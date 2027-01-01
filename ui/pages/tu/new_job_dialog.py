"""Kompatibilitas impor lama: dialog Tugas Baru kini berbagi di ``ui.widgets``."""

from __future__ import annotations

from ui.widgets.new_job_dialog import (
    MAX_BATCH_ITEMS,
    MAX_DRIVE_ROWS,
    NewJobDialog,
    _DriveRow,
)

__all__ = ["MAX_BATCH_ITEMS", "MAX_DRIVE_ROWS", "NewJobDialog", "_DriveRow"]
