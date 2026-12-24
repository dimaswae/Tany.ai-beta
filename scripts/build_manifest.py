"""Build index/manifest.json from existing PDFs and index files. Never touches .npy/.json pairs."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SLUG = "gemini-embedding-001"
EMBED_MODEL = "models/gemini-embedding-001"


def build_manifest(raw_data: Path, index_dir: Path) -> dict:
    by_hash: dict[str, dict] = {}
    for pdf in sorted(raw_data.rglob("*.pdf")):
        h = hashlib.sha1(pdf.read_bytes()).hexdigest()[:12]
        rel_parts = pdf.relative_to(raw_data).parts
        category = rel_parts[0] if len(rel_parts) > 1 else "UNKNOWN"
        match = re.match(r"^(D\d+)\b", pdf.stem)
        by_hash[h] = {
            "hash": h,
            "doc_id": match.group(1) if match else "UNKNOWN",
            "filename": pdf.name,
            "title": pdf.stem,
            "category": category,
            "source_path": str(pdf.relative_to(raw_data)).replace("\\", "/"),
        }

    documents = []
    unknown = []
    for fj in sorted(index_dir.glob(f"*_{SLUG}.json")):
        h = fj.name.split("_", 1)[0]
        records = json.loads(fj.read_text(encoding="utf-8"))
        pages = sorted({int(m["halaman"]) for m in records})
        info = by_hash.get(h)
        if info is None:
            unknown.append(h)
            entry = {
                "hash": h,
                "doc_id": "UNKNOWN",
                "filename": "UNKNOWN",
                "title": "UNKNOWN",
                "category": "UNKNOWN",
                "pages": pages,
                "chunk_count": len(records),
                "unknown_fields": ["doc_id", "filename", "title", "category"],
            }
        else:
            entry = {
                **info,
                "pages": pages,
                "chunk_count": len(records),
                "unknown_fields": [],
            }
        documents.append(entry)

    documents.sort(key=lambda e: (e["doc_id"] == "UNKNOWN", e["doc_id"], e["hash"]))
    return {
        "schema_version": 1,
        "embedding_model": EMBED_MODEL,
        "index_slug": SLUG,
        "dimension": 3072,
        "source": "SHA-1 (first 12 hex) of raw_data PDF bytes matched to existing index files",
        "documents": documents,
        "unknown_hashes": unknown,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-data", default=str(ROOT / "raw_data"))
    parser.add_argument("--index-dir", default=str(ROOT / "index"))
    parser.add_argument("--output", default=str(ROOT / "index" / "manifest.json"))
    parser.add_argument("--check", action="store_true", help="verify output matches existing manifest")
    args = parser.parse_args()

    manifest = build_manifest(Path(args.raw_data), Path(args.index_dir))
    text = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    output = Path(args.output)
    if args.check:
        if not output.exists() or output.read_text(encoding="utf-8") != text:
            print("Manifest is out of date.", file=sys.stderr)
            return 1
        print(f"Manifest up to date ({len(manifest['documents'])} documents).")
        return 0
    output.write_text(text, encoding="utf-8")
    print(f"Wrote {output} ({len(manifest['documents'])} documents).")
    if manifest["unknown_hashes"]:
        print(f"Unknown hashes: {manifest['unknown_hashes']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
