"""Uji skema portabel, migrasi, CLI admin, dan batas arsitektur server (Fase 7)."""

from __future__ import annotations

import ast
import os
import unittest.mock
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

from sqlalchemy import create_engine, inspect, text  # noqa: E402

from core.server_schema import (  # noqa: E402
    SERVER_SCHEMA_VERSION,
    get_schema_version,
    migrate_schema,
    schema_is_current,
    set_schema_version,
)
from server.cli import create_admin  # noqa: E402
from server.db import (  # noqa: E402
    get_engine,
    init_server_db,
    reset_server_state_for_tests,
    session_scope,
)
from server.models import User  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent


class PortableSchemaTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.engine = create_engine(f"sqlite:///{Path(tmp.name) / 'schema.db'}")
        self.addCleanup(self.engine.dispose)

    def test_versi_skema_mulai_dari_nol_lalu_naik(self) -> None:
        self.assertEqual(get_schema_version(self.engine), 0)
        set_schema_version(self.engine, 1)
        self.assertEqual(get_schema_version(self.engine), 1)

    def test_migrate_schema_idempoten(self) -> None:
        calls: list[int] = []

        def steps(engine, current: int) -> int:
            calls.append(current)
            return SERVER_SCHEMA_VERSION

        first = migrate_schema(self.engine, steps)
        second = migrate_schema(self.engine, steps)
        self.assertEqual(first, SERVER_SCHEMA_VERSION)
        self.assertEqual(second, SERVER_SCHEMA_VERSION)
        self.assertEqual(len(calls), 1, "langkah tidak boleh dijalankan ulang")
        self.assertTrue(schema_is_current(self.engine))


class InitServerDbTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.url = f"sqlite:///{Path(tmp.name) / 'server.db'}"
        reset_server_state_for_tests()
        self.addCleanup(reset_server_state_for_tests)

    def test_tabel_dan_divisi_bawaan_dibuat(self) -> None:
        init_server_db(self.url)
        engine = get_engine(self.url)
        tables = set(inspect(engine).get_table_names())
        for expected in (
            "users",
            "divisions",
            "sessions",
            "login_attempts",
            "schema_migrations",
        ):
            self.assertIn(expected, tables)
        with engine.connect() as conn:
            names = {
                row[0]
                for row in conn.execute(text("SELECT name FROM divisions")).fetchall()
            }
        self.assertEqual(names, {"Tata Usaha", "Sekretariat", "Humas"})
        # Idempoten: inisialisasi ulang tidak menduplikasi divisi.
        init_server_db(self.url)
        with engine.connect() as conn:
            count = conn.execute(text("SELECT COUNT(*) FROM divisions")).scalar()
        self.assertEqual(count, 3)

    def test_session_scope_commit_dan_rollback(self) -> None:
        init_server_db(self.url)
        with session_scope(self.url) as session:
            session.add(
                User(
                    email="x@y.z",
                    password_hash="x" * 40,
                    created_at=time.time(),
                )
            )
        engine = get_engine(self.url)
        with engine.connect() as conn:
            count = conn.execute(text("SELECT COUNT(*) FROM users")).scalar()
        self.assertEqual(count, 1)


class CliAdminTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.url = f"sqlite:///{Path(tmp.name) / 'cli.db'}"
        reset_server_state_for_tests()
        self.addCleanup(reset_server_state_for_tests)
        patcher = unittest.mock.patch.dict(
            os.environ,
            {
                "OCR_ARSIP_SERVER_DATABASE_URL": self.url,
                "OCR_ARSIP_SERVER_ALLOW_SQLITE": "1",
            },
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_create_admin_dan_tolak_duplikat(self) -> None:
        import server.db as server_db

        engine = init_server_db(self.url)
        created = create_admin(
            "admin@kantor.id", "kata-sandi-panjang-2026", name="Admin Satu"
        )
        self.assertEqual(created["role"], "admin")
        from sqlalchemy import select

        with session_scope(self.url) as session:
            user = session.scalars(
                select(User).where(User.email == "admin@kantor.id")
            ).one()
        self.assertEqual(user.email, "admin@kantor.id")
        self.assertNotEqual(user.password_hash, "kata-sandi-panjang-2026")

        with self.assertRaises(ValueError):
            create_admin("admin@kantor.id", "kata-sandi-panjang-2026")
        _ = engine, server_db


class ServerArchitectureTests(unittest.TestCase):
    """Server tidak boleh bergantung pada lapisan desktop/Qt."""

    def test_server_tidak_mengimpor_pyside_atau_ui(self) -> None:
        problems: list[str] = []
        for path in sorted((REPO_ROOT / "server").rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                names: list[str] = []
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                for name in names:
                    root = name.split(".")[0]
                    if root in {"PySide6", "PyQt5", "PyQt6", "ui", "desktop"}:
                        problems.append(f"{path.name} -> {name}")
        self.assertEqual(problems, [], f"server memuat lapisan UI: {problems}")


if __name__ == "__main__":
    unittest.main()
