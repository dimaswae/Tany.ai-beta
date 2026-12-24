"""KP readiness assessment adapter over the generic deterministic engine."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict

from planner.assessment import (
    AssessmentResult,
    EvaluationKind,
    EvaluationRule,
    RequirementRule,
    ThresholdOperator,
    assess_readiness,
)
from planner.models import ReadinessStatus, StudentContext
from planner.requirements import Requirement, VerificationStatus
from planner.workflows.kp_requirements import (
    get_kp_requirement_by_id,
    get_kp_requirements,
)

_WORKFLOW_ID = "kp"

# Official regular-KP policy gaps that remain unverified in the indexed corpus.
_POLICY_GAP_REQUIREMENT_IDS = (
    "kp_candidate_minimum_sks",
    "kp_candidate_minimum_semester_regular",
    "kp_candidate_minimum_gpa",
    "kp_candidate_prerequisite_courses",
)

_MBKM_SCOPE_NOTE = (
    "MBKM Magang/Praktik Kerja semester rules, including the D028/D023 semester "
    "5 versus semester 7 conflict, are outside regular KP scope and are not applied "
    "to regular KP eligibility."
)

_POLICY_GAP_EXPLANATION = (
    "Official regular-KP policy evidence is missing for one or more eligibility "
    "dimensions. These are unresolved policy gaps, not missing student information "
    "and not satisfied requirements. No SKS, semester, GPA/IPK, or prerequisite "
    "threshold is inferred. MBKM semester rules are excluded from regular KP."
)

_MANUAL_PROCEDURE_INSTRUCTIONS: dict[str, str] = {
    "kp_registration_window": (
        "Verify KP registration was submitted between dates 1 and 10 of the month."
    ),
    "kp_initial_guidance": (
        "Verify initial guidance was completed with the prospective lecturer or KP institution."
    ),
    "kp_proposal_template": "Verify the KP proposal was prepared using the required template.",
    "kp_proposal_and_cover_letter_submission": (
        "Verify the KP proposal and cover letter were submitted to the institution."
    ),
    "kp_logbook_weekly": "Verify the KP log book was filled weekly.",
    "kp_final_report_two_weeks": (
        "Verify the final KP report was produced within two weeks."
    ),
    "kp_seminar_online_registration": (
        "Verify online registration for the KP/SL seminar was completed."
    ),
    "kp_seminar_draft_report_approved": (
        "Verify the KP/SL draft report was approved by the supervisor."
    ),
    "kp_seminar_completion_certificate_optional": (
        "Verify the optional KP/SL completion certificate status; this item is optional."
    ),
    "kp_seminar_logbook_signed_complete": (
        "Verify the log book/journal is complete and fully signed."
    ),
    "kp_seminar_completion_letter": (
        "Verify the letter confirming completion of KP was obtained."
    ),
    "kp_seminar_presentation_preparation": (
        "Verify the seminar presentation and supporting materials were prepared."
    ),
    "kp_seminar_final_report_one_week": (
        "Verify the draft report was finalized into the KP report within one week."
    ),
    "kp_seminar_assessment_file_one_week": (
        "Verify the KP assessment files were completed within one week, uploaded, and printed."
    ),
}

# Conditional requirements whose applicability is verified only by manual confirmation.
_CONDITIONAL_MANUAL_INSTRUCTIONS: dict[str, tuple[str, str]] = {
    "kp_acceptance_letter_archive": (
        "Confirm whether the KP institution has issued an acceptance letter.",
        "Verify the KP acceptance letter was issued and archived.",
    ),
    "kp_permit_request_form_sipandu": (
        "Confirm whether the student is applying for a KP/PKL/Magang permit letter.",
        "Verify the SIPANDU permit request form was submitted.",
    ),
}


class KPAssessmentResult(BaseModel):
    """KP-specific wrapper preserving the complete generic assessment result."""

    model_config = ConfigDict(frozen=True)

    workflow_id: str = _WORKFLOW_ID
    overall_status: ReadinessStatus
    definitive_readiness_conclusion_possible: bool
    explanation: str
    generic_assessment: AssessmentResult
    unresolved_policy_gaps: list[Requirement]
    policy_gap_explanation: str
    mbkm_scope_note: str = _MBKM_SCOPE_NOTE

    @property
    def requirement_results(self):
        return self.generic_assessment.requirement_results

    @property
    def blocking_requirement_ids(self) -> list[str]:
        return self.generic_assessment.blocking_requirement_ids

    @property
    def missing_information(self) -> list[str]:
        return self.generic_assessment.missing_information

    @property
    def manual_verification_requirement_ids(self) -> list[str]:
        return self.generic_assessment.manual_verification_requirement_ids


def get_kp_assessment_rules() -> list[RequirementRule]:
    """Build explicit rules for every verified KP requirement."""
    rules: list[RequirementRule] = []
    for requirement in get_kp_requirements():
        if requirement.requirement_id == "kp_max_duration_three_months":
            # Numeric target_duration values are interpreted as months for this rule.
            rules.append(
                RequirementRule(
                    requirement_id=requirement.requirement_id,
                    rule=EvaluationRule(
                        kind=EvaluationKind.NUMERIC_THRESHOLD,
                        field="target_duration",
                        threshold=3.0,
                        operator=ThresholdOperator.AT_MOST,
                    ),
                )
            )
            continue

        conditional = _CONDITIONAL_MANUAL_INSTRUCTIONS.get(requirement.requirement_id)
        if conditional is not None:
            condition_instruction, rule_instruction = conditional
            rules.append(
                RequirementRule(
                    requirement_id=requirement.requirement_id,
                    condition=EvaluationRule(
                        kind=EvaluationKind.MANUAL,
                        instructions=condition_instruction,
                    ),
                    rule=EvaluationRule(
                        kind=EvaluationKind.MANUAL,
                        instructions=rule_instruction,
                    ),
                )
            )
            continue

        instruction = _MANUAL_PROCEDURE_INSTRUCTIONS.get(
            requirement.requirement_id,
            f"Verify requirement '{requirement.title}' against official evidence.",
        )
        rules.append(
            RequirementRule(
                requirement_id=requirement.requirement_id,
                rule=EvaluationRule(
                    kind=EvaluationKind.MANUAL,
                    instructions=instruction,
                ),
            )
        )
    return rules


def get_kp_policy_gaps() -> list[Requirement]:
    """Return unresolved regular-KP policy gaps (excluding MBKM conflicts)."""
    gaps: list[Requirement] = []
    for requirement_id in _POLICY_GAP_REQUIREMENT_IDS:
        requirement = get_kp_requirement_by_id(requirement_id)
        if requirement is not None and requirement.verification_status != VerificationStatus.VERIFIED:
            gaps.append(requirement)
    return gaps


def _apply_policy_coverage_safeguard(
    generic_result: AssessmentResult,
    policy_gaps: list[Requirement],
) -> tuple[ReadinessStatus, str, bool]:
    if generic_result.overall_status == ReadinessStatus.NOT_READY:
        explanation = generic_result.explanation
        if policy_gaps:
            explanation += (
                " Confirmed unmet verified requirement(s) determine not_ready even "
                "though official regular-KP policy gaps remain unresolved."
            )
        return ReadinessStatus.NOT_READY, explanation, not policy_gaps

    if policy_gaps and generic_result.overall_status == ReadinessStatus.READY:
        return (
            ReadinessStatus.INDETERMINATE,
            (
                "Configured verified KP requirements were evaluated as met, but "
                "readiness remains indeterminate because unresolved official policy "
                "gaps could materially affect regular KP eligibility."
            ),
            False,
        )

    if policy_gaps and generic_result.overall_status == ReadinessStatus.INDETERMINATE:
        return (
            ReadinessStatus.INDETERMINATE,
            (
                "Readiness is indeterminate because no definitive conclusion can be "
                "established while unresolved official regular-KP policy gaps remain."
            ),
            False,
        )

    if policy_gaps:
        explanation = (
            f"{generic_result.explanation} Unresolved official regular-KP policy gaps "
            "also prevent a definitive eligibility conclusion."
        )
        return generic_result.overall_status, explanation, False

    return generic_result.overall_status, generic_result.explanation, True


def assess_kp_readiness(
    student_context: StudentContext | Mapping[str, Any],
) -> KPAssessmentResult:
    """Assess regular KP readiness using verified requirements and policy safeguards."""
    generic_result = assess_readiness(
        _WORKFLOW_ID,
        student_context,
        get_kp_requirements(),
        get_kp_assessment_rules(),
    )
    policy_gaps = get_kp_policy_gaps()
    overall, explanation, definitive = _apply_policy_coverage_safeguard(
        generic_result, policy_gaps
    )
    return KPAssessmentResult(
        overall_status=overall,
        definitive_readiness_conclusion_possible=definitive,
        explanation=explanation,
        generic_assessment=generic_result,
        unresolved_policy_gaps=policy_gaps,
        policy_gap_explanation=_POLICY_GAP_EXPLANATION,
    )
