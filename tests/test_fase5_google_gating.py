"""Uji gating Google Sheets API tanpa OAuth Client ID (keputusan pengguna #5).

Tanpa Client ID, fitur "Hubungkan Google" dan "Uji Akses Spreadsheet"
nonaktif dengan penjelasan; jalur Apps Script di kartu terpisah tetap aktif.
"""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")
os.environ.setdefault("OCR_ARSIP_USE_PLATFORMDIRS", "1")

from PySide6.QtWidgets import QApplication  # noqa: E402

from ui.pages.sekre.settings_tab import SekreSettingsTab  # noqa: E402


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


class GoogleGatingTests(unittest.TestCase):
    def setUp(self) -> None:
        _app()
        self.tab = SekreSettingsTab()
        self.addCleanup(self.tab.deleteLater)

    def test_tanpa_client_id_tombol_nonaktif_dengan_penjelasan(self) -> None:
        self.tab.google_client_edit.setText("")
        self.tab._update_google_gating()
        self.assertFalse(self.tab.google_connect_btn.isEnabled())
        self.assertFalse(self.tab.google_test_btn.isEnabled())
        tooltip = self.tab.google_connect_btn.toolTip()
        self.assertIn("Client ID", tooltip)
        self.assertIn("Apps Script", tooltip)

    def test_dengan_client_id_tombol_aktif(self) -> None:
        self.tab.google_client_edit.setText("uji.apps.googleusercontent.com")
        self.tab._update_google_gating()
        self.assertTrue(self.tab.google_connect_btn.isEnabled())
        self.assertTrue(self.tab.google_test_btn.isEnabled())

    def test_connect_google_tanpa_client_id_memberi_pesan_apps_script(self) -> None:
        self.tab.google_client_edit.setText("")
        self.tab.connect_google()
        text = self.tab.google_status.text()
        self.assertIn("nonaktif", text.lower())
        self.assertIn("Apps Script", text)

    def test_uji_akses_tanpa_client_id_ditolak_tanpa_jaringan(self) -> None:
        self.tab.google_client_edit.setText("")
        # Tidak ada patch jaringan: bila metode lolos gating, test akan gagal
        # karena mencoba akses token. Dengan gating, hanya status berubah.
        self.tab.test_google_access()
        self.assertIn("nonaktif", self.tab.google_status.text().lower())

    def test_apps_script_card_tetap_aktif(self) -> None:
        # Jalur Apps Script tidak ikut dinonaktifkan.
        self.assertTrue(self.tab.test_sheets_btn.isEnabled())
        self.assertTrue(self.tab.save_sheets_btn.isEnabled())


if __name__ == "__main__":
    unittest.main()
