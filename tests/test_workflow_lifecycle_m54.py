"""Milestone 5.4 generic lifecycle, provenance, and isolation regressions."""

from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.graph import run_graph
from planner.action_plan import TaskDefinition, TaskTrigger
from planner.assessment import (
    EvaluationKind,
    EvaluationRule,
    RequirementEvaluationStatus,
    RequirementRule,
)
from planner.extractor import KPExtractionPayload
from planner.models import PlanStatus
from planner.requirements import (
    RequirementClassification,
    RequirementType,
    VerificationStatus,
)
from planner.workflow_candidate import CandidateStatus
from planner.workflow_compiler import compile_workflow_spec
from planner.workflow_generator import (
    WorkflowFieldExtractionPayload,
    generate_workflow_candidate,
)
from planner.workflow_runtime import run_workflow
from planner.workflow_session import (
    open_instances,
    register_approved_candidate,
    resolve_update_target,
)
from planner.workflow_spec import (
    FieldConstraints,
    FieldSpecDef,
    PolicyGapDef,
    RequirementDef,
    WorkflowSpec,
    WorkflowSpecValidationError,
)
from planner.workflow_state import WorkflowCollection
from planner.workflows.kp_spec import get_kp_workflow_spec


class _Msg:
    def __init__(self, text):
        self.text = text
        self.content = text
        self.tool_calls = []


class _FakeLLM:
    def __init__(
        self,
        *,
        workflow_responses=None,
        kp_payload=None,
        field_values=None,
        chat_text="Jawaban RAG.",
    ):
        self.workflow_responses = list(workflow_responses or [])
        self.kp_payload = kp_payload or KPExtractionPayload()
        self.field_values = field_values or WorkflowFieldExtractionPayload()
        self.chat_text = chat_text
        self.workflow_calls = 0
        self.kp_calls = 0
        self.field_calls = 0

    def with_structured_output(self, schema, **_kwargs):
        if schema is WorkflowSpec or (
            isinstance(schema, dict) and schema.get("title") == "WorkflowSpec"
        ):
            def invoke_workflow(_messages):
                self.workflow_calls += 1
                response = self.workflow_responses.pop(0)
                if isinstance(response, Exception):
                    raise response
                return response

            return SimpleNamespace(invoke=invoke_workflow)
        if schema is KPExtractionPayload:
            def invoke_kp(_messages):
                self.kp_calls += 1
                return self.kp_payload

            return SimpleNamespace(invoke=invoke_kp)
        if schema is WorkflowFieldExtractionPayload:
            def invoke_fields(_messages):
                self.field_calls += 1
                return self.field_values

            return SimpleNamespace(invoke=invoke_fields)
        return SimpleNamespace(invoke=lambda _messages: self.field_values)

    def bind_tools(self, _tools):
        return SimpleNamespace(invoke=lambda _messages: _Msg(self.chat_text))

    def invoke(self, _messages):
        return _Msg(self.chat_text)


class _MultiGudang:
    config_error = None

    def __init__(self, *, include_scholarship_page=True, include_seminar_page=True):
        self._docs = {}
        self._pages = {}
        for requirement in get_kp_workflow_spec().requirements:
            if requirement.verification_status != VerificationStatus.VERIFIED:
                continue
            self._docs[requirement.document_id] = {
                "title": requirement.document_title
            }
            key = (requirement.document_id, requirement.page_number)
            self._pages.setdefault(key, []).append(
                requirement.original_excerpt or ""
            )
        self._docs["D100"] = {"title": "Panduan Beasiswa"}
        if include_scholarship_page:
            self._pages[("D100", 2)] = [
                "Persyaratan beasiswa: IPK minimal 3.25 untuk pendaftar."
            ]
        self._docs["D101"] = {"title": "Panduan Seminar Proposal"}
        if include_seminar_page:
            self._pages[("D101", 3)] = [
                "Peserta wajib menyetorkan abstrak paling lambat 7 hari sebelum acara."
            ]

    def resolve_document(self, document_id):
        return self._docs.get(document_id)

    def baca_halaman(self, document_id, page_number):
        texts = self._pages.get((document_id, page_number))
        if texts is None:
            return None
        return {"teks": " ".join(texts)}


_KNOWLEDGE_SCHOLARSHIP = [
    {
        "doc_id": "D100",
        "judul": "Panduan Beasiswa",
        "halaman": 2,
        "sumber": "Panduan Beasiswa hlm. 2",
        "teks": "Persyaratan beasiswa: IPK minimal 3.25 untuk pendaftar.",
    }
]

_KNOWLEDGE_SEMINAR = [
    {
        "doc_id": "D101",
        "judul": "Panduan Seminar Proposal",
        "halaman": 3,
        "sumber": "Panduan Seminar Proposal hlm. 3",
        "teks": "Peserta wajib menyetorkan abstrak paling lambat 7 hari sebelum acara.",
    }
]


