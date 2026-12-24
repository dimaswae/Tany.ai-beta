"""Generic deterministic action plan engine (workflow-independent)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from planner.assessment import (
    AssessmentResult,
    RequirementEvaluation,
    RequirementEvaluationStatus,
)
from planner.models import (
    AcademicPlan,
    PlanStatus,
    PlanTask,
    PlanType,
    ReadinessStatus,
    StudentContext,
    TaskKind,
    TaskPriority,
    TaskStatus,
)
from planner.requirements import RequirementClassification, VerificationStatus
from planner.validators import validate_plan


class TaskTrigger(str, Enum):
    REQUIREMENT_NOT_MET = "requirement_not_met"
    REQUIREMENT_UNKNOWN = "requirement_unknown"
    REQUIREMENT_MANUAL_VERIFICATION = "requirement_manual_verification"
    ASSESSMENT_NOT_READY = "assessment_not_ready"
    ASSESSMENT_NEEDS_INFORMATION = "assessment_needs_information"
    ASSESSMENT_REQUIRES_MANUAL_VERIFICATION = "assessment_requires_manual_verification"
    ASSESSMENT_INDETERMINATE = "assessment_indeterminate"
    ASSESSMENT_READY = "assessment_ready"


_REQUIREMENT_TRIGGERS = {
    TaskTrigger.REQUIREMENT_NOT_MET,
    TaskTrigger.REQUIREMENT_UNKNOWN,
    TaskTrigger.REQUIREMENT_MANUAL_VERIFICATION,
}

_ASSESSMENT_TRIGGER_STATUS: dict[TaskTrigger, ReadinessStatus] = {
    TaskTrigger.ASSESSMENT_NOT_READY: ReadinessStatus.NOT_READY,
    TaskTrigger.ASSESSMENT_NEEDS_INFORMATION: ReadinessStatus.NEEDS_INFORMATION,
    TaskTrigger.ASSESSMENT_REQUIRES_MANUAL_VERIFICATION: ReadinessStatus.REQUIRES_MANUAL_VERIFICATION,
    TaskTrigger.ASSESSMENT_INDETERMINATE: ReadinessStatus.INDETERMINATE,
    TaskTrigger.ASSESSMENT_READY: ReadinessStatus.READY,
}


class TaskDefinition(BaseModel):
    """Explicit task template supplied by workflow configuration or caller."""

    model_config = ConfigDict(frozen=True)

    task_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = ""
    priority: TaskPriority = TaskPriority.MEDIUM
    requirement_ids: list[str] = Field(default_factory=list)
    triggers: list[TaskTrigger] = Field(min_length=1)
    dependencies: list[str] = Field(default_factory=list)
    optional: bool = False
    manual_verification_required: bool = False
    task_kind: TaskKind = TaskKind.ACTIONABLE
    due_date: date | None = None


def _resolve_workflow(workflow: str | Any) -> tuple[str, str]:
    if isinstance(workflow, str):
        workflow_id = workflow.strip()
        display_name = workflow_id
    else:
        workflow_id = str(getattr(workflow, "workflow_id", "") or "").strip()
        display_name = str(getattr(workflow, "display_name", "") or workflow_id).strip()
    if not workflow_id:
        raise ValueError("A workflow ID or workflow definition with workflow_id is required.")
    return workflow_id, display_name or workflow_id


def _resolve_student_context(
    student_context: StudentContext | Mapping[str, Any] | None,
) -> StudentContext:
    if student_context is None:
        return StudentContext()
    if isinstance(student_context, StudentContext):
        return student_context.model_copy(
            update={"metadata": dict(student_context.metadata)}
        )
    if isinstance(student_context, Mapping):
        return StudentContext(metadata=dict(student_context))
    raise TypeError("student_context must be a StudentContext, mapping, or None.")


def _index_requirement_results(
    assessment: AssessmentResult,
) -> dict[str, RequirementEvaluation]:
    if not isinstance(assessment, AssessmentResult):
        raise TypeError("assessment must be an AssessmentResult.")
    indexed: dict[str, RequirementEvaluation] = {}
    for result in assessment.requirement_results:
        if result.requirement_id in indexed:
            raise ValueError(f"Duplicate requirement result: {result.requirement_id}")
        indexed[result.requirement_id] = result
    return indexed


def _validate_definitions(
    definitions: list[TaskDefinition],
    requirement_results: Mapping[str, RequirementEvaluation],
) -> None:
    known_ids: set[str] = set()
    for definition in definitions:
        if not isinstance(definition, TaskDefinition):
            raise ValueError("Task definitions must be TaskDefinition instances.")
        if definition.task_id in known_ids:
            raise ValueError(f"Duplicate task_id in task definitions: {definition.task_id}")
        known_ids.add(definition.task_id)
        if definition.task_id in definition.dependencies:
            raise ValueError(
                f"Task '{definition.task_id}' cannot depend on itself (dependency cycle)."
            )
        for requirement_id in definition.requirement_ids:
            if requirement_id not in requirement_results:
                raise ValueError(
                    f"Task '{definition.task_id}' references unknown requirement "
                    f"'{requirement_id}'."
                )
        if _REQUIREMENT_TRIGGERS.intersection(definition.triggers):
            if not definition.requirement_ids:
                raise ValueError(
                    f"Task '{definition.task_id}' uses a requirement trigger without requirement_ids."
                )

    for definition in definitions:
        for dependency in definition.dependencies:
            if dependency not in known_ids:
                raise ValueError(
                    f"Task '{definition.task_id}' depends on unavailable task "
                    f"'{dependency}'."
                )


def _requirement_trigger_matches(
    trigger: TaskTrigger,
    result: RequirementEvaluation,
) -> bool:
    if result.verification_status != VerificationStatus.VERIFIED:
        return False
    if result.status == RequirementEvaluationStatus.NOT_APPLICABLE:
        return False
    if trigger == TaskTrigger.REQUIREMENT_NOT_MET:
        return result.status == RequirementEvaluationStatus.NOT_MET
    if trigger == TaskTrigger.REQUIREMENT_UNKNOWN:
        return (
            result.status == RequirementEvaluationStatus.UNKNOWN
            and not result.manual_verification_required
        )
    if trigger == TaskTrigger.REQUIREMENT_MANUAL_VERIFICATION:
        return (
            result.status == RequirementEvaluationStatus.UNKNOWN
            and result.manual_verification_required
        )
    return False


def _definition_matches(
    definition: TaskDefinition,
    assessment: AssessmentResult,
    requirement_results: Mapping[str, RequirementEvaluation],
) -> bool:
    linked_results = [
        requirement_results[requirement_id]
        for requirement_id in definition.requirement_ids
    ]
    if linked_results and all(
        result.status == RequirementEvaluationStatus.NOT_APPLICABLE
        for result in linked_results
    ):
        return False
    if (
        not definition.optional
        and linked_results
        and all(
            result.classification == RequirementClassification.OPTIONAL
            for result in linked_results
        )
    ):
        return False

    for trigger in definition.triggers:
        assessment_status = _ASSESSMENT_TRIGGER_STATUS.get(trigger)
        if assessment_status is not None:
            if assessment.overall_status == assessment_status:
                return True
            continue

        for requirement_id in definition.requirement_ids:
            result = requirement_results[requirement_id]
            if (
                result.classification == RequirementClassification.OPTIONAL
                and not definition.optional
            ):
                continue
            if _requirement_trigger_matches(trigger, result):
                return True
    return False


def generate_action_plan(
    workflow: str | Any,
    assessment: AssessmentResult,
    task_definitions: Iterable[TaskDefinition] | None = None,
    *,
    student_context: StudentContext | Mapping[str, Any] | None = None,
    plan_id: str | None = None,
    title: str | None = None,
    goal: str | None = None,
    plan_type: PlanType = PlanType.ACADEMIC_PROCEDURE,
) -> AcademicPlan:
    """Build and validate a deterministic plan from explicit task definitions."""
    workflow_id, display_name = _resolve_workflow(workflow)
    requirement_results = _index_requirement_results(assessment)
    if assessment.workflow_id != workflow_id:
        raise ValueError(
            f"Assessment workflow_id '{assessment.workflow_id}' does not match "
            f"workflow '{workflow_id}'."
        )

    definitions = list(task_definitions or ())
    _validate_definitions(definitions, requirement_results)

    generated_tasks: list[PlanTask] = []
    for definition in definitions:
        if not _definition_matches(definition, assessment, requirement_results):
            continue
        generated_tasks.append(
            PlanTask(
                task_id=definition.task_id,
                title=definition.title,
                description=definition.description,
                priority=definition.priority,
                status=TaskStatus.PENDING,
                dependencies=list(definition.dependencies),
                due_date=definition.due_date,
                source_citations=[],
                requirement_ids=list(definition.requirement_ids),
                task_kind=definition.task_kind,
                manual_verification_required=definition.manual_verification_required,
                optional=definition.optional,
            )
        )

    resolved_context = _resolve_student_context(student_context)
    resolved_plan_id = plan_id if plan_id is not None else f"{workflow_id}_action_plan"
    resolved_title = title if title is not None else f"{display_name} Action Plan"
    resolved_goal = (
        goal
        if goal is not None
        else (
            f"Carry out configured actions for {display_name} based on readiness "
            f"status '{assessment.overall_status.value}'."
        )
    )

    plan = AcademicPlan(
        plan_id=resolved_plan_id,
        plan_type=plan_type,
        title=resolved_title,
        goal=resolved_goal,
        student_context=resolved_context,
        status=PlanStatus.PLAN_GENERATED,
        workflow_id=workflow_id,
        assessment_status=assessment.overall_status,
        tasks=generated_tasks,
    )

    validation = validate_plan(plan)
    if not validation.ok:
        raise ValueError("Invalid generated action plan: " + "; ".join(validation.errors))
    return plan
