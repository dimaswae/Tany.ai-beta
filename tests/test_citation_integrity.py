"""Tests for citation lifecycle: history reuse, validation, dedup, renumbering."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.graph import run_graph
from tany.citations import (
    reconcile_agent_citations,
    source_identity,
)


class _Msg:
    def __init__(self, text, tool_calls=None):
        self.text = text
        self.content = text
        self.tool_calls = tool_calls or []


class _BoundLLM:
    def __init__(self, responses):
        self._responses = list(responses)

    def invoke(self, _messages):
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class _FakeLLM:
    def __init__(self, responses):
        self._responses = list(responses)

    def bind_tools(self, _tools):
        return _BoundLLM(self._responses)

    def invoke(self, _messages):
        return _Msg("Fallback")


class _FakeGudang:
    def __init__(self, pages=None):
        self.chunks = [{"sumber": "D021 hlm. 1", "teks": "isi"}]
        self.dokumen = ["D021 - SOP"]
        self.config_error = None
        self._pages = pages or {}

    def baca_halaman(self, dokumen, halaman):
        if isinstance(halaman, bool):
            return None
        try:
            page = int(halaman)
        except (TypeError, ValueError):
            return None
        ref = str(dokumen).strip().casefold()
        for (doc, p), value in self._pages.items():
            doc_cf = str(doc).strip().casefold()
            doc_id = doc_cf.split(" - ", 1)[0]
            if p == page and ref in {doc_cf, doc_id}:
                return value
        return None


def _page(doc_id: str, title: str, page: int):
    return {
        "sumber": f"{title} hlm. {page}",
        "teks": f"isi {doc_id} halaman {page}",
        "doc_id": doc_id,
        "halaman": page,
    }


def _chunk(doc_id: str, title: str, page: int):
    return {
        "sumber": f"{title} hlm. {page}",
        "teks": f"potongan {doc_id} halaman {page}",
        "doc_id": doc_id,
        "halaman": page,
        "skor": 0.9,
    }


D009 = "D009 - SOP Pengajuan Cuti Kuliah"
D033 = "D033 - Pedoman Akademik 2025"
D034 = "D034 - SK Standar Pelayanan Tahun 2026"
D021 = "D021 - SOP Pelaksanaan Seminar Kerja Praktek Studi Literatur"


class TestCitationIntegrity(unittest.TestCase):
    def _run(self, responses, retrieve_fn=None, riwayat=None, pages=None):
        return run_graph(
            "Pertanyaan uji",
            riwayat=riwayat,
            gudang=_FakeGudang(pages),
            llm_factory=lambda _s: _FakeLLM(responses),
            retrieve_fn=retrieve_fn or (lambda _q: []),
        )

    def _tool_call(self, query="cuti"):
        return _Msg(
            "",
            [{"name": "cari_dokumen", "args": {"pertanyaan": query}, "id": "1"}],
        )

    def test_1_normal_answer_with_citations(self):
        res = self._run(
            [self._tool_call(), _Msg("Prosedur cuti [1].")],
            retrieve_fn=lambda _q: [_chunk("D009", D009, 2)],
        )
        self.assertEqual(res["jawaban"], "Prosedur cuti [1].")
        self.assertEqual(res["sumber"], [f"[1] {D009} hlm. 2"])
        self.assertEqual(res["execution_mode"], "agent")

    def test_2_history_only_follow_up_reuses_previous_citation(self):
        riwayat = [
            {"role": "user", "content": "Bagaimana prosedur cuti kuliah?"},
            {
                "role": "assistant",
                "content": f"Prosedur cuti dijelaskan [1].\n\n**Sumber:**\n- [1] {D009} hlm. 2",
            },
        ]
        res = self._run(
            [_Msg("Maksimal dua semester [1].")],
            riwayat=riwayat,
            pages={(D009, 2): _page("D009", D009, 2)},
        )
        self.assertEqual(res["jawaban"], "Maksimal dua semester [1].")
        self.assertEqual(res["sumber"], [f"[1] {D009} hlm. 2"])
        self.assertEqual(res["execution_mode"], "agent")

    def test_3_follow_up_with_no_historical_sources_drops_marker(self):
        riwayat = [
            {"role": "user", "content": "Halo"},
            {"role": "assistant", "content": "Halo juga."},
        ]
        res = self._run([_Msg("Jawaban [1].")], riwayat=riwayat)
        self.assertNotIn("[1]", res["jawaban"])
        self.assertEqual(res["sumber"], [])
        self.assertEqual(res["alat"], [])

    def test_4_missing_or_invalid_historical_source_metadata(self):
        riwayat_no_footer = [
            {"role": "user", "content": "Cuti?"},
            {"role": "assistant", "content": "Cuti diatur [1]."},
        ]
        res = self._run([_Msg("Lanjut [1].")], riwayat=riwayat_no_footer)
        self.assertNotIn("[1]", res["jawaban"])
        self.assertEqual(res["sumber"], [])

        riwayat_invalid = [
            {"role": "user", "content": "Cuti?"},
            {
                "role": "assistant",
                "content": f"Cuti diatur [1].\n\n**Sumber:**\n- [1] {D009} hlm. 99",
            },
        ]
        res2 = self._run(
            [_Msg("Lanjut [1].")],
            riwayat=riwayat_invalid,
            pages={(D009, 2): _page("D009", D009, 2)},
        )
        self.assertNotIn("[1]", res2["jawaban"])
        self.assertEqual(res2["sumber"], [])

    def test_5_duplicate_document_and_page_consolidated(self):
        res = self._run(
            [self._tool_call(), _Msg("Isi [1][2].")],
            retrieve_fn=lambda _q: [
                _chunk("D009", D009, 2),
                _chunk("D009", D009, 2),
            ],
        )
        self.assertEqual(res["jawaban"], "Isi [1][1].")
        self.assertEqual(res["sumber"], [f"[1] {D009} hlm. 2"])

    def test_6_same_document_different_pages_remain_distinct(self):
        res = self._run(
            [self._tool_call(), _Msg("A [1] B [2].")],
            retrieve_fn=lambda _q: [
                _chunk("D009", D009, 2),
                _chunk("D009", D009, 3),
            ],
        )
        self.assertEqual(res["jawaban"], "A [1] B [2].")
        self.assertEqual(
            res["sumber"],
            [f"[1] {D009} hlm. 2", f"[2] {D009} hlm. 3"],
        )

    def test_7_multiple_docs_duplicate_and_unique_pages(self):
        res = self._run(
            [self._tool_call(), _Msg("A [1][2][3][4][5].")],
            retrieve_fn=lambda _q: [
                _chunk("D009", D009, 2),
                _chunk("D034", D034, 12),
                _chunk("D009", D009, 2),
                _chunk("D033", D033, 43),
                _chunk("D033", D033, 43),
            ],
        )
        self.assertEqual(res["jawaban"], "A [1][2][1][3][3].")
        self.assertEqual(
            res["sumber"],
            [
                f"[1] {D009} hlm. 2",
                f"[2] {D034} hlm. 12",
                f"[3] {D033} hlm. 43",
            ],
        )

    def test_8_citation_renumbering_by_first_appearance(self):
        res = self._run(
            [self._tool_call(), _Msg("Pakai [3] lalu [1].")],
            retrieve_fn=lambda _q: [
                _chunk("D009", D009, 2),
                _chunk("D034", D034, 12),
                _chunk("D033", D033, 43),
            ],
        )
        self.assertEqual(res["jawaban"], "Pakai [1] lalu [2].")
        self.assertEqual(
            res["sumber"],
            [f"[1] {D033} hlm. 43", f"[2] {D009} hlm. 2"],
        )

    def test_9_malformed_and_unknown_markers_handled_safely(self):
        res = self._run(
            [self._tool_call(), _Msg("A [0] B [99] C [abc] D [-1] E [1].")],
            retrieve_fn=lambda _q: [_chunk("D009", D009, 2)],
        )
        self.assertNotIn("[0]", res["jawaban"])
        self.assertNotIn("[99]", res["jawaban"])
        self.assertNotIn("[-1]", res["jawaban"])
        self.assertIn("[abc]", res["jawaban"])
        self.assertIn("[1]", res["jawaban"])
        self.assertEqual(res["sumber"], [f"[1] {D009} hlm. 2"])

    def test_10_empty_source_list_removes_all_markers(self):
        res = self._run([_Msg("Tanpa sumber [1].")])
        self.assertEqual(res["jawaban"], "Tanpa sumber.")
        self.assertEqual(res["sumber"], [])

    def test_11_multi_turn_citation_continuity_with_structured_metadata(self):
        riwayat = [
            {"role": "user", "content": "Bagaimana prosedur cuti?"},
            {
                "role": "assistant",
                "content": "Prosedur cuti [1].",
                "sumber": [f"[1] {D009} hlm. 2"],
            },
            {"role": "user", "content": "Berapa lama maksimal?"},
            {
                "role": "assistant",
                "content": "Maksimal dua semester [1].",
                "sumber": [f"[1] {D009} hlm. 2"],
            },
        ]
        res = self._run(
            [_Msg("Dua semester [1].")],
            riwayat=riwayat,
            pages={(D009, 2): _page("D009", D009, 2)},
        )
        self.assertEqual(res["jawaban"], "Dua semester [1].")
        self.assertEqual(res["sumber"], [f"[1] {D009} hlm. 2"])


class TestCitationHelpers(unittest.TestCase):
    def test_source_identity_uses_doc_id_and_page_when_available(self):
        self.assertEqual(
            source_identity({"doc_id": "D009", "halaman": "2", "sumber": "X hlm. 2"}),
            source_identity({"sumber": f"{D009} hlm. 2"}),
        )
        self.assertNotEqual(
            source_identity({"doc_id": "D009", "halaman": 2}),
            source_identity({"doc_id": "D009", "halaman": 3}),
        )
        self.assertNotEqual(
            source_identity({"doc_id": "D009", "halaman": 2}),
            source_identity({"doc_id": "D033", "halaman": 2}),
        )

    def test_provenance_distinguishes_current_and_history_turn(self):
        teks, sumber, provenance = reconcile_agent_citations(
            "A [1] B [2].",
            [{"sumber": "D009 hlm. 1", "doc_id": "D009", "halaman": 1}],
            riwayat=[
                {
                    "role": "assistant",
                    "content": (
                        f"Lama [1] [2].\n\n**Sumber:**\n"
                        f"- [1] {D009} hlm. 2\n- [2] {D021} hlm. 1"
                    ),
                }
            ],
            gudang=_FakeGudang(
                {
                    (D009, 2): _page("D009", D009, 2),
                    (D021, 1): _page("D021", D021, 1),
                }
            ),
        )
        self.assertEqual(teks, "A [1] B [2].")
        self.assertEqual(sumber, ["[1] D009 hlm. 1", f"[2] {D021} hlm. 1"])
        self.assertEqual(provenance[0]["origin"], "current")
        self.assertEqual(provenance[1]["origin"], "history_turn_0")

    def test_history_sources_are_not_blindly_copied(self):
        teks, sumber, provenance = reconcile_agent_citations(
            "Hanya memakai [2].",
            [],
            riwayat=[
                {
                    "role": "assistant",
                    "content": (
                        f"A [1] B [2].\n\n**Sumber:**\n"
                        f"- [1] {D009} hlm. 2\n- [2] {D033} hlm. 43"
                    ),
                }
            ],
            gudang=_FakeGudang(
                {
                    (D009, 2): _page("D009", D009, 2),
                    (D033, 43): _page("D033", D033, 43),
                }
            ),
        )
        self.assertEqual(teks, "Hanya memakai [1].")
        self.assertEqual(sumber, [f"[1] {D033} hlm. 43"])
        self.assertEqual(len(provenance), 1)


if __name__ == "__main__":
    unittest.main()
