"""Smoke test minimal untuk CI: worker hidup dan mesin OCR bisa dimuat.

Dipakai ``main.py --smoke``: jalankan di lingkungan headless untuk membuktikan
build berfungsi, tanpa membuka jendela UI.
"""

from __future__ import annotations

import logging
from typing import Tuple

logger = logging.getLogger("ocr-arsip.smoke")


def ocr_engine_smoke() -> Tuple[bool, str]:
    """Coba muat mesin OCR tanpa memproses halaman."""
    try:
        from src.ocr_processor import _get_ocr_engine

        engine, api = _get_ocr_engine()
        return True, f"mesin OCR {api} dimuat"
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def worker_smoke() -> Tuple[bool, str]:
    """Jalankan worker di proses terpisah sebentar, pastikan hidup lalu berhenti."""
    import time

    try:
        from core.worker import WorkerController

        controller = WorkerController(poll_seconds=0.5)
        started = controller.start()
        if not started:
            return False, "worker tidak dapat dimulai"
        # Beri worker waktu singkat untuk menunjukkan prosesnya hidup.
        time.sleep(1.0)
        alive = controller.is_running()
        controller.stop(timeout=5.0)
        return alive, ("worker hidup lalu berhenti" if alive else "worker mati dini")
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


__all__ = ["ocr_engine_smoke", "worker_smoke"]
