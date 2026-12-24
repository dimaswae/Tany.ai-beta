"""Unit tests for Milestone 4.4 generic workflow architecture & registry."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.graph import run_graph
from planner.extractor import KPExtractionPayload
from planner.workflows import (
    DEFAULT_REGISTRY,
    KP_WORKFLOW,
    WorkflowDefinition,
    WorkflowRegistry,
    resolve_workflow,
)


class _Msg:
    def __init__(self, text):
        self.text = text
        self.content = text
        self.tool_calls = []


class _FakeLLM:
    def __init__(self, payload=None, chat_text="RAG ok"):
        self._payload = payload or KPExtractionPayload()
        self._chat_text = chat_text

    def with_structured_output(self, _schema):
        return SimpleNamespace(invoke=lambda _m: self._payload)

    def bind_tools(self, _tools):
        return SimpleNamespace(invoke=lambda _m: _Msg(self._chat_text))

    def invoke(self, _messages):
        return _Msg(self._chat_text)


class _FakeGudang:
    chunks = [{"sumber": "D021 hlm. 1", "teks": "isi"}]
    dokumen = ["D021 - SOP"]
    config_error = None


class TestWorkflowRegistry(unittest.TestCase):
    def test_default_registry_contains_only_kp(self):
        self.assertEqual([w.workflow_id for w in DEFAULT_REGISTRY.list_all()], ["kp"])
        self.assertIs(DEFAULT_REGISTRY.get("kp"), KP_WORKFLOW)
        self.assertTrue(DEFAULT_REGISTRY.is_available("kp"))
        self.assertFalse(DEFAULT_REGISTRY.is_available("krs"))
        self.assertIsNone(DEFAULT_REGISTRY.get("unknown"))

    def test_register_and_duplicate_rejection(self):
        reg = WorkflowRegistry()
        dummy = WorkflowDefinition(
            workflow_id="demo",
            display_name="Demo",
            description="Demo workflow",
            category="test",
            activation_phrases=("demo workflow",),
            field_specs=[],
            extractor=lambda _t, _l: ({}, {}),
        )
        reg.register(dummy)
        self.assertIs(reg.get("demo"), dummy)
        with self.assertRaises(ValueError):
            reg.register(dummy)

    def test_workflow_resolution(self):
        self.assertEqual(
            resolve_workflow("Bantu saya mempersiapkan KP."),
            ("kp", "available"),
        )
        self.assertEqual(
            resolve_workflow("Saya ingin merencanakan KRS semester depan."),
            ("krs", "unavailable"),
        )
        self.assertEqual(
            resolve_workflow("Apa syarat pengajuan cuti kuliah?"),
            (None, "none"),
        )
        self.assertEqual(
            resolve_workflow("Apa syarat pendaftaran KP?"),
            (None, "none"),
        )
        self.assertEqual(
            resolve_workflow("Saya ingin lulus tepat waktu."),
            (None, "ambiguous"),
        )

    def test_unavailable_workflow_does_not_route_to_kp(self):
        res = run_graph(
            "Saya ingin merencanakan KRS semester depan.",
            gudang=_FakeGudang(),
            llm_factory=lambda _s: _FakeLLM(),
            retrieve_fn=lambda _q: [],
        )
        self.assertEqual(res["execution_mode"], "planner_gathering")
        self.assertIn("belum tersedia", res["jawaban"])
        self.assertNotIn("program_study", res["jawaban"])

    def test_ambiguous_request_asks_clarification(self):
        res = run_graph(
            "Saya ingin lulus tepat waktu.",
            gudang=_FakeGudang(),
            llm_factory=lambda _s: _FakeLLM(),
            retrieve_fn=lambda _q: [],
        )
        self.assertEqual(res["execution_mode"], "planner_gathering")
        self.assertIn("masih umum", res["jawaban"])

    def test_kp_workflow_sets_workflow_id_in_state(self):
        res = run_graph(
            "Bantu saya mempersiapkan KP.",
            gudang=_FakeGudang(),
            llm_factory=lambda _s: _FakeLLM(
                KPExtractionPayload(program_study="Teknik Informatika")
            ),
            retrieve_fn=lambda _q: [],
        )
        self.assertEqual(res["execution_mode"], "planner_gathering")
        self.assertEqual(res["planner_state"]["workflow_id"], "kp")
        self.assertEqual(
            res["planner_state"]["collected"]["program_study"],
            "Teknik Informatika",
        )


if __name__ == "__main__":
    unittest.main()
