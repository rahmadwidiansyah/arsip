"""Urutan startup aplikasi desktop: DB, migrasi rahasia, pemulihan job, master."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional

from .paths import ensure_runtime_dirs
from .references import MasterReferenceStatus, check_master_reference

logger = logging.getLogger("ocr-arsip.bootstrap")


@dataclass
class BootstrapResult:
    migration: Dict[str, int] = field(default_factory=dict)
    recovered_jobs: int = 0
    master: Optional[MasterReferenceStatus] = None


def bootstrap_application(
    *,
    init_database: Optional[Callable[[], None]] = None,
    migrate_secrets: Optional[Callable[[], Dict[str, int]]] = None,
    recover_jobs: Optional[Callable[[], int]] = None,
    check_master: Optional[Callable[[], MasterReferenceStatus]] = None,
) -> BootstrapResult:
    """Jalankan persiapan aplikasi secara berurutan sebelum UI/worker dimulai.

    - Tabel database lama dibuat/diperbarui tanpa menghapus data.
    - Rahasia lama (settings.json, .env, DB) dipindah ke keyring/vault.
    - Job ``running`` yatim dikembalikan ke antrean sebelum worker berjalan.
    """
    ensure_runtime_dirs()

    if init_database is None:
        from .db import init_db as init_database  # type: ignore[no-redef]
    if migrate_secrets is None:
        from .migrations import migrate_legacy_secrets as migrate_secrets  # type: ignore[no-redef]
    if recover_jobs is None:
        from core.engine.jobs import recover_orphaned_running_jobs as recover_jobs  # type: ignore[no-redef]
    if check_master is None:
        check_master = check_master_reference

    init_database()

    try:
        migration = migrate_secrets() or {}
    except Exception:
        logger.exception("Migrasi rahasia lama gagal; aplikasi tetap dibuka.")
        migration = {}

    recovered = int(recover_jobs() or 0)
    master = check_master()
    return BootstrapResult(migration=migration, recovered_jobs=recovered, master=master)
