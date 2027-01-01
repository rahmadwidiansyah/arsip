"""Orkestrasi startup aplikasi desktop: bootstrap, worker, jendela utama."""

from __future__ import annotations

import logging
import multiprocessing
import os
import sys
from pathlib import Path
from typing import Optional, Sequence

logger = logging.getLogger("ocr-arsip.desktop")


def _run_smoke_test() -> int:
    """Bukti minimum untuk CI: bootstrap OK, worker hidup, OCR, jendela utama."""
    os.environ.setdefault("OCR_ARSIP_SMOKE", "1")
    from desktop.smoke import ocr_engine_smoke, ui_smoke, worker_smoke

    bootstrap_ok, bootstrap_msg = ocr_engine_smoke()
    print(f"[smoke] OCR: {'OK' if bootstrap_ok else 'GAGAL'} ({bootstrap_msg})")
    worker_ok, worker_msg = worker_smoke()
    print(f"[smoke] Worker: {'OK' if worker_ok else 'GAGAL'} ({worker_msg})")
    ui_ok, ui_msg = ui_smoke()
    print(f"[smoke] UI: {'OK' if ui_ok else 'GAGAL'} ({ui_msg})")
    return 0 if (bootstrap_ok and worker_ok and ui_ok) else 1


def _apply_app_icon(app) -> None:
    """Pakai ikon aplikasi baru (ui/assets/app-icon.png) di jendela/taskbar."""
    from PySide6.QtGui import QIcon

    icon_path = Path(__file__).resolve().parent.parent / "ui" / "assets" / "app-icon.png"
    if not icon_path.exists():
        # Build frozen: bundle PyInstaller menempatkan ui/assets di root bundle.
        meipass = getattr(sys, "_MEIPASS", "")
        icon_path = Path(meipass) / "ui" / "assets" / "app-icon.png" if meipass else icon_path
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))


def main(argv: Optional[Sequence[str]] = None) -> int:
    multiprocessing.freeze_support()

    raw_args = list(sys.argv if argv is None else argv)
    # Mode smoke test (dipakai CI): OCR, worker, dan jendela utama diuji lalu
    # keluar. Dilewati sebelum startup Velopack agar tidak ada auto-update.
    if "--smoke" in raw_args:
        return _run_smoke_test()

    # Velopack: logika startup harus pertama (bisa restart proses untuk update).
    # No-op saat dijalankan dari source, mode smoke, atau paket .deb.
    from core.updater import run_velopack_startup

    run_velopack_startup()

    from PySide6.QtWidgets import QApplication, QMessageBox

    from core.bootstrap import bootstrap_application
    from core.worker import WorkerController
    from ui.main_window import MainWindow
    from ui.theme import apply_theme

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    app = QApplication.instance() or QApplication(raw_args)
    app.setApplicationName("OCR Arsip")
    app.setOrganizationName("TVRI Jawa Tengah")
    _apply_app_icon(app)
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
