"""Uji backup/restore server (Fase 9) dengan pg_dump/pg_restore palsu."""

from __future__ import annotations

import os
import tarfile
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

from server.backup import (  # noqa: E402
    BackupError,
    dump_database,
    make_backup,
    parse_database_url,
    prune_backups,
    restore_backup,
    restore_database,
)

PG_URL = "postgresql+psycopg://arsip:r4hasia@db.internal:5432/ocr_arsip"


def _ok_runner(argv):
    """Runner palsu: tiru pg_dump menulis berkas ``--file``."""
    if argv[0] == "pg_dump" and "--file" in argv:
        Path(argv[argv.index("--file") + 1]).write_bytes(b"PGDMP palsu")
    return 0


def _fail_runner(argv):
    return 1


class ParseUrlTests(unittest.TestCase):
    def test_bagian_url_terurai_dan_password_tidak_di_repr(self) -> None:
        target = parse_database_url(PG_URL)
        self.assertEqual(target.host, "db.internal")
        self.assertEqual(target.port, "5432")
        self.assertEqual(target.user, "arsip")
        self.assertEqual(target.database, "ocr_arsip")
        self.assertNotIn("r4hasia", repr(target))
        self.assertNotIn("r4hasia", str(target))

    def test_sqlite_ditolak(self) -> None:
        with self.assertRaises(BackupError):
            parse_database_url("sqlite:///tmp/x.db")

    def test_url_kosong_ditolak(self) -> None:
        with self.assertRaises(BackupError):
            parse_database_url("")


class DumpTests(unittest.TestCase):
    def test_argv_pg_dump_memuat_flag_aman(self) -> None:
        captured: list[list[str]] = []

        def runner(argv):
            captured.append(argv)
            return 0

        dest = Path(tempfile.mkdtemp()) / "db.dump"
        dump_database(PG_URL, dest, runner=runner)
        argv = captured[0]
        self.assertEqual(argv[0], "pg_dump")
        self.assertIn("--format=custom", argv)
        self.assertIn("--no-owner", argv)
        self.assertIn("--no-privileges", argv)
        self.assertNotIn("r4hasia", argv)  # kata sandi lewat PGPASSWORD

    def test_gagal_runner_ditandai(self) -> None:
        dest = Path(tempfile.mkdtemp()) / "db.dump"
        with self.assertRaises(BackupError):
            dump_database(PG_URL, dest, runner=_fail_runner)

    def test_restore_argv_memuat_clean_if_exists(self) -> None:
        captured: list[list[str]] = []

        source = Path(tempfile.mkdtemp()) / "x.dump"
        source.write_bytes(b"PGDMP")

        def runner(argv):
            captured.append(argv)
            return 0

        restore_database(PG_URL, source, runner=runner)
        argv = captured[0]
        self.assertEqual(argv[0], "pg_restore")
        self.assertIn("--clean", argv)
        self.assertIn("--if-exists", argv)


class PasswordNotInArgvTests(unittest.TestCase):
    def test_pg_dump_tanpa_kata_sandi_di_argv(self) -> None:
        captured: list[list[str]] = []

        def runner(argv):
            captured.append(argv)
            return 0

        dest = Path(tempfile.mkdtemp()) / "db.dump"
        dump_database(PG_URL, dest, runner=runner)
        self.assertNotIn("r4hasia", captured[0])


class BackupRestoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.base = Path(tempfile.mkdtemp())
        self.docs = self.base / "docs"
        self.docs.mkdir()
        (self.docs / "surat-1.pdf").write_bytes(b"%PDF-1.4")
        (self.docs / "surat-2.pdf").write_bytes(b"%PDF-1.4 lain")
        self.out = self.base / "backup"

    def test_backup_membuat_dump_dan_arsip_dokumen(self) -> None:
        result = make_backup(PG_URL, self.docs, self.out, runner=_ok_runner)
        self.assertTrue(Path(str(result["database"])).exists())
        self.assertTrue(Path(str(result["documents"])).exists())
        with tarfile.open(str(result["documents"])) as archive:
            names = archive.getnames()
        self.assertIn("documents/surat-1.pdf", names)

    def test_restore_mengembalikan_dokumen(self) -> None:
        result = make_backup(PG_URL, self.docs, self.out, runner=_ok_runner)
        target = self.base / "pulih"
        restore_backup(PG_URL, result, target, runner=_ok_runner)
        self.assertTrue((target / "documents" / "surat-1.pdf").exists())
        self.assertEqual(
            (target / "documents" / "surat-1.pdf").read_bytes(), b"%PDF-1.4"
        )

    def test_restore_menolak_path_traversal(self) -> None:
        docs_path = self.out / "ocr-arsip-docs-evil.tar.gz"
        self.out.mkdir(parents=True, exist_ok=True)
        import io

        with tarfile.open(docs_path, "w:gz") as dst:
            info = tarfile.TarInfo("../../evil.sh")
            data = b"rm -rf /"
            info.size = len(data)
            dst.addfile(info, io.BytesIO(data))
        with self.assertRaises(BackupError):
            restore_backup(
                PG_URL,
                {
                    "database": str(self.out / "dump-hilang.dump"),
                    "documents": str(docs_path),
                },
                self.base / "pulih2",
                runner=_ok_runner,
            )
        self.assertFalse((self.base / "evil.sh").exists())

    def test_restore_dump_hilang_ditolak(self) -> None:
        with self.assertRaises(BackupError):
            restore_backup(PG_URL, {"database": "/tmp/tidak-ada.dump"}, self.base / "x")

    def test_prune_menyisakan_terbaru(self) -> None:
        from datetime import datetime, timezone

        for day in range(1, 11):
            make_backup(
                PG_URL,
                self.docs,
                self.out,
                now=datetime(2026, 1, day, 2, 0, tzinfo=timezone.utc),
                runner=_ok_runner,
            )
        removed = prune_backups(self.out, keep=7)
        self.assertEqual(len(removed), 6)
        remaining = list(self.out.glob("ocr-arsip-db-*.dump"))
        self.assertEqual(len(remaining), 7)


if __name__ == "__main__":
    unittest.main()
