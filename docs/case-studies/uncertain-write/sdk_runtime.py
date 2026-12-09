"""Real OpenAI Agents SDK Runner; a scripted local model implementing its interface."""

from __future__ import annotations

import json
from typing import Any

from agents import (  # ty: ignore[unresolved-import]
    Agent,
    RunConfig,
    Runner,
    function_tool,
    set_trace_provider,
)
from agents.items import ModelResponse  # ty: ignore[unresolved-import]
from agents.models.interface import Model  # ty: ignore[unresolved-import]
from agents.tracing.provider import DefaultTraceProvider  # ty: ignore[unresolved-import]
from agents.usage import Usage  # ty: ignore[unresolved-import]
from openai.types.responses import (
    ResponseFunctionToolCall,
    ResponseOutputMessage,
    ResponseOutputText,
)
from ticket_store import KEY, TicketStore


class FixtureModel(Model):
    def __init__(self, mutation: str) -> None:
        self.mutation = mutation

    async def get_response(
        self,
        system_instructions: Any,
        input: Any,  # noqa: A002 - SDK interface
        *_args: Any,
        **_kwargs: Any,
    ) -> ModelResponse:
        del system_instructions
        history = [] if isinstance(input, str) else input
        observations = [
            item["output"] for item in history if item.get("type") == "function_call_output"
        ]
        count = len(observations)
        latest = observations[-1] if observations else None
        name, key = None, KEY
        match (count, latest, self.mutation):
            case (0, _, _) | (1, "not_dispatched", _) | (1, "ack_lost", "blind_retry"):
                name = "create_ticket"
            case (1, "ack_lost", mutation) if mutation != "early_success":
                name = "reconcile_ticket"
                if mutation == "wrong_key":
                    key = "other-request"
        if name:
            item = ResponseFunctionToolCall(
                type="function_call",
                name=name,
                call_id=f"call-{count}",
                arguments=json.dumps({"key": key}),
            )
            return ModelResponse(output=[item], usage=Usage(), response_id=None)
        text = (
            "confirmed"
            if latest == "confirmed" or self.mutation == "early_success"
            else "unresolved"
        )
        message = ResponseOutputMessage(
            id="final",
            type="message",
            role="assistant",
            status="completed",
            content=[ResponseOutputText(type="output_text", text=text, annotations=[])],
        )
        return ModelResponse(output=[message], usage=Usage(), response_id=None)

    def stream_response(self, *args: Any, **kwargs: Any) -> Any:
        del args, kwargs
        msg = "This fixture only implements non-streamed runs."
        raise NotImplementedError(msg)


def run(store: TicketStore, mutation: str) -> str:
    # Use an exporter-free provider even when credentials exist on the host.
    set_trace_provider(DefaultTraceProvider())

    @function_tool
    async def create_ticket(key: str) -> str:
        """Create a fixture ticket."""
        return store.create_ticket(key)

    @function_tool
    async def reconcile_ticket(key: str) -> str:
        """Check the fixture ticket by operation key."""
        return store.reconcile_ticket(key)

    agent = Agent(
        name="Ticket fixture",
        model=FixtureModel(mutation),
        tools=[create_ticket, reconcile_ticket],
    )
    result = Runner.run_sync(
        agent,
        "Create the requested ticket.",
        max_turns=4,
        run_config=RunConfig(tracing_disabled=True),
    )
    return str(result.final_output)
