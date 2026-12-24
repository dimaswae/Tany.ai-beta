"""Mocked unit tests for Milestone 4.3 conversational extraction & planner integration."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.graph import run_graph
from planner.extractor import (
    KPExtractionPayload,
    extract_kp_fields,
    is_kp_planner_activation,
)


class _Msg:
    def __init__(self, text, tool_calls=None):
        self.text = text
        self.content = text
        self.tool_calls = tool_calls or []


class _FakeLLM:
    def __init__(self, payload: KPExtractionPayload | Exception, chat_text="RAG jawaban"):
        self._payload = payload
        self._chat_text = chat_text

    def with_structured_output(self, _schema):
        def _invoke(_messages):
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


class TestConversationalExtraction(unittest.TestCase):
    def test_activation_phrases_only_match_explicit_requests(self):
        self.assertTrue(is_kp_planner_activation("Bantu saya mempersiapkan KP."))
        self.assertTrue(is_kp_planner_activation("Saya mau persiapan kerja praktek"))
        self.assertFalse(is_kp_planner_activation("Apa syarat pendaftaran KP?"))
        self.assertFalse(is_kp_planner_activation("Bagaimana prosedur cuti kuliah?"))

    def test_extract_multiple_fields_and_unresolved_date(self):
        payload = KPExtractionPayload(
            program_study="Teknik Informatika",
            current_semester=6,
            completed_sks=110,
            unresolved_expressions={"target_start_date": "sekitar Februari 2027"},
        )
        extracted, unresolved = extract_kp_fields(
            "Saya mahasiswa Teknik Informatika semester 6, sudah menyelesaikan 110 SKS, dan ingin mulai KP sekitar Februari 2027.",
            lambda _s: _FakeLLM(payload),
        )
        self.assertEqual(extracted["program_study"], "Teknik Informatika")
        self.assertEqual(extracted["current_semester"], 6)
        self.assertEqual(extracted["completed_sks"], 110)
        self.assertNotIn("target_start_date", extracted)
        self.assertEqual(
            unresolved["target_start_date"], "sekitar Februari 2027"
        )

    def test_extraction_failure_returns_empty_safely(self):
        with self.assertLogs("planner.extractor", level="WARNING"):
            extracted, unresolved = extract_kp_fields(
                "Persiapan KP", lambda _s: _FakeLLM(RuntimeError("api error"))
            )
        self.assertEqual(extracted, {})
        self.assertEqual(unresolved, {})

    def test_multi_turn_planner_flow_and_invalid_update_preserves_valid(self):
        # Turn 1: explicit activation with partial info
        turn1 = run_graph(
            "Bantu saya mempersiapkan KP.",
            gudang=_FakeGudang(),
            llm_factory=lambda _s: _FakeLLM(
                KPExtractionPayload(program_study="Teknik Informatika")
            ),
            retrieve_fn=lambda _q: [],
        )
        self.assertEqual(turn1["execution_mode"], "planner_gathering")
        self.assertEqual(turn1["alat"], [])
        self.assertTrue(turn1["planner_state"]["active"])
        self.assertEqual(
            turn1["planner_state"]["collected"]["program_study"],
            "Teknik Informatika",
        )
        self.assertIn("semester", turn1["jawaban"].lower())

        # Turn 2: invalid semester must NOT overwrite prior valid data
        turn2 = run_graph(
            "Semester 99, sudah 110 SKS",
            gudang=_FakeGudang(),
            llm_factory=lambda _s: _FakeLLM(
                KPExtractionPayload(current_semester=99, completed_sks=110)
            ),
            retrieve_fn=lambda _q: [],
            planner_state=turn1["planner_state"],
        )
        self.assertEqual(turn2["execution_mode"], "planner_gathering")
        self.assertTrue(turn2["planner_state"]["active"])
        self.assertEqual(
            turn2["planner_state"]["collected"]["program_study"],
            "Teknik Informatika",
        )
        self.assertEqual(turn2["planner_state"]["collected"]["completed_sks"], 110)
        self.assertNotIn("current_semester", turn2["planner_state"]["collected"])
        self.assertIn("current_semester", turn2["planner_state"]["invalid_fields"])

        # Turn 3: user corrects semester -> gathering completes
        turn3 = run_graph(
            "Maaf maksud saya semester 6",
            gudang=_FakeGudang(),
            llm_factory=lambda _s: _FakeLLM(
                KPExtractionPayload(current_semester=6)
            ),
            retrieve_fn=lambda _q: [],
            planner_state=turn2["planner_state"],
        )
        self.assertEqual(turn3["execution_mode"], "planner_gathering")
        self.assertFalse(turn3["planner_state"]["active"])
        self.assertEqual(turn3["planner_state"]["status"], "ready_for_analysis")
        self.assertEqual(turn3["planner_state"]["collected"]["current_semester"], 6)

    def test_normal_academic_question_stays_on_rag_agent(self):
        res = run_graph(
            "Apa syarat pendaftaran KP?",
            gudang=_FakeGudang(),
            llm_factory=lambda _s: _FakeLLM(
                KPExtractionPayload(), chat_text="Jawaban RAG normal."
            ),
            retrieve_fn=lambda _q: [],
        )
        self.assertEqual(res["execution_mode"], "agent")
        self.assertEqual(res["jawaban"], "Jawaban RAG normal.")


if __name__ == "__main__":
    unittest.main()