def _verified_def(**overrides):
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


def _scholarship_spec(**overrides):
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
        "requirements": [_verified_def()],
        "requirement_rules": [
            RequirementRule(
                requirement_id="req_min_gpa",
                rule=EvaluationRule(
                    kind=EvaluationKind.NUMERIC_THRESHOLD,
                    field="gpa",
                    threshold=3.25,
                ),
            )
        ],
        "policy_gaps": [
            PolicyGapDef(
                policy_gap_id="gap_quota",
                title="Kuota belum jelas",
                description="Belum ada sumber resmi.",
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
    }
    data.update(overrides)
    return WorkflowSpec(**data)


def _seminar_spec(**overrides):
    data = {
        "workflow_id": "seminar_proposal",
        "version": "1",
        "display_name": "Persiapan Seminar Proposal",
        "description": "Workflow persiapan seminar proposal.",
        "category": "academic_procedure",
        "goal": "Mempersiapkan seminar proposal.",
        "fields": [
            FieldSpecDef(
                name="abstract_submitted",
                description="Apakah abstrak sudah disetorkan?",
                question="Apakah abstrak sudah disetorkan?",
                required=True,
                value_type="boolean",
            ),
            FieldSpecDef(
                name="draft_pages",
                description="Jumlah halaman draft.",
                question="Berapa halaman draft?",
                required=True,
                value_type="integer",
                constraints=FieldConstraints(min_value=1, max_value=100),
            ),
        ],
        "requirements": [
            RequirementDef(
                requirement_id="req_abstract",
                title="Abstrak disetorkan paling lambat 7 hari sebelum acara",
                description="Peserta wajib menyetorkan abstrak paling lambat 7 hari sebelum acara.",
                requirement_type=RequirementType.PROCEDURE,
                verification_status=VerificationStatus.VERIFIED,
                classification=RequirementClassification.MANDATORY,
                evidence_source="official_guide",
                document_id="D101",
                document_title="Panduan Seminar Proposal",
                page_number=3,
                original_excerpt="menyetorkan abstrak paling lambat 7 hari sebelum acara",
            ),
            RequirementDef(
                requirement_id="req_format_unverified",
                title="Format abstrak belum terverifikasi",
                description="Format abstrak belum ada sumber resmi.",
                requirement_type=RequirementType.DOCUMENT,
                verification_status=VerificationStatus.UNVERIFIED,
                classification=RequirementClassification.OPTIONAL,
            ),
        ],
        "requirement_rules": [
            RequirementRule(
                requirement_id="req_abstract",
                rule=EvaluationRule(
                    kind=EvaluationKind.BOOLEAN,
                    field="abstract_submitted",
                    expected_bool=True,
                ),
            )
        ],
        "policy_gaps": [
            PolicyGapDef(
                policy_gap_id="gap_venue",
                title="Lokasi acara belum jelas",
                description="Belum ada sumber resmi.",
            )
        ],
        "task_definitions": [
            TaskDefinition(
                task_id="submit_abstract",
                title="Setorkan abstrak",
                requirement_ids=["req_abstract"],
                triggers=[TaskTrigger.REQUIREMENT_NOT_MET],
                source_citations=["Panduan Seminar Proposal hlm. 3"],
            )
        ],
    }
    data.update(overrides)
    return WorkflowSpec(**data)


def _run(
    message,
    llm,
    *,
    planner_state=None,
    workflow_collection=None,
    knowledge=None,
    gudang=None,
):
    return run_graph(
        message,
        gudang=gudang or _MultiGudang(),
        llm_factory=lambda _s: llm,
        retrieve_fn=lambda _q: list(knowledge or []),
        planner_state=planner_state,
        workflow_collection=workflow_collection,
    )


def _generate_scholarship(*, collection=None, planner_state=None):
    return _run(
        "Buatkan workflow persiapan beasiswa.",
        _FakeLLM(workflow_responses=[_scholarship_spec()]),
        planner_state=planner_state,
        workflow_collection=collection,
        knowledge=_KNOWLEDGE_SCHOLARSHIP,
    )


def _approve(result):
    return _run(
        "Setujui workflow tersebut.",
        _FakeLLM(),
        planner_state=result["planner_state"],
        workflow_collection=result["workflow_collection"],
    )


class TestGenericLifecycleAndIsolation(unittest.TestCase):
    def test_kp_reference_workflow_full_lifecycle(self):
        created = _run(
            "Tolong buatkan rencana KP saya.",
            _FakeLLM(
                kp_payload=KPExtractionPayload(
                    program_study="Teknik Informatika", current_semester=6
                )
            ),
        )
        instance_id = next(iter(created["workflow_collection"]["instances"]))
        self.assertEqual(
            created["workflow_collection"]["instances"][instance_id]["workflow_id"],
            "kp",
        )
        updated = _run(
            "SKS saya 115.",
            _FakeLLM(kp_payload=KPExtractionPayload(completed_sks=115)),
            planner_state=created["planner_state"],
            workflow_collection=created["workflow_collection"],
        )
        before_cancel = copy.deepcopy(
            updated["workflow_collection"]["instances"][instance_id]
        )
        self.assertEqual(
            before_cancel["collected_information"],
            {
                "program_study": "Teknik Informatika",
                "current_semester": 6,
                "completed_sks": 115,
            },
        )
        self.assertIsNotNone(before_cancel["assessment_snapshot"])
        self.assertIsNotNone(before_cancel["action_plan_snapshot"])
        cancelled = _run(
            f"Batalkan sesi {instance_id}.",
            _FakeLLM(),
            planner_state=updated["planner_state"],
            workflow_collection=updated["workflow_collection"],
        )
        self.assertEqual(
            cancelled["workflow_collection"]["instances"][instance_id][
                "lifecycle_status"
            ],
            "cancelled",
        )
        resumed = _run(
            f"Lanjutkan sesi {instance_id}.",
            _FakeLLM(),
            planner_state=cancelled["planner_state"],
            workflow_collection=cancelled["workflow_collection"],
        )
        resumed_instance = resumed["workflow_collection"]["instances"][instance_id]
        self.assertEqual(resumed_instance["lifecycle_status"], "active")
        self.assertEqual(
            resumed_instance["collected_information"],
            before_cancel["collected_information"],
        )
        self.assertEqual(
            resumed_instance["assessment_snapshot"],
            before_cancel["assessment_snapshot"],
        )

    def test_synthetic_scholarship_full_lifecycle_and_recompute(self):
        generated = _generate_scholarship()
        candidate = next(iter(generated["workflow_collection"]["candidates"].values()))
        self.assertEqual(candidate["status"], CandidateStatus.AWAITING_APPROVAL.value)
        self.assertEqual(candidate["spec"]["requirements"][0]["verification_status"], "verified")
        compile_workflow_spec(candidate["spec"], gudang=_MultiGudang())

        approved = _approve(generated)
        instance_id = next(iter(approved["workflow_collection"]["instances"]))
        first_update = _run(
            "IPK saya 2.9.",
            _FakeLLM(
                field_values=WorkflowFieldExtractionPayload(values={"gpa": 2.9})
            ),
            planner_state=approved["planner_state"],
            workflow_collection=approved["workflow_collection"],
        )
        instance = first_update["workflow_collection"]["instances"][instance_id]
        self.assertEqual(instance["collected_information"], {"gpa": 2.9})
        first_assessment = instance["assessment_snapshot"]
        first_plan = instance["action_plan_snapshot"]
        self.assertIsNotNone(first_assessment)
        self.assertIsNotNone(first_plan)
        self.assertIn("gap_quota", first_update["jawaban"])
        self.assertFalse(first_assessment["definitive_readiness_conclusion_possible"])
        self.assertNotEqual(first_assessment["overall_status"], "ready")
        self.assertIn("Periksa IPK", first_update["jawaban"])

        second_update = _run(
            "IPK saya 3.6.",
            _FakeLLM(
                field_values=WorkflowFieldExtractionPayload(values={"gpa": 3.6})
            ),
            planner_state=first_update["planner_state"],
            workflow_collection=first_update["workflow_collection"],
        )
        instance = second_update["workflow_collection"]["instances"][instance_id]
        self.assertEqual(instance["collected_information"], {"gpa": 3.6})
        self.assertNotEqual(instance["assessment_snapshot"], first_assessment)
        self.assertFalse(
            instance["assessment_snapshot"]["definitive_readiness_conclusion_possible"]
        )
        self.assertNotEqual(
            instance["assessment_snapshot"]["overall_status"], "ready"
        )

        cancelled = _run(
            "Batalkan sesi.",
            _FakeLLM(),
            planner_state=second_update["planner_state"],
            workflow_collection=second_update["workflow_collection"],
        )
        saved = copy.deepcopy(
            cancelled["workflow_collection"]["instances"][instance_id]
        )
        self.assertEqual(saved["lifecycle_status"], "cancelled")
        resumed = _run(
            f"Lanjutkan sesi {instance_id}.",
            _FakeLLM(),
            planner_state=cancelled["planner_state"],
            workflow_collection=cancelled["workflow_collection"],
        )
        resumed_instance = resumed["workflow_collection"]["instances"][instance_id]
        self.assertEqual(resumed_instance["lifecycle_status"], "active")
        self.assertEqual(resumed_instance["collected_information"], {"gpa": 3.6})
        self.assertEqual(
            resumed_instance["assessment_snapshot"],
            saved["assessment_snapshot"],
        )

    def test_synthetic_non_kp_workflow_full_lifecycle(self):
        generated = _run(
            "Buatkan workflow persiapan seminar proposal.",
            _FakeLLM(workflow_responses=[_seminar_spec()]),
            knowledge=_KNOWLEDGE_SEMINAR,
        )
        candidate_id = next(iter(generated["workflow_collection"]["candidates"]))
        approved = _approve(generated)
        collection = approved["workflow_collection"]
        self.assertEqual(
            collection["candidates"][candidate_id]["status"],
            CandidateStatus.APPROVED.value,
        )
        instance_id = next(iter(collection["instances"]))
        self.assertEqual(
            collection["instances"][instance_id]["workflow_id"], "seminar_proposal"
        )
        updated = _run(
            "Abstrak sudah belum disetorkan, draft 5 halaman.",
            _FakeLLM(
                field_values=WorkflowFieldExtractionPayload(
                    values={"abstract_submitted": False, "draft_pages": 5}
                )
            ),
            planner_state=approved["planner_state"],
            workflow_collection=collection,
        )
        instance = updated["workflow_collection"]["instances"][instance_id]
        self.assertEqual(instance["collected_information"]["abstract_submitted"], False)
        self.assertEqual(instance["collected_information"]["draft_pages"], 5)
        assessment = instance["assessment_snapshot"]
        self.assertIn("gap_venue", updated["jawaban"])
        self.assertFalse(assessment["definitive_readiness_conclusion_possible"])
        self.assertNotEqual(assessment["overall_status"], "ready")
        by_id = {
            item["requirement_id"]: item
            for item in assessment["requirement_evaluations"]
        }
        self.assertEqual(by_id["req_abstract"]["status"], "not_met")
        self.assertEqual(
            by_id["req_format_unverified"]["status"],
            RequirementEvaluationStatus.UNKNOWN.value,
        )
        self.assertIsNotNone(instance["action_plan_snapshot"])
        self.assertTrue(instance["action_plan_snapshot"]["tasks"])

        fixed = _run(
            "Abstrak sudah disetorkan, draft 12 halaman.",
            _FakeLLM(
                field_values=WorkflowFieldExtractionPayload(
                    values={"abstract_submitted": True, "draft_pages": 12}
                )
            ),
            planner_state=updated["planner_state"],
            workflow_collection=updated["workflow_collection"],
        )
        instance = fixed["workflow_collection"]["instances"][instance_id]
        self.assertEqual(instance["collected_information"]["abstract_submitted"], True)
        self.assertNotEqual(
            instance["assessment_snapshot"], assessment
        )
        self.assertNotEqual(
            instance["assessment_snapshot"]["overall_status"], "ready"
        )
        self.assertFalse(
            instance["assessment_snapshot"][
                "definitive_readiness_conclusion_possible"
            ]
        )
        cancelled = _run(
            "Batalkan sesi.",
            _FakeLLM(),
            planner_state=fixed["planner_state"],
            workflow_collection=fixed["workflow_collection"],
        )
        self.assertEqual(
            cancelled["workflow_collection"]["instances"][instance_id][
                "lifecycle_status"
            ],
            "cancelled",
        )
        resumed = _run(
            f"Lanjutkan sesi {instance_id}.",
            _FakeLLM(),
            planner_state=cancelled["planner_state"],
            workflow_collection=cancelled["workflow_collection"],
        )
        self.assertEqual(
            resumed["workflow_collection"]["instances"][instance_id][
                "collected_information"
            ],
            instance["collected_information"],
        )

    def test_kp_and_candidate_reject_approve_switch_update_switch_back(self):
        kp = _run(
            "Tolong buatkan rencana KP saya.",
            _FakeLLM(
                kp_payload=KPExtractionPayload(
                    program_study="Teknik Informatika"
                )
            ),
        )
        kp_collection = kp["workflow_collection"]
        kp_id = next(iter(kp_collection["instances"]))
        kp_before = copy.deepcopy(kp_collection["instances"][kp_id])

        first_candidate = _generate_scholarship(
            collection=kp_collection, planner_state=kp["planner_state"]
        )
        rejected = _run(
            "Tolak workflow tersebut.",
            _FakeLLM(),
            planner_state=first_candidate["planner_state"],
            workflow_collection=first_candidate["workflow_collection"],
        )
        self.assertEqual(
            rejected["workflow_collection"]["instances"], kp_collection["instances"]
        )
        self.assertEqual(
            rejected["workflow_collection"]["active_instance_id"], kp_id
        )

        second_candidate = _generate_scholarship(
            collection=rejected["workflow_collection"],
            planner_state=rejected["planner_state"],
        )
        self.assertEqual(
            len(second_candidate["workflow_collection"]["candidates"]), 2
        )
        self.assertEqual(
            second_candidate["workflow_collection"]["instances"][kp_id],
            kp_before,
        )
        approved = _approve(second_candidate)
        collection = approved["workflow_collection"]
        self.assertEqual(collection["active_instance_id"], kp_id)
        self.assertEqual(collection["instances"][kp_id], kp_before)
        scholarship_ids = [
            instance_id
            for instance_id in collection["instances"]
            if instance_id != kp_id
        ]
        self.assertEqual(len(scholarship_ids), 1)
        scholarship_id = scholarship_ids[0]

        switched = _run(
            f"Pindah ke {scholarship_id}.",
            _FakeLLM(),
            planner_state=approved["planner_state"],
            workflow_collection=collection,
        )
        self.assertEqual(
            switched["workflow_collection"]["active_instance_id"], scholarship_id
        )
        updated = _run(
            "IPK saya 3.4.",
            _FakeLLM(
                field_values=WorkflowFieldExtractionPayload(values={"gpa": 3.4})
            ),
            planner_state=switched["planner_state"],
            workflow_collection=switched["workflow_collection"],
        )
        self.assertEqual(
            updated["workflow_collection"]["instances"][scholarship_id][
                "collected_information"
            ],
            {"gpa": 3.4},
        )
        self.assertEqual(
            updated["workflow_collection"]["instances"][kp_id], kp_before
        )

        back = _run(
            f"Pindah ke {kp_id}.",
            _FakeLLM(),
            planner_state=updated["planner_state"],
            workflow_collection=updated["workflow_collection"],
        )
        self.assertEqual(back["workflow_collection"]["active_instance_id"], kp_id)
        self.assertEqual(
            back["workflow_collection"]["instances"][kp_id], kp_before
        )
        scholarship_after = back["workflow_collection"]["instances"][scholarship_id]
        self.assertEqual(scholarship_after["collected_information"], {"gpa": 3.4})

        persisted = json.loads(json.dumps(back["workflow_collection"]))
        restored = WorkflowCollection.from_dict(persisted)
        self.assertEqual(restored.to_dict(), persisted)

        rag = _run(
            "Apa persyaratan beasiswa?",
            _FakeLLM(),
            planner_state=back["planner_state"],
            workflow_collection=persisted,
        )
        self.assertEqual(rag["execution_mode"], "agent")
        self.assertEqual(rag["workflow_collection"], persisted)
        self.assertEqual(rag["planner_state"], back["planner_state"])

    def test_ambiguous_cancel_resume_update_do_not_mutate(self):
        first = _generate_scholarship()
        approved = _approve(first)
        scholarship_id = next(iter(approved["workflow_collection"]["instances"]))
        second = _run(
            "Buat sesi baru beasiswa.",
            _FakeLLM(),
            planner_state=approved["planner_state"],
            workflow_collection=approved["workflow_collection"],
        )
        collection = copy.deepcopy(second["workflow_collection"])
        collection["active_instance_id"] = None
        instance_ids = list(collection["instances"])
        self.assertEqual(len(instance_ids), 2)
        self.assertIn(scholarship_id, instance_ids)
        planner_state = copy.deepcopy(second["planner_state"])
        before = copy.deepcopy(collection)

        for message in ("Batalkan sesi.", "Lanjutkan sesi.", "IPK saya 3.5."):
            with self.subTest(message=message):
                llm = _FakeLLM(
                    field_values=WorkflowFieldExtractionPayload(
                        values={"gpa": 3.5}
                    )
                )
                result = _run(
                    message,
                    llm,
                    planner_state=planner_state,
                    workflow_collection=collection,
                )
                self.assertEqual(result["workflow_collection"], before)
                self.assertEqual(result["planner_state"], planner_state)
                self.assertEqual(llm.field_calls, 0)
                self.assertIn("beberapa sesi", result["jawaban"])
                self.assertIn("belum mengubah", result["jawaban"])

    def test_same_type_instances_explicit_target_and_new_candidate_preserve_state(self):
        first = _generate_scholarship()
        approved = _approve(first)
        first_id = next(iter(approved["workflow_collection"]["instances"]))
        second = _run(
            "Buat sesi baru beasiswa.",
            _FakeLLM(),
            planner_state=approved["planner_state"],
            workflow_collection=approved["workflow_collection"],
        )
        second_id = [
            instance_id
            for instance_id in second["workflow_collection"]["instances"]
            if instance_id != first_id
        ][0]
        self.assertEqual(
            second["workflow_collection"]["active_instance_id"], second_id
        )
        first_before = copy.deepcopy(
            second["workflow_collection"]["instances"][first_id]
        )
        targeted = _run(
            f"IPK saya 3.5 untuk instance {first_id}.",
            _FakeLLM(
                field_values=WorkflowFieldExtractionPayload(values={"gpa": 3.5})
            ),
            planner_state=second["planner_state"],
            workflow_collection=second["workflow_collection"],
        )
        self.assertEqual(
            targeted["workflow_collection"]["instances"][first_id][
                "collected_information"
            ],
            {"gpa": 3.5},
        )
        self.assertEqual(
            targeted["workflow_collection"]["instances"][second_id][
                "collected_information"
            ],
            {},
        )
        self.assertNotEqual(
            targeted["workflow_collection"]["instances"][first_id], first_before
        )

        candidates_before = copy.deepcopy(
            targeted["workflow_collection"]["candidates"]
        )
        instances_before = copy.deepcopy(
            targeted["workflow_collection"]["instances"]
        )
        new_candidate = _run(
            "Buatkan rencana persiapan beasiswa.",
            _FakeLLM(workflow_responses=[_scholarship_spec()]),
            planner_state=targeted["planner_state"],
            workflow_collection=targeted["workflow_collection"],
            knowledge=_KNOWLEDGE_SCHOLARSHIP,
        )
        self.assertEqual(
            len(new_candidate["workflow_collection"]["candidates"]),
            len(candidates_before) + 1,
        )
        for candidate_id, candidate in candidates_before.items():
            self.assertEqual(
                new_candidate["workflow_collection"]["candidates"][candidate_id],
                candidate,
            )
        self.assertEqual(
            new_candidate["workflow_collection"]["instances"], instances_before
        )

    def test_approval_revalidates_provenance_and_blocks_on_changed_source(self):
        gudang = _MultiGudang()
        generated = _run(
            "Buatkan workflow persiapan beasiswa.",
            _FakeLLM(workflow_responses=[_scholarship_spec()]),
            knowledge=_KNOWLEDGE_SCHOLARSHIP,
            gudang=gudang,
        )
        collection = WorkflowCollection.from_dict(
            generated["workflow_collection"]
        )
        candidate_id = next(iter(collection.candidates))
        gudang._pages[("D100", 2)] = ["Halaman berubah tanpa syarat IPK."]
        with self.assertRaises(WorkflowSpecValidationError):
            collection.approve_candidate(candidate_id, gudang=gudang)
        self.assertEqual(
            collection.get_candidate(candidate_id).status,
            CandidateStatus.AWAITING_APPROVAL,
        )
        self.assertEqual(collection.instances, {})

        failed = _run(
            "Setujui workflow tersebut.",
            _FakeLLM(),
            planner_state=generated["planner_state"],
            workflow_collection=generated["workflow_collection"],
            gudang=gudang,
        )
        self.assertEqual(failed["workflow_collection"]["instances"], {})
        self.assertEqual(
            failed["workflow_collection"]["candidates"][candidate_id]["status"],
            CandidateStatus.AWAITING_APPROVAL.value,
        )
        self.assertIn("gagal divalidasi ulang", failed["jawaban"])

    def test_open_instances_and_update_target_are_workflow_agnostic(self):
        collection = WorkflowCollection()
        collection.create_instance(
            _scholarship_spec(), instance_id="beasiswa-1", gudang=_MultiGudang()
        )
        collection.create_instance(
            _seminar_spec(), instance_id="seminar-1", gudang=_MultiGudang()
        )
        self.assertEqual(
            [instance.instance_id for instance in open_instances(collection)],
            ["beasiswa-1", "seminar-1"],
        )
        self.assertEqual(
            [
                instance.instance_id
                for instance in open_instances(collection, "seminar_proposal")
            ],
            ["seminar-1"],
        )
        target, candidates = resolve_update_target(
            collection, text="ubah draft untuk seminar-1"
        )
        self.assertEqual(target.instance_id, "seminar-1")
        self.assertEqual(candidates, [])

    def test_new_dynamic_workflow_activation_does_not_touch_active_kp(self):
        kp = _run(
            "Tolong buatkan rencana KP saya.",
            _FakeLLM(
                kp_payload=KPExtractionPayload(
                    program_study="Teknik Informatika"
                )
            ),
        )
        kp_id = next(iter(kp["workflow_collection"]["instances"]))
        kp_before = copy.deepcopy(kp["workflow_collection"]["instances"][kp_id])
        generated = _generate_scholarship(
            collection=kp["workflow_collection"],
            planner_state=kp["planner_state"],
        )
        approved = _approve(generated)
        activated = _run(
            "Bantu saya mempersiapkan beasiswa.",
            _FakeLLM(),
            planner_state=approved["planner_state"],
            workflow_collection=approved["workflow_collection"],
        )
        self.assertEqual(activated["execution_mode"], "planner_gathering")
        self.assertIn("masih aktif", activated["jawaban"])
        self.assertEqual(activated["workflow_collection"], approved["workflow_collection"])
        self.assertEqual(
            activated["workflow_collection"]["instances"][kp_id], kp_before
        )


class TestProvenanceAndReadinessInvariants(unittest.TestCase):
    def test_generated_citation_alone_cannot_establish_provenance(self):
        gudang = _MultiGudang()
        spec = _scholarship_spec(
            requirements=[
                _verified_def(
                    document_id="D100",
                    document_title="Panduan Beasiswa",
                    page_number=2,
                    original_excerpt="IPK minimal 3.75 karangan model",
                )
            ],
            requirement_rules=[],
        )
        knowledge = [
            {
                **_KNOWLEDGE_SCHOLARSHIP[0],
                "teks": "Persyaratan beasiswa: IPK minimal 3.75 untuk pendaftar.",
            }
        ]
        candidate = generate_workflow_candidate(
            "Siapkan pendaftaran beasiswa.",
            knowledge,
            gudang=gudang,
            llm_factory=lambda _s: _FakeLLM(workflow_responses=[spec]),
        )
        self.assertEqual(candidate.status, CandidateStatus.AWAITING_APPROVAL)
        requirement = candidate.spec.requirements[0]
        self.assertEqual(
            requirement.verification_status, VerificationStatus.UNVERIFIED
        )
        self.assertIsNone(requirement.document_id)
        self.assertEqual(
            candidate.spec.task_definitions[0].source_citations, []
        )
        self.assertTrue(
            any(
                "provenance_downgraded:req_min_gpa" in issue
                for issue in candidate.unresolved_issues
            )
        )

    def test_revision_with_modified_content_cannot_inherit_verification(self):
        previous = _scholarship_spec()
        revised_spec = _scholarship_spec(
            requirements=[
                _verified_def(
                    title="IPK minimal 3.50",
                    description="Pendaftar memiliki IPK minimal 3.50.",
                )
            ]
        )
        candidate = generate_workflow_candidate(
            "Siapkan pendaftaran beasiswa.",
            _KNOWLEDGE_SCHOLARSHIP,
            gudang=_MultiGudang(),
            llm_factory=lambda _s: _FakeLLM(workflow_responses=[revised_spec]),
            revision_of="candidate-lama",
            previous_spec=previous,
            revision_instruction="Naikkan ambang IPK.",
        )
        self.assertEqual(candidate.status, CandidateStatus.AWAITING_APPROVAL)
        requirement = candidate.spec.requirements[0]
        self.assertEqual(
            requirement.verification_status, VerificationStatus.UNVERIFIED
        )
        self.assertEqual(requirement.classification.value, "optional")
        self.assertTrue(
            any(
                "stale_verification_from_revision" in issue
                for issue in candidate.unresolved_issues
            )
        )
        # A new requirement id reusing the same old excerpt for different content
        # is also treated as stale rather than inheriting verification.
        moved_spec = _scholarship_spec(
            requirements=[
                _verified_def(
                    requirement_id="req_min_gpa_baru",
                    title="IPK minimal 3.60",
                    description="Pendaftar memiliki IPK minimal 3.60.",
                )
            ],
            requirement_rules=[],
            task_definitions=[],
        )
        moved = generate_workflow_candidate(
            "Siapkan pendaftaran beasiswa.",
            _KNOWLEDGE_SCHOLARSHIP,
            gudang=_MultiGudang(),
            llm_factory=lambda _s: _FakeLLM(workflow_responses=[moved_spec]),
            previous_spec=previous,
        )
        self.assertEqual(
            moved.spec.requirements[0].verification_status,
            VerificationStatus.UNVERIFIED,
        )
        self.assertTrue(
            any(
                "stale_verification_from_revision" in issue
                for issue in moved.unresolved_issues
            )
        )

    def test_conflicting_unverified_requirements_and_policy_gaps_stay_open(self):
        spec = _seminar_spec(
            requirements=[
                _seminar_spec().requirements[0],
                RequirementDef(
                    requirement_id="req_format_unverified",
                    title="Format abstrak belum terverifikasi",
                    description="Format abstrak belum ada sumber resmi.",
                    requirement_type=RequirementType.DOCUMENT,
                    verification_status=VerificationStatus.UNVERIFIED,
                    classification=RequirementClassification.OPTIONAL,
                ),
                RequirementDef(
                    requirement_id="req_conflict_deadline",
                    title="Tanggal batas simpang siur",
                    description="Dua sumber menyebut tanggal berbeda.",
                    requirement_type=RequirementType.DEADLINE,
                    verification_status=VerificationStatus.CONFLICTING,
                    classification=RequirementClassification.OPTIONAL,
                    notes="Sumber A dan B bertentangan.",
                ),
            ],
            requirement_rules=[
                RequirementRule(
                    requirement_id="req_abstract",
                    rule=EvaluationRule(
                        kind=EvaluationKind.BOOLEAN,
                        field="abstract_submitted",
                        expected_bool=True,
                    ),
                ),
                RequirementRule(
                    requirement_id="req_format_unverified",
                    rule=EvaluationRule(
                        kind=EvaluationKind.BOOLEAN,
                        field="abstract_submitted",
                        expected_bool=True,
                    ),
                ),
                RequirementRule(
                    requirement_id="req_conflict_deadline",
                    rule=EvaluationRule(
                        kind=EvaluationKind.BOOLEAN,
                        field="abstract_submitted",
                        expected_bool=True,
                    ),
                ),
            ],
        )
        result = run_workflow(
            spec,
            {},
            gudang=_MultiGudang(),
            new_answers={"abstract_submitted": True, "draft_pages": 20},
        )
        self.assertEqual(
            result.assessment.overall_status.value, "indeterminate"
        )
        self.assertFalse(result.definitive_readiness_conclusion_possible)
        self.assertEqual(
            [gap.policy_gap_id for gap in result.unresolved_policy_gaps],
            ["gap_venue"],
        )
        evaluations = {
            item.requirement_id: item
            for item in result.assessment.requirement_results
        }
        self.assertEqual(
            evaluations["req_abstract"].status.value, "met"
        )
        self.assertEqual(
            evaluations["req_format_unverified"].status,
            RequirementEvaluationStatus.UNKNOWN,
        )
        self.assertEqual(
            evaluations["req_conflict_deadline"].status,
            RequirementEvaluationStatus.UNKNOWN,
        )
        self.assertNotIn(
            "req_format_unverified",
            {task.requirement_ids[0] for task in result.plan.tasks if task.requirement_ids},
        )
        self.assertNotIn(
            "req_conflict_deadline",
            {task.requirement_ids[0] for task in result.plan.tasks if task.requirement_ids},
        )

    def test_unverified_requirement_never_satisfies_without_policy_gap(self):
        spec = _seminar_spec(
            policy_gaps=[],
            requirements=[_seminar_spec().requirements[1]],
            requirement_rules=[
                RequirementRule(
                    requirement_id="req_format_unverified",
                    rule=EvaluationRule(
                        kind=EvaluationKind.BOOLEAN,
                        field="abstract_submitted",
                        expected_bool=True,
                    ),
                )
            ],
            task_definitions=[],
        )
        result = run_workflow(
            spec,
            {},
            gudang=_MultiGudang(),
            new_answers={"abstract_submitted": True, "draft_pages": 20},
        )
        self.assertEqual(result.assessment.overall_status.value, "indeterminate")
        self.assertFalse(result.definitive_readiness_conclusion_possible)
        evaluations = {
            item.requirement_id: item
            for item in result.assessment.requirement_results
        }
        self.assertEqual(
            evaluations["req_format_unverified"].status,
            RequirementEvaluationStatus.UNKNOWN,
        )


class TestStreamlitSessionBehavior(unittest.TestCase):
    def test_session_persists_serialized_collection_across_reruns(self):
        from streamlit.testing.v1 import AppTest

        script = """
import json
import streamlit as st
from ui.chat import proses_pertanyaan

def jawab(prompt, history, planner_state=None, workflow_collection=None):
    st.session_state["seen_previous"] = (
        json.loads(json.dumps(workflow_collection))
        if workflow_collection is not None
        else None
    )
    if workflow_collection is None:
        collection = {
            "instances": {"kp-1": {"collected_information": {"sks": 100}}},
            "active_instance_id": "kp-1",
            "candidates": {},
        }
    else:
        collection = json.loads(json.dumps(workflow_collection))
        collection["instances"]["kp-1"]["collected_information"]["sks"] += 1
    return {
        "jawaban": "ok:" + prompt,
        "sumber": [],
        "alat": [],
        "workflow_collection": collection,
        "planner_state": {"active": True, "workflow_id": "kp"},
    }

for key, default in (
    ("messages", []),
    ("planner_state", None),
    ("workflow_collection", None),
):
    if key not in st.session_state:
        st.session_state[key] = default
proses_pertanyaan(st.session_state.get("next_prompt", "satu"), jawab)
st.write("STATE:" + json.dumps(st.session_state.workflow_collection, sort_keys=True))
"""
        app = AppTest.from_string(script)
        app.session_state["next_prompt"] = "satu"
        app.run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(
            app.session_state["workflow_collection"]["instances"]["kp-1"][
                "collected_information"
            ]["sks"],
            100,
        )
        self.assertIsNone(app.session_state["seen_previous"])
        self.assertEqual(app.session_state["planner_state"]["active"], True)

        app.session_state["next_prompt"] = "dua"
        app.run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(
            app.session_state["seen_previous"]["instances"]["kp-1"][
                "collected_information"
            ]["sks"],
            100,
        )
        self.assertEqual(
            app.session_state["workflow_collection"]["instances"]["kp-1"][
                "collected_information"
            ]["sks"],
            101,
        )
        self.assertEqual(len(app.session_state["messages"]), 4)


if __name__ == "__main__":
    unittest.main()
