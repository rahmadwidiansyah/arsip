"""Test guardrail dan thread UI pada alur pembaruan di MainWindow."""

from __future__ import annotations

import os
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from core.references import MasterReferenceStatus  # noqa: E402
from core.updater import UpdateCheckResult  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402


def _wait_until(predicate, timeout: float = 3.0) -> bool:
    app = QApplication.instance() or QApplication([])
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.005)
    app.processEvents()
    return bool(predicate())


class UpdaterUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        cls.main_thread = threading.get_ident()

    def _make_window(self) -> MainWindow:
        present = MasterReferenceStatus(
            exists=True,
            path=Path("/tmp/master.xlsx"),
            message="Master referensi tersedia.",
            guidance="",
        )
        patches = [
            patch(
                "ui.main_window.MainWindow._maybe_check_updates_on_start",
                return_value=None,
            ),
            patch(
                "ui.pages.settings_global.SettingsGlobalPage.refresh_all",
                return_value=None,
            ),
            patch("core.engine.jobs.list_jobs", return_value=[]),
        ]
        for item in patches:
            item.start()
        self.addCleanup(lambda: [item.stop() for item in reversed(patches)])
        window = MainWindow(worker_controller=None, master_status=present)
        self.addCleanup(window.close)
        return window

    @staticmethod
    def _dirty_page(saved: list[str]) -> SimpleNamespace:
        return SimpleNamespace(
            has_unsaved_review=lambda: True,
            save_current_review=lambda: saved.append("save"),
            discard_current_review=lambda: saved.append("discard"),
        )

    def test_batal_pada_review_tidak_memulai_unduhan(self) -> None:
        window = self._make_window()
        saved: list[str] = []
        window.module_pages["uji"] = self._dirty_page(saved)

        with (
            patch.object(window, "_jobs_running_hint", return_value=False),
            patch.object(window, "_start_update_download") as start,
            patch(
                "PySide6.QtWidgets.QMessageBox.question",
                return_value=QMessageBox.StandardButton.Cancel,
            ),
        ):
            window._on_update_requested()

        start.assert_not_called()
        self.assertEqual(saved, [])

    def test_lanjut_setelah_review_disimpan_memulai_unduhan(self) -> None:
        window = self._make_window()
        saved: list[str] = []
        window.module_pages["uji"] = self._dirty_page(saved)

        with (
            patch.object(window, "_jobs_running_hint", return_value=False),
            patch.object(window, "_start_update_download") as start,
            patch(
                "PySide6.QtWidgets.QMessageBox.question",
                return_value=QMessageBox.StandardButton.Save,
            ),
        ):
            window._on_update_requested()

        start.assert_called_once()
        self.assertEqual(saved, ["save"])

    def test_coba_lagi_tetap_melewati_guardrail_review(self) -> None:
        window = self._make_window()
        saved: list[str] = []
        window.module_pages["uji"] = self._dirty_page(saved)

        with (
            patch.object(window, "_jobs_running_hint", return_value=False),
            patch.object(window, "_start_update_download") as start,
            patch(
                "PySide6.QtWidgets.QMessageBox.question",
                return_value=QMessageBox.StandardButton.Cancel,
            ),
        ):
            window._on_update_retry()

        start.assert_not_called()
        self.assertEqual(saved, [])

    def test_progres_unduhan_diproses_di_thread_utama(self) -> None:
        window = self._make_window()
        observed: list[tuple[int, int]] = []
        original = window.update_banner.show_download_progress

        def spy(percent: int) -> None:
            observed.append((int(percent), threading.get_ident()))
            original(percent)

        window.update_banner.show_download_progress = spy  # type: ignore[method-assign]
        window._apply_update_now = lambda: None  # type: ignore[method-assign]

        def fake_download(progress_callback=None):
            self.assertIsNotNone(progress_callback)
            progress_callback(37)
            return {"package_format": "deb"}

        with (
            patch("core.updater.download_updates", side_effect=fake_download),
            patch("core.updater.apply_and_restart"),
        ):
            window._start_update_download()
            ok = _wait_until(
                lambda: any(percent == 37 for percent, _ in observed)
                and not window._update_tasks
            )

        self.assertTrue(ok, "Progres unduhan tidak pernah diteruskan ke UI")
        self.assertTrue(
            all(tid == self.main_thread for _, tid in observed),
            f"Progres menyentuh widget dari thread lain: {observed}",
        )

    def test_apply_restart_dijalankan_di_thread_utama_setelah_ui_ditutup(self) -> None:
        window = self._make_window()
        window.show()
        self.app.processEvents()
        calls: list[dict[str, object]] = []

        def fake_apply() -> None:
            calls.append(
                {
                    "thread": threading.get_ident(),
                    "visible": window.isVisible(),
                }
            )
            raise RuntimeError("gagal pasang uji")

        def fake_download(progress_callback=None):
            if progress_callback is not None:
                progress_callback(10)
            return {"package_format": "deb"}

        with (
            patch("core.updater.download_updates", side_effect=fake_download),
            patch("core.updater.apply_and_restart", side_effect=fake_apply),
        ):
            window._start_update_download()
            ok = _wait_until(lambda: bool(calls))

        self.assertTrue(ok, "apply_and_restart tidak dipanggil")
        self.assertEqual(calls[0]["thread"], self.main_thread)
        self.assertFalse(calls[0]["visible"], "UI harus disembunyikan sebelum apply")
        self.assertTrue(window.isVisible())
        self.assertIn(
            "Pembaruan gagal diunduh",
            window.update_banner.info_label.text(),
        )

    def test_update_tertunda_memeriksa_review_dan_batal_tidak_mengunduh(self) -> None:
        window = self._make_window()
        window._show_update_available(
            UpdateCheckResult(
                supported=True,
                has_update=True,
                current_version="0.2.0",
                latest_version="0.2.1",
                release_notes="Perbaikan updater.",
            )
        )
        window._pending_update_after_jobs = True
        window.update_banner.show_blocked_by_jobs()
        saved: list[str] = []
        window.module_pages["uji"] = self._dirty_page(saved)

        with (
            patch.object(window, "_jobs_running_hint", return_value=False),
            patch.object(window, "_start_update_download") as start,
            patch(
                "PySide6.QtWidgets.QMessageBox.question",
                return_value=QMessageBox.StandardButton.Cancel,
            ),
        ):
            window.on_jobs_finished_check()

        start.assert_not_called()
        self.assertFalse(window._pending_update_after_jobs)
        self.assertEqual(saved, [])
        self.assertEqual(window.update_banner._mode, "idle")
        self.assertIn("0.2.1", window.update_banner.info_label.text())

    def test_update_tertunda_lanjut_setelah_review_disimpan(self) -> None:
        window = self._make_window()
        window._show_update_available(
            UpdateCheckResult(
                supported=True,
                has_update=True,
                current_version="0.2.0",
                latest_version="0.2.1",
            )
        )
        window._pending_update_after_jobs = True
        window.update_banner.show_blocked_by_jobs()
        saved: list[str] = []
        window.module_pages["uji"] = self._dirty_page(saved)

        with (
            patch.object(window, "_jobs_running_hint", return_value=False),
            patch.object(window, "_start_update_download") as start,
            patch(
                "PySide6.QtWidgets.QMessageBox.question",
                return_value=QMessageBox.StandardButton.Discard,
            ),
        ):
            window.on_jobs_finished_check()

        start.assert_called_once()
        self.assertFalse(window._pending_update_after_jobs)
        self.assertEqual(saved, ["discard"])


if __name__ == "__main__":
    unittest.main()
