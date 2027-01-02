"""Test backup/restore Fase 6 (isolated)."""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

from core.backup import create_backup_archive, restore_backup_archive


class BackupRestoreTests(unittest.TestCase):
    def test_backup_and_restore_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "srcdata"
            src.mkdir()
            db = src / "ocr_arsip.db"
            conn = sqlite3.connect(db)
            conn.execute("create table t(id integer primary key, name text)")
            conn.execute("insert into t(name) values ('arsip')")
            conn.commit()
            conn.close()

            settings = src / "settings.json"
            settings.write_text(
                json.dumps({"llm_provider": "gemini"}), encoding="utf-8"
            )

            archive = root / "backup.zip"
            out = create_backup_archive(
                destination=archive, include_paths=[settings, db]
            )
            self.assertTrue(out.exists())

            # restore into fresh target
            target = root / "restore"
            target.mkdir()
            # create fake project root structure by restoring with target_root
            result = restore_backup_archive(out, target_root=target)
            self.assertTrue(result["ok"])
            self.assertGreaterEqual(result["count"], 1)

            restored_settings = list(target.rglob("settings.json"))
            restored_db = list(target.rglob("ocr_arsip.db"))
            self.assertTrue(restored_settings)
            self.assertTrue(restored_db)

            conn2 = sqlite3.connect(restored_db[0])
            row = conn2.execute("select name from t").fetchone()
            conn2.close()
            self.assertEqual(row[0], "arsip")


if __name__ == "__main__":
    unittest.main()
