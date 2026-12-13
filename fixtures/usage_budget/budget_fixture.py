"""Synthetic usage evidence for the Marketplace Action smoke; no model calls."""

from datetime import UTC, datetime

from anvil.trace import TraceMetrics, TraceRun


def run_agent(
    *, input_text: str, scenario_id: str, trial: int, run_id: str, max_steps: int
) -> TraceRun:
    _ = max_steps
    match scenario_id:
        case "recorded_zero":
            metrics = TraceMetrics(
                estimated_cost_usd=0.0, recorded_usage_metrics=["estimated_cost_usd"]
            )
        case "cost_missing":
            metrics = TraceMetrics()
        case "over_budget":
            metrics = TraceMetrics(
                estimated_cost_usd=0.25, recorded_usage_metrics=["estimated_cost_usd"]
            )
        case _:
            raise ValueError(f"Unknown budget smoke scenario: {scenario_id}")

    now = datetime.now(UTC)
    return TraceRun(
        input=input_text,
        scenario_id=scenario_id,
        trial=trial,
        run_id=run_id,
        started_at=now,
        ended_at=now,
        status="completed",
        final_output="Offline fixture completed.",
        metrics=metrics,
    )
