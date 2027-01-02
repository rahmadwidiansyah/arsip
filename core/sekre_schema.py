"""Skema/tabel modul Sekre: pembuatan tabel dan migrasi kolom ringan.

Lokasi berkas ini di ``core`` (bukan ``modules``) agar:

- ``core.db.init_db()`` tidak perlu mengimpor paket modul/UI;
- migrasi memakai SQLAlchemy Inspector (portable SQLite + PostgreSQL), bukan
  ``PRAGMA table_info`` yang hanya ada di SQLite.
"""

from __future__ import annotations

import logging
from typing import Optional

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from . import db as core_db
from .sekre_models import SekreBundle, SekreItem

logger = logging.getLogger("ocr-arsip.sekre_schema")

# Kolom yang ditambahkan setelah rilis awal. DDL cukup umum agar jalan di
# SQLite maupun PostgreSQL.
SEKRE_BUNDLE_COLUMNS = {
    "penerima": "TEXT NOT NULL DEFAULT ''",
    "tipe_dokumen": "TEXT NOT NULL DEFAULT 'Disposisi'",
    "sync_status": "TEXT NOT NULL DEFAULT 'local'",
    "state": "TEXT NOT NULL DEFAULT 'completed'",
    "sync_request_id": "TEXT NOT NULL DEFAULT ''",
    "sync_error": "TEXT NOT NULL DEFAULT ''",
    "synced_at": "REAL",
    "kk_row": "INTEGER",
    "dib_rows": "TEXT NOT NULL DEFAULT ''",
    "document_id": "INTEGER",
    "tipe_dokumen_lainnya": "TEXT NOT NULL DEFAULT ''",
    "format_year": "INTEGER",
    "year_fields": "TEXT NOT NULL DEFAULT '{}'",
    "extra_data": "TEXT NOT NULL DEFAULT '{}'",
}

SEKRE_ITEM_COLUMNS = {
    "extra_data": "TEXT NOT NULL DEFAULT '{}'",
}


def ensure_sekre_tables(engine_: Optional[Engine] = None) -> None:
    """Buat tabel Sekre bila belum ada dan tambahkan kolom yang hilang."""
    # Dibaca dinamis dari core.db agar test/alat yang mem-patch engine tetap
    # memakai database sementara, bukan engine global saat impor.
    target = engine_ or core_db.engine
    SekreBundle.__table__.create(bind=target, checkfirst=True)
    SekreItem.__table__.create(bind=target, checkfirst=True)

    inspector = inspect(target)
    if "sekre_bundles" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("sekre_bundles")}
    missing = {
        name: ddl for name, ddl in SEKRE_BUNDLE_COLUMNS.items() if name not in existing
    }
    item_existing = (
        {col["name"] for col in inspector.get_columns("sekre_items")}
        if "sekre_items" in inspector.get_table_names()
        else set()
    )
    item_missing = {
        name: ddl
        for name, ddl in SEKRE_ITEM_COLUMNS.items()
        if name not in item_existing
    }
    if not missing and not item_missing:
        return
    with target.begin() as conn:
        for name, ddl in missing.items():
            conn.execute(text(f"ALTER TABLE sekre_bundles ADD COLUMN {name} {ddl}"))
        for name, ddl in item_missing.items():
            conn.execute(text(f"ALTER TABLE sekre_items ADD COLUMN {name} {ddl}"))


__all__ = ["SEKRE_BUNDLE_COLUMNS", "ensure_sekre_tables"]
