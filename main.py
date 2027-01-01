"""Entry point aplikasi desktop OCR Arsip.

Logika aplikasi desktop sekarang berada di paket ``desktop``; berkas ini
dipertahankan sebagai entry point PyInstaller/skrip agar
``python main.py`` tetap berjalan dan pengguna tidak perlu mengubah cara
menjalankan aplikasi.
"""

from __future__ import annotations

import multiprocessing

from desktop.app import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
