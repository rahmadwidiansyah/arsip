"""Uji gating Google Sheets API tanpa kredensial OAuth (Client ID + secret).

Tanpa Client ID + Client secret (bawaan build maupun isian pengaturan), fitur
"Hubungkan Google" dan "Uji Akses Spreadsheet" nonaktif dengan penjelasan;
jalur Apps Script di kartu terpisah tetap aktif.
"""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")
os.environ.setdefault("OCR_ARSIP_USE_PLATFORMDIRS", "1")

from PySide6.QtWidgets import QApplication, QLineEdit  # noqa: E402

from ui.pages.sekre.settings_tab import SekreSettingsTab  # noqa: E402


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


_EMPTY_GOOGLE_CONFIG = {
    "client_id": "",
    "has_client_id": False,
    "has_client_secret": False,
    "has_client_id_override": False,
    "has_client_secret_override": False,
    "has_builtin_client_id": False,
    "has_builtin_client_secret": False,
    "has_oauth_client": False,
    "has_refresh_token": False,
    "account_email": "",
    "spreadsheet_url": "",
    "configured": False,
}


class GoogleGatingTests(unittest.TestCase):
    def setUp(self) -> None:
        _app()
        self._cfg_patch = patch(
            "core.engine.google_credentials.load_config",
            return_value=dict(_EMPTY_GOOGLE_CONFIG),
        )
        self._cfg_patch.start()
        self.addCleanup(self._cfg_patch.stop)
        self._resolve_patch = patch(
            "core.engine.google_credentials.resolve_client_credentials",
            side_effect=lambda store=None, client_id="", client_secret="": (
                client_id.strip(),
                client_secret.strip(),
            ),
        )
        self.resolve_mock = self._resolve_patch.start()
        self.addCleanup(self._resolve_patch.stop)
        self.tab = SekreSettingsTab()
        self.addCleanup(self.tab.deleteLater)

    def test_tanpa_kredensial_tombol_nonaktif_dengan_penjelasan(self) -> None:
        self.tab.google_client_edit.setText("")
        self.tab.google_secret_edit.setText("")
        self.tab._update_google_gating()
        self.assertFalse(self.tab.google_connect_btn.isEnabled())
        self.assertFalse(self.tab.google_test_btn.isEnabled())
        tooltip = self.tab.google_connect_btn.toolTip()
        self.assertIn("Client ID", tooltip)
        self.assertIn("Client secret", tooltip)
        self.assertIn("Apps Script", tooltip)

    def test_hanya_client_id_tanpa_secret_tetap_nonaktif(self) -> None:
        self.tab.google_client_edit.setText("uji.apps.googleusercontent.com")
        self.tab.google_secret_edit.setText("")
        self.tab._update_google_gating()
        self.assertFalse(self.tab.google_connect_btn.isEnabled())
        self.assertFalse(self.tab.google_test_btn.isEnabled())

    def test_dengan_client_id_dan_secret_tombol_aktif(self) -> None:
        self.tab.google_client_edit.setText("uji.apps.googleusercontent.com")
        self.tab.google_secret_edit.setText("rahasia-uji")
        self.tab._update_google_gating()
        self.assertTrue(self.tab.google_connect_btn.isEnabled())
        self.assertTrue(self.tab.google_test_btn.isEnabled())
        self.assertNotIn("trigger_onepick", self.tab.google_connect_btn.toolTip())

    def test_kredensial_bawaan_build_menghidupkan_tombol_tanpa_isian(self) -> None:
        self.resolve_mock.side_effect = (
            lambda store=None, client_id="", client_secret="": (
                client_id or "build-id.apps.googleusercontent.com",
                client_secret or "build-secret",
            )
        )
        self.tab.google_client_edit.setText("")
        self.tab.google_secret_edit.setText("")
        self.tab._update_google_gating()
        self.assertTrue(self.tab.google_connect_btn.isEnabled())
        self.assertTrue(self.tab.google_test_btn.isEnabled())

    def test_connect_google_tanpa_kredensial_memberi_pesan_apps_script(self) -> None:
        self.tab.google_client_edit.setText("")
        self.tab.google_secret_edit.setText("")
        self.tab.connect_google()
        text = self.tab.google_status.text()
        self.assertIn("nonaktif", text.lower())
        self.assertIn("Apps Script", text)

    def test_uji_akses_tanpa_kredensial_ditolak_tanpa_jaringan(self) -> None:
        self.tab.google_client_edit.setText("")
        self.tab.google_secret_edit.setText("")
        # Tidak ada patch jaringan: bila metode lolos gating, test akan gagal
        # karena mencoba akses token. Dengan gating, hanya status berubah.
        self.tab.test_google_access()
        self.assertIn("nonaktif", self.tab.google_status.text().lower())

    def test_client_secret_field_password_dan_simpan_ke_secretstore(self) -> None:
        self.assertEqual(
            self.tab.google_secret_edit.echoMode(), QLineEdit.EchoMode.Password
        )
        self.tab.google_client_edit.setText("uji.apps.googleusercontent.com")
        self.tab.google_secret_edit.setText("rahasia-baru")
        self.tab.google_sheet_edit.setText("")
        with (
            patch("core.engine.google_credentials.save_client_id") as save_id,
            patch("core.engine.google_credentials.save_client_secret") as save_secret,
            patch("core.engine.google_credentials.save_spreadsheet_url"),
        ):
            self.tab.save_google_config()
        save_id.assert_called_once_with("uji.apps.googleusercontent.com")
        save_secret.assert_called_once_with("rahasia-baru")

    def test_connect_google_mengirim_client_secret_ke_pertukaran_token(self) -> None:
        self.tab.google_client_edit.setText("id.apps.googleusercontent.com")
        self.tab.google_secret_edit.setText("secret-ui")
        self.tab.google_sheet_edit.setText("")

        class _FakeLoopback:
            def __init__(self, *args, **kwargs) -> None:
                pass

            def redirect_uri(self) -> str:
                return "http://127.0.0.1:8677/oauth/callback"

            def start(self) -> None:
                pass

            def wait_result(self, timeout: float = 180.0) -> dict:
                return {"code": "kode-1", "state": "ocr-arsip"}

            def stop(self) -> None:
                pass

        with (
            patch(
                "ui.pages.sekre.settings_tab.LoopbackServer", _FakeLoopback
            ),
            patch(
                "ui.pages.sekre.settings_tab.create_pkce_pair",
                return_value=("verifier-1", "challenge-1"),
            ),
            patch(
                "ui.pages.sekre.settings_tab.build_authorization_url",
                return_value="https://accounts.example/auth",
            ),
            patch("ui.pages.sekre.settings_tab.QDesktopServices.openUrl"),
            patch(
                "core.engine.google_sheets.exchange_authorization_code",
                return_value={
                    "access_token": "at-1",
                    "refresh_token": "rt-1",
                    "expires_in": 3600,
                },
            ) as exchange,
            patch("core.engine.google_credentials.save_client_id") as save_id,
            patch("core.engine.google_credentials.save_client_secret") as save_secret,
            patch("core.engine.google_credentials.save_spreadsheet_url"),
            patch("core.engine.google_credentials.save_tokens") as save_tokens,
        ):
            self.tab.connect_google()

        exchange.assert_called_once()
        args, kwargs = exchange.call_args
        self.assertEqual(args[0], "id.apps.googleusercontent.com")
        self.assertEqual(kwargs.get("client_secret"), "secret-ui")
        save_id.assert_called_once_with("id.apps.googleusercontent.com")
        save_secret.assert_called_once_with("secret-ui")
        save_tokens.assert_called_once()

    def test_apps_script_card_tetap_aktif(self) -> None:
        # Jalur Apps Script tidak ikut dinonaktifkan.
        self.assertTrue(self.tab.test_sheets_btn.isEnabled())
        self.assertTrue(self.tab.save_sheets_btn.isEnabled())


if __name__ == "__main__":
    unittest.main()
