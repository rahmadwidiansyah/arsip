"""Koneksi database untuk job. SQLite lokal atau Postgres lewat DATABASE_URL."""

from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import BASE_DIR


class Base(DeclarativeBase):
    pass

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
SQLITE_PATH = DATA_DIR / "ocr_arsip.db"


def _resolve_database_url() -> str:
    raw = (os.environ.get("DATABASE_URL") or "").strip()
    if not raw:
        return f"sqlite:///{SQLITE_PATH}"

    if os.environ.get("IN_DOCKER", "").lower() in {"1", "true", "yes"}:
        for host in ("@localhost", "@127.0.0.1"):
            if host in raw:
                raw = raw.replace(host, "@host.docker.internal", 1)
                break
    return raw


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


def _migrate_jobs_columns() -> None:
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    if "jobs" not in inspector.get_table_names():
        return
    existing = {column["name"] for column in inspector.get_columns("jobs")}
    if "routing" not in existing:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE jobs ADD COLUMN routing TEXT"))


def init_db() -> None:
    from . import jobs  # noqa: F401  mendaftarkan tabel job
    from . import notifications  # noqa: F401  mendaftarkan tabel notifikasi
    from .llm.pool import models  # noqa: F401  mendaftarkan tabel AI pool

    Base.metadata.create_all(bind=engine)
    _migrate_jobs_columns()


def get_session() -> Session:
    return SessionLocal()
