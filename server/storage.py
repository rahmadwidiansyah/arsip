"""Penyimpanan berkas unggahan server (di luar folder statis/template)."""

from __future__ import annotations

import os
from pathlib import Path

ENV_DOCUMENTS_DIR = "OCR_ARSIP_SERVER_DOCUMENTS_DIR"


class StorageError(RuntimeError):
    """Folder penyimpanan tidak dapat dipakai."""


def server_documents_dir() -> Path:
    """Folder dokumen server; default ``<runtime>/server-documents``."""
    raw = (os.environ.get(ENV_DOCUMENTS_DIR) or "").strip()
    if raw:
        target = Path(raw)
    else:
        from core.paths import DATA_DIR

        target = Path(DATA_DIR) / "server-documents"
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise StorageError(
            f"Folder dokumen server tidak dapat dibuat: {target}"
        ) from exc
    return target


def store_upload(base_dir: Path, name: str, data: bytes) -> Path:
    """Tulis berkas unggahan; nama sudah disanitasi oleh pemanggil."""
    target = Path(base_dir) / Path(str(name)).name
    target.write_bytes(data)
    return target


def resolve_stored(base_dir: Path, stored_name: str) -> Path:
    """Path berkas tersimpan; tolak nama yang mencoba keluar folder."""
    base = Path(base_dir).resolve()
    target = (base / Path(str(stored_name)).name).resolve()
    if not str(target).startswith(str(base)):
        raise StorageError("Nama berkas tidak valid.")
    return target


__all__ = [
    "ENV_DOCUMENTS_DIR",
    "StorageError",
    "resolve_stored",
    "server_documents_dir",
    "store_upload",
]
