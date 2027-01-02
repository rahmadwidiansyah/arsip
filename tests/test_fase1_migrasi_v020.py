"""Uji migrasi dari database yang benar-benar dibuat oleh aplikasi tag v0.2.0.

Fixture ``tests/fixtures/v0.2.0-ocr_arsip.db`` dihasilkan dengan menjalankan
``core.db.init_db()`` dari ``git archive v0.2.0`` lalu mengisi data rekaan:
satu job, satu ``sekre_bundles`` beserta item, pengaturan Telegram, dan
pengaturan aplikasi. Uji ini menjalankan ``init_db()`` kode terbaru pada salinan
fixture di subprocess terisolasi, lalu memeriksa data dan skema hasil migrasi.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "v0.2.0-ocr_arsip.db"
LEGACY_JOB_NAME = "Uji migrasi v0.2.0"
LEGACY_BUNDLE_URL = "https://drive.google.com/file/d/dummy/view"


class MigrasiV020Tests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        # platformdirs di Linux: $XDG_DATA_HOME/ocr-arsip/data/ocr_arsip.db
        self.db_path = self.tmp / "xdg" / "ocr-arsip" / "data" / "ocr_arsip.db"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(FIXTURE, self.db_path)

    def _run_init_db(self) -> subprocess.CompletedProcess[str]:
        env = {
            k: v
            for k, v in os.environ.items()
            if k
            not in {
                "DATABASE_URL",
                "OCR_ARSIP_USE_PLATFORMDIRS",
                "OCR_ARSIP_DISABLE_KEYRING",
                "XDG_DATA_HOME",
                "XDG_CONFIG_HOME",
                "XDG_CACHE_HOME",
            }
        }
        env.update(
            {
                "DATABASE_URL": f"sqlite:///{self.db_path}",
                "OCR_ARSIP_USE_PLATFORMDIRS": "1",
                "OCR_ARSIP_DISABLE_KEYRING": "1",
                "OCR_ARSIP_DESKTOP": "1",
                "XDG_DATA_HOME": str(self.tmp / "xdg"),
                "XDG_CONFIG_HOME": str(self.tmp / "config"),
                "XDG_CACHE_HOME": str(self.tmp / "cache"),
                "QT_QPA_PLATFORM": "offscreen",
            }
        )
        return subprocess.run(
            [sys.executable, "-c", "from core.db import init_db; init_db()"],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )

    def test_fixture_berasal_dari_skema_lama(self) -> None:
        self.assertTrue(FIXTURE.exists(), "fixture v0.2.0 hilang")
        con = sqlite3.connect(FIXTURE)
        self.addCleanup(con.close)
        version = con.execute("PRAGMA user_version").fetchone()[0]
        self.assertEqual(version, 3, "skema v0.2.0 seharusnya user_version=3")
        tables = {
            r[0]
            for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        self.assertNotIn("documents", tables, "tabel documents belum ada di v0.2.0")
        cols = {r[1] for r in con.execute("PRAGMA table_info(jobs)")}
        self.assertNotIn("task_label", cols)
        self.assertNotIn("module", cols)

    def test_init_db_terbaru_berhasil_memigrasikan_db_v020(self) -> None:
        result = self._run_init_db()
        self.assertEqual(
            result.returncode,
            0,
            f"migrasi gagal:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}",
        )

        con = sqlite3.connect(self.db_path)
        self.addCleanup(con.close)
        version = con.execute("PRAGMA user_version").fetchone()[0]
        self.assertEqual(version, 5)

        tables = {
            r[0]
            for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        self.assertIn("documents", tables)
        self.assertIn("sekre_bundles", tables)

        job_cols = {r[1] for r in con.execute("PRAGMA table_info(jobs)")}
        for col in ("task_label", "module", "routing", "document_id"):
            self.assertIn(col, job_cols)

        jobs = con.execute(
            "SELECT name, status, module, task_label FROM jobs"
        ).fetchall()
        self.assertEqual(jobs, [(LEGACY_JOB_NAME, "queued", "tu", "")])

        bundles = con.execute(
            "SELECT link_url, source_name FROM sekre_bundles"
        ).fetchall()
        self.assertEqual(bundles, [(LEGACY_BUNDLE_URL, "v020.pdf")])

        items = con.execute("SELECT uraian, jumlah FROM sekre_items").fetchall()
        self.assertEqual(items, [("Undangan rapat", 2)])

        # Tabel bawaan baru + migrasi data lama ke documents.
        docs = con.execute(
            "SELECT source_type, source_url FROM documents ORDER BY id"
        ).fetchall()
        self.assertEqual(len(docs), 2)
        self.assertIn(("local", "local://v020.pdf"), docs)
        self.assertIn(("drive", LEGACY_BUNDLE_URL), docs)

        telegram = con.execute(
            "SELECT enabled, notify_finished FROM telegram_settings"
        ).fetchall()
        self.assertEqual(telegram, [(0, 1)])

    def test_migrasi_ulang_idempoten(self) -> None:
        first = self._run_init_db()
        self.assertEqual(first.returncode, 0, first.stderr)
        second = self._run_init_db()
        self.assertEqual(
            second.returncode,
            0,
            f"init_db kedua kali gagal:\nSTDERR:\n{second.stderr}",
        )
        con = sqlite3.connect(self.db_path)
        self.addCleanup(con.close)
        self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], 5)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 1)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM documents").fetchone()[0], 2)


if __name__ == "__main__":
    unittest.main()
