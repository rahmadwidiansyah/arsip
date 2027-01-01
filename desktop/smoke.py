"""Smoke test minimal untuk CI: worker hidup, mesin OCR, dan jendela utama.

Dipakai ``main.py --smoke``: jalankan di lingkungan headless untuk membuktikan
build berfungsi, termasuk membuat lalu menutup jendela utama.
"""

from __future__ import annotations

import logging
import os
from typing import Tuple

logger = logging.getLogger("ocr-arsip.smoke")


def ocr_engine_smoke() -> Tuple[bool, str]:
    """Coba muat mesin OCR tanpa memproses halaman."""
    try:
        from core.engine.ocr_processor import _get_ocr_engine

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


def ui_smoke() -> Tuple[bool, str]:
    """Buat jendela utama, tampilkan sebentar, lalu tutup dengan rapi."""
    os.environ.setdefault("OCR_ARSIP_SMOKE", "1")
    try:
        from PySide6.QtWidgets import QApplication

        from core.bootstrap import bootstrap_application
        from ui.main_window import MainWindow
        from ui.theme import apply_theme

        app = QApplication.instance() or QApplication([])
        app.setApplicationName("OCR Arsip")
        app.setOrganizationName("TVRI Jawa Tengah")
        apply_theme(app)
        bootstrap = bootstrap_application()
        window = MainWindow(worker_controller=None, master_status=bootstrap.master)
        try:
            window.show()
            app.processEvents()
            visible = window.isVisible()
            title = window.windowTitle()
            window.close()
            app.processEvents()
            if not visible:
                return False, "jendela utama tidak tampil"
            return True, f"jendela utama dibuat dan ditutup ({title})"
        finally:
            window.deleteLater()
            app.processEvents()
    except Exception as exc:  # noqa: BLE001
        logger.exception("Smoke test UI gagal")
        return False, str(exc)


__all__ = ["ocr_engine_smoke", "ui_smoke", "worker_smoke"]
