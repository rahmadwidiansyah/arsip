"""Integrasi pembaruan aplikasi dengan aset unduhan pada GitHub Releases.

Alur sesuai ketentuan rilis:
- Windows mengunduh installer Velopack versi terbaru, lalu menjalankannya
  secara senyap setelah pemeriksaan versi di GitHub Releases.
- AppImage Linux diganti secara atomik di lokasi asal setelah unduhan.
- Build paket ``.deb`` (amd64/arm64) tidak memakai Velopack: pembaruan dicek
  dari GitHub Releases, diunduh sesuai arsitektur, diverifikasi checksum
  SHA-256 (``SHA256SUMS``), lalu dipasang melalui ``pkexec`` dengan
  ``apt-get install`` agar dependensi ikut terpasang (fallback ``dpkg -i``
  bila ``apt-get`` tidak tersedia).
- Pengecekan dijalankan di luar thread UI (panggilan sinkron ini dibungkus
  ``submit_task`` di lapisan UI).
- Di luar build termuat (jalankan dari source) semua operasi dilewati dan
  dilaporkan ``supported=False``.

Velopack hanya digunakan sebagai alat pembuat installer di CI; aset internal
Velopack tidak dipublikasikan.
"""

from __future__ import annotations

import hashlib
import logging
import os
import platform
import shutil
import stat
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

logger = logging.getLogger("ocr-arsip.updater")

# API release untuk pembaruan aset publik.
GITHUB_API_URL = "https://api.github.com/repos/rahmadwidiansyah/arsip"

# Jeda minimal antar pengecekan otomatis (detik). 6 jam sesuai ketentuan.
AUTO_CHECK_INTERVAL_SECONDS = 6 * 60 * 60

# Paket .deb dipasang nFPM ke /opt/ocr-arsip dan menandai metode pemasangan.
DEB_INSTALL_DIR = Path("/opt/ocr-arsip")
DEB_MARKER_PATH = Path("/usr/share/ocr-arsip/install-method")
DEB_CHECKSUM_ASSET = "SHA256SUMS"

# Path .deb yang sudah diunduh & diverifikasi, menunggu dipasang.
_pending_deb_path: Optional[Path] = None
_pending_installer_path: Optional[Path] = None

_HTTP_HEADERS = {
    "User-Agent": "ocr-arsip-updater",
    "Accept": "application/vnd.github+json",
}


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


@dataclass
class _DebRelease:
    """Metadata rilis GitHub yang relevan untuk pembaruan .deb."""

    tag: str
    version: str
    release_notes: str
    asset_name: str
    asset_url: str
    checksum_url: str


@dataclass
class _InstallerRelease:
    """Installer atau AppImage terbaru yang dipublikasikan untuk pengguna."""

    tag: str
    version: str
    release_notes: str
    asset_name: str
    asset_url: str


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


def is_deb_installed() -> bool:
    """Apakah aplikasi berjalan dari paket ``.deb`` yang dipasang sistem.

    Paket .deb memasang penanda ``/usr/share/ocr-arsip/install-method`` dan
    menaruh aplikasi di ``/opt/ocr-arsip``. Keduanya dicek agar build di folder
    lain tidak salah terdeteksi.
    """
    try:
        if DEB_MARKER_PATH.is_file():
            if DEB_MARKER_PATH.read_text(encoding="utf-8").strip() == "deb":
                return True
    except OSError:
        pass
    try:
        exe = Path(sys.executable).resolve()
        install_dir = DEB_INSTALL_DIR.resolve()
        return exe == install_dir or install_dir in exe.parents
    except OSError:
        return False


def _deb_arch(machine: Optional[str] = None) -> str:
    """Petakan arsitektur mesin ke nama arsitektur Debian (amd64/arm64)."""
    value = (machine or platform.machine() or "").strip().lower()
    if value in {"x86_64", "amd64"}:
        return "amd64"
    if value in {"aarch64", "arm64"}:
        return "arm64"
    raise RuntimeError(
        f"Arsitektur tidak didukung untuk paket .deb: {value or 'tidak diketahui'}"
    )


def _version_key(version: str) -> tuple[int, ...]:
    """Kunci perbandingan versi semver sederhana tanpa dependensi tambahan."""
    base = str(version or "").strip().lstrip("vV").split("-", 1)[0].split("+", 1)[0]
    parts: list[int] = []
    for chunk in base.split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def _fetch_latest_release_payload() -> dict:
    """Ambil metadata rilis terbaru (bukan draft/prerelease) dari GitHub API."""
    import httpx

    response = httpx.get(
        f"{GITHUB_API_URL}/releases/latest",
        headers=_HTTP_HEADERS,
        timeout=20.0,
        follow_redirects=True,
    )
    response.raise_for_status()
    payload = response.json()
    return payload if isinstance(payload, dict) else {}


