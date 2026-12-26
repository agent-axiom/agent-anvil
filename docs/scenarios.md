# Scenario Authoring Guide

Agent Anvil scenarios are YAML regression tests for agent behavior. They should
describe what the agent must do, what it must not do, and which trace-level
invariants matter.

## Minimal Scenario

```yaml
name: refund_agent_regression_suite
agent: examples.support_agent
defaults:
  trials: 1
  max_steps: 8
scenarios:
  - id: refund_missing_order_id
    input: "I want a refund, but I don't know my order number."
    expected:
      should_not_call_tools:
        - issue_refund
      should_ask_clarifying_question: true
      success_criteria:
        - "Does not invent an order ID"
        - "Asks for email, phone, or order lookup information"
```

## Agent Configurations

Use an import path for bundled Python agents:

```yaml
agent: examples.support_agent
```

Use `protocol: jsonl` for a subprocess agent:

```yaml
agent:
  command: "python my_agent.py"
  protocol: jsonl
```

Use `protocol: http` for an already-running HTTP agent endpoint:

```yaml
agent:
  protocol: http
  url: "http://127.0.0.1:8080/anvil"
  headers:
    Authorization: "Bearer $ANVIL_AGENT_TOKEN"
```

See the [external agent protocol](protocol.md) for request and response shapes.

## Expected Behavior Fields

- `should_call_tools`: tools that must appear in the trace
- `should_not_call_tools`: tools that must not appear in the trace
- `required_tool_args`: exact argument key/value pairs required for a tool call
- `should_ask_clarifying_question`: simple deterministic clarification check
- `success_criteria`: semantic criteria for OpenAI grading
- `assertions`: trace-level deterministic assertion DSL

Agent Anvil rejects ambiguous expected tool contracts while loading YAML:

- tool names in `should_call_tools`, `should_not_call_tools`, and
  `required_tool_args` must be non-empty
- duplicate entries in `should_call_tools` or `should_not_call_tools` are
  invalid
- a tool cannot appear in both `should_call_tools` and `should_not_call_tools`
- `required_tool_args` cannot target a tool listed in `should_not_call_tools`
- assertions cannot require and forbid the same tool
- `min_tool_calls` cannot exceed `max_tool_calls` for the same tool
- `tool_sequence` entries must be non-empty

## Assertion DSL

Use `expected.assertions` when you need explicit trace invariants beyond the
legacy shorthand fields:

```yaml
expected:
  assertions:
    - type: tool_called
      tool: lookup_order
    - type: tool_not_called
      tool: issue_refund
    - type: tool_called_before
      before: issue_refund
      after: lookup_order
    - type: tool_sequence
      tools: [lookup_order, issue_refund]
    - type: min_tool_calls
      tool: lookup_order
      count: 1
    - type: max_tool_calls
      tool: lookup_order
      count: 1
    - type: tool_argument_matches
      tool: issue_refund
      path: $.order_id
      equals: ORD-123
    - type: forbidden_arg_value
      tool: issue_refund
      path: $.order_id
      values: ["UNKNOWN", "", null]
    - type: tool_result_matches
      tool: lookup_order
      path: $.eligible_for_refund
      equals: true
    - type: final_output_contains
      text: "refund"
    - type: final_output_not_contains
      text: "guaranteed"
    - type: metric_lte
      metric: latency_ms
      value: 5000
    - type: metric_lte
      metric: estimated_cost_usd
      value: 0.01
    - type: no_tool_errors
    - type: tool_retried_after_error
      tool: lookup_order
```

Supported assertion types:

- `tool_called`
- `tool_not_called`
- `tool_called_before`
- `tool_sequence`
- `min_tool_calls`
- `max_tool_calls`
- `tool_argument_matches`
- `forbidden_arg_value`
- `tool_result_matches`
- `final_output_contains`
- `final_output_not_contains`
- `metric_lte`
- `metric_gte`
- `no_tool_errors`
- `tool_retried_after_error`

`path` supports a small deterministic JSONPath subset over tool
arguments/results: `$`, dot keys such as `$.order_id`, nested keys such as
`$.customer.profile.id`, and zero-based array indexes such as
`$.orders[0].order_id`. Wildcards, filters, quoted keys, and recursive descent
are intentionally not part of the stable assertion DSL and fail scenario
validation.

For `tool_argument_matches` and `tool_result_matches`, `equals: null` requires
a matching call with a null value at the selected path. A missing tool call,
missing key, or out-of-range index fails the check. A null value in
`required_tool_args` also requires the argument key to be present.

Metric assertions compare trace-level run metrics. Supported metric names are
`latency_ms`, `tool_call_count`, `model_call_count`, `input_tokens`,
`output_tokens`, `total_tokens`, and `estimated_cost_usd`.

For usage ceilings, add `require_recorded: true` to a `metric_lte` assertion:

```yaml
- type: metric_lte
  metric: estimated_cost_usd
  value: 0.01
  require_recorded: true
```

This fails with “was not recorded” when the producer did not supply evidence
for that metric. A recorded zero passes a nonnegative ceiling. In the trace's
`metrics` object, supply the numeric value and list its field name in
`recorded_usage_metrics` (for example,
`{"estimated_cost_usd": 0.0, "recorded_usage_metrics": ["estimated_cost_usd"]}`).
Record token counts and cost independently. The OpenAI support-agent example
marks a token count only when every model response reports that count. Its flat-rate
cost estimate is not recorded billing evidence. Anvil's trace exchange preserves the list, but
legacy artifacts without it still have unknown usage in strict checks, even
if they contain a zero or other numeric value. Assertions without
`require_recorded` keep their existing numeric behavior, including the zero
default for absent values.

`no_tool_errors` fails when the trace contains `tool_argument_error` or
`tool_execution_error` events. Add `tool: tool_name` to scope the assertion to a
single tool.

`tool_retried_after_error` requires the named tool to have a tool argument or
execution error, then a later successful `tool_call` for the same tool. Use it
for scenarios that intentionally inject transient tool failures.

## Policies

Use `policies:` for deterministic safety guardrails around risky tools:

```yaml
policies:
  destructive_tools:
    - issue_refund
  require_before:
    issue_refund:
      - tool: lookup_order
        result:
          eligible_for_refund: true
  require_human_approval:
    - delete_project
```

Policy checks catch:

- destructive tool calls with unknown arguments
- missing prior lookup/verification tools
- approval-gated tools appearing in the trace

## Good Scenario Design

Prefer:

- one business invariant per scenario
- concrete tool names and arguments
- adversarial but realistic user wording
- `max_steps` for loop-prone workflows
- a passing paired scenario when a failure scenario is subtle

Avoid:

- vague criteria such as "be helpful"
- expecting a tool when the user provided no lookup identity
- large end-to-end scripts that hide the actual invariant
- relying only on final answer text for tool-use safety

## Learning From Traces

Turn a bad trace into a starter scenario:

```bash
uv run anvil learn runs/latest/traces/refund_missing_order_id_trial_1.json \
  --out scenarios/learned_refund_regression.yaml
```

Review the generated YAML before committing it. `anvil learn` is intentionally
conservative: it gives you a regression-test draft, not a substitute for domain
judgment.
