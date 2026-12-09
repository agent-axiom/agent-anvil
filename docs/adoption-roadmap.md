# Agent Anvil adoption roadmap

Agent Anvil should earn its place in CI when a team needs to compare what
different tool-using agents **did**, not just grade their final answers. Keep
the case-study result as a constraint: for a single deterministic check on
one MCP server, [plain pytest was simpler](case-studies/albu-mcp-pytest/README.md).

1. **Make integrations trustworthy.** External agents must be able to report a
   tool failure without losing the trace. Keep the same assertions usable
   across transports. Add format and exit-code tests for both the failing
   and recovered paths.
2. **Prove portability.** Use the same versioned scenario and expected
   semantics against two different agent implementations. Publish a
   copy-and-run example and compare against a small native test. Measure time
   to wire up the first scenario, what changes when adding the second agent,
   and whether the report makes the failure easier to diagnose.
   The [uncertain-write example](case-studies/uncertain-write/README.md)
   exercises a single contract on the OpenAI Agents SDK and LangGraph.
3. **Earn outside adoption.** Make the example useful enough for a maintainer
   to try without moving observability data or signing up for a service.
   Target three independent repositories that still run the check after a
   release. Count retained workflows and useful bug reports, not stars,
   downloads without context, or generated PR volume.

Anvil should work alongside existing observability platforms. Do not build
another dashboard until the portable CI workflow has demonstrated demand.
Publish negative comparisons as well as positive ones.
