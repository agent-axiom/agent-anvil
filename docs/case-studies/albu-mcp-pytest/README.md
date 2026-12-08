# When pytest is enough: an albu-mcp case study

**Recommendation:** use pytest for this albu-mcp release check. Do not adopt a second
test runner on the strength of this result. Agent Anvil is still worth testing
on a suite where standardized traces across multiple agent implementations
might repay the integration cost.

## Case and method

[Historical albu-mcp fix](https://github.com/dKosarevsky/albu-mcp/commit/559003b231a45c6da6fc380b030054a3297bd2d4):
the dataset profile could construct a preview, but did not expose the tool
that records feedback on it. The fix already added an upstream smoke test;
this pilot is an independent, shared-driver comparison, not a new product bug.

A generated 24×24 RGB image goes through the real stdio MCP server:
onboard → validate → render → record feedback. Both implementations check
the same tool order, visible MCP errors, readiness and accepted feedback.
No model inference, credentials or paid API calls. The old and fixed source
revisions ran under the same dependency lock. The current server ran under
its own lock while the shared driver retained the legacy client.

## Observed

| albu-mcp source | pytest | Anvil |
|---|---|---|
| Before fix (`5f9165a`) | fail (1) | fail (1) |
| Fixed (`559003b`) | pass (0) | pass (0) |
| v1.21.1 checkout (`171e2ca`) | pass (0) | pass (0) |

Both failed because the server returned `Unknown tool: record_preview_feedback`;
all earlier MCP calls completed successfully. See the matrix and compact trace
under `pilot/evidence/`.

pytest produced the exact server error directly in the assertion output,
using the project's existing test runner. Anvil produced a reusable YAML
scenario, machine-readable run artifacts and the full tool trace. It also
needed a JSONL process adapter. At the pinned Anvil revision an external
JSONL agent could not emit the internal `tool_execution_error` event (observed
protocol rejection). We therefore passed the actual MCP response error flag
and message as tool result data, and checked that data explicitly in both
runners. Anvil's human-facing summary named the failed assertion; the exact
MCP error was in its trace.

This is one server-workflow case, not a scalability, performance, CI service,
or multi-agent comparison.

## Reproduce

Copy this case-study directory outside the Agent Anvil checkout before running setup. You will need Git, uv and Python 3.12.
Dependency installation requires network access. The workflow itself uses
only local subprocesses and a generated image.

```bash
./setup.sh current
./pilot/run.sh current
```

Omit `current` from both commands to run only the historical comparison.
The runner expects the old revision to fail and both newer revisions to pass;
its overall exit status is zero when the results match those expectations.
