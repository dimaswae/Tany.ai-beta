"""Tests for Milestone 4.5 official KP requirements and provenance model."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from planner.kp_context import KP_FIELD_SPECS
from planner.requirements import (
    Requirement,
    RequirementClassification,
    RequirementType,
    VerificationStatus,
    validate_requirement_provenance,
)
from planner.workflows.kp_requirements import (
    KP_REQUIREMENT_CATALOG,
    get_kp_requirement_by_id,
    get_kp_requirements,
    get_kp_requirements_by_status,
    get_kp_supporting_information,
)
from tany.knowledge import Gudang

INDEX_DIR = ROOT / "index"
MANIFEST = INDEX_DIR / "manifest.json"
SLUG = "gemini-embedding-001"


def _verified_requirement(**overrides) -> Requirement:
    data = {
        "requirement_id": "demo_req",
        "workflow_id": "demo",
        "title": "Demo requirement",
        "description": "A demo requirement.",
        "requirement_type": RequirementType.DOCUMENT,
        "verification_status": VerificationStatus.VERIFIED,
        "classification": RequirementClassification.MANDATORY,
        "evidence_source": "official_document",
        "document_id": "D026",
        "document_title": "D026 - SOP Persiapan dan Pendaftaran Kerja Praktek",
        "page_number": 2,
        "original_excerpt": "Pendaftaran dilakukan tgl 1 s/d 10 setiap bulan",
    }
    data.update(overrides)
    return Requirement(**data)


class TestRequirementModel(unittest.TestCase):
    def test_valid_requirement_roundtrip(self):
        req = _verified_requirement()
        self.assertEqual(req.requirement_id, "demo_req")
        self.assertEqual(req.verification_status, VerificationStatus.VERIFIED)

    def test_verified_requirement_missing_provenance_rejected(self):
        for field, value in (
            ("document_id", None),
            ("document_title", None),
            ("page_number", None),
            ("original_excerpt", None),
            ("evidence_source", None),
        ):
            with self.subTest(field=field):
                with self.assertRaises(ValidationError):
                    _verified_requirement(**{field: value})

    def test_conditional_requires_conditions(self):
        with self.assertRaises(ValidationError):
            _verified_requirement(
                classification=RequirementClassification.CONDITIONAL,
                applicable_conditions=[],
            )
        ok = _verified_requirement(
            classification=RequirementClassification.CONDITIONAL,
            applicable_conditions=["Hanya saat mendaftar seminar."],
        )
        self.assertEqual(ok.classification, RequirementClassification.CONDITIONAL)

    def test_non_verified_cannot_be_mandatory(self):
        with self.assertRaises(ValidationError):
            Requirement(
                requirement_id="candidate",
                workflow_id="demo",
                title="Candidate",
                description="Unverified candidate.",
                requirement_type=RequirementType.ELIGIBILITY,
                verification_status=VerificationStatus.UNVERIFIED,
                classification=RequirementClassification.MANDATORY,
            )

    def test_unverified_and_conflicting_can_be_conditional(self):
        for status in (VerificationStatus.UNVERIFIED, VerificationStatus.CONFLICTING):
            req = Requirement(
                requirement_id=f"candidate_{status.value}",
                workflow_id="demo",
                title="Candidate",
                description="Candidate rule.",
                requirement_type=RequirementType.ELIGIBILITY,
                verification_status=status,
                classification=RequirementClassification.CONDITIONAL,
                applicable_conditions=["Jika jalur khusus."],
            )
            self.assertEqual(req.verification_status, status)

    def test_generic_model_has_no_kp_specific_fields_or_text(self):
        source = (ROOT / "planner" / "requirements.py").read_text(encoding="utf-8").lower()
        self.assertNotIn("kp", source)
        self.assertNotIn("kerja praktek", source)
        fields = set(Requirement.model_fields)
        for kp_field in ("gpa", "semester", "completed_sks", "prerequisite_courses"):
            self.assertNotIn(kp_field, fields)


class TestKpRequirementsDataset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = Gudang(INDEX_DIR, MANIFEST)
        cls.g.muat_dari_index(SLUG)

    def test_all_verified_requirements_have_valid_provenance(self):
        reqs = get_kp_requirements()
        self.assertGreater(len(reqs), 0)
        for req in reqs:
            with self.subTest(requirement_id=req.requirement_id):
                self.assertEqual(req.workflow_id, "kp")
                self.assertEqual(req.verification_status, VerificationStatus.VERIFIED)
                self.assertEqual(validate_requirement_provenance(req, self.g), [])
        for req in get_kp_supporting_information():
            with self.subTest(support_id=req.requirement_id):
                self.assertEqual(validate_requirement_provenance(req, self.g), [])

    def test_missing_citation_rejected(self):
        with self.assertRaises(ValidationError):
            _verified_requirement(document_id=None, document_title=None)

    def test_invalid_document_and_page_references_rejected(self):
        req = get_kp_requirements()[0]
        bad_doc = req.model_copy(update={"document_id": "D999", "document_title": "D999"})
        self.assertIn("invalid_document_reference", validate_requirement_provenance(bad_doc, self.g))
        bad_page = req.model_copy(
            update={"document_id": "D026", "document_title": "D026 - SOP Persiapan dan Pendaftaran Kerja Praktek", "page_number": 999}
        )
        self.assertIn("invalid_page_reference", validate_requirement_provenance(bad_page, self.g))
        bad_title = req.model_copy(update={"document_title": "Judul salah"})
        self.assertIn("document_title_mismatch", validate_requirement_provenance(bad_title, self.g))

    def test_excerpt_must_exist_on_referenced_page(self):
        req = get_kp_requirements()[0]
        bad = req.model_copy(update={"original_excerpt": "Teks yang tidak ada di halaman ini."})
        self.assertIn("excerpt_not_found_on_page", validate_requirement_provenance(bad, self.g))

    def test_status_classification_and_retrieval_interface(self):
        verified = get_kp_requirements_by_status(VerificationStatus.VERIFIED)
        self.assertEqual(
            [r.requirement_id for r in verified],
            [r.requirement_id for r in get_kp_requirements()],
        )
        self.assertTrue(all(r.verification_status == VerificationStatus.VERIFIED for r in verified))
        unverified = get_kp_requirements_by_status("unverified")
        self.assertGreaterEqual(len(unverified), 4)
        self.assertTrue(all(r.classification != RequirementClassification.MANDATORY for r in unverified))
        conflicting = get_kp_requirements_by_status(VerificationStatus.CONFLICTING)
        self.assertEqual(len(conflicting), 1)
        self.assertEqual(get_kp_requirements_by_status("outdated"), [])
        ids = [r.requirement_id for r in KP_REQUIREMENT_CATALOG]
        self.assertEqual(len(ids), len(set(ids)), "requirement IDs must be unique")
        found = get_kp_requirement_by_id("kp_registration_window")
        self.assertIsNotNone(found)
        self.assertEqual(found.classification, RequirementClassification.MANDATORY)
        self.assertIsNone(get_kp_requirement_by_id("does_not_exist"))

    def test_conflicting_mbkm_candidate_preserves_both_sources_in_notes(self):
        req = get_kp_requirement_by_id("kp_candidate_mbkm_magang_minimum_semester")
        self.assertIsNotNone(req)
        self.assertEqual(req.verification_status, VerificationStatus.CONFLICTING)
        self.assertNotEqual(req.classification, RequirementClassification.MANDATORY)
        self.assertEqual(req.document_id, "D028")
        self.assertEqual(req.page_number, 24)
        self.assertIn("D023", req.notes)
        self.assertIn("semester 7", req.notes)
        self.assertEqual(validate_requirement_provenance(req, self.g), [])

    def test_candidate_context_not_turned_into_mandatory_kp_requirements(self):
        self.assertTrue(KP_FIELD_SPECS)
        for spec in KP_FIELD_SPECS:
            self.assertFalse(spec.verified_requirement, spec.name)
        verified = get_kp_requirements()
        for req in verified:
            self.assertNotIn("minimum_sks", req.requirement_id)
            self.assertNotIn("minimum_gpa", req.requirement_id)
            self.assertNotIn("minimum_semester", req.requirement_id)
            self.assertNotIn("prerequisite_courses", req.requirement_id)
            self.assertNotIn("IPK", req.description)
            self.assertNotIn("minimum SKS", req.description)
            self.assertNotIn("semester minimum", req.description.lower())

    def test_supporting_information_is_not_in_main_requirements(self):
        main_ids = {r.requirement_id for r in get_kp_requirements()}
        support_ids = {r.requirement_id for r in get_kp_supporting_information()}
        self.assertTrue(support_ids)
        self.assertTrue(main_ids.isdisjoint(support_ids))
        self.assertNotIn("kp_support_monitoring_every_two_weeks", main_ids)

    def test_manifest_independence_from_raw_data(self):
        for req in KP_REQUIREMENT_CATALOG:
            if req.document_id and req.page_number:
                with self.subTest(requirement_id=req.requirement_id):
                    self.assertEqual(validate_requirement_provenance(req, self.g), [])
                    self.assertIn(req.document_id, [
                        d.get("doc_id") for d in self.g.documents.values()
                    ])


if __name__ == "__main__":
    unittest.main()
