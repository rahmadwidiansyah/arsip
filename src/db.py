"""Kompatibilitas impor lama. Implementasi database berada di :mod:`core.db`."""

from core.db import (  # noqa: F401
    Base,
    DATA_DIR,
    DATABASE_URL,
    IS_SQLITE,
    SQLITE_PATH,
    SessionLocal,
    engine,
    get_session,
    init_db,
)

__all__ = [
    "Base",
    "DATA_DIR",
    "DATABASE_URL",
    "IS_SQLITE",
    "SQLITE_PATH",
    "SessionLocal",
    "engine",
    "get_session",
    "init_db",
]
