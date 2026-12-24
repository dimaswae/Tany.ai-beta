"""Verify app.py imports cleanly and index configuration mismatch is handled."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestAppBaseline(unittest.TestCase):
    def test_app_imports_headless_with_dummy_key(self):
        env = dict(os.environ)
        env["GEMINI_API_KEY"] = "dummy-test-key"
        code = (
            "import warnings; warnings.filterwarnings('ignore');"
            "import app;"
            "assert app.GUDANG.config_error is None;"
            "assert len(app.GUDANG.chunks) == 784;"
            "assert len(app.GUDANG.dokumen) == 34;"
            "names = [t.name for t in app.buat_alat(app.Sesi())];"
            "assert names == ['cari_dokumen', 'daftar_dokumen', 'baca_halaman'], names;"
            "assert app.jawab_sederhana.__name__ == 'jawab_sederhana';"
            "print('IMPORT_OK')"
        )
        proc = subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-1000:])
        self.assertIn("IMPORT_OK", proc.stdout)

    def test_embed_slug_mismatch_sets_config_error(self):
        from tany.knowledge import Gudang

        g = Gudang(ROOT / "index", ROOT / "index" / "manifest.json")
        g.muat_dari_index("model-yang-tidak-ada")
        self.assertIsNotNone(g.config_error)
        self.assertEqual(g.chunks, [])


if __name__ == "__main__":
    unittest.main()
