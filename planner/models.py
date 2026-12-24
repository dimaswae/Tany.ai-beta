"""Domain models for the generic Academic Planner foundation."""

from __future__ import annotations

from datetime import date, datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class PlanType(str, Enum):
    PERSONAL_ACADEMIC = "personal_academic"
    ACADEMIC_PROCEDURE = "academic_procedure"


class PlanStatus(str, Enum):
    COLLECTING_INFORMATION = "collecting_information"
    READY_FOR_ANALYSIS = "ready_for_analysis"
    ANALYZING = "analyzing"
    PLAN_GENERATED = "plan_generated"
    NEEDS_REVISION = "needs_revision"
    ERROR = "error"


class TaskPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class TaskStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    BLOCKED = "blocked"


class TaskKind(str, Enum):
    ACTIONABLE = "actionable"
    INFORMATIONAL = "informational"


class ReadinessStatus(str, Enum):
    READY = "ready"
    NOT_READY = "not_ready"
    UNKNOWN = "unknown"
    NEEDS_INFORMATION = "needs_information"
    REQUIRES_MANUAL_VERIFICATION = "requires_manual_verification"
    INDETERMINATE = "indeterminate"


ALLOWED_TRANSITIONS: dict[PlanStatus, set[PlanStatus]] = {
    PlanStatus.COLLECTING_INFORMATION: {
        PlanStatus.READY_FOR_ANALYSIS,
        PlanStatus.ERROR,
    },
    PlanStatus.READY_FOR_ANALYSIS: {
        PlanStatus.ANALYZING,
        PlanStatus.COLLECTING_INFORMATION,
        PlanStatus.ERROR,
    },
    PlanStatus.ANALYZING: {
        PlanStatus.PLAN_GENERATED,
        PlanStatus.NEEDS_REVISION,
        PlanStatus.ERROR,
    },
    PlanStatus.PLAN_GENERATED: {
        PlanStatus.NEEDS_REVISION,
        PlanStatus.ERROR,
    },
    PlanStatus.NEEDS_REVISION: {
        PlanStatus.COLLECTING_INFORMATION,
        PlanStatus.READY_FOR_ANALYSIS,
        PlanStatus.ANALYZING,
        PlanStatus.ERROR,
    },
    PlanStatus.ERROR: {
        PlanStatus.COLLECTING_INFORMATION,
        PlanStatus.NEEDS_REVISION,
    },
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class StudentContext(BaseModel):
    program: str | None = None
    semester: int | None = Field(default=None, ge=1, le=16)
    metadata: dict[str, Any] = Field(default_factory=dict)


class RequirementItem(BaseModel):
    requirement_id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    citations: list[str] = Field(default_factory=list)


class ReadinessAssessment(BaseModel):
    overall_status: ReadinessStatus = ReadinessStatus.UNKNOWN
    fulfilled_requirements: list[RequirementItem] = Field(default_factory=list)
    unmet_requirements: list[RequirementItem] = Field(default_factory=list)
    unknown_requirements: list[RequirementItem] = Field(default_factory=list)
    explanation: str = ""
    citations: list[str] = Field(default_factory=list)


class PlanTask(BaseModel):
    task_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = ""
    priority: TaskPriority = TaskPriority.MEDIUM
    status: TaskStatus = TaskStatus.PENDING
    dependencies: list[str] = Field(default_factory=list)
    due_date: date | None = None
    source_citations: list[str] = Field(default_factory=list)
    requirement_ids: list[str] = Field(default_factory=list)
    task_kind: TaskKind = TaskKind.ACTIONABLE
    manual_verification_required: bool = False
    optional: bool = False


class AcademicPlan(BaseModel):
    plan_id: str = Field(min_length=1)
    plan_type: PlanType
    title: str = Field(min_length=1)
    goal: str = Field(min_length=1)
    student_context: StudentContext = Field(default_factory=StudentContext)
    status: PlanStatus = PlanStatus.COLLECTING_INFORMATION
    workflow_id: str | None = None
    assessment_status: ReadinessStatus | None = None
    readiness: ReadinessAssessment | None = None
    tasks: list[PlanTask] = Field(default_factory=list)
    timeline: list[dict[str, Any]] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=_utc_now)

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AcademicPlan:
        return cls.model_validate(data)