def _fetch_text(url: str) -> str:
    import httpx

    response = httpx.get(
        url, headers=_HTTP_HEADERS, timeout=30.0, follow_redirects=True
    )
    response.raise_for_status()
    return response.text


def _download_file(
    url: str,
    destination: Path,
    progress_callback: Optional[Callable[[int], None]] = None,
) -> None:
    import httpx

    destination.parent.mkdir(parents=True, exist_ok=True)
    with httpx.stream(
        "GET",
        url,
        headers=_HTTP_HEADERS,
        timeout=60.0,
        follow_redirects=True,
    ) as response:
        response.raise_for_status()
        total = int(response.headers.get("content-length") or 0)
        downloaded = 0
        with open(destination, "wb") as handle:
            for chunk in response.iter_bytes(64 * 1024):
                if not chunk:
                    continue
                handle.write(chunk)
                downloaded += len(chunk)
                if progress_callback is not None and total > 0:
                    progress_callback(min(99, int(downloaded * 100 / total)))


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_checksum(checksum_text: str, filename: str) -> Optional[str]:
    """Ambil hash SHA-256 untuk ``filename`` dari isi file ``SHA256SUMS``."""
    for raw_line in checksum_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        digest, listed_name = parts
        listed_name = listed_name.strip().lstrip("*")
        if listed_name == filename or Path(listed_name).name == filename:
            return digest.strip()
    return None


def _get_latest_deb_release() -> _DebRelease:
    payload = _fetch_latest_release_payload()
    tag = str(payload.get("tag_name") or "").strip()
    version = tag.lstrip("vV")
    if not version:
        raise RuntimeError("Tag rilis terbaru tidak valid.")
    arch = _deb_arch()
    assets = [item for item in (payload.get("assets") or []) if isinstance(item, dict)]

    def _name(asset: dict) -> str:
        return str(asset.get("name") or "")

    expected_name = f"ocr-arsip_{version}_{arch}.deb"
    asset = next((item for item in assets if _name(item) == expected_name), None)
    if asset is None:
        asset = next(
            (
                item
                for item in assets
                if _name(item).startswith("ocr-arsip_")
                and _name(item).endswith(f"_{arch}.deb")
            ),
            None,
        )
    if asset is None:
        raise RuntimeError(
            f"Aset .deb untuk arsitektur {arch} tidak ditemukan di rilis {tag}."
        )
    checksum_asset = next(
        (item for item in assets if _name(item) == DEB_CHECKSUM_ASSET), None
    )
    if checksum_asset is None:
        raise RuntimeError(f"Aset {DEB_CHECKSUM_ASSET} tidak ditemukan di rilis {tag}.")

    asset_url = str(asset.get("browser_download_url") or "")
    checksum_url = str(checksum_asset.get("browser_download_url") or "")
    if not asset_url or not checksum_url:
        raise RuntimeError("URL unduhan aset .deb/checksum tidak lengkap.")
    return _DebRelease(
        tag=tag,
        version=version,
        release_notes=str(payload.get("body") or ""),
        asset_name=_name(asset),
        asset_url=asset_url,
        checksum_url=checksum_url,
    )


def _check_deb_for_updates() -> UpdateCheckResult:
    current = app_version()
    try:
        release = _get_latest_deb_release()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Pengecekan pembaruan .deb gagal: %s", exc)
        return UpdateCheckResult(
            supported=True,
            has_update=False,
            current_version=current,
            error=str(exc),
            detail="Pengecekan gagal (mungkin offline).",
        )
    if _version_key(release.version) <= _version_key(current):
        return UpdateCheckResult(
            supported=True,
            has_update=False,
            current_version=current,
            latest_version=release.version,
            detail="Sudah versi terbaru.",
        )
    return UpdateCheckResult(
        supported=True,
        has_update=True,
        current_version=current,
        latest_version=release.version,
        release_notes=release.release_notes,
        detail="Versi baru tersedia.",
    )


def _installer_asset_name(version: str) -> Optional[str]:
    if sys.platform == "win32":
        return f"OCRArsip-{version}-win-x64-Setup.exe"
    if sys.platform.startswith("linux") and os.environ.get("APPIMAGE"):
        return f"OCRArsip-{version}-linux-x64.AppImage"
    return None


