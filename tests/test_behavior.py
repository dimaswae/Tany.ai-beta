"""Tests for citation extraction/mapping and fallback error handling (all APIs mocked)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tany.citations import (
    extract_citation_numbers,
    map_agent_sources,
    map_structured_chunks,
)
from tany.fallback import (
    Keluaran,
    buat_pertanyaan_mandiri,
    jawab_sederhana_core,
    riwayat_ke_pesan,
)


class _Msg:
    def __init__(self, text):
        self.text = text
        self.content = text


class _StructuredLLM:
    def __init__(self, result):
        self.result = result

    def with_structured_output(self, _schema):
        return self

    def invoke(self, _messages):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class _RaisingLLM:
    def invoke(self, _messages):
        raise RuntimeError("network failure")

    def with_structured_output(self, _schema):
        return self


class TestCitations(unittest.TestCase):
    def test_extract_valid_sorted_unique(self):
        teks = "Jawaban [2] dan [1][2]. Di luar [9] [0] [1]."
        self.assertEqual(extract_citation_numbers(teks, 2), [1, 2])

    def test_extract_filters_beyond_source_count(self):
        self.assertEqual(extract_citation_numbers("Lihat [1] [3]", 2), [1])
        self.assertEqual(extract_citation_numbers("Tanpa sitasi", 3), [])
        self.assertEqual(extract_citation_numbers(None, 3), [])

    def test_map_agent_sources_preserves_number_order(self):
        terpakai = [
            {"sumber": "A hlm. 1"},
            {"sumber": "B hlm. 2"},
            {"sumber": "C hlm. 3"},
        ]
        self.assertEqual(
            map_agent_sources([1, 3], terpakai),
            ["[1] A hlm. 1", "[3] C hlm. 3"],
        )

    def test_map_structured_chunks_filters_invalid(self):
        potongan = [{"sumber": "A"}, {"sumber": "B"}]
        self.assertEqual(
            map_structured_chunks([2, 1, 0, 3, True], potongan),
            [potongan[1], potongan[0]],
        )


class TestFallback(unittest.TestCase):
    def test_riwayat_strips_display_footer(self):
        riwayat = [
            {"role": "user", "content": "Tanya"},
            {"role": "assistant", "content": "Jawab\n\n**Sumber:**\n- [1] A hlm. 1"},
        ]
        pesan = riwayat_ke_pesan(riwayat)
        self.assertEqual(pesan[1].content, "Jawab")

    def test_rewrite_failure_falls_back_to_original_question(self):
        riwayat = [
            {"role": "user", "content": "Bagaimana cuti?"},
            {"role": "assistant", "content": "Cuti diajukan..."},
        ]

        def llm_factory(_suhu):
            return _RaisingLLM()

        with self.assertLogs("tany.fallback", level="WARNING"):
            mandiri = buat_pertanyaan_mandiri("Berapa lama?", riwayat, llm_factory)
        self.assertEqual(mandiri, "Berapa lama?")

    def test_core_survives_rewrite_failure_and_uses_original_query(self):
        riwayat = [
            {"role": "user", "content": "Cuti?"},
            {"role": "assistant", "content": "..."},
        ]
        calls = {"queries": [], "llm_calls": 0}

        def llm_factory(suhu):
            calls["llm_calls"] += 1
            if suhu == 0:
                return _RaisingLLM()
            return _StructuredLLM(Keluaran(jawaban="Jawaban [1]", nomor_sumber=[1]))

        def retrieve_fn(query):
            calls["queries"].append(query)
            return [{"sumber": "D009 hlm. 1", "teks": "cuti maksimal 2 semester", "skor": 0.9}]

        with self.assertLogs("tany.fallback", level="WARNING"):
            hasil = jawab_sederhana_core(
                "Berapa lama?",
                riwayat,
                llm_factory=llm_factory,
                retrieve_fn=retrieve_fn,
                prompt_sistem="SISTEM",
            )
        self.assertEqual(calls["queries"], ["Berapa lama?"])
        self.assertEqual(hasil["jawaban"], "Jawaban [1]")
        self.assertEqual(hasil["sumber"], ["D009 hlm. 1"])
        self.assertEqual(hasil["alat"], [])

    def test_structured_output_failure_falls_back_to_plain_llm(self):
        class _MixedLLM:
            def with_structured_output(self, _schema):
                return _StructuredLLM(RuntimeError("structured failed"))

            def invoke(self, _messages):
                return _Msg("Jawaban polos")

        def retrieve_fn(_query):
            return [{"sumber": "D009 hlm. 1", "teks": "isi", "skor": 0.9}]

        with self.assertLogs("tany.fallback", level="WARNING"):
            hasil = jawab_sederhana_core(
                "Pertanyaan",
                None,
                llm_factory=lambda _s: _MixedLLM(),
                retrieve_fn=retrieve_fn,
                prompt_sistem="SISTEM",
            )
        self.assertEqual(hasil["jawaban"], "Jawaban polos")
        self.assertEqual(hasil["sumber"], [])
        self.assertEqual(hasil["alat"], [])


if __name__ == "__main__":
    unittest.main()
