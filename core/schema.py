"""Nomor versi skema database + backup otomatis sebelum migrasi.

Ketentuan rilis:
- Skema database punya nomor versi (disimpan ``PRAGMA user_version`` SQLite).
- Backup otomatis dibuat SEBELUM migrasi skema.
- Bila migrasi gagal, backup dipulihkan kembali dan kegagalan dilaporkan.

Nomor versi skema adalah sumber tunggal (konstanta ``SCHEMA_VERSION``) dan
naik monoton. Setiap langkah migrasi baru menambah satu unit.
"""

from __future__ import annotations

import logging
from typing import Callable, Optional

from sqlalchemy import text
from sqlalchemy.engine import Engine

logger = logging.getLogger("ocr-arsip.schema")

# Versi skema saat ini. Naikkan 1 untuk tiap perubahan struktur skema.
SCHEMA_VERSION = 5


def get_schema_version(engine: Engine) -> int:
    """Ambil ``PRAGMA user_version`` dari database SQLite."""
    with engine.connect() as conn:
        value = conn.execute(text("PRAGMA user_version")).scalar()
    return int(value or 0)


def set_schema_version(engine: Engine, version: int) -> None:
    with engine.begin() as conn:
        conn.execute(text(f"PRAGMA user_version = {int(version)}"))


def schema_is_current(engine: Engine) -> bool:
    return get_schema_version(engine) >= SCHEMA_VERSION


def migrate_schema(
    engine: Engine,
    steps: Callable[[Engine, int], int],
) -> Optional[str]:
    """Jalankan migrasi skema dengan backup otomatis + restore bila gagal.

    ``steps(engine, current_version)`` menjalankan migrasi dan mengembalikan
    versi skema tujuan. Bila berhasil, ``user_version`` ditetapkan ke versi
    tujuan. Bila gagal, backup yang dibuat di awal dipulihkan dan nama arsip
    backup dikembalikan (untuk dilaporkan).

    Return:
        ``None`` bila tidak ada yang perlu dipugar (sudah versi terkini),
        atau nama arsip backup yang dipakai bila migrasi berjalan.
    """
    current = get_schema_version(engine)
    if current >= SCHEMA_VERSION:
        return None

    # Backup otomatis sebelum menyentuh skema.
    from .backup import create_backup_archive, restore_backup_archive

    backup_path = create_backup_archive()
    logger.info("Backup otomatis skema dibuat: %s", backup_path)
    try:
        target = int(steps(engine, current) or SCHEMA_VERSION)
        set_schema_version(engine, target)
    except Exception:
        logger.exception("Migrasi skema gagal; memulihkan backup otomatis.")
        try:
            restore_backup_archive(backup_path)
            logger.warning("Backup skema dipulihkan dari: %s", backup_path)
        except Exception as restore_exc:  # noqa: BLE001
            logger.exception("Pulihkan backup skema juga gagal.")
            raise RuntimeError(
                "Migrasi skema gagal dan pemulihan backup juga gagal. "
                f"Arsip backup: {backup_path}"
            ) from restore_exc
        # Migrasi gagal setelah backup dipulihkan: jangan lanjut dengan
        # anggapan skema sudah mutakhir; pemanggil harus melaporkan gagal.
        raise
    logger.info("Skema dimigrasi ke versi %s (user_version).", target)
    return str(backup_path)


__all__ = [
    "SCHEMA_VERSION",
    "get_schema_version",
    "set_schema_version",
    "schema_is_current",
    "migrate_schema",
]
