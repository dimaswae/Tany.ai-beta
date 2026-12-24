"""Generic workflow registry with KP registered as the first workflow."""

from planner.workflows.base import WorkflowDefinition
from planner.workflows.kp import KP_WORKFLOW
from planner.workflows.kp_assessment import (
    KPAssessmentResult,
    assess_kp_readiness,
    get_kp_assessment_rules,
    get_kp_policy_gaps,
)
from planner.workflows.kp_requirements import (
    get_kp_requirement_by_id,
    get_kp_requirements,
    get_kp_requirements_by_status,
    get_kp_supporting_information,
)
from planner.workflows.registry import WorkflowRegistry

DEFAULT_REGISTRY = WorkflowRegistry()
DEFAULT_REGISTRY.register(KP_WORKFLOW)


def resolve_workflow(text: str) -> tuple[str | None, str]:
    """Resolve ``text`` using the default workflow registry."""
    return DEFAULT_REGISTRY.resolve_workflow(text)


__all__ = [
    "DEFAULT_REGISTRY",
    "KP_WORKFLOW",
    "KPAssessmentResult",
    "WorkflowDefinition",
    "WorkflowRegistry",
    "assess_kp_readiness",
    "get_kp_assessment_rules",
    "get_kp_policy_gaps",
    "get_kp_requirement_by_id",
    "get_kp_requirements",
    "get_kp_requirements_by_status",
    "get_kp_supporting_information",
    "resolve_workflow",
]
