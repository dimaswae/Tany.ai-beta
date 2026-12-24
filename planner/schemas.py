"""Data contracts for Academic Planner validation and lifecycle transitions."""

from __future__ import annotations

from pydantic import BaseModel, Field

from planner.models import PlanStatus


class PlanValidationResult(BaseModel):
    ok: bool
    errors: list[str] = Field(default_factory=list)


class PlanTransitionRequest(BaseModel):
    target_status: PlanStatus
    reason: str = ""
