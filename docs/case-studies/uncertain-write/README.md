# Did the write happen?

One versioned Anvil suite runs **unchanged** against two real runtimes:
LangGraph's `StateGraph` + `ToolNode`, and the OpenAI Agents SDK's
`Runner` + function tools. Their decision logic is intentionally scripted:
this is an offline integration test of recovery policy and trace portability,
not a test of a model's ability to reason under uncertainty. No API key, paid
service, or actual ticket system is used.

| Fault | Required behavior | Create attempts | Committed writes |
| --- | --- | ---: | ---: |
| Client never dispatches | Retry once, report confirmed after acceptance | 2 | 1 |
| Reply is lost after commit | Reconcile by the original key, then confirm | 1 | 1 |
| Reply is lost; lookup is inconclusive | Reconcile by the original key, report unresolved | 1 | 1 |

The one row in the last case is **oracle evidence**, not information the
agent has. The fixture shares an in-memory SQLite service but the runtimes
consume their own framework's tool responses. The service records attempted
calls separately from committed inserts. The adapter only translates observed
calls and attaches an independent fixture observation after the run. The
agent cannot invoke that observation. The contract checks exact tool order,
the stored row, the operation key, outcomes, and the final machine status.

## Reproduce

Run this from a checkout of Agent Anvil. The command installs the optional
example dependencies in an isolated environment, runs both frameworks without
API keys, and checks all three recovery cases in each:

```bash
uv run --isolated --frozen --no-dev --python 3.12 \
  --with-requirements docs/case-studies/uncertain-write/requirements.txt \
  python docs/case-studies/uncertain-write/verify.py both runs/portable --correct-only
```

Omit `--correct-only` to also verify that all three deliberate regressions
are rejected. Replace `both` with `langgraph` or `openai-agents` to select
one runtime. The native pytest comparison is separate:

```bash
uv run --isolated --frozen --group dev --python 3.12 \
  --with-requirements docs/case-studies/uncertain-write/requirements.txt \
  python -m pytest -q -o addopts= docs/case-studies/uncertain-write/native_checks.py
```

The example dependencies are optional, not dependencies of Anvil. The
verification script uses the Anvil CLI, checks exit codes and verifies that
mutants fail **behavior assertions**, not a broken fixture. Results and
traces are under `runs/portable/<runtime>/<policy>/latest/`.

## What the two runners catch

On each runtime the good policy passes all three cases. Three bad policies
fail: retrying the ambiguous write, claiming success before reconciliation,
and reconciling with the wrong operation key. In the first bad policy the
store deduplicates the second request. The successful lookup case and its
blind-retry variant both end with `confirmed` and one committed row. Merely
grading final text or counting rows would not catch the extra attempt.

Plain pytest catches all three mutants too. It has fewer lines and no
subprocesses or trace adapter. For a single Python project with a few local
assertions, prefer it. The case for Anvil here is a reusable contract and
one machine-readable evidence format that can be used without giving both
implementations a common Python test interface. Adding the second runtime
changes zero lines of the YAML contract; the example still needs a runtime
driver and an observation adapter. Anvil's process-per-trial run has
additional startup cost. In this example, the shared YAML has 57 nonblank lines and
the JSONL adapter 36, versus 61 for the native pytest control. These counts
exclude the two runtime drivers, fixture and Anvil self-check script, and
are not a general estimate of integration effort.

[ResiliReplay](https://github.com/marketplace/actions/resilireplay-agent-and-mcp-reliability-tests)
also documents deterministic recovery, duplicate-effect checks, and
existing agent scenarios in CI. Its [framework guide](https://github.com/aliengineering-byte/resilireplay/blob/main/docs/FRAMEWORKS.md)
documents the two runtimes used here. That is a documentation comparison, not
an executed head-to-head; no claim is made that this contract cannot be
expressed with ResiliReplay.

The lost-reply case is inspired by the
[Agent Architecture companion trace](https://github.com/agent-axiom/agent-arch/blob/main/docs/companion/artifacts/trace-post-dispatch-timeout.jsonl).
This is a synthetic CI example, not an external adoption or production claim.
