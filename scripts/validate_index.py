"""Offline validation for index JSON/NPY alignment, vectors, and manifest."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tany.validation import validate_index  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index-dir", default=str(ROOT / "index"))
    parser.add_argument("--manifest", default=str(ROOT / "index" / "manifest.json"))
    parser.add_argument("--expected-dim", type=int, default=3072)
    parser.add_argument("--expected-slug", default="gemini-embedding-001")
    parser.add_argument("--raw-data", default=None, help="optional raw_data PDF directory for cross-check")
    parser.add_argument("--json", action="store_true", help="print machine-readable report")
    args = parser.parse_args()

    report = validate_index(
        index_dir=args.index_dir,
        manifest_path=args.manifest,
        expected_dim=args.expected_dim,
        expected_slug=args.expected_slug,
        raw_data_dir=args.raw_data,
    )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Documents: {report['stats']['documents']}")
        print(f"Chunks:    {report['stats']['chunks']}")
        print(f"Dimension: {report['stats']['dimension']}")
        print(f"Manifest:  {report['stats']['manifest_entries']} entries")
        for warning in report["warnings"]:
            print(f"WARNING: {warning}")
        for error in report["errors"]:
            print(f"ERROR: {error}")
        print("OK" if report["ok"] else "FAILED")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
