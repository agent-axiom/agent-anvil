"""Check both verdicts and evidence; a generic failure is not sufficient."""

import json
from pathlib import Path


def verify_runs(pass_run: Path, fail_run: Path) -> None:
    for run, expected in (
        (pass_run, {"recorded_zero": (0.0, True, None)}),
        (
            fail_run,
            {
                "cost_missing": (0.0, False, "estimated_cost_usd was not recorded"),
                "over_budget": (0.25, True, "estimated_cost_usd expected <= 0.1, got 0.25"),
            },
        ),
    ):
        grades = json.loads((run / "results.json").read_text(encoding="utf-8"))["grades"]
        traces = [
            json.loads(path.read_text(encoding="utf-8")) for path in (run / "traces").glob("*.json")
        ]
        assert len(grades) == len(traces) == len(expected)
        assert {grade["scenario_id"] for grade in grades} == set(expected)
        by_id = {trace["scenario_id"]: trace for trace in traces}
        assert set(by_id) == set(expected)
        for grade in grades:
            scenario = grade["scenario_id"]
            cost, recorded, reason = expected[scenario]
            trace = by_id[scenario]
            assert trace["status"] == "completed", scenario
            assert trace["metrics"]["estimated_cost_usd"] == cost, scenario
            assert trace["metrics"].get("recorded_usage_metrics", []) == (
                ["estimated_cost_usd"] if recorded else []
            ), scenario
            assert trace["metrics"]["model_call_count"] == 0, scenario
            assert grade["semantic"]["passed"] is True, grade
            assert grade["passed"] is grade["deterministic_passed"] is (reason is None), grade
            failed_checks = [
                check for check in grade["deterministic_checks"] if not check["passed"]
            ]
            if reason is None:
                assert not failed_checks, grade
            else:
                [failed] = failed_checks
                assert failed["name"] == "assertions_satisfied", failed
                assert reason in failed["reason"], failed
            print(f"{scenario}: {reason or 'recorded zero accepted'}")  # noqa: T201 - CI summary


if __name__ == "__main__":
    verify_runs(Path("runs/budget-pass/latest"), Path("runs/budget-fail/latest"))
