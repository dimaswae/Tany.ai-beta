"""Tests for Milestone 5.3 provenance-gated workflow generator."""

from __future__ import annotations

import sys
import unittest
import json
from pathlib import Path
from types import SimpleNamespace

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from planner.action_plan import TaskDefinition, TaskTrigger
from planner.assessment import EvaluationKind, EvaluationRule, RequirementRule
from planner.requirements import (
    RequirementClassification,
    RequirementType,
    VerificationStatus,
)
from planner.workflow_candidate import CandidateStatus
from planner.workflow_generator import (
    _clean_workflow_spec_schema,
    _make_workflow_spec,
    generate_workflow_candidate,
)
from planner.workflow_spec import (
    FieldConstraints,
    FieldSpecDef,
    PolicyGapDef,
    RequirementDef,
    WorkflowSpec,
)


class _Gudang:
    def __init__(self):
        self.docs = {
            "D100": {"title": "Panduan Beasiswa"},
            "D200": {"title": "Dokumen Tidak Terambil"},
        }
        self.pages = {
            ("D100", 2): "Persyaratan beasiswa: IPK minimal 3.25 untuk pendaftar.",
            ("D200", 1): "Dokumen lain yang tidak diambil.",
        }

    def resolve_document(self, ref):
        return self.docs.get(ref)

    def baca_halaman(self, doc_id, page):
        text = self.pages.get((doc_id, page))
        return {"teks": text} if text is not None else None


class _Structured:
    def __init__(self, response):
        self.response = response
        self.calls = 0

    def invoke(self, _messages):
        self.calls += 1
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


class _LLM:
    def __init__(self, response):
        self.response = response
        self.structured_calls = 0
        self.last_prompt = ""

    def with_structured_output(self, schema, **kwargs):
        self.schema = schema
        self.structured_method = kwargs.get("method")
        wrapper = self

        class _Bound:
            def invoke(self, messages):
                wrapper.structured_calls += 1
                wrapper.last_prompt = str(messages[-1].content)
                if isinstance(wrapper.response, Exception):
                    raise wrapper.response
                return wrapper.response

        return _Bound()

    def invoke(self, _messages):
        if isinstance(self.response, Exception):
            raise self.response
        return SimpleNamespace(content=self.response)


class _FallbackLLM:
    def __init__(self, response):
        self.response = response
        self.schema = None

    def with_structured_output(self, schema, **_kwargs):
        self.schema = schema
        return _Structured(RuntimeError("force JSON fallback"))

    def invoke(self, _messages):
        if isinstance(self.response, Exception):
            raise self.response
        return SimpleNamespace(content=self.response)


def _verified_requirement(**overrides) -> RequirementDef:
    data = {
        "requirement_id": "req_min_gpa",
        "title": "IPK minimal 3.25",
        "description": "Pendaftar memiliki IPK minimal 3.25.",
        "requirement_type": RequirementType.ELIGIBILITY,
        "verification_status": VerificationStatus.VERIFIED,
        "classification": RequirementClassification.MANDATORY,
        "evidence_source": "official_guide",
        "document_id": "D100",
        "document_title": "Panduan Beasiswa",
        "page_number": 2,
        "original_excerpt": "IPK minimal 3.25",
    }
    data.update(overrides)
    return RequirementDef(**data)


