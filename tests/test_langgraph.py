"""Mocked unit tests for the LangGraph orchestrator (no live API calls)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.graph import build_graph, run_graph
from tany.fallback import Keluaran


class _Msg:
    def __init__(self, text, tool_calls=None):
        self.text = text
        self.content = text
        self.tool_calls = tool_calls or []


class _BoundLLM:
    def __init__(self, responses, seen_messages=None):
        self._responses = responses
        self._seen = seen_messages

    def invoke(self, messages):
        if self._seen is not None:
            self._seen.append(list(messages))
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class _FakeLLM:
    def __init__(self, responses, final_text="Jawaban akhir [1]", seen_messages=None):
        self._responses = list(responses)
        self._final_text = final_text
        self._seen = seen_messages

    def bind_tools(self, _tools):
        return _BoundLLM(self._responses, self._seen)

    def with_structured_output(self, _schema):
        return SimpleNamespace(
            invoke=lambda _m: Keluaran(jawaban="Fallback [1]", nomor_sumber=[1])
        )

    def invoke(self, messages):
        if self._seen is not None:
            self._seen.append(list(messages))
        return _Msg(self._final_text)


class _FakeGudang:
    def __init__(self, docs=None):
        self.chunks = [{"sumber": "D021 hlm. 1", "teks": "isi"}]
        self.dokumen = docs or ["D021 - SOP"]
        self.config_error = None

    def baca_halaman(self, dokumen: str, halaman: int):
        if dokumen == "D021" and halaman == 1:
            return {"sumber": "D021 - SOP hlm. 1", "teks": "halaman 1"}
        return None


class TestLangGraphOrchestrator(unittest.TestCase):
    def test_graph_compiles(self):
        graph = build_graph(
            llm_factory=lambda _s: _FakeLLM([]),
            retrieve_fn=lambda _q: [],
            gudang=_FakeGudang(),
        )
        self.assertIsNotNone(graph)

    def test_normal_response_without_tools(self):
        llm = _FakeLLM([_Msg("Halo, saya asisten kemahasiswaan.")])
        res = run_graph(
            "Halo",
            gudang=_FakeGudang(),
            llm_factory=lambda _s: llm,
            retrieve_fn=lambda _q: [],
        )
        self.assertEqual(res["jawaban"], "Halo, saya asisten kemahasiswaan.")
        self.assertEqual(res["sumber"], [])
        self.assertEqual(res["alat"], [])
        self.assertEqual(res["execution_mode"], "agent")

    def test_single_tool_call_and_citation_preservation(self):
        llm = _FakeLLM(
            [
                _Msg("", [{"name": "cari_dokumen", "args": {"pertanyaan": "cuti"}, "id": "1"}]),
                _Msg("Prosedur cuti [1]."),
            ]
        )
        res = run_graph(
            "Bagaimana cuti?",
            gudang=_FakeGudang(),
            llm_factory=lambda _s: llm,
            retrieve_fn=lambda _q: [{"sumber": "D009 hlm. 1", "teks": "cuti"}],
        )
        self.assertEqual(res["jawaban"], "Prosedur cuti [1].")
        self.assertEqual(res["sumber"], ["[1] D009 hlm. 1"])
        self.assertEqual(res["alat"], ['cari_dokumen("cuti")'])
        self.assertEqual(res["execution_mode"], "agent")

    def test_multiple_sequential_tool_calls(self):
        llm = _FakeLLM(
            [
                _Msg("", [{"name": "daftar_dokumen", "args": {}, "id": "1"}]),
                _Msg("", [{"name": "baca_halaman", "args": {"dokumen": "D021", "halaman": 1}, "id": "2"}]),
                _Msg("Hasil dari [1]."),
            ]
        )
        res = run_graph(
            "Baca D021 halaman 1",
            gudang=_FakeGudang(),
            llm_factory=lambda _s: llm,
            retrieve_fn=lambda _q: [],
        )
        self.assertEqual(res["jawaban"], "Hasil dari [1].")
        self.assertEqual(res["sumber"], ["[1] D021 - SOP hlm. 1"])
        self.assertEqual(len(res["alat"]), 2)
        self.assertEqual(res["execution_mode"], "agent")

    def test_tool_failure_handled_safely(self):
        def bad_retrieve(_q):
            raise RuntimeError("secret-db-password")

        llm = _FakeLLM(
            [
                _Msg("", [{"name": "cari_dokumen", "args": {"pertanyaan": "x"}, "id": "1"}]),
                _Msg("Maaf, gagal mengambil data."),
            ]
        )
        with self.assertLogs("agent.graph.nodes", level="ERROR"):
            res = run_graph(
                "Cek x",
                gudang=_FakeGudang(),
                llm_factory=lambda _s: llm,
                retrieve_fn=bad_retrieve,
            )
        self.assertEqual(res["execution_mode"], "agent")
        self.assertNotIn("secret-db-password", res["jawaban"])

    def test_gemini_failure_routes_to_fallback(self):
        llm = _FakeLLM([RuntimeError("api down")])
        with self.assertLogs("agent.graph.nodes", level="ERROR"):
            res = run_graph(
                "Bagaimana cuti?",
                gudang=_FakeGudang(),
                llm_factory=lambda _s: llm,
                retrieve_fn=lambda _q: [{"sumber": "D009 hlm. 1", "teks": "cuti"}],
            )
        self.assertEqual(res["jawaban"], "Fallback [1]")
        self.assertEqual(res["sumber"], ["D009 hlm. 1"])
        self.assertEqual(res["execution_mode"], "fallback")

    def test_empty_model_response_routes_to_fallback(self):
        llm = _FakeLLM([_Msg("   ")])
        res = run_graph(
            "Bagaimana cuti?",
            gudang=_FakeGudang(),
            llm_factory=lambda _s: llm,
            retrieve_fn=lambda _q: [{"sumber": "D009 hlm. 1", "teks": "cuti"}],
        )
        self.assertEqual(res["jawaban"], "Fallback [1]")
        self.assertEqual(res["execution_mode"], "fallback")

    def test_max_iteration_limit_stops_loop(self):
        # Always asks for a tool call; graph must force a final answer at maks_langkah.
        responses = [
            _Msg("", [{"name": "daftar_dokumen", "args": {}, "id": str(i)}])
            for i in range(5)
        ]
        llm = _FakeLLM(responses, final_text="Ringkasan akhir.")
        res = run_graph(
            "Loop test",
            gudang=_FakeGudang(),
            llm_factory=lambda _s: llm,
            retrieve_fn=lambda _q: [],
            maks_langkah=2,
        )
        self.assertEqual(res["jawaban"], "Ringkasan akhir.")
        self.assertEqual(len(res["alat"]), 2)
        self.assertEqual(res["execution_mode"], "agent")

    def test_conversation_history_preserved(self):
        seen = []
        llm = _FakeLLM([_Msg("Lanjutan dijawab.")], seen_messages=seen)
        history = [
            {"role": "user", "content": "Pertanyaan awal"},
            {"role": "assistant", "content": "Jawaban awal\n\n**Sumber:**\n- [1] A"},
        ]
        run_graph(
            "Lalu?",
            riwayat=history,
            gudang=_FakeGudang(),
            llm_factory=lambda _s: llm,
            retrieve_fn=lambda _q: [],
        )
        contents = [m.content for m in seen[0]]
        self.assertIn("Pertanyaan awal", contents)
        self.assertIn("Jawaban awal", contents)
        self.assertIn("Lalu?", contents)


if __name__ == "__main__":
    unittest.main()
