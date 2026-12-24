"""Minimal typed state schema for the Tany.AI LangGraph orchestrator."""

from __future__ import annotations

from typing import TypedDict


class GraphState(TypedDict, total=False):
    user_input: str
    conversation_history: list
    messages: list
    retrieved_knowledge: list[dict]
    tool_results: list[str]
    citations: list[str]
    citation_provenance: list[dict]
    execution_mode: str
    error: str | None
    final_response: str
    iterations: int
    start_time: float
    planner_state: dict | None
    planner_active: bool
    intent: str
