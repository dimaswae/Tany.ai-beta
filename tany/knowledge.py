"""Index loading, manifest-based document identity, and exact page lookup."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import numpy as np

from tany.logging_utils import get_logger

DEFAULT_INDEX_DIR = Path("index")
DEFAULT_MANIFEST_PATH = Path("index/manifest.json")

log = get_logger(__name__)


class IndexConfigurationError(RuntimeError):
    """Raised when the configured embedding model does not match available index files."""


def embed_slug(embed_model: str) -> str:
    return embed_model.replace("models/", "").replace("/", "_")


def load_manifest(path: str | Path = DEFAULT_MANIFEST_PATH) -> dict[str, dict]:
    path = Path(path)
    if not path.exists():
        log.warning("manifest_missing", extra={"event": "manifest_missing"})
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        log.exception("manifest_unreadable", extra={"event": "manifest_unreadable"})
        return {}
    docs = data.get("documents", []) if isinstance(data, dict) else []
    result: dict[str, dict] = {}
    for entry in docs:
        if isinstance(entry, dict) and entry.get("hash"):
            result[str(entry["hash"])] = entry
    return result


class Gudang:
    def __init__(
        self,
        index_dir: str | Path = DEFAULT_INDEX_DIR,
        manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    ):
        self.index_dir = Path(index_dir)
        self.manifest_path = Path(manifest_path)
        self.chunks: list[dict] = []
        self.vektor: np.ndarray | None = None
        self.dokumen: dict[str, int] = {}
        self.documents: dict[str, dict] = {}
        self.config_error: str | None = None

    def muat_dari_index(self, embed_slug_value: str | None = None) -> None:
        slug = embed_slug_value or "gemini-embedding-001"
        if not self.index_dir.exists():
            self.config_error = f"Direktori indeks tidak ditemukan: {self.index_dir}"
            log.error("index_dir_missing", extra={"event": "index_dir_missing"})
            return

        manifest = load_manifest(self.manifest_path)
        files = sorted(self.index_dir.glob(f"*_{slug}.json"))
        if not files:
            self.config_error = f"Tidak ada berkas indeks untuk model embedding slug '{slug}'"
            log.error(
                "index_embedding_mismatch",
                extra={"event": "index_embedding_mismatch", "doc_hash": slug},
            )
            return

        for fj in files:
            fv = fj.with_suffix(".npy")
            kode = fj.name.split("_", 1)[0]
            if not fv.exists():
                log.error(
                    "index_pair_missing",
                    extra={"event": "index_pair_missing", "doc_hash": kode},
                )
                self.config_error = f"Pasangan .npy tidak ditemukan untuk indeks {fj.name}"
                continue
            try:
                mentah = json.loads(fj.read_text(encoding="utf-8"))
                vek = np.load(fv)
            except Exception:
                log.exception(
                    "index_file_unreadable",
                    extra={"event": "index_file_unreadable", "doc_hash": kode},
                )
                self.config_error = f"Berkas indeks tidak dapat dibaca: {fj.name}"
                continue
            if not isinstance(mentah, list) or vek.ndim != 2 or vek.shape[0] != len(mentah):
                log.error(
                    "index_alignment_mismatch",
                    extra={
                        "event": "index_alignment_mismatch",
                        "doc_hash": kode,
                        "doc_id": str(vek.shape),
                    },
                )
                self.config_error = f"JSON/NPY tidak sejajar untuk indeks {kode}"
                continue

            entry = manifest.get(kode)
            if entry is None:
                log.warning(
                    "manifest_entry_missing",
                    extra={"event": "manifest_entry_missing", "doc_hash": kode},
                )
                entry = {
                    "hash": kode,
                    "doc_id": "UNKNOWN",
                    "filename": "UNKNOWN",
                    "title": f"Dokumen {kode[:6]}",
                    "category": "UNKNOWN",
                    "pages": [],
                }
            title = str(entry.get("title") or f"Dokumen {kode[:6]}")
            entry = {**entry, "hash": kode, "title": title}
            self.documents[kode] = entry

            for m in mentah:
                page = m["halaman"]
                self.chunks.append(
                    {
                        "sumber": f"{title} hlm. {page}",
                        "teks": m["teks"],
                        "doc_hash": kode,
                        "doc_id": str(entry.get("doc_id", "UNKNOWN")),
                        "halaman": page,
                    }
                )
            self.vektor = vek if self.vektor is None else np.vstack([self.vektor, vek])
            self.dokumen[title] = len(mentah)

        if not self.chunks and not self.config_error:
            self.config_error = "Indeks pengetahuan kosong."
            log.error("index_empty", extra={"event": "index_empty"})

    def resolve_document(self, ref: str) -> dict | None:
        """Resolve a doc reference by exact ID, filename, or title (case-insensitive)."""
        if not isinstance(ref, str):
            return None
        key = " ".join(ref.strip().split()).casefold()
        if not key:
            return None
        matches: dict[str, dict] = {}
        for kode, entry in self.documents.items():
            doc_id = str(entry.get("doc_id", "")).strip().casefold()
            filename = str(entry.get("filename", "")).strip().casefold()
            title = str(entry.get("title", "")).strip().casefold()
            stem = filename[:-4] if filename.endswith(".pdf") else filename
            if key in {doc_id, filename, title, stem}:
                matches[kode] = entry
        if len(matches) == 1:
            return next(iter(matches.values()))
        if len(matches) > 1:
            log.warning(
                "ambiguous_document_reference",
                extra={"event": "ambiguous_document_reference"},
            )
        return None

    def baca_halaman(self, dokumen: str, halaman) -> dict | None:
        """Return full text of one page from exactly one document, or None."""
        entry = self.resolve_document(dokumen)
        if entry is None:
            return None
        if isinstance(halaman, bool):
            return None
        try:
            page = int(halaman)
        except (TypeError, ValueError):
            return None
        if isinstance(halaman, float) and not halaman.is_integer():
            return None
        if page < 1:
            return None
        pages = entry.get("pages")
        if pages and page not in {int(p) for p in pages}:
            return None
        kode = entry.get("hash")
        cocok = [
            c
            for c in self.chunks
            if c.get("doc_hash") == kode and c.get("halaman") == page
        ]
        if not cocok:
            return None
        return {
            "sumber": f"{entry.get('title')} hlm. {page}",
            "teks": "\n".join(c["teks"] for c in cocok),
            "doc_hash": kode,
            "doc_id": str(entry.get("doc_id", "UNKNOWN")),
            "halaman": page,
        }

    def ringkasan(self) -> str:
        return f"{len(self.dokumen)} dokumen · {len(self.chunks)} potongan"
