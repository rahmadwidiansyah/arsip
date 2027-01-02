"""Test updater berbasis aset rilis dan smoke test jendela utama."""

from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import core.updater as updater
from core.updater import (
    DEB_CHECKSUM_ASSET,
    UpdateCheckResult,
    _DebRelease,
    _deb_arch,
    _parse_checksum,
    _version_key,
)


class DebUpdaterTests(unittest.TestCase):
    def tearDown(self) -> None:
        updater._pending_deb_path = None
        updater._pending_installer_path = None

    def test_latest_installer_release_uses_versioned_windows_asset(self) -> None:
        payload = {
            "tag_name": "v0.4.0",
            "body": "Perbaikan.",
            "assets": [
                {
                    "name": "OCRArsip-0.4.0-win-x64-Setup.exe",
                    "browser_download_url": "https://example.test/installer.exe",
                },
                {"name": "RELEASES"},
                {"name": "old.nupkg"},
            ],
        }
        with (
            patch.object(updater.sys, "platform", "win32"),
            patch.object(
                updater, "_fetch_latest_release_payload", return_value=payload
            ),
        ):
            release = updater._get_latest_installer_release()
        self.assertEqual(release.version, "0.4.0")
        self.assertEqual(release.asset_name, "OCRArsip-0.4.0-win-x64-Setup.exe")
        self.assertEqual(release.asset_url, "https://example.test/installer.exe")

    def test_check_for_updates_detects_latest_windows_installer(self) -> None:
        payload = {
            "tag_name": "v0.4.0",
            "body": "Perbaikan.",
            "assets": [
                {
                    "name": "OCRArsip-0.4.0-win-x64-Setup.exe",
                    "browser_download_url": "https://example.test/installer.exe",
                }
            ],
        }
        with (
            patch.object(updater, "is_frozen", return_value=True),
            patch.object(updater, "is_deb_installed", return_value=False),
            patch.object(updater.sys, "platform", "win32"),
            patch.object(updater, "app_version", return_value="0.3.0"),
            patch.object(
                updater, "_fetch_latest_release_payload", return_value=payload
            ),
        ):
            result = updater.check_for_updates()
        self.assertTrue(result.has_update)
        self.assertEqual(result.latest_version, "0.4.0")
        self.assertEqual(result.release_notes, "Perbaikan.")

    def test_installer_update_download_is_saved_with_versioned_name(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        payload = {
            "tag_name": "v0.4.0",
            "assets": [
                {
                    "name": "OCRArsip-0.4.0-win-x64-Setup.exe",
                    "browser_download_url": "https://example.test/installer.exe",
                }
            ],
        }
        progress: list[int] = []

        def fake_download(url: str, destination: Path, progress_callback=None) -> None:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(b"installer")
            if progress_callback is not None:
                progress_callback(50)

        with (
            patch.object(updater.sys, "platform", "win32"),
            patch.object(updater, "app_version", return_value="0.3.0"),
            patch.object(
                updater, "_fetch_latest_release_payload", return_value=payload
            ),
            patch.object(updater, "_download_file", side_effect=fake_download),
            patch("core.paths.CACHE_DIR", Path(tmp.name)),
        ):
            info = updater.download_updates(progress_callback=progress.append)
        target = Path(tmp.name) / "updates" / "OCRArsip-0.4.0-win-x64-Setup.exe"
        self.assertEqual(info["package_format"], "windows-installer")
        self.assertEqual(Path(info["path"]), target)
        self.assertEqual(target.read_bytes(), b"installer")
        self.assertEqual(progress[-1], 100)
        self.assertEqual(updater._pending_installer_path, target)

    def test_latest_appimage_release_uses_versioned_linux_asset(self) -> None:
        payload = {
            "tag_name": "v0.4.0",
            "assets": [
                {
                    "name": "OCRArsip-0.4.0-linux-x64.AppImage",
                    "browser_download_url": "https://example.test/app.AppImage",
                }
            ],
        }
        with (
            patch.object(updater.sys, "platform", "linux"),
            patch.dict(os.environ, {"APPIMAGE": "/opt/OCRArsip.AppImage"}),
            patch.object(
                updater, "_fetch_latest_release_payload", return_value=payload
            ),
        ):
            release = updater._get_latest_installer_release()
        self.assertEqual(release.asset_name, "OCRArsip-0.4.0-linux-x64.AppImage")

    def test_apply_appimage_replaces_existing_file_and_starts_new_version(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        current = Path(tmp.name) / "OCRArsip.AppImage"
        current.write_bytes(b"old")
        downloaded = Path(tmp.name) / "OCRArsip-0.4.0-linux-x64.AppImage"
        downloaded.write_bytes(b"new")
        updater._pending_installer_path = downloaded

        with (
            patch.object(updater.sys, "platform", "linux"),
            patch.dict(os.environ, {"APPIMAGE": str(current)}),
            patch.object(updater.subprocess, "Popen") as popen,
            patch.object(updater.sys, "argv", [str(current), "--open"]),
        ):
            updater.apply_and_restart()

        self.assertEqual(current.read_bytes(), b"new")
        if os.name != "nt":
            self.assertTrue(current.stat().st_mode & 0o111)
        resolved = current.resolve()
        popen.assert_called_once_with(
            [str(resolved), "--open"],
            cwd=str(resolved.parent),
            close_fds=True,
        )

    def test_apply_windows_starts_versioned_installer_silently(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        installer = Path(tmp.name) / "OCRArsip-0.4.0-win-x64-Setup.exe"
        installer.write_bytes(b"installer")
        updater._pending_installer_path = installer
        with (
            patch.object(updater.sys, "platform", "win32"),
            patch.object(updater.subprocess, "Popen") as popen,
        ):
            updater.apply_and_restart()
        popen.assert_called_once_with([str(installer), "--silent"], close_fds=True)

    def test_deb_arch_hanya_amd64_dan_arm64(self) -> None:
        self.assertEqual(_deb_arch("x86_64"), "amd64")
        self.assertEqual(_deb_arch("amd64"), "amd64")
        self.assertEqual(_deb_arch("aarch64"), "arm64")
        self.assertEqual(_deb_arch("arm64"), "arm64")
        with self.assertRaises(RuntimeError):
            _deb_arch("i686")
        with self.assertRaises(RuntimeError):
            _deb_arch("armv7l")

    def test_version_key_dan_checksum_parser(self) -> None:
        self.assertGreater(_version_key("v0.2.0"), _version_key("0.1.10"))
        self.assertGreater(_version_key("0.1.10"), _version_key("0.1.9"))
        self.assertEqual(_version_key("0.1.1"), _version_key("v0.1.1"))
        digest = "a" * 64
        text = f"{digest}  ocr-arsip_0.2.0_amd64.deb\n{'b' * 64} *ocr-arsip_0.2.0_arm64.deb\n"
        self.assertEqual(_parse_checksum(text, "ocr-arsip_0.2.0_amd64.deb"), digest)
        self.assertEqual(_parse_checksum(text, "ocr-arsip_0.2.0_arm64.deb"), "b" * 64)
        self.assertIsNone(_parse_checksum(text, "tidak-ada.deb"))

    def test_is_deb_installed_deteksi_penanda_atau_folder_opt(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        marker = Path(tmp.name) / "install-method"
        marker.write_text("deb\n", encoding="utf-8")
        with (
            patch.object(updater, "DEB_MARKER_PATH", marker),
            patch.object(updater.sys, "executable", "/tmp/OCRArsip"),
        ):
            self.assertTrue(updater.is_deb_installed())

        marker.write_text("appimage\n", encoding="utf-8")
        with (
            patch.object(updater, "DEB_MARKER_PATH", marker),
            patch.object(updater.sys, "executable", "/tmp/OCRArsip"),
        ):
            self.assertFalse(updater.is_deb_installed())

        with (
            patch.object(updater, "DEB_MARKER_PATH", Path(tmp.name) / "tidak-ada"),
            patch.object(updater.sys, "executable", "/opt/ocr-arsip/OCRArsip"),
        ):
            self.assertTrue(updater.is_deb_installed())

    def test_check_for_updates_deb_mendeteksi_versi_baru(self) -> None:
        payload = {
            "tag_name": "v0.2.0",
            "body": "Perbaikan dan fitur baru.",
            "assets": [
                {
                    "name": "ocr-arsip_0.2.0_amd64.deb",
                    "browser_download_url": "https://example.test/ocr-arsip_0.2.0_amd64.deb",
                },
                {
                    "name": DEB_CHECKSUM_ASSET,
                    "browser_download_url": "https://example.test/SHA256SUMS",
                },
            ],
        }
        with (
            patch.object(updater, "is_frozen", return_value=True),
            patch.object(updater, "is_deb_installed", return_value=True),
            patch.object(updater, "app_version", return_value="0.1.1"),
            patch.object(updater, "_deb_arch", return_value="amd64"),
            patch.object(
                updater, "_fetch_latest_release_payload", return_value=payload
            ),
        ):
            result = updater.check_for_updates()
        self.assertTrue(result.supported)
        self.assertTrue(result.has_update)
        self.assertEqual(result.current_version, "0.1.1")
        self.assertEqual(result.latest_version, "0.2.0")
        self.assertIn("Perbaikan", result.release_notes)

    def test_check_for_updates_deb_sudah_terbaru_dan_offline(self) -> None:
        payload = {
            "tag_name": "v0.1.1",
            "assets": [
                {
                    "name": "ocr-arsip_0.1.1_amd64.deb",
                    "browser_download_url": "https://example.test/a.deb",
                },
                {
                    "name": DEB_CHECKSUM_ASSET,
                    "browser_download_url": "https://example.test/SHA256SUMS",
                },
            ],
        }
        with (
            patch.object(updater, "is_frozen", return_value=True),
            patch.object(updater, "is_deb_installed", return_value=True),
            patch.object(updater, "app_version", return_value="0.1.1"),
            patch.object(updater, "_deb_arch", return_value="amd64"),
            patch.object(
                updater, "_fetch_latest_release_payload", return_value=payload
            ),
        ):
            result = updater.check_for_updates()
        self.assertTrue(result.supported)
        self.assertFalse(result.has_update)
        self.assertEqual(result.error, "")

        with (
            patch.object(updater, "is_frozen", return_value=True),
            patch.object(updater, "is_deb_installed", return_value=True),
            patch.object(updater, "app_version", return_value="0.1.1"),
            patch.object(
                updater,
                "_fetch_latest_release_payload",
                side_effect=RuntimeError("offline"),
            ),
        ):
            failed = updater.check_for_updates()
        self.assertTrue(failed.supported)
        self.assertFalse(failed.has_update)
        self.assertIn("offline", failed.error)

    def test_check_for_updates_dilewati_di_mode_smoke(self) -> None:
        with (
            patch.object(updater, "is_frozen", return_value=True),
            patch.dict(os.environ, {"OCR_ARSIP_SMOKE": "1"}),
        ):
            result = updater.check_for_updates()
        self.assertFalse(result.supported)
        self.assertFalse(result.has_update)

    def test_download_updates_deb_verifikasi_checksum(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        content = b"paket deb palsu"
        digest = hashlib.sha256(content).hexdigest()
        release = _DebRelease(
            tag="v0.2.0",
            version="0.2.0",
            release_notes="",
            asset_name="ocr-arsip_0.2.0_amd64.deb",
            asset_url="https://example.test/ocr-arsip_0.2.0_amd64.deb",
            checksum_url="https://example.test/SHA256SUMS",
        )
        progress: list[int] = []

        def fake_download(url: str, destination: Path, progress_callback=None) -> None:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
            if progress_callback is not None:
                progress_callback(50)

        with (
            patch.object(updater, "is_deb_installed", return_value=True),
            patch.object(updater, "app_version", return_value="0.1.1"),
            patch.object(updater, "_get_latest_deb_release", return_value=release),
            patch.object(
                updater,
                "_fetch_text",
                return_value=f"{digest}  ocr-arsip_0.2.0_amd64.deb\n",
            ),
            patch.object(updater, "_download_file", side_effect=fake_download),
            patch("core.paths.CACHE_DIR", Path(tmp.name)),
        ):
            info = updater.download_updates(progress_callback=progress.append)

        target = Path(tmp.name) / "updates" / "ocr-arsip_0.2.0_amd64.deb"
        self.assertEqual(info["package_format"], "deb")
        self.assertEqual(info["path"], str(target))
        self.assertTrue(target.is_file())
        self.assertEqual(target.read_bytes(), content)
        self.assertEqual(progress[-1], 100)
        self.assertEqual(updater._pending_deb_path, target)

    def test_download_updates_deb_checksum_salah_ditolak(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        release = _DebRelease(
            tag="v0.2.0",
            version="0.2.0",
            release_notes="",
            asset_name="ocr-arsip_0.2.0_amd64.deb",
            asset_url="https://example.test/ocr-arsip_0.2.0_amd64.deb",
            checksum_url="https://example.test/SHA256SUMS",
        )

        def fake_download(url: str, destination: Path, progress_callback=None) -> None:
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(b"isi berubah")

        with (
            patch.object(updater, "is_deb_installed", return_value=True),
            patch.object(updater, "app_version", return_value="0.1.1"),
            patch.object(updater, "_get_latest_deb_release", return_value=release),
            patch.object(
                updater,
                "_fetch_text",
                return_value=f"{'0' * 64}  ocr-arsip_0.2.0_amd64.deb\n",
            ),
            patch.object(updater, "_download_file", side_effect=fake_download),
            patch("core.paths.CACHE_DIR", Path(tmp.name)),
        ):
            with self.assertRaises(RuntimeError):
                updater.download_updates()
        self.assertIsNone(updater._pending_deb_path)
        self.assertFalse(
            (Path(tmp.name) / "updates" / "ocr-arsip_0.2.0_amd64.deb").exists()
        )
        self.assertFalse(
            (Path(tmp.name) / "updates" / "ocr-arsip_0.2.0_amd64.deb.part").exists()
        )

    def test_apply_deb_memakai_pkexec_apt_get_lalu_restart(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        deb = Path(tmp.name) / "ocr-arsip_0.2.0_amd64.deb"
        deb.write_bytes(b"deb")
        updater._pending_deb_path = deb
        run_mock = SimpleNamespace(returncode=0, stdout="", stderr="")
        exec_calls: list[tuple] = []

        def fake_execv(path, args):
            exec_calls.append((path, args))

        with (
            patch.object(updater, "is_deb_installed", return_value=True),
            patch.object(updater.shutil, "which", return_value="/usr/bin/apt-get"),
            patch.object(updater.subprocess, "run", return_value=run_mock) as run,
            patch.object(updater.os, "execv", side_effect=fake_execv),
            patch.object(updater.sys, "argv", ["OCRArsip", "--flag"]),
        ):
            updater.apply_and_restart()

        command = run.call_args.args[0]
        self.assertEqual(
            command,
            [
                "pkexec",
                "env",
                "DEBIAN_FRONTEND=noninteractive",
                "/usr/bin/apt-get",
                "install",
                "-y",
                str(deb),
            ],
        )
        self.assertTrue(run.call_args.kwargs["check"] is False)
        self.assertEqual(len(exec_calls), 1)
        self.assertEqual(exec_calls[0][1], [updater.sys.executable, "--flag"])
        self.assertIsNone(updater._pending_deb_path)

    def test_apply_deb_fallback_dpkg_bila_apt_get_tidak_tersedia(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        deb = Path(tmp.name) / "ocr-arsip_0.2.0_amd64.deb"
        deb.write_bytes(b"deb")
        updater._pending_deb_path = deb
        run_mock = SimpleNamespace(returncode=0, stdout="", stderr="")

        with (
            patch.object(updater, "is_deb_installed", return_value=True),
            patch.object(updater.shutil, "which", return_value=None),
            patch.object(updater.subprocess, "run", return_value=run_mock) as run,
            patch.object(updater.os, "execv"),
            patch.object(updater.sys, "argv", ["OCRArsip"]),
        ):
            updater.apply_and_restart()

        self.assertEqual(
            run.call_args.args[0],
            ["pkexec", "dpkg", "-i", str(deb)],
        )

    def test_apply_deb_gagal_tidak_restart(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        deb = Path(tmp.name) / "ocr-arsip_0.2.0_amd64.deb"
        deb.write_bytes(b"deb")
        updater._pending_deb_path = deb
        failed = subprocess.CompletedProcess(
            ["pkexec"], 1, stdout="", stderr="izin ditolak"
        )
        with (
            patch.object(updater, "is_deb_installed", return_value=True),
            patch.object(updater.shutil, "which", return_value="/usr/bin/apt-get"),
            patch.object(updater.subprocess, "run", return_value=failed),
            patch.object(updater.os, "execv") as execv,
        ):
            with self.assertRaises(RuntimeError) as ctx:
                updater.apply_and_restart()
        self.assertIn("izin ditolak", str(ctx.exception))
        execv.assert_not_called()


class SmokeEntryTests(unittest.TestCase):
    def test_smoke_test_menjalankan_ocr_worker_dan_ui(self) -> None:
        import main as desktop_main

        with (
            patch("desktop.smoke.ocr_engine_smoke", return_value=(True, "ocr ok")),
            patch("desktop.smoke.worker_smoke", return_value=(True, "worker ok")),
            patch("desktop.smoke.ui_smoke", return_value=(True, "ui ok")),
        ):
            code = desktop_main.main(["--smoke"])
        self.assertEqual(code, 0)

    def test_smoke_test_gagal_bila_ui_gagal(self) -> None:
        import main as desktop_main

        with (
            patch("desktop.smoke.ocr_engine_smoke", return_value=(True, "ocr ok")),
            patch("desktop.smoke.worker_smoke", return_value=(True, "worker ok")),
            patch("desktop.smoke.ui_smoke", return_value=(False, "ui error")),
        ):
            code = desktop_main.main(["--smoke"])
        self.assertEqual(code, 1)

    def test_update_check_result_default(self) -> None:
        result = UpdateCheckResult(supported=False, has_update=False)
        self.assertFalse(result.ok)


if __name__ == "__main__":
    unittest.main()
