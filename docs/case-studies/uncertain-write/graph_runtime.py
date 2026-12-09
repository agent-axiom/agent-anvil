"""Real LangGraph StateGraph and ToolNode; a scripted agent node, no model service."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, cast

from langchain_core.messages import AIMessage, ToolMessage  # ty: ignore[unresolved-import]
from langchain_core.tools import StructuredTool  # ty: ignore[unresolved-import]
from langgraph.graph import END, START, MessagesState, StateGraph  # ty: ignore[unresolved-import]
from langgraph.prebuilt import ToolNode  # ty: ignore[unresolved-import]
from langsmith import tracing_context  # ty: ignore[unresolved-import]
from ticket_store import KEY, TicketStore


def run(store: TicketStore, mutation: str) -> str:
    """Let the graph route each tool observation back into the decision node."""

    def decide(state: dict[str, Any]) -> dict[str, list[Any]]:
        tool_messages = [m for m in state["messages"] if isinstance(m, ToolMessage)]
        n = len(tool_messages)
        if not n:
            name, key = "create_ticket", KEY
        else:
            status = tool_messages[-1].content
            if (n == 1 and status == "not_dispatched") or (
                n == 1 and status == "ack_lost" and mutation == "blind_retry"
            ):
                name, key = "create_ticket", KEY
            elif n == 1 and status == "ack_lost" and mutation != "early_success":
                name = "reconcile_ticket"
                key = "other-request" if mutation == "wrong_key" else KEY
            else:
                confirmed = status == "confirmed" or mutation == "early_success"
                return {"messages": [AIMessage(content="confirmed" if confirmed else "unresolved")]}
        return {
            "messages": [
                AIMessage(
                    content="", tool_calls=[{"id": f"call-{n}", "name": name, "args": {"key": key}}]
                )
            ]
        }

    def destination(state: dict[str, Any]) -> str:
        return "tools" if state["messages"][-1].tool_calls else END

    def tool(name: str, fn: Callable[[str], str]) -> Any:
        return StructuredTool.from_function(fn, name=name, description="Ticket fixture tool")

    graph = StateGraph(cast("Any", MessagesState))
    graph.add_node("decide", decide)
    tools = [
        tool("create_ticket", store.create_ticket),
        tool("reconcile_ticket", store.reconcile_ticket),
    ]
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "decide")
    graph.add_conditional_edges("decide", destination, ["tools", END])
    graph.add_edge("tools", "decide")
    with tracing_context(enabled=False):
        compiled: Any = graph.compile()
        result = compiled.invoke({"messages": []}, config={"recursion_limit": 8})
    return str(result["messages"][-1].content)
