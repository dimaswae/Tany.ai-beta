"""Deterministic validation helpers for AcademicPlan (no LLM calls)."""

from __future__ import annotations

from collections.abc import Iterable

from planner.models import (
    ALLOWED_TRANSITIONS,
    AcademicPlan,
    PlanStatus,
    PlanTask,
    ReadinessAssessment,
    ReadinessStatus,
)
from planner.schemas import PlanValidationResult


def detect_dependency_cycles(tasks: list[PlanTask]) -> list[str]:
    """Return error messages for any cycles in task ``dependencies`` edges."""
    by_id = {t.task_id: t for t in tasks}
    visiting: set[str] = set()
    visited: set[str] = set()
    errors: list[str] = []

    def dfs(task_id: str, path: list[str]) -> None:
        if task_id in visiting:
            cycle_start = path.index(task_id)
            cycle = " -> ".join(path[cycle_start:] + [task_id])
            errors.append(f"Dependency cycle detected: {cycle}")
            return
        if task_id in visited or task_id not in by_id:
            return
        visiting.add(task_id)
        for dep in by_id[task_id].dependencies:
            dfs(dep, path + [dep])
        visiting.remove(task_id)
        visited.add(task_id)

    for task in tasks:
        if task.task_id not in visited:
            dfs(task.task_id, [task.task_id])
    return errors


def validate_dependencies(tasks: list[PlanTask]) -> list[str]:
    """Check duplicate task IDs, unknown dependency targets, and cycles."""
    errors: list[str] = []
    seen: set[str] = set()
    for task in tasks:
        if task.task_id in seen:
            errors.append(f"Duplicate task_id: {task.task_id}")
        seen.add(task.task_id)

    for task in tasks:
        for dep in task.dependencies:
            if dep not in seen:
                errors.append(
                    f"Task '{task.task_id}' depends on unknown task '{dep}'"
                )

    errors.extend(detect_dependency_cycles(tasks))
    return errors


def validate_date_ordering(tasks: list[PlanTask]) -> list[str]:
    """Ensure a task's ``due_date`` is not earlier than any dependency's ``due_date``."""
    by_id = {t.task_id: t for t in tasks}
    errors: list[str] = []
    for task in tasks:
        if task.due_date is None:
            continue
        for dep_id in task.dependencies:
            dep = by_id.get(dep_id)
            if dep and dep.due_date is not None and task.due_date < dep.due_date:
                errors.append(
                    f"Task '{task.task_id}' due_date ({task.due_date}) precedes dependency '{dep_id}' ({dep.due_date})"
                )
    return errors


def validate_citations(
    plan: AcademicPlan,
    valid_sources: Iterable[str],
) -> list[str]:
    """Verify citations at plan, readiness/requirement, and task levels."""
    allowed = set(valid_sources)
    errors: list[str] = []

    for ref in plan.citations:
        if ref not in allowed:
            errors.append(f"Plan references unknown citation '{ref}'")

    if plan.readiness is not None:
        for ref in plan.readiness.citations:
            if ref not in allowed:
                errors.append(f"Readiness references unknown citation '{ref}'")
        for req in (
            plan.readiness.fulfilled_requirements
            + plan.readiness.unmet_requirements
            + plan.readiness.unknown_requirements
        ):
            for ref in req.citations:
                if ref not in allowed:
                    errors.append(
                        f"Requirement '{req.requirement_id}' references unknown citation '{ref}'"
                    )

    for task in plan.tasks:
        for ref in task.source_citations:
            if ref not in allowed:
                errors.append(
                    f"Task '{task.task_id}' references unknown citation '{ref}'"
                )
    return errors


def validate_readiness_consistency(
    readiness: ReadinessAssessment | None,
) -> list[str]:
    """Check that ``overall_status`` agrees with requirement buckets."""
    if readiness is None:
        return []
    errors: list[str] = []
    if readiness.overall_status == ReadinessStatus.READY and (
        readiness.unmet_requirements or readiness.unknown_requirements
    ):
        errors.append(
            "Readiness cannot be 'ready' when unmet or unknown requirements exist"
        )
    if (
        readiness.overall_status == ReadinessStatus.NOT_READY
        and not readiness.unmet_requirements
    ):
        errors.append(
            "Readiness 'not_ready' requires at least one unmet requirement"
        )
    return errors


def validate_transition(current: PlanStatus, target: PlanStatus) -> list[str]:
    """Check whether moving from ``current`` to ``target`` is permitted."""
    if target not in ALLOWED_TRANSITIONS.get(current, set()):
        return [
            f"Invalid status transition: {current.value} -> {target.value}"
        ]
    return []


def transition_status(plan: AcademicPlan, target: PlanStatus) -> AcademicPlan:
    """Return a copy of ``plan`` with ``status=target`` or raise ``ValueError``."""
    errors = validate_transition(plan.status, target)
    if errors:
        raise ValueError(errors[0])
    return plan.model_copy(update={"status": target})


def validate_plan(
    plan: AcademicPlan,
    *,
    valid_sources: Iterable[str] | None = None,
) -> PlanValidationResult:
    """Run all deterministic structural, date, readiness, and optional citation checks."""
    errors = validate_dependencies(plan.tasks)
    errors.extend(validate_date_ordering(plan.tasks))
    errors.extend(validate_readiness_consistency(plan.readiness))
    if valid_sources is not None:
        errors.extend(validate_citations(plan, valid_sources))
    return PlanValidationResult(ok=not errors, errors=errors)
