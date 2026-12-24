"""Tests for Milestone 4.7 KP readiness assessment integration."""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from planner.assessment import (
    AssessmentResult,
    EvaluationKind,
    RequirementEvaluationStatus,
)
from planner.models import ReadinessStatus
from planner.requirements import (
    Requirement,
    RequirementClassification,
    VerificationStatus,
)
from planner.workflows.kp_assessment import (
    assess_kp_readiness,
    get_kp_assessment_rules,
    get_kp_policy_gaps,
)
from planner.workflows.kp_requirements import (
    KP_REQUIREMENT_CATALOG,
    get_kp_requirement_by_id,
    get_kp_requirements,
)

POLICY_GAP_IDS = {
    "kp_candidate_minimum_sks",
    "kp_candidate_minimum_semester_regular",
    "kp_candidate_minimum_gpa",
    "kp_candidate_prerequisite_courses",
}
MBKM_CONFLICT_ID = "kp_candidate_mbkm_magang_minimum_semester"


def _result_by_id(result, requirement_id):
    return next(
        item
        for item in result.requirement_results
        if item.requirement_id == requirement_id
    )


class TestKpReadinessIntegration(unittest.TestCase):
    def test_verified_mandatory_requirement_with_matching_evidence(self):
        result = assess_kp_readiness({"target_duration": 3})
        evaluation = _result_by_id(result, "kp_max_duration_three_months")

        self.assertEqual(evaluation.status, RequirementEvaluationStatus.MET)
        self.assertEqual(evaluation.classification, RequirementClassification.MANDATORY)
        self.assertEqual(evaluation.verification_status, VerificationStatus.VERIFIED)
        self.assertEqual(evaluation.student_evidence, {"target_duration": 3})
        self.assertEqual(len(evaluation.source_references), 1)
        source = evaluation.source_references[0]
        self.assertEqual(source.document_id, "D001")
        self.assertEqual(source.page_number, 2)
        self.assertIn("Maksimum 3 Bulan", source.original_excerpt)

    def test_verified_mandatory_with_confirmed_unmet_is_not_ready(self):
        result = assess_kp_readiness({"target_duration": 4})
        evaluation = _result_by_id(result, "kp_max_duration_three_months")

        self.assertEqual(evaluation.status, RequirementEvaluationStatus.NOT_MET)
        self.assertEqual(evaluation.student_evidence, {"target_duration": 4})
        self.assertEqual(result.overall_status, ReadinessStatus.NOT_READY)
        self.assertEqual(result.generic_assessment.overall_status, ReadinessStatus.NOT_READY)
        self.assertIn("kp_max_duration_three_months", result.blocking_requirement_ids)
        self.assertFalse(result.definitive_readiness_conclusion_possible)

    def test_missing_student_information_is_unknown(self):
        result = assess_kp_readiness({})
        evaluation = _result_by_id(result, "kp_max_duration_three_months")

        self.assertEqual(evaluation.status, RequirementEvaluationStatus.UNKNOWN)
        self.assertIn("target_duration", evaluation.missing_information)
        self.assertEqual(result.generic_assessment.overall_status, ReadinessStatus.NEEDS_INFORMATION)
        self.assertEqual(result.overall_status, ReadinessStatus.NEEDS_INFORMATION)
        self.assertIn("target_duration", result.missing_information)
        self.assertNotEqual(result.overall_status, ReadinessStatus.READY)

    def test_manual_verification_requirements_remain_unresolved(self):
        context = {"target_duration": 3}
        first = assess_kp_readiness(context)
        second = assess_kp_readiness(context)

        evaluation = _result_by_id(first, "kp_proposal_template")
        self.assertEqual(evaluation.status, RequirementEvaluationStatus.UNKNOWN)
        self.assertTrue(evaluation.manual_verification_required)
        self.assertIn("Manual verification required", evaluation.explanation)
        self.assertIn("kp_proposal_template", first.manual_verification_requirement_ids)
        self.assertIn("kp_proposal_template", first.blocking_requirement_ids)
        self.assertEqual(first.overall_status, ReadinessStatus.REQUIRES_MANUAL_VERIFICATION)
        self.assertEqual(first.model_dump(), second.model_dump())

    def test_optional_requirement_does_not_block(self):
        result = assess_kp_readiness({"target_duration": 3})
        evaluation = _result_by_id(
            result, "kp_seminar_completion_certificate_optional"
        )

        self.assertEqual(evaluation.classification, RequirementClassification.OPTIONAL)
        self.assertEqual(evaluation.status, RequirementEvaluationStatus.UNKNOWN)
        self.assertTrue(evaluation.manual_verification_required)
        self.assertNotIn(
            "kp_seminar_completion_certificate_optional",
            result.blocking_requirement_ids,
        )
        self.assertIn(
            "kp_seminar_completion_certificate_optional",
            result.manual_verification_requirement_ids,
        )

    def test_conditional_requirements_respect_applicability(self):
        rules = {rule.requirement_id: rule for rule in get_kp_assessment_rules()}
        for requirement_id in (
            "kp_acceptance_letter_archive",
            "kp_permit_request_form_sipandu",
        ):
            with self.subTest(requirement_id=requirement_id):
                requirement = get_kp_requirement_by_id(requirement_id)
                self.assertEqual(
                    requirement.classification,
                    RequirementClassification.CONDITIONAL,
                )
                bound = rules[requirement_id]
                self.assertIsNotNone(bound.condition)
                self.assertEqual(bound.condition.kind, EvaluationKind.MANUAL)

                result = assess_kp_readiness({"target_duration": 3})
                evaluation = _result_by_id(result, requirement_id)
                self.assertEqual(evaluation.status, RequirementEvaluationStatus.UNKNOWN)
                self.assertTrue(evaluation.manual_verification_required)
                self.assertIn(
                    "Conditional applicability",
                    evaluation.explanation,
                )
                self.assertNotEqual(evaluation.status, RequirementEvaluationStatus.MET)

    def test_unverified_requirements_never_become_satisfied(self):
        result = assess_kp_readiness(
            {
                "completed_sks": 200,
                "current_semester": 16,
                "gpa": 4.0,
                "prerequisite_courses": ["Semua MK"],
            }
        )
        evaluated_ids = {item.requirement_id for item in result.requirement_results}
        gap_ids = {gap.requirement_id for gap in result.unresolved_policy_gaps}

        self.assertEqual(gap_ids, POLICY_GAP_IDS)
        self.assertTrue(evaluated_ids.isdisjoint(gap_ids))
        for gap in result.unresolved_policy_gaps:
            self.assertEqual(gap.verification_status, VerificationStatus.UNVERIFIED)
        self.assertFalse(any(item.status == RequirementEvaluationStatus.MET for item in result.requirement_results if item.requirement_id in gap_ids))
        self.assertNotEqual(result.overall_status, ReadinessStatus.READY)

    def test_conflicting_requirement_never_authoritative(self):
        rules = get_kp_assessment_rules()
        result = assess_kp_readiness({"target_duration": 3, "current_semester": 7})
        ids = {item.requirement_id for item in result.requirement_results}
        gap_ids = {gap.requirement_id for gap in result.unresolved_policy_gaps}

        self.assertNotIn(MBKM_CONFLICT_ID, ids)
        self.assertNotIn(MBKM_CONFLICT_ID, gap_ids)
        self.assertNotIn(MBKM_CONFLICT_ID, {rule.requirement_id for rule in rules})
        self.assertIn("MBKM", result.mbkm_scope_note)
        self.assertIn("not applied", result.mbkm_scope_note)

    def test_mbkm_semester_values_are_not_applied_to_regular_kp(self):
        duration_three = assess_kp_readiness({"current_semester": 5, "target_duration": 3})
        duration_seven = assess_kp_readiness({"current_semester": 7, "target_duration": 3})

        self.assertEqual(duration_three.model_dump(), duration_seven.model_dump())
        for rule in get_kp_assessment_rules():
            if rule.rule.field:
                self.assertNotEqual(rule.rule.field, "current_semester")
            if rule.condition and rule.condition.field:
                self.assertNotEqual(rule.condition.field, "current_semester")

    def test_each_regular_policy_gap_prevents_ready_conclusion(self):
        result = assess_kp_readiness(
            {
                "program_study": "Informatika",
                "current_semester": 6,
                "completed_sks": 120,
                "gpa": 3.5,
                "prerequisite_courses": ["Algoritma"],
                "target_start_date": "2027-01-05",
                "target_duration": 3,
                "internship_location": "Bandung",
                "prospective_company": "PT Contoh",
            }
        )
        gap_ids = {gap.requirement_id for gap in result.unresolved_policy_gaps}
        self.assertEqual(gap_ids, POLICY_GAP_IDS)
        self.assertNotEqual(result.overall_status, ReadinessStatus.READY)
        self.assertFalse(result.definitive_readiness_conclusion_possible)
        for gap_id in POLICY_GAP_IDS:
            with self.subTest(gap_id=gap_id):
                gap = get_kp_requirement_by_id(gap_id)
                self.assertEqual(gap.verification_status, VerificationStatus.UNVERIFIED)
                self.assertNotIn(gap_id, result.missing_information)
        self.assertIn("not missing student information", result.policy_gap_explanation)
        self.assertIn("No SKS, semester, GPA/IPK", result.policy_gap_explanation)

    def test_generic_ready_cannot_bypass_policy_coverage_safeguard(self):
        fake_ready = AssessmentResult(
            workflow_id="kp",
            overall_status=ReadinessStatus.READY,
            explanation="Configured verified requirements met.",
            requirement_results=[],
        )
        with patch(
            "planner.workflows.kp_assessment.assess_readiness",
            return_value=fake_ready,
        ):
            result = assess_kp_readiness({"target_duration": 3})

        self.assertEqual(result.overall_status, ReadinessStatus.INDETERMINATE)
        self.assertEqual(result.generic_assessment.overall_status, ReadinessStatus.READY)
        self.assertFalse(result.definitive_readiness_conclusion_possible)
        self.assertIn("unresolved official policy gaps", result.explanation)
        self.assertEqual(len(result.unresolved_policy_gaps), 4)

    def test_confirmed_unmet_remains_not_ready_with_unresolved_policies(self):
        result = assess_kp_readiness({"target_duration": 4})

        self.assertEqual(result.overall_status, ReadinessStatus.NOT_READY)
        self.assertEqual(len(result.unresolved_policy_gaps), 4)
        self.assertIn("Confirmed unmet verified requirement", result.explanation)
        self.assertIn("policy gaps remain unresolved", result.explanation)
        self.assertEqual(result.blocking_requirement_ids, ["kp_max_duration_three_months"])

    def test_adapter_preserves_requirement_evidence_and_provenance(self):
        result = assess_kp_readiness({"target_duration": 3})
        original = {r.requirement_id: r for r in get_kp_requirements()}

        self.assertEqual(result.workflow_id, "kp")
        self.assertEqual(len(result.requirement_results), 17)
        self.assertEqual(
            result.requirement_results,
            result.generic_assessment.requirement_results,
        )
        for evaluation in result.requirement_results:
            requirement = original[evaluation.requirement_id]
            with self.subTest(requirement_id=evaluation.requirement_id):
                self.assertEqual(evaluation.classification, requirement.classification)
                self.assertEqual(
                    evaluation.verification_status,
                    requirement.verification_status,
                )
                self.assertEqual(len(evaluation.source_references), 1)
                source = evaluation.source_references[0]
                self.assertEqual(source.evidence_source, requirement.evidence_source)
                self.assertEqual(source.document_id, requirement.document_id)
                self.assertEqual(source.document_title, requirement.document_title)
                self.assertEqual(source.page_number, requirement.page_number)
                self.assertEqual(source.original_excerpt, requirement.original_excerpt)

    def test_incomplete_student_context_does_not_raise(self):
        for context in (
            {},
            {"target_duration": None},
            {"target_duration": "belum tahu"},
            {"target_duration": "3 bulan", "current_semester": None},
            {"completed_sks": 0},
        ):
            with self.subTest(context=context):
                result = assess_kp_readiness(context)
                self.assertEqual(result.workflow_id, "kp")
                self.assertIn(result.overall_status, set(ReadinessStatus))
                self.assertFalse(result.definitive_readiness_conclusion_possible)
                self.assertNotEqual(result.overall_status, ReadinessStatus.READY)

    def test_context_and_requirement_dataset_are_not_mutated(self):
        context = {
            "program_study": "Informatika",
            "current_semester": 5,
            "completed_sks": 100,
            "gpa": 3.5,
            "prerequisite_courses": ["Algoritma", "Basis Data"],
            "target_duration": 4,
        }
        context_before = copy.deepcopy(context)
        requirements_before = tuple(r.model_dump() for r in get_kp_requirements())
        catalog_before = tuple(r.model_dump() for r in KP_REQUIREMENT_CATALOG)
        rules_before = tuple(rule.model_dump() for rule in get_kp_assessment_rules())

        result = assess_kp_readiness(context)

        self.assertEqual(result.overall_status, ReadinessStatus.NOT_READY)
        self.assertEqual(context, context_before)
        self.assertEqual(
            tuple(r.model_dump() for r in get_kp_requirements()),
            requirements_before,
        )
        self.assertEqual(
            tuple(r.model_dump() for r in KP_REQUIREMENT_CATALOG),
            catalog_before,
        )
        self.assertEqual(
            tuple(rule.model_dump() for rule in get_kp_assessment_rules()),
            rules_before,
        )

    def test_rule_mapping_covers_verified_requirements_conservatively(self):
        verified_ids = {r.requirement_id for r in get_kp_requirements()}
        rules = get_kp_assessment_rules()
        rule_ids = {rule.requirement_id for rule in rules}
        self.assertEqual(len(rules), len(rule_ids))
        self.assertEqual(rule_ids, verified_ids)

        numeric_rules = [r for r in rules if r.rule.kind == EvaluationKind.NUMERIC_THRESHOLD]
        self.assertEqual(len(numeric_rules), 1)
        self.assertEqual(numeric_rules[0].requirement_id, "kp_max_duration_three_months")
        self.assertEqual(numeric_rules[0].rule.field, "target_duration")
        self.assertEqual(numeric_rules[0].rule.threshold, 3.0)
        self.assertEqual(numeric_rules[0].rule.operator.value, "at_most")

        for rule in rules:
            fields = {rule.rule.field, rule.condition.field if rule.condition else None}
            with self.subTest(requirement_id=rule.requirement_id):
                self.assertTrue(fields.isdisjoint({"completed_sks", "current_semester", "gpa", "prerequisite_courses"}))
                if rule.requirement_id != "kp_max_duration_three_months":
                    self.assertEqual(rule.rule.kind, EvaluationKind.MANUAL)

    def test_policy_gap_retrieval_excludes_mbkm_and_returns_candidates(self):
        gaps = get_kp_policy_gaps()
        gap_ids = [gap.requirement_id for gap in gaps]
        self.assertEqual(len(gaps), 4)
        self.assertEqual(set(gap_ids), POLICY_GAP_IDS)
        self.assertNotIn(MBKM_CONFLICT_ID, gap_ids)
        for gap in gaps:
            self.assertIsInstance(gap, Requirement)
            self.assertEqual(gap.workflow_id, "kp")
            self.assertEqual(gap.verification_status, VerificationStatus.UNVERIFIED)

    def test_basic_input_type_errors_are_rejected(self):
        with self.assertRaises(TypeError):
            assess_kp_readiness("bukan mapping")


if __name__ == "__main__":
    unittest.main()
