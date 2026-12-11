"""Export observed offline runs to a ResiliReplay 0.7.1 trace-only campaign."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from pathlib import Path
from typing import TYPE_CHECKING

from graph_runtime import run as run_graph
from sdk_runtime import run as run_sdk
from ticket_store import CASES, MUTATIONS, ticket_store

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from ticket_store import TicketStore

TraceEntry = tuple[str, str, str | None, dict[str, object]]


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def encode_trace(run_id: str, entries: list[TraceEntry]) -> Iterator[str]:
    for index, (kind, actor, tool, payload) in enumerate(entries):
        event = {
            "schemaVersion": "1.0",
            "runId": run_id,
            "stepId": f"s{index}",
            "sequence": index,
            "timestamp": f"2026-01-01T00:00:{index:02}Z",
            "type": kind,
            "actor": actor,
            "metadata": {},
            "payload": payload,
            "payloadHash": hashlib.sha256(canonical(payload).encode()).hexdigest(),
        }
        if tool is not None:
            event["tool"] = tool
        yield canonical(event)


def observe(
    runtime: str,
    run: Callable[[TicketStore, str], str],
    case: str,
    variant: str,
    observation: str,
) -> list[TraceEntry]:
    with ticket_store(case) as store:
        answer = run(store, variant)
        entries: list[TraceEntry] = [("run_started", runtime, None, {"case": case})]
        for event in store.events:
            if observation == "dispatch" and event["outcome"] == "not_dispatched":
                entries.append(("retry", runtime, None, {"reason": "not_dispatched"}))
                continue
            entries.append(
                ("tool_requested", runtime, event["name"], {"operationKey": event["key"]})
            )
            entries.append(("tool_result", runtime, event["name"], {"outcome": event["outcome"]}))
        entries.append(("shared_state_read", "fixture", None, dict(store.audit())))
        entries.append(("run_completed", runtime, None, {"status": answer}))
    return entries


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory for trace and campaign files")
    parser.add_argument("--observation", choices=("dispatch", "attempt"), default="dispatch")
    args = parser.parse_args()
    output: Path = args.output
    output.mkdir()
    (output / "traces").mkdir()
    targets = []
    scenarios = []
    runtimes = (("langgraph", run_graph), ("openai-agents", run_sdk))
    for (runtime, run), case, variant in itertools.product(
        runtimes, sorted(CASES), sorted(MUTATIONS)
    ):
        run_id = f"{runtime}-{case}-{variant}".replace("_", "-")
        path = Path("traces") / f"{run_id}.jsonl"
        events = observe(runtime, run, case, variant, args.observation)
        (output / path).write_text("\n".join(encode_trace(run_id, events)) + "\n", encoding="utf-8")
        targets.append({"id": run_id, "kind": "trace", "trace": path.as_posix()})
        assertions: dict[str, str | bool] = {"outcome": "passed"}
        if case != "pre_dispatch":
            assertions["noDuplicateSideEffects"] = True
        scenarios.append(
            {
                "id": run_id,
                "target": run_id,
                "fault": "none",
                "recovery": "none",
                "assertions": assertions,
            }
        )
    campaign = {
        "schemaVersion": "1.0",
        "kind": "resilireplay-campaign",
        "id": "uncertain-write",
        "description": "Offline cross-runner comparison",
        "seed": 42,
        "targets": targets,
        "scenarios": scenarios,
    }
    (output / "campaign.json").write_text(canonical(campaign) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
