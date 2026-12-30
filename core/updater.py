"""Integrasi Velopack: cek, unduh, dan pasang pembaruan aplikasi.

Alur sesuai ketentuan rilis:
- Sumber update: ``GithubSource`` dari velopack PyPI, tanpa token, tanpa
  prerelease.
- Pengecekan dijalankan di luar thread UI (panggilan sinkron ini dibungkus
  ``submit_task`` di lapisan UI).
- Di luar build termuat (jalankan dari source) semua operasi dilewati dan
  dilaporkan ``supported=False``.

Versi yang terpakai harus sama dengan paket ``velopack`` PyPI dan alat ``vpk``
(CI memintanya dari NuGet, keduanya 1.2.161).
"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass
from typing import Any, Callable, Optional

logger = logging.getLogger("ocr-arsip.updater")

# Identitas rilis. Harus sama di:
# - ``GithubSource`` di modul ini,
# - ``vpk pack --packId`` di CI,
# - file rilis GitHub.
GITHUB_REPO_URL = "https://github.com/rahmadwidiansyah/arsip"
VELOPACK_PACK_ID = "TVRI.JawaTengah.OCR-Arsip"

# Jeda minimal antar pengecekan otomatis (detik). 6 jam sesuai ketentuan.
AUTO_CHECK_INTERVAL_SECONDS = 6 * 60 * 60


@dataclass
class UpdateCheckResult:
    """Hasil pengecekan versi baru."""

    supported: bool
    has_update: bool
    current_version: str = ""
    latest_version: str = ""
    release_notes: str = ""
    error: str = ""
    detail: str = ""

    @property
    def ok(self) -> bool:
        return self.supported and not self.error


def is_frozen() -> bool:
    """Apakah aplikasi berjalan dari build termuat (bukan source)."""
    return bool(getattr(sys, "frozen", False))


def app_version() -> str:
    """Versi aplikasi dari sumber tunggal (``core.version``).

    Di build termuat nilai ini terbaca dari ``pyproject.toml`` yang dibekukan
    PyInstaller (masuk lewat ``datas``/import), jadi selalu selaras dengan
    versi rilis yang dibuat ``semantic-release``.
    """
    from core import version

    return str(version.APP_VERSION or "0.0.0")


def _build_update_manager() -> Any:
    from velopack import GithubSource, UpdateManager

    source = GithubSource(GITHUB_REPO_URL, access_token=None, prerelease=False)
    return UpdateManager(source)


def check_for_updates() -> UpdateCheckResult:
    """Cek ketersediaan versi baru.

    Aman dipanggil dari thread mana pun. Di luar build termuat, atau bila
    modul ``velopack`` tidak tersedia, mengembalikan ``supported=False``
    tanpa memicu error — sesuai ketentuan "lewati bila dijalankan dari source".
    """
    if not is_frozen():
        return UpdateCheckResult(
            supported=False,
            has_update=False,
            current_version=app_version(),
            detail="Dijalankan dari source; pengecekan pembaruan dilewati.",
        )
    try:
        manager = _build_update_manager()
        info = manager.check_for_updates()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Pengecekan pembaruan gagal: %s", exc)
        return UpdateCheckResult(
            supported=True,
            has_update=False,
            current_version=app_version(),
            error=str(exc),
            detail="Pengecekan gagal (mungkin offline).",
        )
    if info is None:
        return UpdateCheckResult(
            supported=True,
            has_update=False,
            current_version=app_version(),
            detail="Sudah versi terbaru.",
        )
    latest = ""
    try:
        target = getattr(info, "TargetFullRelease", None)
        if target is not None:
            latest = str(getattr(target, "Version", "") or target)
    except Exception:  # noqa: BLE001
        latest = ""
    notes = str(getattr(info, "ReleaseNotes", "") or "")
    return UpdateCheckResult(
        supported=True,
        has_update=True,
        current_version=app_version(),
        latest_version=latest,
        release_notes=notes,
        detail="Versi baru tersedia.",
    )


def download_updates(progress_callback: Optional[Callable[[int], None]] = None) -> Any:
    """Unduh pembaruan yang tersedia.

    ``progress_callback`` menerima nilai 0-100. Dipanggil dari thread.
    """
    manager = _build_update_manager()
    info = manager.check_for_updates()
    if info is None:
        raise RuntimeError("Tidak ada pembaruan untuk diunduh.")

    def _report(percent: int) -> None:
        if progress_callback is not None:
            progress_callback(int(percent))

    manager.download_updates(info, progress_callback=_report if progress_callback else None)
    return info


def apply_and_restart(restart_args: Optional[list] = None) -> None:
    """Pasang pembaruan yang sudah diunduh dan mulai ulang aplikasi.

    Proses tidak kembali setelah fungsi ini (aplikasi di-restart oleh
    Velopack). Dipanggil dari thread setelah unduhan selesai.
    """
    manager = _build_update_manager()
    info = manager.check_for_updates()
    if info is None:
        raise RuntimeError("Tidak ada pembaruan untuk dipasang.")
    if restart_args:
        manager.apply_updates_and_restart_with_args(info, restart_args)
    else:
        manager.apply_updates_and_restart(info)


def run_velopack_startup() -> None:
    """Jalankan logika startup Velopack di titik masuk (sebelum kode aplikasi).

    Sesuai ketentuan: ``multiprocessing.freeze_support()`` →
    ``velopack.App().run()`` → kode aplikasi. Di luar build termuat, fungsi
    ini no-op agar jalankan-dari-source tidak terpengaruh.
    """
    if not is_frozen():
        return
    try:
        import velopack
    except Exception:  # noqa: BLE001
        logger.warning("Modul velopack tidak tersedia; lanjut tanpa Velopack.")
        return
    try:
        app = velopack.App()
        app.set_auto_apply_on_startup(True)
        app.run()
    except Exception:  # noqa: BLE001
        logger.exception("Startup Velopack gagal; aplikasi tetap dijalankan.")