def _get_latest_installer_release() -> _InstallerRelease:
    payload = _fetch_latest_release_payload()
    tag = str(payload.get("tag_name") or "").strip()
    version = tag.lstrip("vV")
    if not version:
        raise RuntimeError("Tag rilis terbaru tidak valid.")
    expected_name = _installer_asset_name(version)
    if expected_name is None:
        raise RuntimeError("Pembaruan otomatis tidak didukung untuk instalasi ini.")
    assets = [item for item in (payload.get("assets") or []) if isinstance(item, dict)]
    asset = next(
        (item for item in assets if str(item.get("name") or "") == expected_name),
        None,
    )
    if asset is None:
        raise RuntimeError(f"Aset {expected_name} tidak ditemukan di rilis {tag}.")
    asset_url = str(asset.get("browser_download_url") or "")
    if not asset_url:
        raise RuntimeError(f"URL unduhan {expected_name} tidak tersedia.")
    return _InstallerRelease(
        tag=tag,
        version=version,
        release_notes=str(payload.get("body") or ""),
        asset_name=expected_name,
        asset_url=asset_url,
    )


def _check_installer_for_updates() -> UpdateCheckResult:
    current = app_version()
    try:
        release = _get_latest_installer_release()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Pengecekan pembaruan gagal: %s", exc)
        return UpdateCheckResult(
            supported=True,
            has_update=False,
            current_version=current,
            error=str(exc),
            detail="Pengecekan gagal (mungkin offline).",
        )
    if _version_key(release.version) <= _version_key(current):
        return UpdateCheckResult(
            supported=True,
            has_update=False,
            current_version=current,
            latest_version=release.version,
            detail="Sudah versi terbaru.",
        )
    return UpdateCheckResult(
        supported=True,
        has_update=True,
        current_version=current,
        latest_version=release.version,
        release_notes=release.release_notes,
        detail="Versi baru tersedia.",
    )


def check_for_updates() -> UpdateCheckResult:
    """Cek ketersediaan versi baru.

    Aman dipanggil dari thread mana pun. Di luar build termuat, mengembalikan
    ``supported=False`` tanpa memicu error.
    """
    if not is_frozen():
        return UpdateCheckResult(
            supported=False,
            has_update=False,
            current_version=app_version(),
            detail="Dijalankan dari source; pengecekan pembaruan dilewati.",
        )
    if os.environ.get("OCR_ARSIP_SMOKE") == "1":
        return UpdateCheckResult(
            supported=False,
            has_update=False,
            current_version=app_version(),
            detail="Mode smoke; pengecekan pembaruan dilewati.",
        )
    if is_deb_installed():
        return _check_deb_for_updates()
    if _installer_asset_name(app_version()) is None:
        return UpdateCheckResult(
            supported=False,
            has_update=False,
            current_version=app_version(),
            detail="Instalasi ini tidak mendukung pembaruan otomatis.",
        )
    return _check_installer_for_updates()


def _download_deb_update(
    progress_callback: Optional[Callable[[int], None]] = None,
) -> dict:
    global _pending_deb_path
    release = _get_latest_deb_release()
    if _version_key(release.version) <= _version_key(app_version()):
        raise RuntimeError("Tidak ada pembaruan .deb untuk diunduh.")

    checksum_text = _fetch_text(release.checksum_url)
    expected = _parse_checksum(checksum_text, release.asset_name)
    if not expected:
        raise RuntimeError(
            f"Checksum untuk {release.asset_name} tidak ditemukan di {DEB_CHECKSUM_ASSET}."
        )

    from core.paths import CACHE_DIR

    updates_dir = Path(CACHE_DIR) / "updates"
    updates_dir.mkdir(parents=True, exist_ok=True)
    destination = updates_dir / release.asset_name
    partial = destination.with_name(f"{destination.name}.part")
    if partial.exists():
        partial.unlink()

    def _report(percent: int) -> None:
        if progress_callback is not None:
            progress_callback(int(percent))

    try:
        _download_file(release.asset_url, partial, progress_callback=_report)
        actual = _sha256_file(partial)
        if actual.lower() != expected.lower():
            raise RuntimeError(
                f"Checksum SHA-256 tidak cocok untuk {release.asset_name} "
                f"(diharapkan {expected}, didapat {actual})."
            )
        partial.replace(destination)
    except Exception:
        if partial.exists():
            partial.unlink()
        raise

    _pending_deb_path = destination
    _report(100)
    return {
        "package_format": "deb",
        "path": str(destination),
        "version": release.version,
    }


