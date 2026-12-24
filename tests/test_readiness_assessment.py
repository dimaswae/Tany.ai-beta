"""Tests for Milestone 4.6 generic deterministic readiness assessment engine."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from planner.assessment import (
    EvaluationKind,
    EvaluationRule,
    RequirementEvaluationStatus,
    RequirementRule,
    ThresholdOperator,
    assess_readiness,
)
from planner.models import ReadinessStatus, StudentContext
from planner.requirements import (
    Requirement,
    RequirementClassification,
    RequirementType,
    VerificationStatus,
)


def _requirement(
    requirement_id: str,
    *,
    workflow_id: str = "thesis",
    classification: RequirementClassification = RequirementClassification.MANDATORY,
    verification_status: VerificationStatus = VerificationStatus.VERIFIED,
    include_source: bool | None = None,
    title: str | None = None,
) -> Requirement:
    data = {
        "requirement_id": requirement_id,
        "workflow_id": workflow_id,
        "title": title or f"Requirement {requirement_id}",
        "description": f"Description for {requirement_id}.",
        "requirement_type": RequirementType.ELIGIBILITY,
        "verification_status": verification_status,
        "classification": classification,
    }
    if classification == RequirementClassification.CONDITIONAL:
        data["applicable_conditions"] = ["Only when the stated condition applies."]
    if include_source is None:
        include_source = verification_status == VerificationStatus.VERIFIED
    if include_source:
        data.update(
            {
                "evidence_source": "official_test_source",
                "document_id": "DOC-42",
                "document_title": "DOC-42 - Official Test Guideline",
                "page_number": 4,
                "original_excerpt": "Official requirement excerpt.",
            }
        )
    return Requirement(**data)


def _bool_rule(
    requirement_id: str,
    field: str,
    expected: bool = True,
    *,
    condition: EvaluationRule | None = None,
) -> RequirementRule:
    return RequirementRule(
        requirement_id=requirement_id,
        rule=EvaluationRule(
            kind=EvaluationKind.BOOLEAN,
            field=field,
            expected_bool=expected,
        ),
        condition=condition,
    )


class TestRequirementEvaluation(unittest.TestCase):
    def test_met_and_not_met_boolean_requirements(self):
        reqs = [
            _requirement("application_submitted"),
            _requirement("fee_paid"),
        ]
        rules = [
            _bool_rule("application_submitted", "submitted", True),
            _bool_rule("fee_paid", "fee_paid", True),
        ]
        result = assess_readiness(
            "thesis",
            {"submitted": True, "fee_paid": False},
            reqs,
            rules,
        )
        by_id = {r.requirement_id: r for r in result.requirement_results}
        self.assertEqual(by_id["application_submitted"].status, RequirementEvaluationStatus.MET)
        self.assertEqual(by_id["fee_paid"].status, RequirementEvaluationStatus.NOT_MET)
        self.assertTrue(by_id["application_submitted"].student_evidence)
        self.assertEqual(result.overall_status, ReadinessStatus.NOT_READY)

    def test_unknown_student_information(self):
        req = _requirement("transcript_present")
        rule = _bool_rule("transcript_present", "transcript_present", True)
        result = assess_readiness("thesis", {}, [req], [rule])
        evaluation = result.requirement_results[0]
        self.assertEqual(evaluation.status, RequirementEvaluationStatus.UNKNOWN)
        self.assertEqual(evaluation.missing_information, ["transcript_present"])
        self.assertEqual(result.overall_status, ReadinessStatus.NEEDS_INFORMATION)
        self.assertEqual(result.missing_information, ["transcript_present"])

    def test_not_applicable_conditional_requirement(self):
        req = _requirement(
            "exchange_visa",
            workflow_id="exchange",
            classification=RequirementClassification.CONDITIONAL,
        )
        rule = RequirementRule(
            requirement_id="exchange_visa",
            condition=EvaluationRule(
                kind=EvaluationKind.ENUM_VALUE,
                field="track",
                allowed_values=("exchange",),
            ),
            rule=EvaluationRule(
                kind=EvaluationKind.BOOLEAN,
                field="visa_approved",
                expected_bool=True,
            ),
        )
        result = assess_readiness(
            "exchange",
            {"track": "regular", "visa_approved": False},
            [req],
            [rule],
        )
        evaluation = result.requirement_results[0]
        self.assertEqual(evaluation.status, RequirementEvaluationStatus.NOT_APPLICABLE)
        self.assertFalse(evaluation.manual_verification_required)
        self.assertIn("Condition not met", evaluation.explanation)

    def test_optional_requirement_does_not_require_manual_or_block(self):
        reqs = [
            _requirement("mandatory_ok"),
            _requirement(
                "optional_bonus",
                classification=RequirementClassification.OPTIONAL,
            ),
        ]
        rules = [
            _bool_rule("mandatory_ok", "ok", True),
            RequirementRule(
                requirement_id="optional_bonus",
                rule=EvaluationRule(
                    kind=EvaluationKind.MANUAL,
                    instructions="Optional reviewer check.",
                ),
            ),
        ]
        result = assess_readiness("thesis", {"ok": True}, reqs, rules)
        optional = next(
            r for r in result.requirement_results if r.requirement_id == "optional_bonus"
        )
        self.assertEqual(optional.status, RequirementEvaluationStatus.UNKNOWN)
        self.assertTrue(optional.manual_verification_required)
        self.assertEqual(result.overall_status, ReadinessStatus.READY)
        self.assertIn("optional_bonus", result.manual_verification_requirement_ids)

    def test_manual_verification_is_supported(self):
        req = _requirement("manual_review")
        rule = RequirementRule(
            requirement_id="manual_review",
            rule=EvaluationRule(
                kind=EvaluationKind.MANUAL,
                field="portfolio",
                instructions="Reviewer must inspect the submitted portfolio.",
            ),
        )
        result = assess_readiness(
            "thesis",
            {"portfolio": "portfolio.pdf"},
            [req],
            [rule],
        )
        evaluation = result.requirement_results[0]
        self.assertEqual(evaluation.status, RequirementEvaluationStatus.UNKNOWN)
        self.assertTrue(evaluation.manual_verification_required)
        self.assertEqual(evaluation.student_evidence, {"portfolio": "portfolio.pdf"})
        self.assertIn("Reviewer must inspect", evaluation.explanation)
        self.assertEqual(
            result.overall_status,
            ReadinessStatus.REQUIRES_MANUAL_VERIFICATION,
        )
        self.assertEqual(result.blocking_requirement_ids, ["manual_review"])

    def test_unverified_and_conflicting_requirements_are_not_evaluated(self):
        for status in (
            VerificationStatus.UNVERIFIED,
            VerificationStatus.CONFLICTING,
            VerificationStatus.OUTDATED,
        ):
            with self.subTest(status=status.value):
                req = _requirement(
                    "candidate_rule",
                    verification_status=status,
                    classification=RequirementClassification.CONDITIONAL,
                    include_source=True,
                )
                rule = _bool_rule("candidate_rule", "satisfied", True)
                result = assess_readiness(
                    "thesis",
                    {"satisfied": True},
                    [req],
                    [rule],
                )
                evaluation = result.requirement_results[0]
                self.assertEqual(evaluation.status, RequirementEvaluationStatus.UNKNOWN)
                self.assertNotEqual(evaluation.status, RequirementEvaluationStatus.MET)
                self.assertIn("not used as an authoritative", evaluation.explanation)
                self.assertEqual(result.overall_status, ReadinessStatus.INDETERMINATE)
                self.assertEqual(evaluation.source_references[0].document_id, "DOC-42")

    def test_numeric_enum_and_presence_rules(self):
        reqs = [
            _requirement("minimum_credits"),
            _requirement("allowed_language"),
            _requirement("portfolio_url"),
        ]
        rules = [
            RequirementRule(
                requirement_id="minimum_credits",
                rule=EvaluationRule(
                    kind=EvaluationKind.NUMERIC_THRESHOLD,
                    field="credits",
                    threshold=90,
                    operator=ThresholdOperator.AT_LEAST,
                ),
            ),
            RequirementRule(
                requirement_id="allowed_language",
                rule=EvaluationRule(
                    kind=EvaluationKind.ENUM_VALUE,
                    field="language",
                    allowed_values=("English", "Indonesian"),
                ),
            ),
            RequirementRule(
                requirement_id="portfolio_url",
                rule=EvaluationRule(kind=EvaluationKind.PRESENT, field="portfolio_url"),
            ),
        ]
        result = assess_readiness(
            "thesis",
            {"credits": 90, "language": "english", "portfolio_url": "https://example.test"},
            reqs,
            rules,
        )
        self.assertTrue(
            all(
                r.status == RequirementEvaluationStatus.MET
                for r in result.requirement_results
            )
        )
        self.assertEqual(result.overall_status, ReadinessStatus.READY)

        below = assess_readiness(
            "thesis",
            {"credits": 89, "language": "french", "portfolio_url": ""},
            reqs,
            rules,
        )
        by_id = {r.requirement_id: r for r in below.requirement_results}
        self.assertEqual(by_id["minimum_credits"].status, RequirementEvaluationStatus.NOT_MET)
        self.assertEqual(by_id["allowed_language"].status, RequirementEvaluationStatus.NOT_MET)
        self.assertEqual(by_id["portfolio_url"].status, RequirementEvaluationStatus.NOT_MET)

    def test_present_rule_missing_field_is_unknown(self):
        req = _requirement("portfolio_url")
        rule = RequirementRule(
            requirement_id="portfolio_url",
            rule=EvaluationRule(kind=EvaluationKind.PRESENT, field="portfolio_url"),
        )
        result = assess_readiness("thesis", {}, [req], [rule])
        self.assertEqual(result.requirement_results[0].status, RequirementEvaluationStatus.UNKNOWN)
        self.assertEqual(result.overall_status, ReadinessStatus.NEEDS_INFORMATION)


class TestOverallReadiness(unittest.TestCase):
    def test_all_mandatory_requirements_met_is_ready(self):
        req = _requirement("form_submitted")
        result = assess_readiness(
            "thesis",
            {"submitted": True},
            [req],
            [_bool_rule("form_submitted", "submitted", True)],
        )
        self.assertEqual(result.overall_status, ReadinessStatus.READY)
        self.assertEqual(result.requirement_results[0].source_references[0].document_id, "DOC-42")
        self.assertEqual(result.blocking_requirement_ids, [])
        self.assertIn("authoritative", result.explanation)

    def test_mandatory_not_met_prevents_ready(self):
        reqs = [
            _requirement("required_a"),
            _requirement("required_b"),
        ]
        rules = [
            _bool_rule("required_a", "a", True),
            _bool_rule("required_b", "b", True),
        ]
        result = assess_readiness("thesis", {"a": True, "b": False}, reqs, rules)
        self.assertEqual(result.overall_status, ReadinessStatus.NOT_READY)
        self.assertEqual(result.blocking_requirement_ids, ["required_b"])
        self.assertIn("required_b", result.explanation)

    def test_mandatory_missing_info_prevents_ready(self):
        req = _requirement("required_a")
        result = assess_readiness(
            "thesis",
            {},
            [req],
            [_bool_rule("required_a", "a", True)],
        )
        self.assertEqual(result.overall_status, ReadinessStatus.NEEDS_INFORMATION)
        self.assertEqual(result.blocking_requirement_ids, ["required_a"])

    def test_confirmed_unmet_beats_unknown_and_manual(self):
        reqs = [
            _requirement("required_a"),
            _requirement("required_b"),
            _requirement("required_c"),
        ]
        rules = [
            _bool_rule("required_a", "a", True),
            _bool_rule("required_b", "b", True),
            RequirementRule(
                requirement_id="required_c",
                rule=EvaluationRule(kind=EvaluationKind.MANUAL, instructions="Check C."),
            ),
        ]
        result = assess_readiness("thesis", {"a": False}, reqs, rules)
        self.assertEqual(result.overall_status, ReadinessStatus.NOT_READY)
        self.assertEqual(result.blocking_requirement_ids, ["required_a"])

    def test_conditional_requirement_applies_and_can_block(self):
        reqs = [
            _requirement("mandatory_ok"),
            _requirement(
                "lab_access",
                classification=RequirementClassification.CONDITIONAL,
            ),
        ]
        condition = EvaluationRule(
            kind=EvaluationKind.BOOLEAN,
            field="needs_lab",
            expected_bool=True,
        )
        rules = [
            _bool_rule("mandatory_ok", "ok", True),
            _bool_rule("lab_access", "lab_induction", True, condition=condition),
        ]
        result = assess_readiness(
            "thesis",
            {"ok": True, "needs_lab": True, "lab_induction": False},
            reqs,
            rules,
        )
        self.assertEqual(result.overall_status, ReadinessStatus.NOT_READY)
        self.assertEqual(result.blocking_requirement_ids, ["lab_access"])
        self.assertEqual(
            result.requirement_results[1].status,
            RequirementEvaluationStatus.NOT_MET,
        )

    def test_conditional_requirement_does_not_apply(self):
        reqs = [
            _requirement("mandatory_ok"),
            _requirement(
                "lab_access",
                classification=RequirementClassification.CONDITIONAL,
            ),
        ]
        condition = EvaluationRule(
            kind=EvaluationKind.BOOLEAN,
            field="needs_lab",
            expected_bool=True,
        )
        rules = [
            _bool_rule("mandatory_ok", "ok", True),
            _bool_rule("lab_access", "lab_induction", True, condition=condition),
        ]
        result = assess_readiness(
            "thesis",
            {"ok": True, "needs_lab": False, "lab_induction": False},
            reqs,
            rules,
        )
        self.assertEqual(result.overall_status, ReadinessStatus.READY)
        self.assertEqual(
            result.requirement_results[1].status,
            RequirementEvaluationStatus.NOT_APPLICABLE,
        )
        self.assertEqual(result.blocking_requirement_ids, [])

    def test_conditional_requirement_unknown_condition_prevents_ready(self):
        reqs = [_requirement("lab_access", classification=RequirementClassification.CONDITIONAL)]
        rules = [
            _bool_rule(
                "lab_access",
                "lab_induction",
                True,
                condition=EvaluationRule(
                    kind=EvaluationKind.BOOLEAN,
                    field="needs_lab",
                    expected_bool=True,
                ),
            )
        ]
        result = assess_readiness("thesis", {"lab_induction": True}, reqs, rules)
        self.assertEqual(result.overall_status, ReadinessStatus.NEEDS_INFORMATION)
        self.assertEqual(result.requirement_results[0].status, RequirementEvaluationStatus.UNKNOWN)
        self.assertIn("Conditional applicability", result.requirement_results[0].explanation)

    def test_optional_requirement_missing_or_unmet_does_not_block(self):
        reqs = [
            _requirement("mandatory_ok"),
            _requirement("optional_item", classification=RequirementClassification.OPTIONAL),
        ]
        rules = [
            _bool_rule("mandatory_ok", "ok", True),
            _bool_rule("optional_item", "optional_ok", True),
        ]
        for context in ({"ok": True}, {"ok": True, "optional_ok": False}):
            with self.subTest(context=context):
                result = assess_readiness("thesis", context, reqs, rules)
                self.assertEqual(result.overall_status, ReadinessStatus.READY)
                self.assertEqual(result.blocking_requirement_ids, [])

    def test_no_authoritative_mandatory_requirements_is_indeterminate(self):
        optional = _requirement("optional_item", classification=RequirementClassification.OPTIONAL)
        rule = _bool_rule("optional_item", "optional_ok", True)
        scenarios = [
            ("empty", [], []),
            ("optional_only", [optional], [rule]),
            ("optional_only_met", [optional], [rule]),
        ]
        for name, reqs, rules in scenarios:
            with self.subTest(name=name):
                context = {"optional_ok": True} if name == "optional_only_met" else {}
                result = assess_readiness("thesis", context, reqs, rules)
                self.assertEqual(result.overall_status, ReadinessStatus.INDETERMINATE)

    def test_conditional_not_applicable_alone_is_indeterminate(self):
        req = _requirement(
            "conditional_only",
            classification=RequirementClassification.CONDITIONAL,
        )
        rule = _bool_rule(
            "conditional_only",
            "satisfied",
            True,
            condition=EvaluationRule(
                kind=EvaluationKind.BOOLEAN,
                field="applies",
                expected_bool=True,
            ),
        )
        result = assess_readiness("thesis", {"applies": False}, [req], [rule])
        self.assertEqual(result.overall_status, ReadinessStatus.INDETERMINATE)

    def test_unverified_rule_alone_never_makes_student_ready(self):
        req = _requirement(
            "candidate_rule",
            verification_status=VerificationStatus.UNVERIFIED,
            classification=RequirementClassification.CONDITIONAL,
        )
        result = assess_readiness(
            "thesis",
            {"satisfied": True},
            [req],
            [_bool_rule("candidate_rule", "satisfied", True)],
        )
        self.assertEqual(result.overall_status, ReadinessStatus.INDETERMINATE)
        self.assertNotEqual(
            result.requirement_results[0].status,
            RequirementEvaluationStatus.MET,
        )

    def test_mixed_requirement_outcomes(self):
        reqs = [
            _requirement("mandatory_ok"),
            _requirement("conditional_missing", classification=RequirementClassification.CONDITIONAL),
            _requirement("optional_not_met", classification=RequirementClassification.OPTIONAL),
            _requirement(
                "conflicting_candidate",
                verification_status=VerificationStatus.CONFLICTING,
                classification=RequirementClassification.CONDITIONAL,
            ),
        ]
        rules = [
            _bool_rule("mandatory_ok", "ok", True),
            _bool_rule(
                "conditional_missing",
                "safety_training",
                True,
                condition=EvaluationRule(
                    kind=EvaluationKind.BOOLEAN,
                    field="lab_work",
                    expected_bool=True,
                ),
            ),
            _bool_rule("optional_not_met", "optional_ok", True),
            _bool_rule("conflicting_candidate", "conflict_value", True),
        ]
        result = assess_readiness(
            "thesis",
            {
                "ok": True,
                "lab_work": True,
                "optional_ok": False,
                "conflict_value": True,
            },
            reqs,
            rules,
        )
        by_id = {r.requirement_id: r for r in result.requirement_results}
        self.assertEqual(by_id["mandatory_ok"].status, RequirementEvaluationStatus.MET)
        self.assertEqual(by_id["conditional_missing"].status, RequirementEvaluationStatus.UNKNOWN)
        self.assertEqual(by_id["optional_not_met"].status, RequirementEvaluationStatus.NOT_MET)
        self.assertEqual(by_id["conflicting_candidate"].status, RequirementEvaluationStatus.UNKNOWN)
        self.assertEqual(result.overall_status, ReadinessStatus.NEEDS_INFORMATION)
        self.assertEqual(result.blocking_requirement_ids, ["conditional_missing"])
        self.assertEqual(result.missing_information, ["safety_training"])


class TestGenericArchitectureAndDeterminism(unittest.TestCase):
    def test_accepts_different_workflow_ids_and_definition_objects(self):
        for workflow_id in ("thesis", "scholarship"):
            with self.subTest(workflow_id=workflow_id):
                req = _requirement("application_complete", workflow_id=workflow_id)
                rules = [_bool_rule("application_complete", "complete", True)]
                result = assess_readiness(workflow_id, {"complete": True}, [req], rules)
                self.assertEqual(result.workflow_id, workflow_id)
                self.assertEqual(result.overall_status, ReadinessStatus.READY)

        definition = SimpleNamespace(workflow_id="exchange")
        req = _requirement("visa_ready", workflow_id="exchange")
        result = assess_readiness(
            definition,
            {"visa": True},
            [req],
            [_bool_rule("visa_ready", "visa", True)],
        )
        self.assertEqual(result.workflow_id, "exchange")

    def test_student_context_model_and_mapping_are_supported(self):
        req = _requirement("semester_ok")
        # StudentContext.semester becomes a normal context field.
        rule = RequirementRule(
            requirement_id="semester_ok",
            rule=EvaluationRule(
                kind=EvaluationKind.NUMERIC_THRESHOLD,
                field="semester",
                threshold=4,
                operator=ThresholdOperator.AT_LEAST,
            ),
        )
        context = StudentContext(program="Informatics", semester=5, metadata={"flag": True})
        result = assess_readiness("thesis", context, [req], [rule])
        self.assertEqual(result.overall_status, ReadinessStatus.READY)
        self.assertEqual(result.requirement_results[0].student_evidence, {"semester": 5})

    def test_repeated_assessments_are_deterministic(self):
        req = _requirement("application_submitted")
        rules = [_bool_rule("application_submitted", "submitted", True)]
        context = {"submitted": True, "score": 88}
        first = assess_readiness("thesis", context, [req], rules)
        second = assess_readiness("thesis", context, [req], rules)
        self.assertEqual(first.model_dump(), second.model_dump())

    def test_source_provenance_is_preserved_on_result(self):
        req = _requirement("verified_item")
        result = assess_readiness(
            "thesis",
            {"ok": True},
            [req],
            [_bool_rule("verified_item", "ok", True)],
        )
        source = result.requirement_results[0].source_references[0]
        self.assertEqual(source.evidence_source, req.evidence_source)
        self.assertEqual(source.document_id, req.document_id)
        self.assertEqual(source.document_title, req.document_title)
        self.assertEqual(source.page_number, req.page_number)
        self.assertEqual(source.original_excerpt, req.original_excerpt)

    def test_generic_engine_has_no_domain_imports_or_fields(self):
        source = (ROOT / "planner" / "assessment.py").read_text(encoding="utf-8").lower()
        for forbidden in (
            "planner.workflows",
            "workflows.kp",
            "kp_requirements",
            "kp_context",
            "kerja praktek",
            "internship_location",
            "completed_sks",
        ):
            self.assertNotIn(forbidden, source)
        self.assertNotIn("kp", source)

        req = _requirement("english_score_ok", workflow_id="scholarship")
        result = assess_readiness(
            "scholarship",
            {"english_score": 550},
            [req],
            [
                RequirementRule(
                    requirement_id="english_score_ok",
                    rule=EvaluationRule(
                        kind=EvaluationKind.NUMERIC_THRESHOLD,
                        field="english_score",
                        threshold=500,
                    ),
                )
            ],
        )
        self.assertEqual(result.overall_status, ReadinessStatus.READY)

    def test_input_validation_rejects_misconfiguration(self):
        req = _requirement("item")
        with self.assertRaises(ValueError):
            assess_readiness("other_workflow", {"ok": True}, [req], [])
        with self.assertRaises(ValueError):
            assess_readiness(
                "thesis",
                {"ok": True},
                [req, req],
                [_bool_rule("item", "ok")],
            )
        with self.assertRaises(ValueError):
            assess_readiness(
                "thesis",
                {"ok": True},
                [req],
                [_bool_rule("unknown_item", "ok")],
            )
        with self.assertRaises(ValueError):
            assess_readiness(
                "thesis",
                {"ok": True},
                [req],
                [_bool_rule("item", "ok"), _bool_rule("item", "ok")],
            )
        with self.assertRaises(ValueError):
            assess_readiness(
                "thesis",
                {"ok": True},
                [req],
                [
                    _bool_rule(
                        "item",
                        "ok",
                        condition=EvaluationRule(
                            kind=EvaluationKind.BOOLEAN,
                            field="cond",
                            expected_bool=True,
                        ),
                    )
                ],
            )
        with self.assertRaises(ValueError):
            assess_readiness("", {}, [], [])

    def test_rule_model_validation(self):
        with self.assertRaises(ValidationError):
            EvaluationRule(kind=EvaluationKind.BOOLEAN, field="x")
        with self.assertRaises(ValidationError):
            EvaluationRule(kind=EvaluationKind.BOOLEAN, expected_bool=True)
        with self.assertRaises(ValidationError):
            EvaluationRule(kind=EvaluationKind.NUMERIC_THRESHOLD, field="x")
        with self.assertRaises(ValidationError):
            EvaluationRule(kind=EvaluationKind.ENUM_VALUE, field="x", allowed_values=())
        with self.assertRaises(ValidationError):
            EvaluationRule(kind=EvaluationKind.MANUAL)


if __name__ == "__main__":
    unittest.main()
