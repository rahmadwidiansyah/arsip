"""Test kerangka UI PySide6, registry modul, dan Pengaturan Global (headless)."""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from core.references import MasterReferenceStatus  # noqa: E402
from modules import get_module, list_modules  # noqa: E402
from core.engine.llm.pool import manager as ai_manager  # noqa: E402
from ui.pages.ai_account_dialog import AccountDialog  # noqa: E402
from ui.pages.settings_global import SettingsGlobalPage  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402


ACCOUNT = {
    "id": 7,
    "provider": "gemini",
    "alias": "Akun Uji",
    "base_url": "",
    "is_active": True,
    "is_valid": True,
    "priority": 1,
    "health_status": "unknown",
    "key_suffix": "1234",
    "key_configured": True,
    "last_tested_at": None,
    "last_test_status": "",
    "last_test_message": "",
    "last_discovery_at": None,
    "discovery_status": "live",
    "consecutive_failures": 0,
    "cooldown_until": None,
    "in_cooldown": False,
    "model_count": 2,
}

MODELS = [
    {
        "id": 101,
        "account_id": 7,
        "model_id": "gemini-2.5-flash",
        "display_name": "Gemini 2.5 Flash",
        "supports_generate": True,
        "category": "text_generation",
        "variant": "flash",
        "release_channel": "stable",
        "free_tier": "free",
        "is_eligible": True,
        "is_enabled": True,
        "failure_count": 0,
        "last_error": "",
        "last_seen_at": None,
        "input_token_limit": None,
        "output_token_limit": None,
    },
    {
        "id": 102,
        "account_id": 7,
        "model_id": "gemini-2.5-pro",
        "display_name": "Gemini 2.5 Pro",
        "supports_generate": True,
        "category": "text_generation",
        "variant": "pro",
        "release_channel": "stable",
        "free_tier": "paid",
        "is_eligible": True,
        "is_enabled": True,
        "failure_count": 2,
        "last_error": "rate limit",
        "last_seen_at": None,
        "input_token_limit": None,
        "output_token_limit": None,
    },
]

ROUTING = {
    "mode": "manual",
    "free_policy": "free_only",
    "allow_paid_fallback": False,
    "max_candidates": 6,
    "max_attempts": 4,
    "primary_provider": "gemini",
    "primary_model": "gemini-2.5-flash",
    "fallback_models": ["gemini-2.5-pro", "Coding"],
    "updated_at": 0.0,
}

SECRET_STATUS = {
    "backend": "fernet",
    "label": "Fallback Fernet lokal",
    "detail": "Keyring tidak tersedia. Rahasia disimpan terenkripsi.",
}

TELEGRAM = {
    "enabled": False,
    "chat_id": "",
    "notify_finished": True,
    "notify_failed": True,
    "token_configured": True,
    "token_suffix": "abcd",
    "last_sent_at": None,
    "last_error": "",
    "updated_at": 0.0,
}

RESOLVE = {
    "candidates": [
        {
            "account_id": 7,
            "alias": "Akun Uji",
            "provider": "gemini",
            "model_id": "gemini-2.5-flash",
            "free_tier": "free",
            "score": 100,
        },
        {
            "account_id": 8,
            "alias": "OpenAI Lokal",
            "provider": "openai_compatible",
            "model_id": "gpt-4o-mini",
            "free_tier": "unknown",
            "score": 50,
        },
    ],
    "skipped": [
        {
            "provider": "gemini",
            "model": "gemini-2.5-pro",
            "reason": "difilter kebijakan model gratis",
        },
    ],
    "method": "auto",
    "routing": dict(ROUTING),
}


class ModuleRegistryTests(unittest.TestCase):
    def test_builtin_modules_are_registered_in_order(self) -> None:
        modules = list_modules()
        self.assertEqual([module.id for module in modules], ["tu", "sekre", "humas"])
        self.assertEqual(
            [module.name for module in modules], ["Tata Usaha", "Sekretariat", "Humas"]
        )
        self.assertEqual(get_module("humas").status_label, "Kartu persiapan")
        self.assertTrue(all(module.description for module in modules))
        with self.assertRaises(KeyError):
            get_module("tidak-ada")


class UiHeadlessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _patch_manager(self):
        from unittest.mock import patch

        return (
            patch(
                "ui.pages.settings_global.secret_backend_status",
                return_value=dict(SECRET_STATUS),
            ),
            patch.object(ai_manager, "list_accounts", return_value=[dict(ACCOUNT)]),
            patch.object(
                ai_manager, "list_models", return_value=[dict(m) for m in MODELS]
            ),
            patch.object(ai_manager, "get_routing", return_value=dict(ROUTING)),
            patch(
                "ui.pages.settings_global.telegram_get_public_settings",
                return_value=dict(TELEGRAM),
            ),
            patch(
                "ui.pages.settings_global.routing_resolve", return_value=dict(RESOLVE)
            ),
            patch(
                "ui.pages.settings_global.probe_ocr_engine",
                return_value={"ok": True, "api": "rapidocr_v2"},
            ),
        )

    def test_module_pages_can_be_created(self) -> None:
        for module in list_modules():
            page = module.create_page()
            self.assertIsNotNone(page)
            page.deleteLater()
        self.app.processEvents()

    def test_pdf_viewer_handles_valid_pdf_zoom_and_missing_cache(self) -> None:
        import pymupdf
        import tempfile
        from pathlib import Path

        from ui.widgets.pdf_viewer import PdfViewerWidget

        with tempfile.TemporaryDirectory() as td:
            pdf_path = Path(td) / "dua-halaman.pdf"
            doc = pymupdf.open()
            try:
                doc.new_page()
                doc.new_page()
                doc.save(pdf_path)
            finally:
                doc.close()

            viewer = PdfViewerWidget()
            self.addCleanup(viewer.deleteLater)
            viewer.resize(520, 520)
            viewer.show()
            self.app.processEvents()
            viewer.load_pdf(pdf_path)
            self.assertEqual(viewer.page_count(), 2)
            self.assertEqual(viewer.current_page(), 1)
            self.assertTrue(viewer._fit_mode)
            self.assertLess(viewer.zoom_factor(), 1.0)
            viewer.set_page(2)
            self.assertEqual(viewer.current_page(), 2)
            zoom_before = viewer.zoom_factor()
            viewer.zoom_in()
            self.assertFalse(viewer._fit_mode)
            self.assertGreater(viewer.zoom_factor(), zoom_before)
            viewer.zoom_fit()
            self.assertTrue(viewer._fit_mode)
            self.assertAlmostEqual(viewer.zoom_factor(), zoom_before, places=2)
            viewer.clear()
            self.assertEqual(viewer.page_count(), 0)

            calls: list[bool] = []
            viewer.load_pdf(
                Path("/nonexistent/arsip-hilang.pdf"),
                missing_hint="PDF cache tidak ditemukan.",
                on_redownload=lambda: calls.append(True),
            )
            self.assertEqual(viewer.page_count(), 0)
            self.assertIn("tidak ditemukan", viewer.missing_message())
            self.assertTrue(viewer.redownload_button().isEnabled())
            viewer.redownload_button().click()
            self.assertEqual(calls, [True])

    def test_module_workspace_shell_switches_tabs_and_emits_back(self) -> None:
        from PySide6.QtWidgets import QLabel

        from ui.widgets.module_shell import ModuleWorkspaceShell

        back_calls: list[bool] = []
        shell = ModuleWorkspaceShell(
            title="Tata Usaha",
            subtitle="Modul arsip TU",
            on_back=lambda: back_calls.append(True),
        )
        self.addCleanup(shell.deleteLater)

        shell.add_tab("dashboard", "Dashboard", QLabel("dashboard"))
        shell.add_tab("tasks", "Tugas", QLabel("tasks"))
        self.assertEqual(shell.current_tab_key(), "dashboard")

        shell.set_current_tab("tasks")
        self.assertEqual(shell.current_tab_key(), "tasks")
        shell.set_current_tab("tidak-ada")  # harus aman (diabaikan)
        self.assertEqual(shell.current_tab_key(), "tasks")

        shell.back_button().click()
        self.assertEqual(back_calls, [True])

    def test_apply_theme_supports_light_and_dark_palettes(self) -> None:
        from ui.theme import PALETTES, apply_theme

        self.assertIn("light", PALETTES)
        self.assertIn("dark", PALETTES)
        self.assertEqual(PALETTES["light"]["accent"], "#2F55A4")
        self.assertEqual(PALETTES["dark"]["navy"], "#17213C")
        self.assertEqual(PALETTES["light"]["sidebar"], "#1F3566")
        self.assertEqual(PALETTES["dark"]["sidebar"], "#17213C")
        self.assertEqual(apply_theme(self.app, mode="dark"), "dark")
        self.assertIn(PALETTES["dark"]["paper"], self.app.styleSheet())
        self.assertEqual(apply_theme(self.app, mode="sepia"), "light")
        self.assertIn(PALETTES["light"]["paper"], self.app.styleSheet())
        self.assertEqual(apply_theme(self.app, mode="light"), "light")

    def test_settings_page_shows_accounts_models_routing_and_toggles_model(
        self,
    ) -> None:
        from unittest.mock import patch

        calls: list[tuple[int, bool]] = []
        patches = self._patch_manager()
        patches += (
            patch.object(
                ai_manager,
                "set_model_enabled",
                side_effect=lambda model_id, enabled: calls.append((model_id, enabled)),
            ),
        )
        for item in patches:
            item.start()
        self.addCleanup(lambda: [item.stop() for item in reversed(patches)])

        page = SettingsGlobalPage()
        self.addCleanup(page.deleteLater)

        self.assertEqual(page.secret_badge.text(), "Fallback Fernet lokal")
        self.assertIn("config/settings.json", page.secret_detail_label.text())
        self.assertEqual(page.accounts_table.rowCount(), 1)
        self.assertEqual(page.accounts_table.item(0, 0).text(), "Akun Uji")
        self.assertEqual(page.accounts_table.item(0, 1).text(), "Gemini")
        self.assertEqual(page.accounts_table.item(0, 2).text(), "Siap")
        self.assertEqual(page.accounts_table.item(0, 3).text(), "2")
        self.assertEqual(page.accounts_table.item(0, 5).text(), "•••• 1234")
        self.assertEqual(page.models_table.rowCount(), 2)

        first_model = page.models_table.item(0, 4)
        self.assertEqual(first_model.checkState(), Qt.CheckState.Checked)
        page._on_model_item_clicked(first_model)
        self.assertEqual(calls, [(101, False)])
        self.assertEqual(first_model.checkState(), Qt.CheckState.Unchecked)
        page._on_model_item_clicked(first_model)
        self.assertEqual(calls, [(101, False), (101, True)])

        page.models_filter.setText("pro")
        self.assertEqual(page.models_table.rowCount(), 1)
        self.assertEqual(page.models_table.item(0, 0).text(), "gemini-2.5-pro")

        self.assertEqual(page.routing_mode_combo.currentData(), "manual")
        self.assertEqual(page.routing_policy_combo.currentData(), "free_only")
        self.assertFalse(page.routing_allow_paid_check.isChecked())
        self.assertEqual(page.routing_max_candidates_spin.value(), 6)
        self.assertEqual(page.routing_max_attempts_spin.value(), 4)
        self.assertEqual(page.routing_primary_provider_combo.currentData(), "gemini")
        self.assertEqual(page.routing_primary_model_edit.text(), "gemini-2.5-flash")
        self.assertEqual(page.routing_fallback_edit.text(), "gemini-2.5-pro, Coding")

    def test_settings_page_empty_accounts_state(self) -> None:
        from unittest.mock import patch

        with (
            patch(
                "ui.pages.settings_global.secret_backend_status",
                return_value=dict(SECRET_STATUS),
            ),
            patch.object(ai_manager, "list_accounts", return_value=[]),
            patch.object(ai_manager, "list_models", return_value=[]),
            patch.object(ai_manager, "get_routing", return_value=dict(ROUTING)),
            patch(
                "ui.pages.settings_global.telegram_get_public_settings",
                return_value=dict(TELEGRAM),
            ),
            patch(
                "ui.pages.settings_global.routing_resolve", return_value=dict(RESOLVE)
            ),
            patch(
                "ui.pages.settings_global.probe_ocr_engine",
                return_value={"ok": True, "api": "rapidocr_v2"},
            ),
        ):
            page = SettingsGlobalPage()
            self.addCleanup(page.deleteLater)
            self.assertEqual(page.accounts_table.rowCount(), 0)
            self.assertFalse(page.accounts_empty.isHidden())
            self.assertEqual(page.models_table.rowCount(), 0)
            self.assertFalse(page.edit_btn.isEnabled())
            self.assertFalse(page.test_btn.isEnabled())

    def test_settings_page_shows_active_routing_candidates_and_telegram_tab(
        self,
    ) -> None:
        import time

        from unittest.mock import patch

        saved: list[dict] = []
        test_calls: list[dict] = []
        patches = self._patch_manager()
        patches += (
            patch(
                "ui.pages.settings_global.telegram_save_settings",
                side_effect=lambda payload: saved.append(dict(payload))
                or dict(TELEGRAM),
            ),
            patch(
                "ui.pages.settings_global.telegram_test_connection",
                side_effect=lambda payload=None: test_calls.append(dict(payload or {}))
                or {"ok": True, "message": "terkirim"},
            ),
        )
        for item in patches:
            item.start()
        self.addCleanup(lambda: [item.stop() for item in reversed(patches)])

        page = SettingsGlobalPage()
        self.addCleanup(page.deleteLater)

        self.assertEqual(
            [page.tabs.tabText(i) for i in range(page.tabs.count())],
            [
                "Akun dan Model",
                "Routing AI",
                "Notifikasi Telegram",
                "Tampilan, OCR dan Data",
            ],
        )

        # Kandidat aktif routing dirender
        candidate_texts = [
            page.routing_candidates.item(i).text()
            for i in range(page.routing_candidates.count())
        ]
        self.assertIn("gemini-2.5-flash", " ".join(candidate_texts))
        self.assertIn("gpt-4o-mini", " ".join(candidate_texts))
        self.assertIn(
            "difilter kebijakan model gratis", page.routing_skipped_label.text()
        )

        # Tab Telegram: muat, simpan, tes kirim (async)
        self.assertTrue(page.telegram_enabled_check.isEnabled())
        self.assertIn("abcd", page.telegram_token_suffix.text())
        page.telegram_enabled_check.setChecked(True)
        page.telegram_chat_edit.setText("-100123")
        page.save_telegram()
        self.assertEqual(saved[-1]["chat_id"], "-100123")
        self.assertTrue(saved[-1]["enabled"])
        self.assertIn("disimpan", page.telegram_status_label.text())

        page.telegram_test_btn.click()
        for _ in range(400):
            self.app.processEvents()
            time.sleep(0.01)
            text = page.telegram_status_label.text().lower()
            if "tes" in text or "gagal" in text:
                break
        self.assertEqual(len(test_calls), 1)
        self.assertEqual(test_calls[0].get("chat_id"), "-100123")
        self.assertIn("tes", page.telegram_status_label.text().lower())

    def test_settings_page_backup_restore_and_ocr_status(self) -> None:
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as td:
            zip_path = Path(td) / "backup.zip"
            zip_path.write_bytes(b"PK")
            saved: list[dict] = []
            patches = self._patch_manager()
            patches += (
                patch(
                    "ui.pages.settings_global.create_backup_archive",
                    return_value=zip_path,
                ),
                patch(
                    "ui.pages.settings_global.restore_backup_archive",
                    return_value={
                        "ok": True,
                        "restored_files": ["config/settings.json"],
                        "count": 1,
                    },
                ),
                patch(
                    "ui.pages.settings_global.save_core_settings",
                    side_effect=lambda s: saved.append(dict(s)) or s,
                ),
            )
            for item in patches:
                item.start()
            self.addCleanup(lambda: [item.stop() for item in reversed(patches)])

            page = SettingsGlobalPage()
            self.addCleanup(page.deleteLater)

            # Tampilan: tema + path data
            self.assertEqual(page.theme_combo.count(), 2)
            self.assertIn("data", page.paths_label.text().lower())

            # Probe OCR (patched, sinkron)
            page.ocr_probe_and_apply()
            self.assertIn("rapidocr_v2", page.ocr_status_label.text())

            # Backup & restore (patched)
            created = page.create_backup()
            self.assertEqual(created, zip_path)
            page._on_backup_created(created)
            self.assertIn("backup dibuat", page.backup_status_label.text().lower())

            restored = page.restore_backup(zip_path)
            self.assertTrue(restored["ok"])
            page._on_restored(restored)
            self.assertIn("1", page.backup_status_label.text())

            # Pilih tema gelapkan: persist via save_core_settings (patched)
            page.theme_combo.setCurrentIndex(0)
            page.theme_combo.setCurrentIndex(1)
            self.assertEqual(saved[-1], {"theme": "dark"})

    def test_main_window_navigation_banner_and_worker_status(self) -> None:
        from unittest.mock import patch

        missing = MasterReferenceStatus(
            exists=False,
            path=__import__("pathlib").Path("/tmp/tidak-ada-master.xlsx"),
            message="Master referensi belum ditemukan.",
            guidance="Letakkan workbook master di config/master_reference.xlsx.",
        )
        patches = self._patch_manager()
        # Data ringkasan Beranda di-patch agar tidak menyentuh DB asli.
        patches += (
            patch("core.engine.jobs.list_jobs", return_value=[]),
            patch(
                "core.engine.dib_export.get_output_state_from_db",
                return_value={"total_rows": 0, "last_row": None},
            ),
            patch.object(
                __import__("modules.sekre.service", fromlist=["service"]).service,
                "list_bundles",
                return_value=[],
            ),
        )
        for item in patches:
            item.start()
        self.addCleanup(lambda: [item.stop() for item in reversed(patches)])

        window = MainWindow(worker_controller=None, master_status=missing)
        self.addCleanup(window.close)
        self.assertEqual(
            [entry["key"] for entry in window._nav_entries],
            ["home", "settings"],
        )
        self.assertEqual(window.current_page_key(), "home")
        self.assertEqual(set(window.home_page.module_cards), {"tu", "sekre", "humas"})

        def global_active() -> list[str]:
            return [
                key for key, button in window._nav_buttons.items() if button.isChecked()
            ] + [
                f"module:{key}"
                for key, button in window._global_module_buttons.items()
                if button.isChecked()
            ]

        self.assertEqual(global_active(), ["home"])
        # PR 3: peringatan master berscope modul TU; Beranda tidak memaksanya.
        self.assertTrue(window.warning_banner.isHidden())
        self.assertIn("config/master_reference.xlsx", window.warning_guidance.text())
        self.assertEqual(
            window.master_status_label.text(), "Master referensi belum ada"
        )
        self.assertEqual(window.worker_status_label.text(), "Worker belum dijalankan")

        window.show()
        self.app.processEvents()
        self.assertTrue(window.warning_banner.isHidden())

        # Klik pill Tata Usaha -> workspace modul TU; banner master muncul di sini.
        window.home_page.module_cards["tu"].click()
        self.app.processEvents()
        self.assertIsNot(window.stack.currentWidget(), window.home_page)
        tu_page = window.module_pages.get("tu")
        self.assertIsNotNone(tu_page)
        self.assertEqual(global_active(), ["module:tu"])
        self.assertTrue(window.warning_banner.isVisible())
        window.show_home()
        self.app.processEvents()
        self.assertIs(window.stack.currentWidget(), window.home_page)
        self.assertEqual(global_active(), ["home"])
        self.assertTrue(window.warning_banner.isHidden())

        # Tombol sidebar beralih hanya antara terang dan gelap, selaras dengan Settings.
        with (
            patch(
                "core.settings.load_public_settings", return_value={"theme": "light"}
            ),
            patch(
                "ui.main_window.load_public_settings", return_value={"theme": "light"}
            ),
        ):
            window._theme = "light"
            saved: dict = {}
            with patch(
                "ui.main_window.save_settings",
                side_effect=lambda s: saved.update(s) or True,
            ):
                window.toggle_theme()
                self.assertEqual(window.current_theme(), "dark")
                self.assertEqual(saved.get("theme"), "dark")
                self.assertEqual(window.settings_page.theme_combo.currentData(), "dark")
                window.toggle_theme()
                self.assertEqual(window.current_theme(), "light")
                self.assertEqual(saved.get("theme"), "light")
                with (
                    patch("ui.pages.settings_global.apply_theme"),
                    patch("ui.pages.settings_global.save_core_settings"),
                ):
                    dark_index = window.settings_page.theme_combo.findData("dark")
                    window.settings_page.theme_combo.setCurrentIndex(dark_index)
                    self.assertEqual(window.current_theme(), "dark")
                    self.assertEqual(window.theme_button.text(), "Mode Terang")
                    window.toggle_theme()
                    self.assertEqual(window.current_theme(), "light")
                    self.assertEqual(saved.get("theme"), "light")

        # Toggle sidebar collapse/expand (lebar 232 / 72 sesuai PR 3)
        self.assertFalse(window.is_sidebar_collapsed())
        window.sidebar_toggle_btn.click()
        self.app.processEvents()
        self.assertTrue(window.is_sidebar_collapsed())
        self.assertEqual(window._sidebar.width(), 72)
        self.assertTrue(window._brand_block.isHidden())
        window.sidebar_toggle_btn.click()
        self.app.processEvents()
        self.assertFalse(window.is_sidebar_collapsed())
        self.assertEqual(window._sidebar.width(), 232)
        self.assertFalse(window._brand_block.isHidden())

        window.open_settings()
        self.assertIs(window.stack.currentWidget(), window.settings_page)
        self.assertEqual(global_active(), ["settings"])
        window.close()
        self.app.processEvents()

    def test_sidebar_ciut_ikon_menu_aktif_memakai_warna_aktif(self) -> None:
        from unittest.mock import patch

        from PySide6.QtCore import QSize
        from PySide6.QtGui import QColor

        from ui.main_window import MainWindow
        from ui.theme import PALETTES

        missing = MasterReferenceStatus(
            exists=True,
            path=__import__("pathlib").Path("/tmp/master-ada.xlsx"),
            message="Master referensi tersedia.",
            guidance="",
        )
        patches = list(self._patch_manager()) + [
            patch("core.engine.jobs.list_jobs", return_value=[]),
            patch(
                "core.engine.dib_export.get_output_state_from_db",
                return_value={"total_rows": 0, "last_row": None},
            ),
            patch.object(
                __import__("modules.sekre.service", fromlist=["service"]).service,
                "list_bundles",
                return_value=[],
            ),
            patch("modules.sekre.service.service.list_jobs", return_value=[]),
            patch("modules.tu.service.service.list_jobs", return_value=[]),
        ]
        for item in patches:
            item.start()
        self.addCleanup(lambda: [item.stop() for item in reversed(patches)])

        def dominan(button) -> QColor:
            image = button.icon().pixmap(QSize(32, 32)).toImage()
            counts: dict[tuple[int, int, int], int] = {}
            for y in range(image.height()):
                for x in range(image.width()):
                    color = image.pixelColor(x, y)
                    if color.alpha() > 200:
                        key = (color.red(), color.green(), color.blue())
                        counts[key] = counts.get(key, 0) + 1
            self.assertTrue(counts, "ikon harus punya piksel tampak")
            rgb = max(counts, key=counts.get)
            return QColor(*rgb)

        def rgb(hex_color: str) -> tuple[int, int, int]:
            c = QColor(hex_color)
            return (c.red(), c.green(), c.blue())

        window = MainWindow(worker_controller=None, master_status=missing)
        self.addCleanup(window.close)
        home_btn = window._nav_buttons["home"]
        self.assertTrue(home_btn.isChecked())
        window.sidebar_toggle_btn.click()
        self.app.processEvents()
        self.assertTrue(window.is_sidebar_collapsed())
        self.assertEqual(home_btn.text(), "")
        for mode in ("light", "dark"):
            with patch("ui.main_window.active_palette", return_value=PALETTES[mode]):
                window._theme = mode
                window._sync_theme_button()
                active = rgb(PALETTES[mode]["sidebar_active_text"])
                inactive = rgb(PALETTES[mode]["sidebar_text"])
                self.assertNotEqual(active, inactive)
                self.assertEqual(
                    (
                        dominan(home_btn).red(),
                        dominan(home_btn).green(),
                        dominan(home_btn).blue(),
                    ),
                    active,
                )
                self.assertEqual(
                    (
                        dominan(window._nav_buttons["settings"]).red(),
                        dominan(window._nav_buttons["settings"]).green(),
                        dominan(window._nav_buttons["settings"]).blue(),
                    ),
                    inactive,
                )
                # Menu subhalaman modul aktif juga memakai warna aktif saat ciut.
                window.open_module("tu")
                self.app.processEvents()
                active_module_btn = next(
                    b for b in window._module_nav_buttons.values() if b.isChecked()
                )
                self.assertEqual(active_module_btn.text(), "")
                self.assertEqual(
                    (
                        dominan(active_module_btn).red(),
                        dominan(active_module_btn).green(),
                        dominan(active_module_btn).blue(),
                    ),
                    active,
                )
                window.show_home()
                self.app.processEvents()

    def test_first_run_wizard_can_skip_all_steps(self) -> None:
        from unittest.mock import patch

        from ui.pages.first_run_wizard import FirstRunWizard

        with patch.object(ai_manager, "list_accounts", return_value=[]):
            wizard = FirstRunWizard()
        self.addCleanup(wizard.deleteLater)
        for _ in range(3):
            wizard.skip_button().click()
            self.app.processEvents()
        self.assertIn(wizard.result(), (0, 1))
        wizard.accept()
        self.app.processEvents()

    def test_first_run_wizard_saves_account_and_runs_real_connection_test(self) -> None:
        from unittest.mock import patch

        from ui.pages.first_run_wizard import FirstRunWizard

        created: list[dict] = []
        tested: list[int] = []

        def fake_submit(fn, **kwargs):
            result = fn()
            if kwargs.get("on_success") is not None:
                kwargs["on_success"](result)
            if kwargs.get("on_finished") is not None:
                kwargs["on_finished"]()
            return None

        with (
            patch.object(
                ai_manager,
                "create_account",
                side_effect=lambda **kw: created.append(kw) or {"id": 42, **kw},
            ),
            patch.object(
                ai_manager,
                "test_account",
                side_effect=lambda aid: tested.append(aid)
                or {"ok": True, "model": "gemini-2.5-flash", "latency_ms": 120},
            ),
            patch("ui.pages.first_run_wizard.submit_task", side_effect=fake_submit),
        ):
            wizard = FirstRunWizard()
            self.addCleanup(wizard.deleteLater)
            wizard.alias_edit.setText("Akun Kantor")
            wizard.api_key_edit.setText("AIza-test-key")
            wizard.next_button().click()
            self.assertEqual(wizard.current_step(), 1)
            self.assertEqual(len(created), 1)
            self.assertEqual(created[0]["alias"], "Akun Kantor")
            self.assertEqual(created[0]["api_key"], "AIza-test-key")

            wizard.test_btn.click()
            self.assertEqual(tested, [42])
            self.assertIn("berhasil", wizard.test_status.text().lower())
            self.assertIn("gemini-2.5-flash", wizard.test_status.text())

    def test_main_window_with_existing_master_hides_banner(self) -> None:
        present = MasterReferenceStatus(
            exists=True,
            path=__import__("pathlib").Path("/tmp/master.xlsx"),
            message="Master referensi tersedia.",
            guidance="",
        )
        patches = self._patch_manager()
        for item in patches:
            item.start()
        self.addCleanup(lambda: [item.stop() for item in reversed(patches)])
        window = MainWindow(worker_controller=None, master_status=present)
        self.addCleanup(window.close)
        self.assertTrue(window.warning_banner.isHidden())
        self.assertEqual(window.master_status_label.text(), "Master referensi siap")

    def test_account_dialog_validation_and_payload(self) -> None:
        dialog = AccountDialog()
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.provider_combo.currentData(), "gemini")

        dialog._validate_and_accept()
        self.assertNotEqual(dialog.result(), 1)
        self.assertTrue(
            dialog.error_label.isVisibleTo(dialog) or dialog.error_label.text()
        )
        self.assertIn("API key Gemini", dialog.error_label.text())

        dialog.alias_edit.setText("Akun Baru")
        dialog.api_key_edit.setText("AIza-uji")
        dialog._validate_and_accept()
        self.assertEqual(dialog.result(), 1)
        payload = dialog.payload()
        self.assertEqual(payload["provider"], "gemini")
        self.assertEqual(payload["alias"], "Akun Baru")
        self.assertEqual(payload["api_key"], "AIza-uji")
        self.assertEqual(payload["priority"], 1)

        compatible = AccountDialog()
        self.addCleanup(compatible.close)
        index = compatible.provider_combo.findData("openai_compatible")
        compatible.provider_combo.setCurrentIndex(index)
        compatible._validate_and_accept()
        self.assertNotEqual(compatible.result(), 1)
        self.assertIn("Base URL", compatible.error_label.text())
        compatible.base_url_edit.setText("http://localhost:11434/v1")
        compatible._validate_and_accept()
        self.assertIn("model", compatible.error_label.text().lower())
        compatible.model_edit.setText("llama3.2")
        compatible._validate_and_accept()
        self.assertEqual(compatible.result(), 1)
        compatible_payload = compatible.payload()
        self.assertEqual(compatible_payload["provider"], "openai_compatible")
        self.assertEqual(compatible_payload["base_url"], "http://localhost:11434/v1")
        self.assertEqual(compatible_payload["model"], "llama3.2")
        self.assertEqual(compatible_payload["api_key"], "")

    def test_account_dialog_edit_keeps_key_when_blank(self) -> None:
        dialog = AccountDialog(account=dict(ACCOUNT))
        self.addCleanup(dialog.close)
        self.assertFalse(dialog.provider_combo.isEnabled())
        self.assertIn("1234", dialog.api_key_edit.placeholderText())
        dialog.alias_edit.setText("Akun Diubah")
        dialog.priority_spin.setValue(3)
        dialog._validate_and_accept()
        self.assertEqual(dialog.result(), 1)
        payload = dialog.payload()
        self.assertEqual(payload["alias"], "Akun Diubah")
        self.assertEqual(payload["priority"], 3)
        self.assertNotIn("api_key", payload)
        self.assertTrue(payload["is_active"])

        dialog2 = AccountDialog(account=dict(ACCOUNT))
        self.addCleanup(dialog2.close)
        dialog2.api_key_edit.setText("sk-baru")
        dialog2._validate_and_accept()
        self.assertEqual(dialog2.payload()["api_key"], "sk-baru")

    def test_account_dialog_api_key_field_matches_other_fields(self) -> None:
        """Kolom API key setinggi kolom lain (termasuk skala 125%/150%)."""
        dialog = AccountDialog()
        self.addCleanup(dialog.close)
        dialog.resize(470, 560)
        dialog.show()
        for _ in range(4):
            self.app.processEvents()
        self.assertEqual(
            dialog.api_key_edit.height(),
            dialog.alias_edit.height(),
            "API key harus setinggi kolom teks lain",
        )
        self.assertGreater(dialog.api_key_edit.height(), 10)
        # Checkbox "Tampilkan kunci" sejajar, bukan menumpuk kolom.
        self.assertEqual(
            dialog.show_key_check.parentWidget(),
            dialog.api_key_edit.parentWidget(),
        )
        dialog.close()

    def test_account_dialog_survives_scaled_display(self) -> None:
        """Simulasi skala 125%/150%: tinggi kolom tetap sama antar kolom."""
        from PySide6.QtGui import QFont

        dialog = AccountDialog()
        self.addCleanup(dialog.close)
        base_font = QFont(self.app.font())
        for factor in (1.25, 1.5):
            font = QFont(base_font)
            font.setPointSizeF(base_font.pointSizeF() * factor)
            dialog.setFont(font)
            dialog.resize(470, 560)
            dialog.show()
            for _ in range(3):
                self.app.processEvents()
            self.assertEqual(
                dialog.api_key_edit.height(),
                dialog.alias_edit.height(),
                f"skala {factor}",
            )
            self.assertGreater(dialog.api_key_edit.height(), 10)
            dialog.hide()
        dialog.setFont(base_font)
        dialog.close()

    def test_apply_theme_full_coverage(self) -> None:
        from unittest.mock import patch
        from ui.theme import PALETTE, PALETTES, apply_theme

        self.assertIn("light", PALETTES)
        self.assertIn("dark", PALETTES)
        self.assertIs(PALETTE, PALETTES["light"])
        self.assertEqual(PALETTES["light"]["accent"], "#2F55A4")
        self.assertEqual(PALETTES["dark"]["navy"], "#17213C")
        self.assertEqual(apply_theme(self.app, mode="dark"), "dark")
        self.assertIn(PALETTES["dark"]["paper"], self.app.styleSheet())
        self.assertEqual(apply_theme(self.app, mode="light"), "light")
        with patch("ui.theme.load_public_settings", return_value={"theme": "dark"}):
            self.assertEqual(apply_theme(self.app), "dark")
            self.assertIn(PALETTES["dark"]["paper"], self.app.styleSheet())
        # Kembalikan ke light agar state QApplication bersih untuk test lain.
        apply_theme(self.app, mode="light")


