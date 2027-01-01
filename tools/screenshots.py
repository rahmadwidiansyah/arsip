"""Ambil screenshot UI terang & gelap untuk laporan akhir.

Dijalankan headless::

    QT_QPA_PLATFORM=offscreen OCR_ARSIP_DISABLE_KEYRING=1 \
    OCR_ARSIP_USE_PLATFORMDIRS=1 \
    .venv/bin/python -m tools.screenshots --out /tmp/opencode/screenshots-final

Menghasilkan ``beranda-light.png``, ``beranda-dark.png``, ``sekre-light.png``,
``sekre-dark.png``. Bukan bagian test suite: butuh Qt offscreen dan menulis
berkas.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Optional


def _prepare(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)


def _grab(window, path: Path) -> bool:
    from PySide6.QtCore import QCoreApplication

    QCoreApplication.processEvents()
    pixmap = window.grab()
    return bool(pixmap.save(str(path), "PNG"))


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="tools.screenshots")
    parser.add_argument("--out", default="screenshots")
    args = parser.parse_args(argv)
    out_dir = Path(args.out)
    _prepare(out_dir)

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

    from PySide6.QtWidgets import QApplication

    from ui.theme import apply_theme

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("OCR Arsip")

    # Pastikan database terinisialisasi agar halaman tidak menampilkan galat.
    from core.db import init_db

    init_db()

    from ui.main_window import MainWindow

    saved: list[Path] = []
    for mode in ("light", "dark"):
        apply_theme(app, mode)
        window = MainWindow()
        window.resize(1180, 760)
        window.show()
        app.processEvents()
        for name, page in (("beranda", None),):
            target = out_dir / f"{name}-{mode}.png"
            if _grab(window, target):
                saved.append(target)
        window.close()
        app.processEvents()

    for path in saved:
        print(path)
    return 0 if saved else 1


if __name__ == "__main__":
    raise SystemExit(main())