def _spec(**overrides) -> WorkflowSpec:
    data = {
        "workflow_id": "beasiswa",
        "version": "1",
        "display_name": "Persiapan Beasiswa",
        "description": "Workflow persiapan beasiswa.",
        "category": "academic_procedure",
        "goal": "Mempersiapkan pendaftaran beasiswa.",
        "fields": [
            FieldSpecDef(
                name="gpa",
                description="IPK mahasiswa.",
                question="Berapa IPK kamu?",
                required=True,
                value_type="number",
                constraints=FieldConstraints(min_value=0, max_value=4),
            )
        ],
        "requirements": [_verified_requirement()],
        "requirement_rules": [
            RequirementRule(
                requirement_id="req_min_gpa",
                rule=EvaluationRule(
                    kind=EvaluationKind.NUMERIC_THRESHOLD,
                    field="gpa",
                    threshold=3.25,
                    operator="at_least",
                ),
            )
        ],
        "policy_gaps": [
            PolicyGapDef(
                policy_gap_id="gap_quota",
                title="Kuota penerima belum jelas",
                description="Informasi kuota resmi belum ditemukan.",
            )
        ],
        "task_definitions": [
            TaskDefinition(
                task_id="check_gpa",
                title="Periksa IPK",
                requirement_ids=["req_min_gpa"],
                triggers=[TaskTrigger.REQUIREMENT_NOT_MET],
                source_citations=["Panduan Beasiswa hlm. 2"],
            )
        ],
        "scope_notes": ["Hanya dokumen resmi yang diambil."],
        "metadata": {"source": "generator-test"},
    }
    data.update(overrides)
    return WorkflowSpec(**data)


_KNOWLEDGE = [
    {
        "doc_id": "D100",
        "judul": "Panduan Beasiswa",
        "halaman": 2,
        "sumber": "Panduan Beasiswa hlm. 2",
        "teks": "Persyaratan beasiswa: IPK minimal 3.25 untuk pendaftar.",
    }
]