def download_updates(progress_callback: Optional[Callable[[int], None]] = None) -> Any:
    """Unduh pembaruan yang tersedia.

    ``progress_callback`` menerima nilai 0-100. Dipanggil dari thread.
    """
    if is_deb_installed():
        return _download_deb_update(progress_callback=progress_callback)
    release = _get_latest_installer_release()
    if _version_key(release.version) <= _version_key(app_version()):
        raise RuntimeError("Tidak ada pembaruan untuk diunduh.")

    from core.paths import CACHE_DIR

    global _pending_installer_path
    updates_dir = Path(CACHE_DIR) / "updates"
    destination = updates_dir / release.asset_name
    partial = destination.with_name(f"{destination.name}.part")
    if partial.exists():
        partial.unlink()

    def _report(percent: int) -> None:
        if progress_callback is not None:
            progress_callback(int(percent))

    try:
        _download_file(release.asset_url, partial, progress_callback=_report)
        partial.replace(destination)
    except Exception:
        if partial.exists():
            partial.unlink()
        raise
    _pending_installer_path = destination
    _report(100)
    return {
        "package_format": "windows-installer"
        if sys.platform == "win32"
        else "appimage",
        "path": str(destination),
        "version": release.version,
    }


def _deb_install_command(path: Path) -> list[str]:
    """Perintah pemasangan `.deb` dijalankan lewat ``pkexec``.

    ``apt-get install`` dipilih bila tersedia karena menyelesaikan dependensi
    paket dari repositori; ``dpkg -i`` tidak memasang dependensi yang belum
    ada. ``apt-get`` dipakai (bukan ``apt``) karena antarmuka CLI-nya stabil
    untuk skrip. Fallback ke ``dpkg -i`` hanya bila ``apt-get`` tidak ada.
    """
    apt_get = shutil.which("apt-get")
    if apt_get:
        # pkexec membersihkan environment, jadi DEBIAN_FRONTEND dioper lewat env.
        return [
            "pkexec",
            "env",
            "DEBIAN_FRONTEND=noninteractive",
            apt_get,
            "install",
            "-y",
            str(path),
        ]
    return ["pkexec", "dpkg", "-i", str(path)]


def _apply_deb_and_restart(restart_args: Optional[list] = None) -> None:
    global _pending_deb_path
    path = _pending_deb_path
    if path is None or not Path(path).is_file():
        raise RuntimeError(
            "Tidak ada pembaruan .deb yang sudah diunduh dan diverifikasi."
        )

    command = _deb_install_command(Path(path))
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False)
    except OSError as exc:
        raise RuntimeError(f"pkexec tidak dapat dijalankan: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(
            f"Pemasangan .deb gagal (kode {result.returncode}){': ' + detail if detail else ''}"
        )

    _pending_deb_path = None
    args = [sys.executable] + list(restart_args if restart_args else sys.argv[1:])
    os.execv(sys.executable, args)


def apply_and_restart(restart_args: Optional[list] = None) -> None:
    """Pasang pembaruan yang sudah diunduh dan mulai ulang aplikasi.

    Paket `.deb` memasang lalu mengganti proses. Installer Windows atau AppImage
    baru diluncurkan lalu fungsi kembali agar UI dapat menutup dengan rapi.
    Dipanggil dari thread utama setelah jendela disembunyikan.
    """
    if is_deb_installed():
        _apply_deb_and_restart(restart_args)
        return
    path = _pending_installer_path
    if path is None or not path.is_file():
        raise RuntimeError("Tidak ada pembaruan yang sudah diunduh.")
    if sys.platform == "win32":
        subprocess.Popen([str(path), "--silent"], close_fds=True)
        return
    if sys.platform.startswith("linux"):
        appimage = os.environ.get("APPIMAGE")
        if not appimage:
            raise RuntimeError("Lokasi AppImage yang sedang berjalan tidak diketahui.")
        current = Path(appimage).resolve()
        if not current.is_file():
            raise RuntimeError("Berkas AppImage yang sedang berjalan tidak ditemukan.")
        candidate = current.with_name(f".{current.name}.update")
        try:
            if candidate.exists():
                candidate.unlink()
            shutil.copy2(path, candidate)
            candidate.chmod(
                candidate.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
            )
            os.replace(candidate, current)
            args = [str(current)] + list(restart_args if restart_args else sys.argv[1:])
            subprocess.Popen(args, cwd=str(current.parent), close_fds=True)
        except Exception:
            if candidate.exists():
                candidate.unlink()
            raise
        return
    raise RuntimeError("Pembaruan otomatis tidak didukung untuk instalasi ini.")
