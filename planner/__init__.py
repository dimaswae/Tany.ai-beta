"""Generic Academic Planner domain foundation (no KP eligibility/plan generation yet)."""

from planner.action_plan import TaskDefinition, TaskTrigger, generate_action_plan
from planner.assessment import (
    AssessmentResult,
    EvaluationKind,
    EvaluationRule,
    RequirementEvaluation,
    RequirementEvaluationStatus,
    RequirementRule,
    RequirementSourceReference,
    ThresholdOperator,
    assess_readiness,
)
from planner.extractor import (
    KPExtractionPayload,
    extract_kp_fields,
    is_kp_planner_activation,
)
from planner.gathering import FieldSpec, GatheringResult, gather_information
from planner.intent import (
    is_kp_planner_cancel,
    is_kp_planner_resume,
    looks_like_question,
)
from planner.kp_context import KP_FIELD_SPECS, gather_kp_context
from planner.models import (
    ALLOWED_TRANSITIONS,
    AcademicPlan,
    PlanStatus,
    PlanTask,
    PlanType,
    ReadinessAssessment,
    ReadinessStatus,
    RequirementItem,
    StudentContext,
    TaskKind,
    TaskPriority,
    TaskStatus,
)
from planner.requirements import (
    Requirement,
    RequirementClassification,
    RequirementType,
    VerificationStatus,
    validate_requirement_provenance,
)
from planner.schemas import PlanTransitionRequest, PlanValidationResult
from planner.state import PlannerState
from planner.validators import (
    detect_dependency_cycles,
    transition_status,
    validate_citations,
    validate_date_ordering,
    validate_dependencies,
    validate_plan,
    validate_readiness_consistency,
    validate_transition,
)

__all__ = [
    "ALLOWED_TRANSITIONS",
    "AcademicPlan",
    "AssessmentResult",
    "EvaluationKind",
    "EvaluationRule",
    "FieldSpec",
    "GatheringResult",
    "KPExtractionPayload",
    "KP_FIELD_SPECS",
    "PlanStatus",
    "PlanTask",
    "PlanTransitionRequest",
    "PlanType",
    "PlanValidationResult",
    "PlannerState",
    "ReadinessAssessment",
    "ReadinessStatus",
    "Requirement",
    "RequirementClassification",
    "RequirementEvaluation",
    "RequirementEvaluationStatus",
    "RequirementItem",
    "RequirementRule",
    "RequirementSourceReference",
    "RequirementType",
    "StudentContext",
    "TaskDefinition",
    "TaskKind",
    "TaskPriority",
    "TaskStatus",
    "TaskTrigger",
    "ThresholdOperator",
    "VerificationStatus",
    "assess_readiness",
    "detect_dependency_cycles",
    "extract_kp_fields",
    "gather_information",
    "gather_kp_context",
    "generate_action_plan",
    "is_kp_planner_activation",
    "is_kp_planner_cancel",
    "is_kp_planner_resume",
    "looks_like_question",
    "transition_status",
    "validate_citations",
    "validate_date_ordering",
    "validate_dependencies",
    "validate_plan",
    "validate_readiness_consistency",
    "validate_requirement_provenance",
    "validate_transition",
]
