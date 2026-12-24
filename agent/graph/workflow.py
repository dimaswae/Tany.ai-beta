"""LangGraph workflow builder and runner for Tany.AI."""

from __future__ import annotations

from collections.abc import Callable

from langgraph.graph import END, START, StateGraph

from agent.config import MAKS_LANGKAH, PROMPT_SISTEM
from agent.graph.nodes import make_nodes
from agent.graph.state import GraphState
from agent.tools import Sesi
from tany.knowledge import Gudang


def build_graph(
    *,
    llm_factory: Callable[[float], object],
    retrieve_fn: Callable[[str], list[dict]],
    gudang: Gudang,
    sesi: Sesi | None = None,
    prompt_sistem: str = PROMPT_SISTEM,
    maks_langkah: int = MAKS_LANGKAH,
):
    """Compile the single-agent LangGraph orchestrator."""
    active_sesi = sesi if sesi is not None else Sesi()
    nodes = make_nodes(
        llm_factory=llm_factory,
        retrieve_fn=retrieve_fn,
        gudang=gudang,
        sesi=active_sesi,
        prompt_sistem=prompt_sistem,
        maks_langkah=maks_langkah,
    )
    graph = StateGraph(GraphState)
    graph.add_node("initialize", nodes["initialize"])
    graph.add_node("planner_gathering", nodes["planner_gathering"])
    graph.add_node("agent", nodes["agent"])
    graph.add_node("tools", nodes["tools"])
    graph.add_node("finalization", nodes["finalization"])
    graph.add_node("fallback", nodes["fallback"])

    graph.add_edge(START, "initialize")
    graph.add_conditional_edges(
        "initialize",
        nodes["route_after_initialize"],
        {
            "planner_gathering": "planner_gathering",
            "agent": "agent",
        },
    )
    graph.add_edge("planner_gathering", END)
    graph.add_conditional_edges(
        "agent",
        nodes["route_after_agent"],
        {
            "tools": "tools",
            "finalization": "finalization",
            "fallback": "fallback",
        },
    )
    graph.add_edge("tools", "agent")
    graph.add_edge("finalization", END)
    graph.add_edge("fallback", END)
    return graph.compile()


def run_graph(
    pertanyaan: str,
    riwayat=None,
    *,
    gudang: Gudang,
    llm_factory: Callable[[float], object],
    retrieve_fn: Callable[[str], list[dict]],
    prompt_sistem: str = PROMPT_SISTEM,
    maks_langkah: int = MAKS_LANGKAH,
    planner_state: dict | None = None,
) -> dict:
    """Execute one user turn through the compiled LangGraph orchestrator."""
    app = build_graph(
        llm_factory=llm_factory,
        retrieve_fn=retrieve_fn,
        gudang=gudang,
        prompt_sistem=prompt_sistem,
        maks_langkah=maks_langkah,
    )
    state = app.invoke(
        {
            "user_input": pertanyaan,
            "conversation_history": list(riwayat) if riwayat else [],
            "planner_state": planner_state,
        }
    )
    return {
        "jawaban": state.get("final_response", ""),
        "sumber": state.get("citations", []),
        "alat": state.get("tool_results", []),
        "execution_mode": state.get("execution_mode", "agent"),
        "planner_state": state.get("planner_state"),
    }
