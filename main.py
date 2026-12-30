"""Entry point aplikasi desktop OCR Arsip (PySide6).

Jalankan dengan ``python main.py``. Worker berjalan di proses terpisah.
"""

from __future__ import annotations

import logging
import multiprocessing
import sys
from typing import Any, Optional, Sequence

logger = logging.getLogger("ocr-arsip.main")


def main(argv: Optional[Sequence[str]] = None) -> int:
    multiprocessing.freeze_support()

    from PySide6.QtWidgets import QApplication, QMessageBox

    from core.bootstrap import bootstrap_application
    from core.worker import WorkerController
    from ui.main_window import MainWindow
    from ui.theme import apply_theme

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    app = QApplication.instance() or QApplication(list(argv) if argv else sys.argv)
    app.setApplicationName("OCR Arsip")
    app.setOrganizationName("TVRI Jawa Tengah")
    apply_theme(app)

    try:
        bootstrap = bootstrap_application()
    except Exception as exc:  # noqa: BLE001
        logger.exception("Persiapan aplikasi gagal")
        QMessageBox.critical(
            None,
            "OCR Arsip gagal dibuka",
            f"Persiapan aplikasi gagal: {exc}\n\n"
            "Periksa berkas di folder data/ dan konfigurasi aplikasi, lalu coba lagi.",
        )
        return 1

    controller = WorkerController()
    window = MainWindow(
        worker_controller=controller,
        master_status=bootstrap.master,
    )

    def shutdown() -> None:
        controller.stop()

    app.aboutToQuit.connect(shutdown)
    controller.start()
    window.show()
    window.maybe_show_first_run_wizard()
    return int(app.exec())


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
