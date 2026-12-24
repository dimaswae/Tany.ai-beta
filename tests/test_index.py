"""Tests for index integrity, manifest completeness, identity and page lookup."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tany.knowledge import Gudang, embed_slug, load_manifest
from tany.validation import validate_index

INDEX_DIR = ROOT / "index"
MANIFEST = INDEX_DIR / "manifest.json"
SLUG = "gemini-embedding-001"


class TestIndexIntegrity(unittest.TestCase):
    def test_validate_index_with_manifest_and_raw_data(self):
        report = validate_index(INDEX_DIR, MANIFEST, raw_data_dir=ROOT / "raw_data")
        self.assertTrue(report["ok"], report["errors"])
        self.assertEqual(report["stats"]["documents"], 34)
        self.assertEqual(report["stats"]["chunks"], 784)
        self.assertEqual(report["stats"]["dimension"], 3072)
        self.assertEqual(report["stats"]["manifest_entries"], 34)

    def test_validate_index_without_raw_data(self):
        report = validate_index(INDEX_DIR, MANIFEST)
        self.assertTrue(report["ok"], report["errors"])
        self.assertTrue(report["warnings"])

    def test_json_npy_alignment(self):
        json_files = sorted(INDEX_DIR.glob(f"*_{SLUG}.json"))
        self.assertEqual(len(json_files), 34)
        for fj in json_files:
            fv = fj.with_suffix(".npy")
            self.assertTrue(fv.exists(), fj.name)
            records = json.loads(fj.read_text(encoding="utf-8"))
            vectors = np.load(fv)
            self.assertEqual(vectors.shape[0], len(records), fj.name)

    def test_embedding_dimensions_and_dtype(self):
        for fv in sorted(INDEX_DIR.glob(f"*_{SLUG}.npy")):
            vectors = np.load(fv)
            self.assertEqual(vectors.ndim, 2, fv.name)
            self.assertEqual(vectors.shape[1], 3072, fv.name)
            self.assertEqual(vectors.dtype, np.float32, fv.name)
            self.assertTrue(np.isfinite(vectors).all(), fv.name)

    def test_vectors_normalized(self):
        for fv in sorted(INDEX_DIR.glob(f"*_{SLUG}.npy")):
            vectors = np.load(fv)
            norms = np.linalg.norm(vectors, axis=1)
            self.assertTrue(np.allclose(norms, 1.0, atol=1e-4), fv.name)


class TestManifest(unittest.TestCase):
    def test_manifest_completeness(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(manifest["embedding_model"], "models/gemini-embedding-001")
        self.assertEqual(manifest["index_slug"], SLUG)
        docs = manifest["documents"]
        self.assertEqual(len(docs), 34)
        index_hashes = {
            fj.name.split("_", 1)[0] for fj in INDEX_DIR.glob(f"*_{SLUG}.json")
        }
        manifest_hashes = {d["hash"] for d in docs}
        self.assertEqual(index_hashes, manifest_hashes)
        self.assertEqual(len({d["doc_id"] for d in docs}), 34)
        for entry in docs:
            for field in ("hash", "doc_id", "filename", "title", "category", "pages", "chunk_count"):
                self.assertIn(field, entry)
            self.assertNotEqual(entry["doc_id"], "UNKNOWN")
            self.assertTrue(entry["filename"].endswith(".pdf"))
            self.assertEqual(entry["title"], Path(entry["filename"]).stem)
            self.assertIn(entry["category"], {"administrasi", "akademik", "beasiswa", "kemahasiswaan"})
            records = json.loads(
                (INDEX_DIR / f"{entry['hash']}_{SLUG}.json").read_text(encoding="utf-8")
            )
            self.assertEqual(entry["chunk_count"], len(records))
            self.assertEqual(entry["pages"], sorted({r["halaman"] for r in records}))

    def test_specific_known_mapping(self):
        by_hash = load_manifest(MANIFEST)
        entry = by_hash["0ad4d0fda592"]
        self.assertEqual(entry["doc_id"], "D021")
        self.assertEqual(entry["category"], "administrasi")
        self.assertEqual(
            entry["title"],
            "D021 - SOP Pelaksanaan Seminar Kerja Praktek Studi Literatur",
        )

    def test_identity_resolution_without_raw_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_index = Path(tmp) / "index"
            tmp_index.mkdir()
            for fj in INDEX_DIR.glob(f"*_{SLUG}.json"):
                shutil.copy2(fj, tmp_index / fj.name)
                fv = fj.with_suffix(".npy")
                shutil.copy2(fv, tmp_index / fv.name)
            shutil.copy2(MANIFEST, tmp_index / "manifest.json")
            self.assertFalse(Path(tmp, "raw_data").exists())

            g = Gudang(tmp_index, tmp_index / "manifest.json")
            g.muat_dari_index(SLUG)
            self.assertIsNone(g.config_error)
            self.assertEqual(len(g.dokumen), 34)
            self.assertEqual(len(g.chunks), 784)
            for kode, entry in g.documents.items():
                self.assertNotIn("Dokumen ", entry["title"])
                self.assertNotEqual(entry["doc_id"], "UNKNOWN")
            self.assertIn("D023 - SOP Magang dan Penelitian MBKM", g.dokumen)
            self.assertTrue(
                all("Dokumen " not in c["sumber"] for c in g.chunks),
                "every chunk must resolve to a manifest title",
            )
            self.assertTrue(
                any(c["sumber"].startswith("D023 - SOP Magang dan Penelitian MBKM") for c in g.chunks)
            )

    def test_missing_manifest_marks_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_index = Path(tmp) / "index"
            tmp_index.mkdir()
            fj = INDEX_DIR / f"0ad4d0fda592_{SLUG}.json"
            fv = INDEX_DIR / f"0ad4d0fda592_{SLUG}.npy"
            shutil.copy2(fj, tmp_index / fj.name)
            shutil.copy2(fv, tmp_index / fv.name)
            g = Gudang(tmp_index, tmp_index / "manifest.json")
            g.muat_dari_index(SLUG)
            self.assertIsNone(g.config_error)
            self.assertEqual(g.documents["0ad4d0fda592"]["doc_id"], "UNKNOWN")
            self.assertEqual(g.resolve_document("D021"), None)

    def test_slug_matches_embedding_model(self):
        self.assertEqual(embed_slug("models/gemini-embedding-001"), "gemini-embedding-001")


class TestExactPageLookup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = Gudang(INDEX_DIR, MANIFEST)
        cls.g.muat_dari_index(SLUG)

    def test_exact_page_match_by_doc_id(self):
        result = self.g.baca_halaman("D021", 1)
        self.assertIsNotNone(result)
        self.assertEqual(result["doc_hash"], "0ad4d0fda592")
        self.assertEqual(result["doc_id"], "D021")
        self.assertEqual(
            result["sumber"],
            "D021 - SOP Pelaksanaan Seminar Kerja Praktek Studi Literatur hlm. 1",
        )
        records = json.loads(
            (INDEX_DIR / f"0ad4d0fda592_{SLUG}.json").read_text(encoding="utf-8")
        )
        expected = "\n".join(r["teks"] for r in records if r["halaman"] == 1)
        self.assertEqual(result["teks"], expected)

    def test_exact_page_match_by_title_and_filename_and_case(self):
        title = "D021 - SOP Pelaksanaan Seminar Kerja Praktek Studi Literatur"
        expected = self.g.baca_halaman("D021", 1)
        for ref in (
            title.lower(),
            f"{title}.pdf",
            title.upper(),
            "d021",
        ):
            got = self.g.baca_halaman(ref, 1)
            self.assertIsNotNone(got, ref)
            self.assertEqual(got["teks"], expected["teks"])

    def test_substring_does_not_match(self):
        for ref in ("SOP", "D02", "D021 - SOP", "Magang", "D", "SOP Magang"):
            self.assertIsNone(self.g.baca_halaman(ref, 1), ref)

    def test_no_merging_across_documents(self):
        result = self.g.baca_halaman("D021", 1)
        records = json.loads(
            (INDEX_DIR / f"0ad4d0fda592_{SLUG}.json").read_text(encoding="utf-8")
        )
        page_chunks = {r["teks"] for r in records if r["halaman"] == 1}
        for part in result["teks"].split("\n"):
            self.assertIn(part, page_chunks)

    def test_invalid_pages_rejected(self):
        for page in (0, -1, 999, True, 1.5, "abc", None):
            self.assertIsNone(self.g.baca_halaman("D021", page), repr(page))

    def test_page_not_in_manifest_rejected(self):
        # D021 has pages 1-3 only; page 4 is out of range.
        self.assertIsNone(self.g.baca_halaman("D021", 4))


if __name__ == "__main__":
    unittest.main()
