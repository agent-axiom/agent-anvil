from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from anvil.cli import app
from anvil.grading import deterministic_grade_trace
from anvil.scenario import ScenarioCase, ScenarioDefaults
from anvil.storage import write_trace
from anvil.trace import TraceRun
from anvil.trace_bridge import OpenAITracePayloadError, export_openai_trace, import_openai_trace


def _trace() -> TraceRun:
    now = datetime(2026, 5, 5, tzinfo=UTC)
    return TraceRun(
        run_id="run_bridge",
        scenario_id="refund_valid_order",
        trial=1,
        input="Refund ORD-123",
        started_at=now,
        ended_at=now,
        status="completed",
        steps=[
            {
                "type": "model_call",
                "model": "gpt-5.4-mini",
                "input": "Refund ORD-123",
                "output_text": "I will look up the order.",
                "tool_calls": [{"name": "lookup_order"}],
            },
            {
                "type": "tool_call",
                "tool_name": "lookup_order",
                "arguments": {"order_id": "ORD-123"},
                "result": {"eligible_for_refund": True},
            },
        ],
        final_output="Order verified.",
    )


def test_export_openai_trace_maps_anvil_events(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    (run_dir / "traces").mkdir(parents=True)
    write_trace(run_dir, _trace())
    out = tmp_path / "openai-trace.json"

    export_openai_trace(run_dir, out_path=out)

    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["format"] == "openai-trace"
    assert payload["traces"][0]["events"][0]["type"] == "generation"
    assert payload["traces"][0]["events"][1]["type"] == "tool_call"
    assert payload["traces"][0]["events"][1]["name"] == "lookup_order"


def test_import_openai_trace_writes_anvil_trace(tmp_path: Path) -> None:
    source = tmp_path / "openai-trace.json"
    source.write_text(
        json.dumps(
            {
                "format": "openai-trace",
                "run_id": "run_imported",
                "traces": [
                    {
                        "scenario_id": "imported_case",
                        "trial": 1,
                        "input": "hello",
                        "final_output": "done",
                        "events": [
                            {
                                "type": "generation",
                                "model": "gpt-5.4-mini",
                                "output_text": "hello",
                            },
                            {
                                "type": "tool_call",
                                "name": "lookup_order",
                                "arguments": {"order_id": "ORD-123"},
                                "result": {"status": "found"},
                            },
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    out_dir = tmp_path / "imported"

    imported = import_openai_trace(source, out_dir=out_dir)

    assert len(imported) == 1
    trace_path = out_dir / "traces" / "imported_case_trial_1.json"
    assert trace_path.exists()
    trace = TraceRun.model_validate_json(trace_path.read_text(encoding="utf-8"))
    assert trace.steps[0]["type"] == "model_call"
    assert trace.steps[1]["tool_name"] == "lookup_order"
    assert trace.metrics.total_tokens == 0  # Legacy payloads do not include metrics.


def test_import_openai_trace_rejects_non_object_payload(tmp_path: Path) -> None:
    source = tmp_path / "openai-trace.json"
    source.write_text(json.dumps([]), encoding="utf-8")

    with pytest.raises(
        OpenAITracePayloadError,
        match="trace payload must be a JSON object",
    ):
        import_openai_trace(source, out_dir=tmp_path / "imported")


def test_import_openai_trace_rejects_missing_traces_list(tmp_path: Path) -> None:
    source = tmp_path / "openai-trace.json"
    source.write_text(json.dumps({"format": "openai-trace"}), encoding="utf-8")

    with pytest.raises(
        OpenAITracePayloadError,
        match="trace payload traces must be a list",
    ):
        import_openai_trace(source, out_dir=tmp_path / "imported")


def test_import_openai_trace_rejects_non_object_trace_items(tmp_path: Path) -> None:
    source = tmp_path / "openai-trace.json"
    source.write_text(
        json.dumps({"format": "openai-trace", "traces": ["not-an-object"]}),
        encoding="utf-8",
    )

    with pytest.raises(
        OpenAITracePayloadError,
        match="each trace payload item must be a JSON object",
    ):
        import_openai_trace(source, out_dir=tmp_path / "imported")


def test_import_openai_trace_rejects_non_list_events(tmp_path: Path) -> None:
    source = tmp_path / "openai-trace.json"
    source.write_text(
        json.dumps(
            {
                "format": "openai-trace",
                "traces": [{"scenario_id": "bad_events", "events": "not-a-list"}],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(
        OpenAITracePayloadError,
        match="trace payload events must be a list",
    ):
        import_openai_trace(source, out_dir=tmp_path / "imported")


def test_import_openai_trace_rejects_non_object_events(tmp_path: Path) -> None:
    source = tmp_path / "openai-trace.json"
    source.write_text(
        json.dumps(
            {
                "format": "openai-trace",
                "traces": [{"scenario_id": "bad_events", "events": ["not-an-object"]}],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(
        OpenAITracePayloadError,
        match="each trace event must be a JSON object",
    ):
        import_openai_trace(source, out_dir=tmp_path / "imported")


def test_import_openai_trace_wraps_converted_trace_validation_errors(
    tmp_path: Path,
) -> None:
    source = tmp_path / "openai-trace.json"
    source.write_text(
        json.dumps(
            {
                "format": "openai-trace",
                "traces": [
                    {
                        "scenario_id": "bad_tool_call",
                        "events": [{"type": "tool_call", "arguments": {"order_id": "ORD-123"}}],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(
        OpenAITracePayloadError,
        match=r"could not convert OpenAI trace item to anvil\.trace\.v1",
    ):
        import_openai_trace(source, out_dir=tmp_path / "imported")


def test_cli_trace_export_and_import(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    (run_dir / "traces").mkdir(parents=True)
    write_trace(run_dir, _trace())
    out = tmp_path / "openai-trace.json"
    imported = tmp_path / "imported"
    runner = CliRunner()

    export_result = runner.invoke(
        app,
        ["trace", "export", str(run_dir), "--format", "openai-trace", "--out", str(out)],
    )
    import_result = runner.invoke(
        app,
        ["trace", "import", str(out), "--format", "openai-trace", "--out", str(imported)],
    )

    assert export_result.exit_code == 0
    assert import_result.exit_code == 0
    assert (imported / "traces" / "refund_valid_order_trial_1.json").exists()


def test_cli_trace_export_prints_clean_error_for_invalid_trace_artifact(
    tmp_path: Path,
) -> None:
    run_dir = tmp_path / "run"
    (run_dir / "traces").mkdir(parents=True)
    (run_dir / "traces" / "bad-trace.json").write_text("{not json", encoding="utf-8")
    out = tmp_path / "openai-trace.json"

    result = CliRunner().invoke(
        app,
        ["trace", "export", str(run_dir), "--format", "openai-trace", "--out", str(out)],
    )

    assert result.exit_code == 1
    assert "Invalid trace artifact:" in result.stderr
    assert "could not parse trace artifact" in result.stderr
    assert "Traceback" not in result.stderr


def test_cli_trace_import_prints_clean_error_for_malformed_payload(
    tmp_path: Path,
) -> None:
    source = tmp_path / "bad-openai-trace.json"
    source.write_text("{not json", encoding="utf-8")

    result = CliRunner().invoke(
        app,
        [
            "trace",
            "import",
            str(source),
            "--format",
            "openai-trace",
            "--out",
            str(tmp_path / "out"),
        ],
    )

    assert result.exit_code == 1
    assert "Invalid OpenAI trace payload:" in result.stderr
    assert "could not parse" in result.stderr
    assert "Traceback" not in result.stderr


def test_cli_trace_import_prints_clean_error_for_wrong_format(
    tmp_path: Path,
) -> None:
    source = tmp_path / "wrong-format.json"
    source.write_text(json.dumps({"format": "not-openai-trace"}), encoding="utf-8")

    result = CliRunner().invoke(
        app,
        [
            "trace",
            "import",
            str(source),
            "--format",
            "openai-trace",
            "--out",
            str(tmp_path / "out"),
        ],
    )

    assert result.exit_code == 1
    assert "Invalid OpenAI trace payload:" in result.stderr
    assert "trace payload format must be openai-trace" in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize(
    "tools", [["create_ticket", "reconcile_ticket"], ["reconcile_ticket", "create_ticket"]]
)
def test_bridge_preserves_order_and_budget_verdict(tmp_path: Path, tools: list[str]) -> None:
    trace = _trace()
    data = trace.model_dump()
    data["steps"].extend({"type": "tool_call", "tool_name": tool} for tool in tools)
    data["metrics"].update(
        input_tokens=80, output_tokens=40, total_tokens=120, estimated_cost_usd=0.25
    )
    trace = TraceRun.model_validate(data)
    run_dir = tmp_path / "run"
    (run_dir / "traces").mkdir(parents=True)
    write_trace(run_dir, trace)
    exported = export_openai_trace(run_dir, out_path=tmp_path / "exchange.json")
    (imported,) = import_openai_trace(exported, out_dir=tmp_path / "imported")

    assert imported.tool_names() == trace.tool_names()
    assert imported.final_output == trace.final_output
    assert imported.status == trace.status
    for check, expected in [
        (
            {
                "type": "tool_sequence",
                "tools": ["lookup_order", "create_ticket", "reconcile_ticket"],
            },
            tools == ["create_ticket", "reconcile_ticket"],
        ),
        ({"type": "metric_lte", "metric": "total_tokens", "value": 119}, False),
        ({"type": "metric_lte", "metric": "estimated_cost_usd", "value": 0.1}, False),
    ]:
        scenario = ScenarioCase.model_validate(
            {"id": "refund_valid_order", "input": trace.input, "expected": {"assertions": [check]}}
        )
        assert deterministic_grade_trace(scenario, trace, ScenarioDefaults()).passed is expected
        assert deterministic_grade_trace(scenario, imported, ScenarioDefaults()).passed is expected
    assert imported.metrics == trace.metrics


def test_bridge_does_not_invent_completion_time(tmp_path: Path) -> None:
    data = _trace().model_dump()
    data.update(status="running", ended_at=None)
    run_dir = tmp_path / "run"
    (run_dir / "traces").mkdir(parents=True)
    write_trace(run_dir, TraceRun.model_validate(data))
    exported = export_openai_trace(run_dir, out_path=tmp_path / "exchange.json")
    (imported,) = import_openai_trace(exported, out_dir=tmp_path / "imported")

    assert imported.status == "running"
    assert imported.ended_at is None
    assert imported.metrics.latency_ms == 0


def test_bridge_rejects_malformed_metrics(tmp_path: Path) -> None:
    source = tmp_path / "exchange.json"
    source.write_text(
        json.dumps(
            {"format": "openai-trace", "traces": [{"metrics": {"total_tokens": "unknown"}}]}
        ),
        encoding="utf-8",
    )
    out_dir = tmp_path / "imported"

    with pytest.raises(OpenAITracePayloadError, match="total_tokens"):
        import_openai_trace(source, out_dir=out_dir)
    assert not list((out_dir / "traces").glob("*.json"))


@pytest.mark.parametrize(
    ("metrics", "token_failure", "cost_failure"),
    [
        ({}, "was not recorded", "was not recorded"),
        (
            {"total_tokens": 0, "estimated_cost_usd": 0.0},
            "was not recorded",
            "was not recorded",
        ),
        (
            {
                "total_tokens": 0,
                "estimated_cost_usd": 0.0,
                "recorded_usage_metrics": ["total_tokens", "estimated_cost_usd"],
            },
            None,
            None,
        ),
        (
            {
                "total_tokens": 119,
                "estimated_cost_usd": 0.1,
                "recorded_usage_metrics": ["total_tokens", "estimated_cost_usd"],
            },
            None,
            None,
        ),
        (
            {
                "total_tokens": 120,
                "estimated_cost_usd": 0.25,
                "recorded_usage_metrics": ["total_tokens", "estimated_cost_usd"],
            },
            "got 120",
            "got 0.25",
        ),
        (
            {"total_tokens": 120, "recorded_usage_metrics": ["total_tokens"]},
            "got 120",
            "was not recorded",
        ),
    ],
)
def test_strict_budget_distinguishes_recorded_and_missing_usage_after_exchange(
    tmp_path: Path,
    metrics: dict[str, object],
    token_failure: str | None,
    cost_failure: str | None,
) -> None:
    data = _trace().model_dump(mode="json")
    data.pop("steps")
    data["metrics"] = metrics
    source = tmp_path / "source.json"
    source.write_text(json.dumps({"format": "openai-trace", "traces": [data]}))
    first_dir = tmp_path / "first"
    (first,) = import_openai_trace(source, out_dir=first_dir)
    exported = export_openai_trace(first_dir, out_path=tmp_path / "exported.json")
    (second,) = import_openai_trace(exported, out_dir=tmp_path / "second")

    for trace in (first, second):
        for metric, ceiling, problem in (
            ("total_tokens", 119, token_failure),
            ("estimated_cost_usd", 0.1, cost_failure),
        ):
            scenario = ScenarioCase.model_validate(
                {
                    "id": trace.scenario_id,
                    "input": trace.input,
                    "expected": {
                        "assertions": [
                            {
                                "type": "metric_lte",
                                "metric": metric,
                                "value": ceiling,
                                "require_recorded": True,
                            }
                        ]
                    },
                }
            )
            grade = deterministic_grade_trace(scenario, trace, ScenarioDefaults())
            assert grade.passed is (problem is None)
            if problem is not None:
                assert any(problem in check.reason for check in grade.checks)


@pytest.mark.parametrize(
    "metrics",
    [
        {"recorded_usage_metrics": ["estimated_cost_usd"]},
        {"estimated_cost_usd": "nan", "recorded_usage_metrics": ["estimated_cost_usd"]},
        {"total_tokens": -1, "recorded_usage_metrics": ["total_tokens"]},
    ],
)
def test_bridge_rejects_invalid_recorded_usage(tmp_path: Path, metrics: dict[str, object]) -> None:
    source = tmp_path / "source.json"
    source.write_text(json.dumps({"format": "openai-trace", "traces": [{"metrics": metrics}]}))
    with pytest.raises(OpenAITracePayloadError, match="recorded usage metric"):
        import_openai_trace(source, out_dir=tmp_path / "out")
    assert not list((tmp_path / "out" / "traces").glob("*.json"))


def test_strict_budget_rejects_nonusage_metric() -> None:
    with pytest.raises(ValueError, match="only supported for metric_lte on usage metrics"):
        ScenarioCase.model_validate(
            {
                "id": "test_budget",
                "input": "test",
                "expected": {
                    "assertions": [
                        {
                            "type": "metric_lte",
                            "metric": "tool_call_count",
                            "value": 1,
                            "require_recorded": True,
                        }
                    ]
                },
            }
        )
