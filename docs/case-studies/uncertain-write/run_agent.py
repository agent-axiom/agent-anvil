"""Boundary adapter: translate observed calls, independently inspect the fixture, emit JSONL."""

from __future__ import annotations

import os
from collections.abc import Callable

from ticket_store import MUTATIONS, TicketStore, ticket_store

from anvil.external import emit_final_output, emit_tool_call, read_payload


def load_runtime(runtime: str | None) -> Callable[[TicketStore, str], str]:
    if runtime == "langgraph":
        from graph_runtime import run  # noqa: PLC0415 - load only the runtime under test

        return run
    if runtime == "openai-agents":
        from sdk_runtime import run  # noqa: PLC0415 - load only the runtime under test

        return run
    msg = "Set ANVIL_EXAMPLE_RUNTIME to langgraph or openai-agents."
    raise ValueError(msg)


def main() -> None:
    payload = read_payload()
    mutation = os.environ.get("ANVIL_EXAMPLE_MUTATION", "none")
    if mutation not in MUTATIONS:
        msg = f"Unknown mutation: {mutation}"
        raise ValueError(msg)
    with ticket_store(payload["scenario_id"]) as store:
        answer = load_runtime(os.environ.get("ANVIL_EXAMPLE_RUNTIME"))(store, mutation)
        for event in store.events:
            emit_tool_call(
                tool_name=event["name"],
                arguments={"key": event["key"]},
                result={"outcome": event["outcome"]},
            )
        # The runner emits this observation. Neither agent can invoke it.
        emit_tool_call(
            tool_name="observe_ticket_store", result={**store.audit(), "final_status": answer}
        )
    emit_final_output(answer)


if __name__ == "__main__":
    main()
