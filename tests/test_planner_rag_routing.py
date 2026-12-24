"""Mocked tests for Milestone 4.3.1 planner/RAG routing hardening."""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.graph import run_graph
from planner.extractor import KPExtractionPayload
from planner.intent import (
    is_kp_planner_activation,
    is_kp_planner_cancel,
    is_kp_planner_resume,
    looks_like_question,
)


class _Msg:
    def __init__(self, text):
        self.text = text
        self.content = text
        self.tool_calls = []


class _FakeLLM:
    def __init__(self, payload: KPExtractionPayload | Exception, chat_text="Jawaban RAG"):
        self._payload = payload
        self._chat_text = chat_text
        self.structured_calls = 0

    def with_structured_output(self, _schema):
        def _invoke(_messages):
            self.structured_calls += 1
            if isinstance(self._payload, Exception):
                raise self._payload
            return self._payload

        return SimpleNamespace(invoke=_invoke)

    def bind_tools(self, _tools):
        return SimpleNamespace(invoke=lambda _m: _Msg(self._chat_text))

    def invoke(self, _messages):
        return _Msg(self._chat_text)


class _FakeGudang:
    chunks = [{"sumber": "D021 hlm. 1", "teks": "isi"}]
    dokumen = ["D021 - SOP"]
    config_error = None


def _run(message, llm, planner_state=None, riwayat=None):
    return run_graph(
        message,
        riwayat=riwayat,
        gudang=_FakeGudang(),
        llm_factory=lambda _s: llm,
        retrieve_fn=lambda _q: [],
        planner_state=planner_state,
    )


def _active_state(**collected):
    base_collected = {"program_study": "Teknik Informatika", "current_semester": 6}
    base_collected.update(collected)
    return {
        "active": True,
        "status": "collecting_information",
        "collected": base_collected,
        "missing_required": [] if "completed_sks" in base_collected else ["completed_sks"],
        "unknown_optional": ["gpa", "prerequisite_courses", "target_start_date"],
        "invalid_fields": {},
        "unresolved_expressions": {},
        "last_user_statement": "Saya semester 6.",
    }


class TestIntentDetection(unittest.TestCase):
    def test_deterministic_commands_are_distinguished(self):
        self.assertTrue(is_kp_planner_activation("Bantu saya mempersiapkan KP."))
        self.assertFalse(is_kp_planner_activation("Bagaimana cara mempersiapkan KP?"))
        self.assertFalse(is_kp_planner_activation("Batalkan persiapan KP."))
        self.assertFalse(is_kp_planner_activation("Lanjutkan persiapan KP saya."))
        self.assertTrue(is_kp_planner_resume("Lanjutkan persiapan KP saya."))
        self.assertTrue(is_kp_planner_cancel("Batalkan persiapan KP."))
        self.assertFalse(is_kp_planner_cancel("Jangan batalkan persiapan KP."))
        self.assertFalse(is_kp_planner_resume("Jangan lanjutkan persiapan KP."))

    def test_question_detection(self):
        self.assertTrue(looks_like_question("Apa prosedur pengajuan cuti kuliah?"))
        self.assertTrue(looks_like_question("Bagaimana cara mengajukan cuti kuliah"))
        self.assertFalse(looks_like_question("Saya Teknik Informatika semester 6."))
        self.assertFalse(looks_like_question("SKS saya 2000."))


