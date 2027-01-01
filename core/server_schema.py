"""Versi skema database portable (SQLite + PostgreSQL) untuk server.

Desktop memakai SQLite; server (Fase 7+) boleh memakai PostgreSQL.
``PRAGMA user_version`` hanya ada di SQLite, jadi versi skema server disimpan
di tabel ``schema_migrations`` yang berjalan di kedua database. Desktop tetap
memakai ``PRAGMA user_version`` (lihat :mod:`core.schema`) supaya data lama
tidak tersentuh.
"""

from __future__ import annotations

import logging
from typing import Callable

from sqlalchemy import text
from sqlalchemy.engine import Engine

logger = logging.getLogger("ocr-arsip.server.schema")

# Versi skema server saat ini. Naikkan 1 per perubahan struktur.
SERVER_SCHEMA_VERSION = 2

_MIGRATIONS_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER NOT NULL,
    applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""


def _ensure_migrations_table(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(text(_MIGRATIONS_TABLE_DDL))


def get_schema_version(engine: Engine) -> int:
    """Versi skema tertinggi yang sudah dijalankan (0 bila belum ada)."""
    _ensure_migrations_table(engine)
    with engine.connect() as conn:
        value = conn.execute(
            text("SELECT COALESCE(MAX(version), 0) FROM schema_migrations")
        ).scalar()
    return int(value or 0)


def set_schema_version(engine: Engine, version: int) -> None:
    """Catat satu versi skema sebagai sudah dijalankan."""
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO schema_migrations (version) VALUES (:version)"),
            {"version": int(version)},
        )


def schema_is_current(engine: Engine) -> bool:
    return get_schema_version(engine) >= SERVER_SCHEMA_VERSION


def migrate_schema(
    engine: Engine,
    steps: Callable[[Engine, int], int],
) -> int:
    """Jalankan langkah migrasi hingga mencapai versi tujuan.

    ``steps(engine, current)`` menjalankan seluruh migrasi yang belum diterapkan
    dan mengembalikan versi akhir. Setiap versi dicatat satu baris di
    ``schema_migrations`` sehingga migrasi bersifat idempoten.
    """
    _ensure_migrations_table(engine)
    current = get_schema_version(engine)
    if current >= SERVER_SCHEMA_VERSION:
        return current
    target = int(steps(engine, current) or SERVER_SCHEMA_VERSION)
    for version in range(current + 1, target + 1):
        set_schema_version(engine, version)
    logger.info("Skema server dimigrasi ke versi %s.", target)
    return target


__all__ = [
    "SERVER_SCHEMA_VERSION",
    "get_schema_version",
    "set_schema_version",
    "schema_is_current",
    "migrate_schema",
]
