"""Lapisan database server: engine, sesi, dan migrasi skema awal."""

from __future__ import annotations

import logging
import time
from contextlib import contextmanager
from typing import Iterator, Optional

from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from core.server_schema import SERVER_SCHEMA_VERSION, migrate_schema

from . import config
from . import sekre_models  # noqa: F401 - daftarkan tabel Sekre ke metadata
from .models import Division, LoginAttempt, ServerBase, SessionToken, User

logger = logging.getLogger("ocr-arsip.server.db")

_engine: Optional[Engine] = None
_session_factory: Optional[sessionmaker] = None
# Engine untuk URL eksplisit (dipakai pengujian/CLI) di-cache agar bisa
# di-dispose dengan benar sebelum direktori sementara dihapus (Windows).
_engines: dict[str, Engine] = {}


def _create_engine(url: str) -> Engine:
    kwargs: dict = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 20.0}
    engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _pragmas(dbapi_conn, _record):  # type: ignore[no-untyped-def]
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def get_engine(url: Optional[str] = None) -> Engine:
    """Engine server; bila ``url`` diberikan, buat engine terpisah (untuk uji)."""
    if url is not None:
        cached = _engines.get(url)
        if cached is None:
            cached = _create_engine(url)
            _engines[url] = cached
        return cached
    global _engine, _session_factory
    if _engine is None:
        _engine = _create_engine(config.database_url())
        _session_factory = sessionmaker(
            bind=_engine, autoflush=False, expire_on_commit=False
        )
    return _engine


def get_session_factory(url: Optional[str] = None) -> sessionmaker:
    if url is not None:
        return sessionmaker(
            bind=get_engine(url), autoflush=False, expire_on_commit=False
        )
    get_engine()
    if _session_factory is None:
        raise RuntimeError("Session factory server belum diinisialisasi.")
    return _session_factory


@contextmanager
def session_scope(url: Optional[str] = None) -> Iterator[Session]:
    factory = get_session_factory(url)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _initial_migration(engine: Engine, current: int) -> int:
    """Versi 1: pengguna/divisi/sesi; versi 2: antrean Sekre.

    ``create_all`` idempoten sehingga langkah ini juga menambahkan tabel baru
    pada database yang sudah berjalan.
    """
    ServerBase.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        if conn.execute(select(Division.id).limit(1)).first() is None:
            conn.execute(
                Division.__table__.insert(),
                [
                    {"name": "Tata Usaha", "slug": "tu", "created_at": time.time()},
                    {"name": "Sekretariat", "slug": "sekre", "created_at": time.time()},
                    {"name": "Humas", "slug": "humas", "created_at": time.time()},
                ],
            )
    return SERVER_SCHEMA_VERSION


def init_server_db(url: Optional[str] = None) -> Engine:
    engine = get_engine(url)
    migrate_schema(engine, _initial_migration)
    return engine


def reset_server_state_for_tests() -> None:
    """Kosongkan koneksi global (dipakai pengujian)."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    for engine in _engines.values():
        engine.dispose()
    _engines.clear()
    _engine = None
    _session_factory = None


__all__ = [
    "Division",
    "LoginAttempt",
    "ServerBase",
    "SessionToken",
    "User",
    "get_engine",
    "get_session_factory",
    "init_server_db",
    "reset_server_state_for_tests",
    "session_scope",
]