class BerandaRedesignTests(unittest.TestCase):
    """Beranda PR 3: kartu modul, riwayat QTableView + model, filter, cari, keadaan kosong/gagal."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _make_page(self):
        from ui.pages.home_page import HomePage

        page = HomePage()
        self.addCleanup(page.deleteLater)
        return page

    @staticmethod
    def _fake_jobs():
        import time
        from datetime import datetime, timedelta

        now = datetime.now()
        today = now.replace(hour=9, minute=0, second=0, microsecond=0)
        yesterday = today - timedelta(days=1)
        older = today - timedelta(days=5)
        t_today = time.mktime(today.timetuple())
        t_y15 = time.mktime(yesterday.replace(hour=15).timetuple())
        t_y9 = time.mktime(yesterday.replace(hour=9).timetuple())
        t_old = time.mktime(older.replace(hour=8).timetuple())
        return [
            {
                "id": "j1",
                "module": "tu",
                "label": "Permohonan Produksi Iklan",
                "name": "",
                "drive_url": "",
                "no_berkas_override": "1900",
                "status": "review",
                "progress": 50,
                "stage_detail": "",
                "created_at": t_today,
            },
            {
                "id": "j2",
                "module": "sekre",
                "label": "Agenda 1901",
                "name": "",
                "drive_url": "https://drive.google.com/file/d/abc123/x",
                "no_berkas_override": "1901",
                "status": "failed",
                "progress": 100,
                "stage_detail": "Halaman 2 tidak terbaca",
                "created_at": t_y15,
            },
            {
                "id": "j3",
                "module": "tu",
                "label": "",
                "name": "surat_pemasukan.pdf",
                "drive_url": "",
                "no_berkas_override": "",
                "status": "completed",
                "progress": 100,
                "stage_detail": "",
                "created_at": t_y9,
            },
            {
                "id": "j4",
                "module": "humas",
                "label": "",
                "name": "",
                "drive_url": "https://drive.google.com/file/d/xyz789/view",
                "no_berkas_override": "",
                "status": "queued",
                "progress": 0,
                "stage_detail": "",
                "created_at": t_old,
            },
        ]

    def test_history_model_groups_by_day(self) -> None:
        from ui.pages.home_page import HistoryModel

        model = HistoryModel()
        entries = [
            {
                "module": "tu",
                "job_id": "j1",
                "title": "Surat A",
                "subtitle": "Agenda 1900",
                "status": "review",
                "module_label": "Tata Usaha",
                "created_at": 1.0,
                "day": "Hari ini",
            },
            {
                "module": "sekre",
                "job_id": "j2",
                "title": "Surat B",
                "subtitle": "",
                "status": "failed",
                "module_label": "Sekretariat",
                "created_at": 0.5,
                "day": "Hari ini",
            },
            {
                "module": "sekre",
                "job_id": "j3",
                "title": "Surat C",
                "subtitle": "Agenda 1901",
                "status": "completed",
                "module_label": "Sekretariat",
                "created_at": 100.0,
                "day": "Kemarin",
            },
        ]
        model.set_entries(entries)
        self.assertEqual(model.columnCount(), 5)
        # 2 grup hari + 3 baris tugas.
        self.assertEqual(model.rowCount(), 5)
        self.assertEqual(
            [e["job_id"] for e in model.entries_in_view()],
            ["j1", "j2", "j3"],
        )

    def test_refresh_summary_cards_and_filtering(self) -> None:
        from unittest.mock import patch

        page = self._make_page()
        with patch("core.engine.jobs.list_jobs", return_value=self._fake_jobs()):
            page.refresh_summary()
        self.assertEqual(len(page._entries), 4)
        # Kartu ringkasan modul: gagal diprioritaskan, lalu perlu review; Humas placeholder.
        self.assertEqual(page.module_cards["tu"].value(), "1 perlu review")
        self.assertEqual(page.module_cards["sekre"].value(), "1 gagal")
        self.assertEqual(page.module_cards["humas"].value(), "Segera hadir")
        # Baris: 3 grup hari + 4 tugas (timestamp deterministik).
        self.assertEqual(page._history_model.rowCount(), 7)
        # Filter "Perlu review".
        page._set_filter("review")
        self.assertEqual(
            [e["job_id"] for e in page._history_model.entries_in_view()], ["j1"]
        )
        # Filter "Gagal".
        page._set_filter("failed")
        self.assertEqual(
            [e["job_id"] for e in page._history_model.entries_in_view()], ["j2"]
        )
        # Kembali "Semua".
        page._set_filter("all")
        self.assertEqual(len(page._history_model.entries_in_view()), 4)
        # Tombol lihat semua.
        page._toggle_show_all()
        self.assertEqual(page._show_all_btn.text(), "Tampilkan 10 terbaru")
        page._toggle_show_all()
        self.assertEqual(page._show_all_btn.text(), "Lihat semua")

    def test_home_search_filters_entries(self) -> None:
        from unittest.mock import patch

        page = self._make_page()
        with patch("core.engine.jobs.list_jobs", return_value=self._fake_jobs()):
            page.refresh_summary()
        page._search_edit.setText("Permohonan")
        self.assertEqual(
            [e["job_id"] for e in page._history_model.entries_in_view()], ["j1"]
        )
        # Subtitle juga ikut dicari (case-insensitif).
        page._search_edit.setText("agenda 1901")
        self.assertEqual(
            [e["job_id"] for e in page._history_model.entries_in_view()], ["j2"]
        )
        # Kosongkan kembali.
        page._search_edit.clear()
        self.assertEqual(len(page._history_model.entries_in_view()), 4)

    def test_history_row_heights_explicit(self) -> None:
        from unittest.mock import patch

        page = self._make_page()
        with patch("core.engine.jobs.list_jobs", return_value=self._fake_jobs()):
            page.refresh_summary()
        view = page.history_view
        for r in range(page._history_model.rowCount()):
            kind = page._history_model.data(
                page._history_model.index(r, 0), Qt.ItemDataRole.UserRole + 2
            )
            expected = 32 if kind == "group" else 52
            self.assertEqual(view.rowHeight(r), expected, f"baris {r}")

    def test_action_column_hit_test(self) -> None:
        from unittest.mock import patch

        page = self._make_page()
        with patch("core.engine.jobs.list_jobs", return_value=self._fake_jobs()):
            page.refresh_summary()
        page.resize(1000, 600)
        page.show()
        self.app.processEvents()
        # Baris tugas pertama (j1 = grup hari ini, lalu j1).
        from ui.pages.home_page import _action_button_rects

        model = page._history_model
        row = next(
            r
            for r in range(model.rowCount())
            if model.data(model.index(r, 0), Qt.ItemDataRole.UserRole + 2) == "job"
        )
        index = model.index(row, 4)
        rect = page.history_view.visualRect(index)
        filt = page._action_filter
        boxes = [box for _a, box in _action_button_rects(rect)]
        self.assertEqual(filt._hit_action(index, boxes[0].center()), "review")
        self.assertEqual(filt._hit_action(index, boxes[1].center()), "retry")
        self.assertEqual(filt._hit_action(index, boxes[2].center()), "delete")
        # Di luar tombol (celah 4px antara tombol 1 dan 2) -> tidak ada aksi.
        gap_x = rect.center().x() - 18
        self.assertIsNone(filt._hit_action(index, QPoint(gap_x, rect.center().y())))
        # Kolom selain Aksi -> tidak ada aksi.
        self.assertIsNone(filt._hit_action(model.index(row, 0), boxes[0].center()))

    def test_action_retry_requeues_job(self) -> None:
        from unittest.mock import patch

        page = self._make_page()
        with patch("core.engine.jobs.list_jobs", return_value=self._fake_jobs()):
            page.refresh_summary()
        model = page._history_model
        row = next(
            r
            for r in range(model.rowCount())
            if model.data(model.index(r, 0), Qt.ItemDataRole.UserRole + 2) == "job"
        )
        with patch("core.engine.jobs.retry_job", return_value=True) as mock_retry:
            page._on_action_clicked(row, "retry")
        mock_retry.assert_called_once_with("j1")

    def test_action_review_emits_open_job(self) -> None:
        from unittest.mock import patch

        page = self._make_page()
        with patch("core.engine.jobs.list_jobs", return_value=self._fake_jobs()):
            page.refresh_summary()
        model = page._history_model
        row = next(
            r
            for r in range(model.rowCount())
            if model.data(model.index(r, 0), Qt.ItemDataRole.UserRole + 2) == "job"
        )
        emitted: list = []
        page.open_job_requested.connect(lambda j: emitted.append(j))
        page._on_action_clicked(row, "review")
        self.assertEqual(emitted, ["j1"])

    def test_action_delete_confirms_and_deletes(self) -> None:
        from unittest.mock import patch

        page = self._make_page()
        with patch("core.engine.jobs.list_jobs", return_value=self._fake_jobs()):
            page.refresh_summary()
        model = page._history_model
        row = next(
            r
            for r in range(model.rowCount())
            if model.data(model.index(r, 0), Qt.ItemDataRole.UserRole + 2) == "job"
        )
        with (
            patch.object(page, "_confirm_delete", return_value=True),
            patch("core.engine.jobs.delete_job", return_value=True) as mock_del,
            patch("core.engine.jobs.list_jobs", return_value=self._fake_jobs()),
        ):
            page._on_action_clicked(row, "delete")
        mock_del.assert_called_once_with("j1")
        # Batal dikonfirmasi -> tidak hapus.
        with (
            patch.object(page, "_confirm_delete", return_value=False),
            patch("core.engine.jobs.delete_job") as mock_cancel,
            patch("core.engine.jobs.list_jobs", return_value=self._fake_jobs()),
        ):
            # Jalur batal: tidak ada hapus, tidak ada refresh -> baris tetap valid.
            page._on_action_clicked(row, "delete")
        mock_cancel.assert_not_called()

    def test_status_label_with_progress(self) -> None:
        from ui.pages.home_page import _status_label

        self.assertEqual(
            _status_label({"status": "running", "progress": 60}), "Diproses 60%"
        )
        self.assertEqual(
            _status_label({"status": "running", "progress": 0}), "Diproses"
        )
        self.assertEqual(_status_label({"status": "failed"}), "Gagal")
        self.assertEqual(_status_label({"status": "review"}), "Perlu review")

    def test_home_empty_and_error_states(self) -> None:
        from unittest.mock import patch

        page = self._make_page()
        with patch("core.engine.jobs.list_jobs", return_value=[]):
            page.refresh_summary()
        # isVisible() bergantung parent ter-shown; periksa flag sendiri lewat isHidden().
        self.assertFalse(page._empty_state.isHidden())
        self.assertTrue(page.history_view.isHidden())
        self.assertTrue(page._error_state.isHidden())

        with patch(
            "core.engine.jobs.list_jobs", side_effect=RuntimeError("DB offline")
        ):
            page.refresh_summary()
        self.assertFalse(page._error_state.isHidden())
        self.assertIn("DB offline", page._error_label.text())
        self.assertTrue(page._empty_state.isHidden())

        # Jalur "Coba lagi": refresh sukses menghilangkan state error.
        with patch("core.engine.jobs.list_jobs", return_value=self._fake_jobs()):
            page.refresh_summary()
        self.assertTrue(page._error_state.isHidden())
        self.assertFalse(page.history_view.isHidden())

    def test_job_title_fallback_to_file_name(self) -> None:
        from ui.pages.home_page import _job_title

        self.assertEqual(
            _job_title({"label": "", "name": "folder/surat_masuk.pdf"}),
            "surat_masuk.pdf",
        )
        self.assertEqual(
            _job_title(
                {
                    "label": "",
                    "name": "https://drive.google.com/file/d/abc123/x",
                    "drive_url": "",
                }
            ),
            "Tanpa judul",
        )
        self.assertEqual(_job_title({"label": "Perihal A"}), "Perihal A")

    def test_time_label_format(self) -> None:
        import time

        from ui.pages.home_page import _time_label

        self.assertRegex(_time_label(time.time()), r"^\d{2}\.\d{2}$")
        self.assertEqual(_time_label(0), "-")


if __name__ == "__main__":
    unittest.main()
