"""Regression tests for Milestone 2 modularization boundaries (all APIs mocked)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import agent
import planner
import ui
from agent.config import DEFAULT_EMBED_MODEL, MAKS_LANGKAH, MODEL
from agent.runner import jawab
from agent.tools import Sesi, buat_alat
from tany.fallback import Keluaran
from tany.knowledge import Gudang


class _FakeAIMessage:
    def __init__(self, text: str, tool_calls=None):
        self.text = text
        self.content = text
        self.tool_calls = tool_calls or []


class _FakeBoundModel:
    def __init__(self, responses):
        self._responses = list(responses)

    def invoke(self, _messages):
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class _FakeAgentLLM:
    def __init__(self, responses):
        self._responses = list(responses)

    def bind_tools(self, _tools):
        return _FakeBoundModel(self._responses)

    def invoke(self, _messages):
        return _FakeAIMessage("Jawaban akhir [1]")


class _FakeFallbackLLM:
    def with_structured_output(self, _schema):
        return self

    def invoke(self, _messages):
        return Keluaran(jawaban="Fallback jawaban [1]", nomor_sumber=[1])


class _FakeGudang:
    def __init__(self, chunks=None, dokumen=None):
        self.chunks = chunks if chunks is not None else []
        self.dokumen = dokumen if dokumen is not None else []
        self.config_error = None

    def baca_halaman(self, dokumen: str, halaman: int):
        if dokumen == "D021" and halaman == 1:
            return {
                "sumber": "D021 - SOP hlm. 1",
                "teks": "Isi halaman satu",
            }
        return None


class TestModularization(unittest.TestCase):
    def test_packages_and_config_preserved(self):
        self.assertEqual(MODEL, "gemini-3.1-flash-lite")
        self.assertEqual(MAKS_LANGKAH, 4)
        self.assertEqual(DEFAULT_EMBED_MODEL, "models/gemini-embedding-001")
        self.assertTrue(callable(ui.render_app))
        self.assertTrue(callable(agent.jawab))
        self.assertIsNotNone(planner.__doc__)

    def test_tools_available_with_expected_names(self):
        sesi = Sesi()
        gudang = _FakeGudang(dokumen=["D021 - SOP"])
        tools = buat_alat(sesi, lambda _q: [], gudang)
        self.assertEqual(
            [t.name for t in tools],
            ["cari_dokumen", "daftar_dokumen", "baca_halaman"],
        )
        self.assertIn("D021 - SOP", tools[1].invoke({}))
        self.assertIn("Isi halaman satu", tools[2].invoke({"dokumen": "D021", "halaman": 1}))

    def test_agent_execution_and_citations_mocked(self):
        gudang = _FakeGudang(
            chunks=[{"sumber": "D021 hlm. 1", "teks": "syarat KP"}],
            dokumen=["D021 - SOP"],
        )

        def retrieve_fn(_q):
            return [{"sumber": "D021 hlm. 1", "teks": "syarat KP", "skor": 0.9}]

        llm_responses = [
            _FakeAIMessage(
                "",
                tool_calls=[
                    {
                        "name": "cari_dokumen",
                        "args": {"pertanyaan": "syarat KP"},
                        "id": "call-1",
                    }
                ],
            ),
            _FakeAIMessage("Syarat KP ada di dokumen [1]."),
        ]
        fake_llm = _FakeAgentLLM(llm_responses)

        hasil = jawab(
            "Apa syarat KP?",
            [],
            gudang=gudang,
            llm_factory=lambda _suhu: fake_llm,
            retrieve_fn=retrieve_fn,
        )
        self.assertEqual(hasil["jawaban"], "Syarat KP ada di dokumen [1].")
        self.assertEqual(hasil["sumber"], ["[1] D021 hlm. 1"])
        self.assertEqual(hasil["alat"], ['cari_dokumen("syarat KP")'])

    def test_fallback_path_invoked_on_agent_failure(self):
        gudang = _FakeGudang(chunks=[{"sumber": "D009 hlm. 1", "teks": "cuti"}])

        def retrieve_fn(_q):
            return [{"sumber": "D009 hlm. 1", "teks": "cuti", "skor": 0.9}]

        def llm_factory(_suhu):
            return SimpleNamespace(
                bind_tools=lambda _t: _FakeBoundModel([RuntimeError("agent down")]),
                with_structured_output=lambda _s: _FakeFallbackLLM(),
                invoke=lambda _m: Keluaran(jawaban="Fallback jawaban [1]", nomor_sumber=[1]),
            )

        with self.assertLogs("agent.graph.nodes", level="ERROR"):
            hasil = jawab(
                "Bagaimana cuti?",
                [],
                gudang=gudang,
                llm_factory=llm_factory,
                retrieve_fn=retrieve_fn,
            )
        self.assertEqual(hasil["jawaban"], "Fallback jawaban [1]")
        self.assertEqual(hasil["sumber"], ["D009 hlm. 1"])
        self.assertEqual(hasil["alat"], [])

    def test_empty_index_returns_safe_message(self):
        gudang = _FakeGudang(chunks=[])
        hasil = jawab(
            "Halo",
            [],
            gudang=gudang,
            llm_factory=lambda _s: None,
            retrieve_fn=lambda _q: [],
        )
        self.assertEqual(hasil["jawaban"], "Indeks pengetahuan (`index/`) belum tersedia.")
        self.assertEqual(hasil["sumber"], [])
        self.assertEqual(hasil["alat"], [])


if __name__ == "__main__":
    unittest.main()
