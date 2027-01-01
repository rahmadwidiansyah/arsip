"""Koneksi database SQLite lokal. Postgres hanya dipertahankan untuk kompatibilitas sementara."""

from __future__ import annotations

import logging
import os
from typing import Optional

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .paths import DATA_DIR, DATABASE_PATH

logger = logging.getLogger("ocr-arsip.db")


class Base(DeclarativeBase):
    pass


# Data permanen pengguna: tidak boleh terhapus oleh pembersihan job/cache.
PERMANENT_TABLES = (
    "documents",
    "dib_rows",
    "ai_index2_entries",
    "ai_accounts",
    "ai_models",
    "ai_routing",
    "telegram_settings",
    "review_corrections",
)

# Data kerja sementara: boleh dibersihkan setelah job selesai/dibatalkan.
# `stream_events` (SSE web) dipensiunkan pada Fase 3; tabel lama bisa tetap ada di DB.
TEMPORARY_TABLES = ("jobs", "job_events")

SQLITE_PATH = DATABASE_PATH
# `init_db()` memanggil `SekreService.ensure_tables()`, sedangkan method itu
# memanggil `init_db()`. Guard ini memutus rekursi pada pemanggilan bersarang.
_init_db_in_progress = False


def _resolve_database_url() -> str:
    raw = (os.environ.get("DATABASE_URL") or "").strip()
    if not raw:
        return f"sqlite:///{SQLITE_PATH}"

    # Kompatibilitas container web lama; akan dihapus pada Fase 3.
    if os.environ.get("IN_DOCKER", "").lower() in {"1", "true", "yes"}:
        for host in ("@localhost", "@127.0.0.1"):
            if host in raw:
                raw = raw.replace(host, "@host.docker.internal", 1)
                break
    return raw


DATA_DIR.mkdir(parents=True, exist_ok=True)
DATABASE_URL = _resolve_database_url()
IS_SQLITE = DATABASE_URL.startswith("sqlite")

_engine_kwargs: dict = {"pool_pre_ping": True, "future": True}
if IS_SQLITE:
    _engine_kwargs["connect_args"] = {"check_same_thread": False}

engine: Engine = create_engine(DATABASE_URL, **_engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

if IS_SQLITE:

    @event.listens_for(engine, "connect")
    def _enable_sqlite_pragmas(dbapi_conn, _record):  # type: ignore[no-untyped-def]
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def _ensure_column(engine_: Engine, table: str, column: str, ddl: str) -> None:
    inspector = inspect(engine_)
    if table not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns(table)}
    if column not in existing:
        with engine_.begin() as connection:
            connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))


def _migrate_jobs_columns(engine_: Optional[Engine] = None) -> None:
    target = engine_ or engine
    _ensure_column(target, "jobs", "task_label", "VARCHAR(512) DEFAULT '' NOT NULL")
    _ensure_column(target, "jobs", "routing", "TEXT")
    _ensure_column(target, "jobs", "module", "TEXT NOT NULL DEFAULT 'tu'")
    for table in ("jobs", "dib_rows", "review_corrections"):
        _ensure_column(target, table, "document_id", "INTEGER")


def init_db() -> None:
    global _init_db_in_progress
    if _init_db_in_progress:
        return
    _init_db_in_progress = True
    try:
        # Impor model lama agar seluruh tabel terdaftar pada Base yang sama.
        from core.engine import jobs  # noqa: F401
        from core.engine import notifications  # noqa: F401
        from core.engine.llm.pool import models  # noqa: F401
        from core import documents as _documents  # noqa: F401

        def _steps(engine_, current: int) -> int:
            # DDL idempoten: buat tabel + tambahkan kolom yang hilang.
            Base.metadata.create_all(bind=engine_)
            _migrate_jobs_columns(engine_)
            # Tabel Sekre kini bagian inti: tidak ada lagi impor modul/UI dari
            # lapisan database. Kegagalan migrasi tetap tidak ditelan.
            from .sekre_schema import ensure_sekre_tables

            ensure_sekre_tables(engine_)
            factory = sessionmaker(
                bind=engine_, autoflush=False, expire_on_commit=False
            )
            # Kegagalan migrasi tidak boleh ditelan: backup otomatis akan
            # dipulihkan dan aplikasi diberi tahu agar migrasi dicoba lagi.
            _documents.migrate_legacy_documents(session_factory=factory)
            from core.schema import SCHEMA_VERSION

            return SCHEMA_VERSION

        from core.schema import migrate_schema

        migrate_schema(engine, _steps)
    finally:
        _init_db_in_progress = False


def get_session() -> Session:
    return SessionLocal()


def table_counts(session_factory=None) -> dict[str, int]:
    """Jumlah baris per tabel yang sudah ada; dipakai verifikasi data permanen."""
    from sqlalchemy import inspect as sa_inspect

    factory = session_factory or SessionLocal
    with factory() as session:
        inspector = sa_inspect(session.get_bind())
        existing = set(inspector.get_table_names())
        counts: dict[str, int] = {}
        for table in PERMANENT_TABLES + TEMPORARY_TABLES:
            if table not in existing:
                continue
            counts[table] = int(
                session.execute(text(f'SELECT COUNT(*) FROM "{table}"')).scalar() or 0
            )
        return counts


# Daftarkan model Document pada Base yang sama untuk semua pemakai.
from . import documents as _documents  # noqa: E402,F401