class TestPlannerRagRouting(unittest.TestCase):
    def test_active_planner_routes_unrelated_question_to_rag_and_preserves_state(self):
        turn1_llm = _FakeLLM(KPExtractionPayload(program_study="Teknik Informatika"))
        turn1 = _run("Bantu saya mempersiapkan KP.", turn1_llm)
        self.assertEqual(turn1["execution_mode"], "planner_gathering")

        turn2_llm = _FakeLLM(KPExtractionPayload(current_semester=6))
        turn2 = _run("Saya semester 6.", turn2_llm, turn1["planner_state"])
        self.assertEqual(turn2["execution_mode"], "planner_gathering")
        snapshot = copy.deepcopy(turn2["planner_state"])

        rag_llm = _FakeLLM(KPExtractionPayload(), chat_text="Prosedur cuti dari dokumen.")
        turn3 = _run("Apa prosedur pengajuan cuti kuliah?", rag_llm, turn2["planner_state"])
        self.assertEqual(turn3["execution_mode"], "agent")
        self.assertEqual(turn3["jawaban"], "Prosedur cuti dari dokumen.")
        self.assertEqual(rag_llm.structured_calls, 0)
        self.assertEqual(turn3["planner_state"], snapshot)
        self.assertTrue(turn3["planner_state"]["active"])

    def test_resume_asks_only_missing_and_preserves_validated_information(self):
        prior = _active_state()
        llm = _FakeLLM(KPExtractionPayload())
        res = _run("Lanjutkan persiapan KP saya.", llm, prior)
        self.assertEqual(res["execution_mode"], "planner_gathering")
        self.assertEqual(llm.structured_calls, 0)
        self.assertEqual(res["planner_state"]["collected"], prior["collected"])
        self.assertTrue(res["planner_state"]["active"])
        self.assertEqual(res["planner_state"]["missing_required"], ["completed_sks"])
        self.assertIn("SKS", res["jawaban"])
        self.assertNotIn("program studi", res["jawaban"].lower())
        self.assertNotIn("semester berapa", res["jawaban"].lower())

    def test_explicit_cancel_preserves_collected_data_and_history(self):
        prior = _active_state()
        history = [
            {"role": "user", "content": "Bantu saya mempersiapkan KP."},
            {"role": "assistant", "content": "Baik."},
        ]
        history_snapshot = copy.deepcopy(history)
        llm = _FakeLLM(KPExtractionPayload())
        res = _run("Batalkan persiapan KP.", llm, prior, riwayat=history)
        self.assertEqual(res["execution_mode"], "planner_gathering")
        self.assertEqual(llm.structured_calls, 0)
        self.assertFalse(res["planner_state"]["active"])
        self.assertEqual(res["planner_state"]["status"], "cancelled")
        self.assertEqual(res["planner_state"]["collected"], prior["collected"])
        self.assertIn("dibatalkan", res["jawaban"].lower())
        self.assertEqual(history, history_snapshot)

    def test_resume_after_cancel_reactivates_preserved_session(self):
        prior = _active_state()
        cancelled = _run(
            "Batalkan persiapan KP.", _FakeLLM(KPExtractionPayload()), prior
        )
        llm = _FakeLLM(KPExtractionPayload())
        resumed = _run(
            "Lanjutkan persiapan KP saya.", llm, cancelled["planner_state"]
        )
        self.assertEqual(llm.structured_calls, 0)
        self.assertTrue(resumed["planner_state"]["active"])
        self.assertEqual(resumed["planner_state"]["status"], "collecting_information")
        self.assertEqual(resumed["planner_state"]["collected"], prior["collected"])

    def test_cancel_without_active_session_is_safe(self):
        res = _run("Batalkan persiapan KP.", _FakeLLM(KPExtractionPayload()), None)
        self.assertEqual(res["execution_mode"], "planner_gathering")
        self.assertIsNone(res["planner_state"])
        self.assertIn("tidak ada sesi", res["jawaban"].lower())

        completed = _active_state(completed_sks=110)
        completed["active"] = False
        completed["status"] = "ready_for_analysis"
        completed["missing_required"] = []
        llm = _FakeLLM(KPExtractionPayload())
        res2 = _run("Batalkan persiapan KP.", llm, completed)
        self.assertEqual(llm.structured_calls, 0)
        self.assertEqual(res2["planner_state"], completed)

    def test_new_activation_while_active_does_not_overwrite(self):
        prior = _active_state()
        snapshot = copy.deepcopy(prior)
        llm = _FakeLLM(KPExtractionPayload(program_study="Sistem Informasi"))
        res = _run("Bantu saya mempersiapkan KP.", llm, prior)
        self.assertEqual(res["execution_mode"], "planner_gathering")
        self.assertEqual(llm.structured_calls, 0)
        self.assertEqual(res["planner_state"], snapshot)
        self.assertIn("masih aktif", res["jawaban"].lower())
        self.assertIn("batalkan", res["jawaban"].lower())

    def test_resume_without_saved_session(self):
        llm = _FakeLLM(KPExtractionPayload())
        res = _run("Lanjutkan persiapan KP saya.", llm, None)
        self.assertEqual(res["execution_mode"], "planner_gathering")
        self.assertEqual(llm.structured_calls, 0)
        self.assertIsNone(res["planner_state"])
        self.assertIn("belum ada sesi", res["jawaban"].lower())

    def test_negated_cancel_and_question_during_active_session_are_non_destructive(self):
        prior = _active_state()
        snapshot = copy.deepcopy(prior)

        llm = _FakeLLM(KPExtractionPayload())
        res = _run("Jangan batalkan persiapan KP.", llm, prior)
        self.assertEqual(res["execution_mode"], "planner_gathering")
        self.assertNotEqual(res["planner_state"]["status"], "cancelled")
        self.assertTrue(res["planner_state"]["active"])
        self.assertEqual(res["planner_state"]["collected"], snapshot["collected"])

        rag_llm = _FakeLLM(KPExtractionPayload(), chat_text="Jawaban RAG.")
        res2 = _run("Apakah saya harus mengisi SKS sekarang?", rag_llm, prior)
        self.assertEqual(res2["execution_mode"], "agent")
        self.assertEqual(rag_llm.structured_calls, 0)
        self.assertEqual(res2["planner_state"], snapshot)

    def test_invalid_update_preserves_validated_value_then_correction_updates(self):
        prior = _active_state(completed_sks=110)
        prior["missing_required"] = []
        llm = _FakeLLM(KPExtractionPayload(completed_sks=2000))
        res = _run("SKS saya 2000.", llm, prior)
        self.assertEqual(res["execution_mode"], "planner_gathering")
        self.assertEqual(llm.structured_calls, 1)
        self.assertEqual(res["planner_state"]["collected"]["completed_sks"], 110)
        self.assertIn("completed_sks", res["planner_state"]["invalid_fields"])
        self.assertTrue(res["planner_state"]["active"])

        llm2 = _FakeLLM(KPExtractionPayload(completed_sks=115))
        res2 = _run("Koreksi, SKS saya 115.", llm2, res["planner_state"])
        self.assertEqual(res2["planner_state"]["collected"]["completed_sks"], 115)
        self.assertEqual(res2["planner_state"]["invalid_fields"], {})
        self.assertFalse(res2["planner_state"]["active"])
        self.assertEqual(res2["planner_state"]["status"], "ready_for_analysis")

    def test_resume_completed_session_reports_ready_without_reextracting(self):
        prior = _active_state(completed_sks=110)
        prior["active"] = False
        prior["status"] = "ready_for_analysis"
        prior["missing_required"] = []
        llm = _FakeLLM(KPExtractionPayload())
        res = _run("Lanjutkan persiapan KP saya.", llm, prior)
        self.assertEqual(llm.structured_calls, 0)
        self.assertFalse(res["planner_state"]["active"])
        self.assertEqual(res["planner_state"]["status"], "ready_for_analysis")
        self.assertEqual(res["planner_state"]["collected"], prior["collected"])
        self.assertIn("ready_for_analysis", res["jawaban"])


if __name__ == "__main__":
    unittest.main()
