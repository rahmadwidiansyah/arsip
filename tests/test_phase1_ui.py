"""Test kerangka UI PySide6, registry modul, dan Pengaturan Global (headless)."""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from core.references import MasterReferenceStatus  # noqa: E402
from modules import get_module, list_modules  # noqa: E402
from src.llm.pool import manager as ai_manager  # noqa: E402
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


class ModuleRegistryTests(unittest.TestCase):
    def test_builtin_modules_are_registered_in_order(self) -> None:
        modules = list_modules()
        self.assertEqual([module.id for module in modules], ["tu", "sekre", "humas"])
        self.assertEqual([module.name for module in modules], ["Tata Usaha", "Sekretariat", "Humas"])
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
            patch("ui.pages.settings_global.secret_backend_status", return_value=dict(SECRET_STATUS)),
            patch.object(ai_manager, "list_accounts", return_value=[dict(ACCOUNT)]),
            patch.object(ai_manager, "list_models", return_value=[dict(m) for m in MODELS]),
            patch.object(ai_manager, "get_routing", return_value=dict(ROUTING)),
        )

    def test_module_pages_can_be_created(self) -> None:
        for module in list_modules():
            page = module.create_page()
            self.assertIsNotNone(page)
            page.deleteLater()
        self.app.processEvents()

    def test_settings_page_shows_accounts_models_routing_and_toggles_model(self) -> None:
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
        self.assertEqual(
            page.routing_fallback_edit.text(), "gemini-2.5-pro, Coding"
        )

    def test_settings_page_empty_accounts_state(self) -> None:
        from unittest.mock import patch

        with (
            patch("ui.pages.settings_global.secret_backend_status", return_value=dict(SECRET_STATUS)),
            patch.object(ai_manager, "list_accounts", return_value=[]),
            patch.object(ai_manager, "list_models", return_value=[]),
            patch.object(ai_manager, "get_routing", return_value=dict(ROUTING)),
        ):
            page = SettingsGlobalPage()
            self.addCleanup(page.deleteLater)
            self.assertEqual(page.accounts_table.rowCount(), 0)
            self.assertFalse(page.accounts_empty.isHidden())
            self.assertEqual(page.models_table.rowCount(), 0)
            self.assertFalse(page.edit_btn.isEnabled())
            self.assertFalse(page.test_btn.isEnabled())

    def test_main_window_navigation_banner_and_worker_status(self) -> None:
        from unittest.mock import patch

        missing = MasterReferenceStatus(
            exists=False,
            path=__import__("pathlib").Path("/tmp/tidak-ada-master.xlsx"),
            message="Master referensi belum ditemukan.",
            guidance="Letakkan workbook master di config/master_reference.xlsx.",
        )
        patches = self._patch_manager()
        for item in patches:
            item.start()
        self.addCleanup(lambda: [item.stop() for item in reversed(patches)])

        window = MainWindow(worker_controller=None, master_status=missing)
        self.addCleanup(window.close)
        self.assertEqual(
            [entry["key"] for entry in window._nav_entries],
            ["tu", "sekre", "humas", "settings"],
        )
        self.assertEqual(window.stack.count(), 4)
        self.assertEqual(set(window.module_pages), {"tu", "sekre", "humas"})
        self.assertEqual(window.page_title.text(), "Tata Usaha")
        self.assertFalse(window.warning_banner.isHidden())
        self.assertIn("config/master_reference.xlsx", window.warning_guidance.text())
        self.assertEqual(window.master_status_label.text(), "Master referensi belum ada")
        self.assertEqual(window.worker_status_label.text(), "Worker belum dijalankan")

        window.show()
        self.app.processEvents()
        self.assertTrue(window.warning_banner.isVisible())
        window.set_current_page("settings")
        self.assertEqual(window.page_title.text(), "Pengaturan Global")
        self.assertIs(window.stack.currentWidget(), window.settings_page)
        window.set_current_page("humas")
        self.assertEqual(window.page_title.text(), "Humas")
        window.close()
        self.app.processEvents()

    def test_main_window_with_existing_master_hides_banner(self) -> None:
        from unittest.mock import patch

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
        self.assertTrue(dialog.error_label.isVisibleTo(dialog) or dialog.error_label.text())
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


if __name__ == "__main__":
    unittest.main()
