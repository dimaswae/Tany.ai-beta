"""Minimal typed state schema for future planner orchestration."""

from __future__ import annotations

from typing import TypedDict

from planner.models import AcademicPlan


class PlannerState(TypedDict, total=False):
    plan: AcademicPlan | None
    active_step_id: str | None
    validation_errors: list[str]
    status: str
