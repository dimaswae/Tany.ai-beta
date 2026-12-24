"""Generic deterministic readiness assessment engine (workflow-independent)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from planner.models import ReadinessStatus, StudentContext
from planner.requirements import (
    Requirement,
    RequirementClassification,
    VerificationStatus,
)


class RequirementEvaluationStatus(str, Enum):
    MET = "met"
    NOT_MET = "not_met"
    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not_applicable"


class EvaluationKind(str, Enum):
    BOOLEAN = "boolean"
    NUMERIC_THRESHOLD = "numeric_threshold"
    ENUM_VALUE = "enum_value"
    PRESENT = "present"
    MANUAL = "manual"


class ThresholdOperator(str, Enum):
    AT_LEAST = "at_least"
    AT_MOST = "at_most"
    GREATER_THAN = "greater_than"
    LESS_THAN = "less_than"
    EQUALS = "equals"


class EvaluationRule(BaseModel):
    """Declarative deterministic rule evaluated against one student context field."""

    model_config = ConfigDict(frozen=True)

    kind: EvaluationKind
    field: str | None = None
    expected_bool: bool | None = None
    threshold: float | None = None
    operator: ThresholdOperator = ThresholdOperator.AT_LEAST
    allowed_values: tuple[str, ...] = ()
    instructions: str = ""

    @model_validator(mode="after")
    def _validate_rule(self) -> "EvaluationRule":
        if self.kind == EvaluationKind.MANUAL:
            if not self.instructions.strip():
                raise ValueError("Manual evaluation rule requires instructions.")
            return self
        if not (self.field and self.field.strip()):
            raise ValueError(f"{self.kind.value} rule requires field.")
        if self.kind == EvaluationKind.BOOLEAN and self.expected_bool is None:
            raise ValueError("Boolean rule requires expected_bool.")
        if self.kind == EvaluationKind.NUMERIC_THRESHOLD and self.threshold is None:
            raise ValueError("Numeric threshold rule requires threshold.")
        if self.kind == EvaluationKind.ENUM_VALUE and not any(
            v.strip() for v in self.allowed_values
        ):
            raise ValueError("Enum rule requires allowed_values.")
        return self


class RequirementRule(BaseModel):
    """Binds a requirement to its deterministic evaluator and optional condition."""

    model_config = ConfigDict(frozen=True)

    requirement_id: str = Field(min_length=1)
    rule: EvaluationRule
    condition: EvaluationRule | None = None


class RequirementSourceReference(BaseModel):
    """Preserved official source provenance copied from a requirement."""

    model_config = ConfigDict(frozen=True)

    evidence_source: str | None = None
    document_id: str | None = None
    document_title: str | None = None
    page_number: int | None = None
    original_excerpt: str | None = None


class RequirementEvaluation(BaseModel):
    """Traceable outcome for one requirement."""

    model_config = ConfigDict(frozen=True)

    requirement_id: str
    title: str
    classification: RequirementClassification
    verification_status: VerificationStatus
    status: RequirementEvaluationStatus
    explanation: str
    student_evidence: dict[str, Any] = Field(default_factory=dict)
    source_references: list[RequirementSourceReference] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    manual_verification_required: bool = False


class AssessmentResult(BaseModel):
    """Structured deterministic readiness result for one workflow."""

    model_config = ConfigDict(frozen=True)

    workflow_id: str
    overall_status: ReadinessStatus
    explanation: str
    requirement_results: list[RequirementEvaluation] = Field(default_factory=list)
    blocking_requirement_ids: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    manual_verification_requirement_ids: list[str] = Field(default_factory=list)


def _resolve_workflow_id(workflow: str | Any) -> str:
    if isinstance(workflow, str):
        workflow_id = workflow.strip()
    else:
        workflow_id = str(getattr(workflow, "workflow_id", "") or "").strip()
    if not workflow_id:
        raise ValueError("A workflow ID or workflow definition with workflow_id is required.")
    return workflow_id


def _normalize_context(context: StudentContext | Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(context, StudentContext):
        data = dict(context.metadata)
        if context.program is not None:
            data["program"] = context.program
        if context.semester is not None:
            data["semester"] = context.semester
        return data
    if isinstance(context, Mapping):
        return dict(context)
    raise TypeError("student_context must be a StudentContext or mapping.")


def _lookup(data: Mapping[str, Any], field: str) -> tuple[Any, bool]:
    if field in data:
        return data[field], True
    current: Any = data
    for part in field.split("."):
        if not isinstance(current, Mapping) or part not in current:
            return None, False
        current = current[part]
    return current, True


def _is_empty_collection(value: Any) -> bool:
    return isinstance(value, (str, list, tuple, set, dict)) and len(value) == 0


def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _evaluate_rule(
    rule: EvaluationRule,
    data: Mapping[str, Any],
) -> tuple[
    RequirementEvaluationStatus,
    str,
    dict[str, Any],
    list[str],
    bool,
]:
    if rule.kind == EvaluationKind.MANUAL:
        evidence: dict[str, Any] = {}
        if rule.field:
            value, present = _lookup(data, rule.field)
            if present and value is not None:
                evidence[rule.field] = value
        return (
            RequirementEvaluationStatus.UNKNOWN,
            f"Manual verification required: {rule.instructions.strip()}",
            evidence,
            [],
            True,
        )

    field = rule.field or ""
    value, present = _lookup(data, field)
    evidence = {field: value} if present and value is not None else {}

    if not present or value is None:
        return (
            RequirementEvaluationStatus.UNKNOWN,
            f"Student information for '{field}' is missing.",
            evidence,
            [field],
            False,
        )

    if rule.kind == EvaluationKind.PRESENT:
        if _is_empty_collection(value) or _is_blank(value):
            return (
                RequirementEvaluationStatus.NOT_MET,
                f"Required information '{field}' is present but empty.",
                evidence,
                [],
                False,
            )
        return (
            RequirementEvaluationStatus.MET,
            f"Required information '{field}' is present.",
            evidence,
            [],
            False,
        )

    if isinstance(value, str) and not value.strip():
        return (
            RequirementEvaluationStatus.UNKNOWN,
            f"Student information for '{field}' is blank.",
            evidence,
            [field],
            False,
        )

    if rule.kind == EvaluationKind.BOOLEAN:
        if not isinstance(value, bool):
            return (
                RequirementEvaluationStatus.UNKNOWN,
                f"Student information for '{field}' is not a boolean.",
                evidence,
                [field],
                False,
            )
        met = value is rule.expected_bool
        return (
            RequirementEvaluationStatus.MET if met else RequirementEvaluationStatus.NOT_MET,
            f"'{field}' is {value}, expected {rule.expected_bool}.",
            evidence,
            [],
            False,
        )

    if rule.kind == EvaluationKind.NUMERIC_THRESHOLD:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return (
                RequirementEvaluationStatus.UNKNOWN,
                f"Student information for '{field}' is not numeric.",
                evidence,
                [field],
                False,
            )
        threshold = rule.threshold
        assert threshold is not None
        comparisons = {
            ThresholdOperator.AT_LEAST: value >= threshold,
            ThresholdOperator.AT_MOST: value <= threshold,
            ThresholdOperator.GREATER_THAN: value > threshold,
            ThresholdOperator.LESS_THAN: value < threshold,
            ThresholdOperator.EQUALS: value == threshold,
        }
        met = comparisons[rule.operator]
        return (
            RequirementEvaluationStatus.MET if met else RequirementEvaluationStatus.NOT_MET,
            f"'{field}' is {value}; rule requires {rule.operator.value} {threshold}.",
            evidence,
            [],
            False,
        )

    if rule.kind == EvaluationKind.ENUM_VALUE:
        if isinstance(value, (list, tuple, set, dict)):
            return (
                RequirementEvaluationStatus.UNKNOWN,
                f"Student information for '{field}' is not a single value.",
                evidence,
                [field],
                False,
            )
        allowed = {v.strip().casefold() for v in rule.allowed_values if v.strip()}
        actual = str(value).strip().casefold()
        met = actual in allowed
        return (
            RequirementEvaluationStatus.MET if met else RequirementEvaluationStatus.NOT_MET,
            f"'{field}' is '{value}'; allowed values: {', '.join(rule.allowed_values)}.",
            evidence,
            [],
            False,
        )

    raise ValueError(f"Unsupported evaluation rule kind: {rule.kind}")


def _source_references(requirement: Requirement) -> list[RequirementSourceReference]:
    if not any(
        (
            requirement.evidence_source,
            requirement.document_id,
            requirement.document_title,
            requirement.page_number,
            requirement.original_excerpt,
        )
    ):
        return []
    return [
        RequirementSourceReference(
            evidence_source=requirement.evidence_source,
            document_id=requirement.document_id,
            document_title=requirement.document_title,
            page_number=requirement.page_number,
            original_excerpt=requirement.original_excerpt,
        )
    ]


def _evaluate_requirement(
    requirement: Requirement,
    rule: RequirementRule | None,
    data: Mapping[str, Any],
) -> RequirementEvaluation:
    sources = _source_references(requirement)

    def build(
        status: RequirementEvaluationStatus,
        explanation: str,
        *,
        evidence: dict[str, Any] | None = None,
        missing: list[str] | None = None,
        manual: bool = False,
    ) -> RequirementEvaluation:
        return RequirementEvaluation(
            requirement_id=requirement.requirement_id,
            title=requirement.title,
            classification=requirement.classification,
            verification_status=requirement.verification_status,
            status=status,
            explanation=explanation,
            student_evidence=evidence or {},
            source_references=sources,
            missing_information=missing or [],
            manual_verification_required=manual,
        )

    if requirement.verification_status != VerificationStatus.VERIFIED:
        return build(
            RequirementEvaluationStatus.UNKNOWN,
            (
                f"Requirement is {requirement.verification_status.value} and is not "
                "used as an authoritative assessment rule."
            ),
        )

    if rule is None:
        return build(
            RequirementEvaluationStatus.UNKNOWN,
            "No evaluation rule is configured for this requirement.",
        )

    condition_evidence: dict[str, Any] = {}
    if rule.condition is not None:
        cond_status, cond_explanation, cond_evidence, cond_missing, cond_manual = (
            _evaluate_rule(rule.condition, data)
        )
        condition_evidence.update(cond_evidence)
        if cond_status == RequirementEvaluationStatus.NOT_MET:
            return build(
                RequirementEvaluationStatus.NOT_APPLICABLE,
                f"Condition not met: {cond_explanation}",
                evidence=condition_evidence,
            )
        if cond_status != RequirementEvaluationStatus.MET:
            return build(
                RequirementEvaluationStatus.UNKNOWN,
                f"Conditional applicability is not established: {cond_explanation}",
                evidence=condition_evidence,
                missing=cond_missing,
                manual=cond_manual,
            )
    elif requirement.classification == RequirementClassification.CONDITIONAL:
        return build(
            RequirementEvaluationStatus.UNKNOWN,
            (
                "Conditional requirement has no condition evaluator; applicability "
                "cannot be established."
            ),
        )

    status, explanation, evidence, missing, manual = _evaluate_rule(rule.rule, data)
    merged_evidence = {**condition_evidence, **evidence}
    return build(
        status,
        explanation,
        evidence=merged_evidence,
        missing=missing,
        manual=manual,
    )


def _index_rules(
    rules: Iterable[RequirementRule] | Mapping[str, EvaluationRule | RequirementRule] | None,
    requirement_ids: set[str],
) -> dict[str, RequirementRule]:
    indexed: dict[str, RequirementRule] = {}
    if rules is None:
        return indexed
    if isinstance(rules, Mapping):
        items: list[RequirementRule] = []
        for requirement_id, item in rules.items():
            if isinstance(item, RequirementRule):
                if item.requirement_id != requirement_id:
                    raise ValueError(
                        f"Rule key '{requirement_id}' does not match rule requirement_id "
                        f"'{item.requirement_id}'."
                    )
                items.append(item)
            elif isinstance(item, EvaluationRule):
                items.append(RequirementRule(requirement_id=requirement_id, rule=item))
            else:
                raise ValueError(f"Unsupported rule value for '{requirement_id}'.")
    else:
        items = list(rules)
    for item in items:
        if not isinstance(item, RequirementRule):
            raise ValueError("Evaluation rules must be RequirementRule instances.")
        if item.requirement_id in indexed:
            raise ValueError(f"Duplicate evaluation rule for '{item.requirement_id}'.")
        if item.requirement_id not in requirement_ids:
            raise ValueError(
                f"Evaluation rule references unknown requirement '{item.requirement_id}'."
            )
        indexed[item.requirement_id] = item
    return indexed


def _calculate_overall(
    results: list[RequirementEvaluation],
) -> tuple[ReadinessStatus, str, list[str], list[str], list[str]]:
    authoritative_required = [
        r
        for r in results
        if r.verification_status == VerificationStatus.VERIFIED
        and r.classification
        in (RequirementClassification.MANDATORY, RequirementClassification.CONDITIONAL)
        and r.status != RequirementEvaluationStatus.NOT_APPLICABLE
    ]
    manual_ids = [r.requirement_id for r in results if r.manual_verification_required]

    if not authoritative_required:
        non_authoritative = [
            r for r in results if r.verification_status != VerificationStatus.VERIFIED
        ]
        if non_authoritative:
            explanation = (
                "No authoritative mandatory or applicable conditional requirements are "
                "available; unverified, conflicting, or outdated rules cannot establish readiness."
            )
        elif results:
            explanation = (
                "No authoritative mandatory or applicable conditional requirements apply; "
                "readiness cannot be declared from optional or inapplicable items alone."
            )
        else:
            explanation = "No requirements were supplied; readiness cannot be determined."
        return ReadinessStatus.INDETERMINATE, explanation, [], [], manual_ids

    unmet = [r for r in authoritative_required if r.status == RequirementEvaluationStatus.NOT_MET]
    if unmet:
        ids = [r.requirement_id for r in unmet]
        return (
            ReadinessStatus.NOT_READY,
            "Confirmed unmet required requirement(s): " + ", ".join(ids) + ".",
            ids,
            [],
            manual_ids,
        )

    unknown_nonmanual = [
        r
        for r in authoritative_required
        if r.status == RequirementEvaluationStatus.UNKNOWN and not r.manual_verification_required
    ]
    unknown_manual = [
        r
        for r in authoritative_required
        if r.status == RequirementEvaluationStatus.UNKNOWN and r.manual_verification_required
    ]
    unresolved = unknown_nonmanual + unknown_manual
    unresolved_ids = [r.requirement_id for r in unresolved]
    missing: list[str] = []
    for result in unresolved:
        for field in result.missing_information:
            if field not in missing:
                missing.append(field)

    if unknown_nonmanual:
        explanation = (
            "Required student information is missing or invalid for: "
            + ", ".join(r.requirement_id for r in unknown_nonmanual)
            + "."
        )
        if unknown_manual:
            explanation += (
                " Manual verification is also required for: "
                + ", ".join(r.requirement_id for r in unknown_manual)
                + "."
            )
        return (
            ReadinessStatus.NEEDS_INFORMATION,
            explanation,
            unresolved_ids,
            missing,
            manual_ids,
        )

    if unknown_manual:
        explanation = (
            "Manual verification is required for: "
            + ", ".join(r.requirement_id for r in unknown_manual)
            + "."
        )
        return (
            ReadinessStatus.REQUIRES_MANUAL_VERIFICATION,
            explanation,
            unresolved_ids,
            missing,
            manual_ids,
        )

    return (
        ReadinessStatus.READY,
        (
            f"All {len(authoritative_required)} authoritative mandatory or applicable "
            "conditional requirement(s) are met."
        ),
        [],
        [],
        manual_ids,
    )


def assess_readiness(
    workflow: str | Any,
    student_context: StudentContext | Mapping[str, Any],
    requirements: Iterable[Requirement],
    rules: Iterable[RequirementRule] | Mapping[str, EvaluationRule | RequirementRule] | None = None,
) -> AssessmentResult:
    """Evaluate requirements deterministically and compute conservative readiness."""
    workflow_id = _resolve_workflow_id(workflow)
    data = _normalize_context(student_context)

    requirement_list = list(requirements)
    seen: set[str] = set()
    for requirement in requirement_list:
        if requirement.requirement_id in seen:
            raise ValueError(f"Duplicate requirement_id: {requirement.requirement_id}")
        seen.add(requirement.requirement_id)
        if requirement.workflow_id != workflow_id:
            raise ValueError(
                f"Requirement '{requirement.requirement_id}' belongs to workflow "
                f"'{requirement.workflow_id}', not '{workflow_id}'."
            )

    indexed_rules = _index_rules(rules, seen)
    for requirement in requirement_list:
        bound = indexed_rules.get(requirement.requirement_id)
        if (
            bound is not None
            and bound.condition is not None
            and requirement.classification != RequirementClassification.CONDITIONAL
        ):
            raise ValueError(
                f"Condition evaluator is only allowed for conditional requirement "
                f"'{requirement.requirement_id}'."
            )

    results = [
        _evaluate_requirement(
            requirement,
            indexed_rules.get(requirement.requirement_id),
            data,
        )
        for requirement in requirement_list
    ]
    overall, explanation, blocking, missing, manual_ids = _calculate_overall(results)
    return AssessmentResult(
        workflow_id=workflow_id,
        overall_status=overall,
        explanation=explanation,
        requirement_results=results,
        blocking_requirement_ids=blocking,
        missing_information=missing,
        manual_verification_requirement_ids=manual_ids,
    )
