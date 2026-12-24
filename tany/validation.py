"""Offline validation for the existing knowledge index and document manifest."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

EXPECTED_DIM = 3072
EXPECTED_SLUG = "gemini-embedding-001"
REQUIRED_MANIFEST_FIELDS = (
    "hash",
    "doc_id",
    "filename",
    "title",
    "category",
    "pages",
    "chunk_count",
)


def validate_index(
    index_dir: str | Path = "index",
    manifest_path: str | Path = "index/manifest.json",
    expected_dim: int = EXPECTED_DIM,
    expected_slug: str = EXPECTED_SLUG,
    raw_data_dir: str | Path | None = None,
) -> dict:
    index_dir = Path(index_dir)
    manifest_path = Path(manifest_path)
    errors: list[str] = []
    warnings: list[str] = []
    stats: dict = {
        "documents": 0,
        "chunks": 0,
        "dimension": None,
        "manifest_entries": 0,
    }

    if not index_dir.exists():
        return {"ok": False, "errors": [f"index dir not found: {index_dir}"], "warnings": [], "stats": stats}

    json_files = sorted(index_dir.glob(f"*_{expected_slug}.json"))
    npy_files = sorted(index_dir.glob(f"*_{expected_slug}.npy"))
    json_stems = {f.stem for f in json_files}
    npy_stems = {f.stem for f in npy_files}
    if not json_files:
        errors.append(f"no index JSON files found for slug '{expected_slug}'")
    for stem in sorted(json_stems - npy_stems):
        errors.append(f"missing NPY for {stem}.json")
    for stem in sorted(npy_stems - json_stems):
        errors.append(f"missing JSON for {stem}.npy")

    dims: set[int] = set()
    hashes: set[str] = set()
    json_pages: dict[str, list[int]] = {}
    json_counts: dict[str, int] = {}

    for fj in json_files:
        fv = fj.with_suffix(".npy")
        kode = fj.name.split("_", 1)[0]
        hashes.add(kode)
        try:
            data = json.loads(fj.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{fj.name}: invalid JSON ({exc})")
            continue
        if not isinstance(data, list) or not data:
            errors.append(f"{fj.name}: expected non-empty list")
            continue
        for i, item in enumerate(data):
            if not isinstance(item, dict) or "halaman" not in item or "teks" not in item:
                errors.append(f"{fj.name}[{i}]: expected keys 'halaman' and 'teks'")
                break
            if not isinstance(item["halaman"], int) or isinstance(item["halaman"], bool):
                errors.append(f"{fj.name}[{i}]: 'halaman' must be int")
                break
            if not isinstance(item["teks"], str):
                errors.append(f"{fj.name}[{i}]: 'teks' must be str")
                break
        json_counts[kode] = len(data)
        json_pages[kode] = sorted({int(m["halaman"]) for m in data})
        stats["chunks"] += len(data)
        stats["documents"] += 1

        if not fv.exists():
            continue
        try:
            vek = np.load(fv)
        except Exception as exc:
            errors.append(f"{fv.name}: unreadable ({exc})")
            continue
        if vek.ndim != 2:
            errors.append(f"{fv.name}: expected 2D array, got {vek.ndim}D")
            continue
        dims.add(int(vek.shape[1]))
        if vek.shape[1] != expected_dim:
            errors.append(f"{fv.name}: dimension {vek.shape[1]} != {expected_dim}")
        if vek.shape[0] != len(data):
            errors.append(f"{fv.name}: rows {vek.shape[0]} != JSON records {len(data)}")
        if vek.dtype != np.float32:
            errors.append(f"{fv.name}: dtype {vek.dtype} != float32")
        if not np.isfinite(vek).all():
            errors.append(f"{fv.name}: contains NaN/Inf")
        norms = np.linalg.norm(vek, axis=1)
        if len(norms) and not np.allclose(norms, 1.0, atol=1e-4, rtol=1e-4):
            errors.append(
                f"{fv.name}: vectors not normalized (min={norms.min():.6f}, max={norms.max():.6f})"
            )

    stats["dimension"] = next(iter(dims)) if len(dims) == 1 else sorted(dims)

    if not manifest_path.exists():
        errors.append(f"manifest not found: {manifest_path}")
        manifest_docs = []
    else:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{manifest_path}: invalid JSON ({exc})")
            manifest = {}
        manifest_docs = manifest.get("documents", []) if isinstance(manifest, dict) else []
        if not isinstance(manifest_docs, list):
            errors.append("manifest: 'documents' must be a list")
            manifest_docs = []
        stats["manifest_entries"] = len(manifest_docs)

    seen: set[str] = set()
    doc_ids: list[str] = []
    for idx, entry in enumerate(manifest_docs):
        label = f"manifest[{idx}]"
        if not isinstance(entry, dict):
            errors.append(f"{label}: expected object")
            continue
        for field in REQUIRED_MANIFEST_FIELDS:
            if field not in entry:
                errors.append(f"{label}: missing field '{field}'")
        h = entry.get("hash")
        if not isinstance(h, str) or not h:
            errors.append(f"{label}: invalid hash")
            continue
        if h in seen:
            errors.append(f"{label}: duplicate hash {h}")
        seen.add(h)
        if h not in hashes:
            errors.append(f"{label}: hash {h} has no matching index files")
            continue
        for field in ("doc_id", "filename", "title", "category"):
            value = entry.get(field)
            if not isinstance(value, str) or not value.strip():
                errors.append(f"{label}: '{field}' must be a non-empty string (use 'UNKNOWN' if unverifiable)")
        if entry.get("doc_id") != "UNKNOWN":
            doc_ids.append(str(entry.get("doc_id")))
        pages = entry.get("pages")
        if not isinstance(pages, list) or any(
            isinstance(p, bool) or not isinstance(p, int) or p < 1 for p in pages
        ):
            errors.append(f"{label}: 'pages' must be a list of positive ints")
        else:
            if pages != sorted(set(pages)):
                errors.append(f"{label}: 'pages' must be sorted unique")
            if h in json_pages and pages != json_pages[h]:
                errors.append(f"{label}: pages do not match JSON for {h}")
        if h in json_counts and entry.get("chunk_count") != json_counts[h]:
            errors.append(
                f"{label}: chunk_count {entry.get('chunk_count')} != JSON count {json_counts[h]}"
            )

    if len(doc_ids) != len(set(doc_ids)):
        errors.append("manifest: duplicate verified doc_id values")
    for h in sorted(hashes - seen):
        errors.append(f"manifest missing entry for index hash {h}")

    if raw_data_dir is not None and Path(raw_data_dir).exists():
        import hashlib

        raw_hashes: dict[str, Path] = {}
        for pdf in sorted(Path(raw_data_dir).rglob("*.pdf")):
            raw_hashes[hashlib.sha1(pdf.read_bytes()).hexdigest()[:12]] = pdf
        for entry in manifest_docs:
            if not isinstance(entry, dict):
                continue
            h = entry.get("hash")
            pdf = raw_hashes.get(h)
            if pdf is None:
                errors.append(f"raw_data: no PDF for manifest hash {h}")
            elif entry.get("filename") != pdf.name:
                errors.append(
                    f"raw_data: hash {h} filename '{entry.get('filename')}' != '{pdf.name}'"
                )
    else:
        warnings.append("raw_data not present; manifest verified against index only")

    return {"ok": not errors, "errors": errors, "warnings": warnings, "stats": stats}
