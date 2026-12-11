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

## Trace-only comparison with ResiliReplay 0.7.1

ResiliReplay also supports local recovery checks. Here its published CLI
ran a [trace campaign](https://github.com/aliengineering-byte/resilireplay/blob/v0.7.1/docs/CAMPAIGN_SCHEMA.md)
on fresh executions of **the same Python drivers and SQLite fixture**. The exporter
translates observations without deciding whether the recovery was correct. It
preserves the operation key, outcome, independent store audit, and final status.
This tests the built-in trace campaign assertions, not ResiliReplay's MCP fault
injector, live framework capture, or custom test extensions. No approved
baseline or model API is used.

| Case on each runtime | Anvil + native pytest | ResiliReplay, dispatch view |
| --- | --- | --- |
| Correct policy, all three cases | Accepted | Accepted |
| Blind retry after a lost reply | Rejected | Rejected |
| Premature success | Rejected | Accepted |
| Reconciliation with the wrong key | Rejected | Accepted |

The dispatch view emits a retry marker for the pre-dispatch failure and a
tool request only for a dispatched operation. ResiliReplay flags two same-key
requests after a lost reply even when SQLite deduplicates the insert. It does
not compare the reconciliation key or final status to the case-specific
expectations in this campaign. The alternative attempt view emits the
pre-dispatch attempt as another tool request; with that mapping the verified
retry is also rejected as a duplicate. This difference is about the
observation boundary, not the number of committed rows. It is not a claim
that a custom ResiliReplay check cannot enforce the full contract.

To reproduce from the repository root, choose a new output directory:

```bash
export OPENAI_AGENTS_DISABLE_TRACING=1
uv run --isolated --frozen --no-dev --python 3.12 \
  --with-requirements docs/case-studies/uncertain-write/requirements.txt \
  python docs/case-studies/uncertain-write/export_resilireplay.py ./resilireplay-dispatch
(cd resilireplay-dispatch && \
  npx --yes resilireplay@0.7.1 campaign run campaign.json --output evidence)
```

The campaign intentionally exits nonzero: 20 of 24 runs match its assertions,
and four blind retries fail. Rerun the export with `--observation attempt` in
a different directory: 12 of 24 match. The counts include variants exercised
against the pre-dispatch control, where these variants do not change the
agent's behavior. Per-case metrics are in `evidence/campaign-run.json`.

The lost-reply case is inspired by the
[Agent Architecture companion trace](https://github.com/agent-axiom/agent-arch/blob/main/docs/companion/artifacts/trace-post-dispatch-timeout.jsonl).
This is a synthetic CI example, not an external adoption or production claim.