class TestWorkflowGenerator(unittest.TestCase):
    def setUp(self):
        self.gudang = _Gudang()

    def _generate_fallback(self, raw):
        llm = _FallbackLLM(raw)
        candidate = generate_workflow_candidate(
            "Siapkan pendaftaran beasiswa.",
            _KNOWLEDGE,
            gudang=self.gudang,
            llm_factory=lambda _s: llm,
        )
        return candidate, llm

    def test_provider_schema_avoids_gemini_state_expansion(self):
        original = WorkflowSpec.model_json_schema()
        schema = _clean_workflow_spec_schema(original)

        def schema_keys(value):
            if isinstance(value, dict):
                return set(value).union(*(schema_keys(item) for item in value.values()))
            if isinstance(value, list):
                return set().union(*(schema_keys(item) for item in value))
            return set()

        keys = schema_keys(schema)
        self.assertNotIn("anyOf", keys)
        self.assertNotIn("enum", keys)
        self.assertNotIn("const", keys)
        self.assertEqual(
            schema["required"],
            ["workflow_id", "display_name", "description", "category", "goal"],
        )
        self.assertEqual(schema["properties"]["workflow_id"]["type"], "string")
        self.assertIn("Allowed values (validated by Python)", str(schema["$defs"]))
        self.assertIn("enum", str(original))

    def test_valid_candidate_preserves_verified_source_and_policy_gap(self):
        llm = _LLM(_spec())
        candidate = generate_workflow_candidate(
            "Siapkan pendaftaran beasiswa.",
            _KNOWLEDGE,
            gudang=self.gudang,
            llm_factory=lambda _s: llm,
        )
        self.assertEqual(candidate.status, CandidateStatus.AWAITING_APPROVAL)
        self.assertEqual(candidate.validation_errors, [])
        self.assertIsNotNone(candidate.spec)
        self.assertEqual(
            candidate.spec.requirements[0].verification_status,
            VerificationStatus.VERIFIED,
        )
        self.assertEqual(
            [gap.policy_gap_id for gap in candidate.spec.policy_gaps],
            ["gap_quota"],
        )
        self.assertIn("policy_gap:gap_quota", candidate.unresolved_issues)
        self.assertIn("IPK minimal 3.25", llm.last_prompt)
        self.assertIn("Panduan Beasiswa", llm.last_prompt)
        self.assertEqual(llm.structured_method, "json_schema")

    def test_json_fallback_accepts_string(self):
        candidate, _llm = self._generate_fallback(
            json.dumps(_spec().model_dump(mode="json"))
        )
        self.assertEqual(candidate.status, CandidateStatus.AWAITING_APPROVAL)
        self.assertIsNotNone(candidate.spec)

    def test_json_fallback_accepts_dictionary(self):
        candidate, _llm = self._generate_fallback(_spec().model_dump(mode="python"))
        self.assertEqual(candidate.status, CandidateStatus.AWAITING_APPROVAL)
        self.assertIsNotNone(candidate.spec)

    def test_json_fallback_rejects_list(self):
        candidate, _llm = self._generate_fallback([_spec().model_dump(mode="json")])
        self.assertEqual(candidate.status, CandidateStatus.REJECTED)
        self.assertIn("output type: list", candidate.validation_errors[0])

    def test_json_fallback_reports_malformed_json(self):
        candidate, _llm = self._generate_fallback('{"workflow_id":')
        self.assertEqual(candidate.status, CandidateStatus.REJECTED)
        self.assertIn("malformed_json", candidate.validation_errors[0])

    def test_json_fallback_rejects_invalid_workflow_spec(self):
        invalid = _spec().model_dump(mode="python")
        invalid["fields"] = "not-a-list"
        candidate, _llm = self._generate_fallback(invalid)
        self.assertEqual(candidate.status, CandidateStatus.REJECTED)
        self.assertIn("schema validation", candidate.validation_errors[0])

    def test_json_fallback_rejects_verified_requirement_missing_provenance(self):
        invalid = _spec().model_dump(mode="python")
        invalid["requirements"][0]["evidence_source"] = None
        candidate, _llm = self._generate_fallback(invalid)
        self.assertEqual(candidate.status, CandidateStatus.REJECTED)
        self.assertIn("missing provenance", candidate.validation_errors[0])

    def test_malformed_structured_output_rejected(self):
        llm = _LLM({"workflow_id": "beasiswa"})
        candidate = generate_workflow_candidate(
            "Siapkan beasiswa.",
            _KNOWLEDGE,
            gudang=self.gudang,
            llm_factory=lambda _s: llm,
        )
        self.assertEqual(candidate.status, CandidateStatus.REJECTED)
        self.assertIsNone(candidate.spec)
        self.assertTrue(
            candidate.validation_errors[0].startswith("invalid_structure:")
        )

    def test_missing_required_fields_rejected(self):
        llm = _LLM(
            {
                "workflow_id": "beasiswa",
                "description": "x",
                "category": "academic_procedure",
                "goal": "x",
            }
        )
        candidate = generate_workflow_candidate(
            "Siapkan beasiswa.",
            _KNOWLEDGE,
            gudang=self.gudang,
            llm_factory=lambda _s: llm,
        )
        self.assertEqual(candidate.status, CandidateStatus.REJECTED)
        self.assertIn("invalid_structure", candidate.validation_errors[0])

    def test_unsupported_verified_claim_downgraded_and_citation_removed(self):
        spec = _spec(
            requirements=[
                _verified_requirement(
                    original_excerpt="IPK minimal 3.75 karangan model"
                )
            ],
            requirement_rules=[],
        )
        # The original excerpt is not on the real page, so WorkflowSpec can be
        # constructed but provenance must fail.
        candidate = generate_workflow_candidate(
            "Siapkan beasiswa.",
            _KNOWLEDGE,
            gudang=self.gudang,
            llm_factory=lambda _s: _LLM(spec),
        )
        self.assertEqual(candidate.status, CandidateStatus.AWAITING_APPROVAL)
        req = candidate.spec.requirements[0]
        self.assertEqual(req.verification_status, VerificationStatus.UNVERIFIED)
        self.assertEqual(req.classification, RequirementClassification.OPTIONAL)
        self.assertIsNone(req.document_id)
        self.assertTrue(
            any("provenance_downgraded:req_min_gpa" in i for i in candidate.unresolved_issues)
        )
        self.assertEqual(candidate.spec.task_definitions[0].source_citations, [])

    def test_invalid_document_and_page_claims_downgraded(self):
        cases = [
            {"document_id": "D999"},
            {"page_number": 99},
            {"document_title": "Judul Palsu"},
        ]
        for overrides in cases:
            with self.subTest(overrides=overrides):
                spec = _spec(
                    requirements=[_verified_requirement(**overrides)],
                    requirement_rules=[],
                    task_definitions=[],
                )
                candidate = generate_workflow_candidate(
                    "Siapkan beasiswa.",
                    _KNOWLEDGE,
                    gudang=self.gudang,
                    llm_factory=lambda _s: _LLM(spec),
                )
                self.assertEqual(candidate.status, CandidateStatus.AWAITING_APPROVAL)
                req = candidate.spec.requirements[0]
                self.assertEqual(req.verification_status, VerificationStatus.UNVERIFIED)
                self.assertTrue(
                    any("provenance_downgraded" in i for i in candidate.unresolved_issues)
                )

    def test_source_exists_but_was_not_retrieved_is_downgraded(self):
        spec = _spec(
            requirements=[
                _verified_requirement(
                    document_id="D200",
                    document_title="Dokumen Tidak Terambil",
                    page_number=1,
                    original_excerpt="Dokumen lain",
                )
            ],
            requirement_rules=[],
            task_definitions=[
                TaskDefinition(
                    task_id="other_task",
                    title="Other",
                    requirement_ids=["req_min_gpa"],
                    triggers=[TaskTrigger.REQUIREMENT_NOT_MET],
                    source_citations=["Dokumen Tidak Terambil hlm. 1"],
                )
            ],
        )
        candidate = generate_workflow_candidate(
            "Siapkan beasiswa.",
            _KNOWLEDGE,
            gudang=self.gudang,
            llm_factory=lambda _s: _LLM(spec),
        )
        req = candidate.spec.requirements[0]
        self.assertEqual(req.verification_status, VerificationStatus.UNVERIFIED)
        self.assertTrue(
            any(
                "not_supported_by_retrieved_knowledge" in issue
                for issue in candidate.unresolved_issues
            )
        )

    def test_empty_retrieval_context_rejected_without_llm_call(self):
        llm = _LLM(_spec())
        candidate = generate_workflow_candidate(
            "Siapkan beasiswa.",
            [],
            gudang=self.gudang,
            llm_factory=lambda _s: llm,
        )
        self.assertEqual(candidate.status, CandidateStatus.REJECTED)
        self.assertEqual(candidate.validation_errors, ["insufficient_retrieval_context"])
        self.assertEqual(llm.structured_calls, 0)

    def test_llm_generation_failure_rejected(self):
        candidate = generate_workflow_candidate(
            "Siapkan beasiswa.",
            _KNOWLEDGE,
            gudang=self.gudang,
            llm_factory=lambda _s: _LLM(RuntimeError("provider down")),
        )
        self.assertEqual(candidate.status, CandidateStatus.REJECTED)
        self.assertEqual(candidate.validation_errors, ["generation_failed: RuntimeError"])

    def test_conflicting_policy_gap_not_silently_resolved(self):
        gap = PolicyGapDef(
            policy_gap_id="gap_conflict_deadline",
            title="Deadline bertentangan",
            description="Dua sumber resmi menyebut tanggal berbeda.",
        )
        spec = _spec(policy_gaps=[gap])
        candidate = generate_workflow_candidate(
            "Siapkan beasiswa.",
            _KNOWLEDGE,
            gudang=self.gudang,
            llm_factory=lambda _s: _LLM(spec),
        )
        self.assertEqual(
            [g.policy_gap_id for g in candidate.spec.policy_gaps],
            ["gap_conflict_deadline"],
        )
        self.assertIn(
            "policy_gap:gap_conflict_deadline", candidate.unresolved_issues
        )

    def test_provider_emitted_mandatory_requirement_not_verified(self):
        spec = _spec(requirement_rules=[], task_definitions=[])
        raw = spec.model_dump(mode="python")
        raw["requirements"][0]["classification"] = "mandatory"
        raw["requirements"][0]["verification_status"] = "unverified"
        normalized = _make_workflow_spec(raw)
        self.assertEqual(normalized.requirements[0].classification, RequirementClassification.OPTIONAL)
        self.assertEqual(normalized.requirements[0].verification_status, VerificationStatus.UNVERIFIED)
