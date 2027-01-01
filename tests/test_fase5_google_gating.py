"""Uji UI Google: kartu koneksi di Pengaturan Global + kartu penunjuk di Sekre.

Koneksi Google (OAuth Desktop + Sheets API langsung) dikelola di **Pengaturan
Global** karena bersifat aplikasi, bukan milik modul Sekre. Client ID/secret
bawaan build disembunyikan; form kredensial hanya tampil bila build tidak
membawa kredensial atau pengguna membuka opsi lanjutan. Otorisasi berjalan di
thread latar sehingga tidak membekukan UI.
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
from ui.widgets.google_connection import GoogleConnectionCard  # noqa: E402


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


def _cfg(**overrides):
    data = dict(_EMPTY_GOOGLE_CONFIG)
    data.update(overrides)
    return data


def _make_loopback_cls(created: list):
    """Kelas LoopbackServer tiruan; instansia dicatat untuk verifikasi state."""

    class _FakeLoopback:
        def __init__(self, *args, **kwargs) -> None:
            self.expected_state = ""
            self.started = False
            created.append(self)

        def redirect_uri(self) -> str:
            return "http://127.0.0.1:8677/oauth/callback"

        def start(self) -> None:
            self.started = True

        def wait_result(self, timeout: float = 180.0) -> dict:
            return {"code": "kode-1", "state": self.expected_state}

        def stop(self) -> None:
            self.started = False

    return _FakeLoopback


class GoogleConnectionCardTests(unittest.TestCase):
    _BUILD_CFG = _cfg(
        has_builtin_client_id=True, has_builtin_client_secret=True
    )

    def setUp(self) -> None:
        _app()
        self._patchers: list = []
        self.addCleanup(self._stop_patchers)
        self._patch_google_config(self._BUILD_CFG, ada_kredensial=True)
        self.card = GoogleConnectionCard()
        self.addCleanup(self.card.deleteLater)

    def _stop_patchers(self) -> None:
        while self._patchers:
            self._patchers.pop().stop()

    def _patch_google_config(self, cfg: dict, *, ada_kredensial: bool) -> None:
        """Ganti mock konfigurasi Google; patcher lama dihentikan lebih dulu."""
        self._stop_patchers()
        if ada_kredensial:
            resolve = lambda store=None, client_id="", client_secret="": (  # noqa: E731
                client_id.strip() or "build-id.apps.googleusercontent.com",
                client_secret.strip() or "build-secret",
            )
        else:
            resolve = lambda store=None, client_id="", client_secret="": (  # noqa: E731
                client_id.strip(),
                client_secret.strip(),
            )
        for item in (
            patch("core.engine.google_credentials.load_config", return_value=dict(cfg)),
            patch(
                "core.engine.google_credentials.resolve_client_credentials",
                side_effect=resolve,
            ),
        ):
            item.start()
            self._patchers.append(item)

    def _pakai_kredensial_kosong(self) -> None:
        """Build tanpa kredensial bawaan dan resolve tidak mengembalikan apa pun."""
        self._patch_google_config(_EMPTY_GOOGLE_CONFIG, ada_kredensial=False)
        self.card.refresh()

    def test_bawaan_build_form_kredensial_disembunyikan(self) -> None:
        """Pengguna tidak melihat isian Client ID/secret bila build membawanya."""
        # isVisible() selalu False bila induk belum ditampilkan; isHidden()
        # menguji flag eksplisit yang diatur kode.
        self.assertTrue(self.card.credentials_box.isHidden())
        # tidak ada checkbox "timpa kredensial": pengguna tidak boleh diminta
        # mengisi Client ID/secret pada build yang sudah membawanya
        self.assertFalse(hasattr(self.card, "override_check"))

    def test_bawaan_build_tombol_aktif_tanpa_isian(self) -> None:
        self.assertTrue(self.card.google_connect_btn.isEnabled())
        self.assertTrue(self.card.google_test_btn.isEnabled())

    def test_tanpa_kredensial_tombol_nonaktif_dengan_penjelasan(self) -> None:
        self._pakai_kredensial_kosong()
        self.assertFalse(self.card.google_connect_btn.isEnabled())
        self.assertFalse(self.card.google_test_btn.isEnabled())
        tooltip = self.card.google_connect_btn.toolTip()
        self.assertIn("Client ID", tooltip)
        self.assertIn("Client secret", tooltip)

    def test_build_tanpa_kredensial_form_tampil_dan_bisa_aktif(self) -> None:
        """Build tanpa kredensial: form muncul, isian lengkap menghidupkan."""
        self._pakai_kredensial_kosong()
        self.assertFalse(self.card.credentials_box.isHidden())
        self.assertFalse(self.card.google_connect_btn.isEnabled())
        self.card.google_client_edit.setText("uji.apps.googleusercontent.com")
        self.card.google_secret_edit.setText("rahasia-uji")
        self.assertTrue(self.card.google_connect_btn.isEnabled())
        self.assertTrue(self.card.google_test_btn.isEnabled())
        self.assertNotIn("trigger_onepick", self.card.google_connect_btn.toolTip())

    def test_tombol_aksi_mendapat_tinggi_di_layout(self) -> None:
        """Regresi: tombol tidak boleh 0 px (sempat hilang karena FlowLayout)."""
        self.card.resize(900, 420)
        self.card.show()
        _app().processEvents()
        _app().processEvents()
        for button in (
            self.card.google_connect_btn,
            self.card.google_test_btn,
            self.card.google_save_btn,
            self.card.google_disconnect_btn,
        ):
            self.assertTrue(button.isVisible())
            self.assertGreater(button.geometry().height(), 10)
            self.assertGreater(button.geometry().width(), 10)
        self.card.hide()

    def test_client_secret_field_password_mode(self) -> None:
        self.assertEqual(
            self.card.google_secret_edit.echoMode(), QLineEdit.EchoMode.Password
        )

    def test_form_kredensial_muncul_hanya_tanpa_kredensial_build(self) -> None:
        self.assertTrue(self.card.credentials_box.isHidden())
        self._pakai_kredensial_kosong()
        self.assertFalse(self.card.credentials_box.isHidden())
        # kembali ke build dengan kredensial: form disembunyikan lagi
        self._patch_google_config(self._BUILD_CFG, ada_kredensial=True)
        self.card.refresh()
        self.assertTrue(self.card.credentials_box.isHidden())

    def test_connect_google_menyimpan_token_lewat_thread_latar(self) -> None:
        """connect_google tidak memblokir: pekerjaan dijalankan submit_task."""
        created: list = []
        opened: list = []
        tasks: list = []
        loopback_cls = _make_loopback_cls(created)
        with (
            patch("ui.widgets.google_connection.LoopbackServer", loopback_cls),
            patch(
                "ui.widgets.google_connection.create_pkce_pair",
                return_value=("verifier-1", "challenge-1"),
            ),
            patch(
                "ui.widgets.google_connection.build_authorization_url",
                return_value="https://accounts.example/auth",
            ) as build_url,
            patch(
                "ui.widgets.google_connection.QDesktopServices.openUrl",
                side_effect=lambda url: opened.append(url.toString()),
            ),
            patch(
                "ui.widgets.google_connection.exchange_authorization_code",
                return_value={
                    "access_token": "at-1",
                    "refresh_token": "rt-1",
                    "expires_in": 3600,
                },
            ) as exchange,
            patch("core.engine.google_credentials.save_tokens") as save_tokens,
            patch(
                "ui.widgets.google_connection.submit_task",
                side_effect=lambda fn, **kw: tasks.append((fn, kw)),
            ),
        ):
            self.card.connect_google()
            self.assertEqual(len(tasks), 1)
            fn, kwargs = tasks[0]
            self.assertFalse(self.card.google_connect_btn.isEnabled())
            fn()
            kwargs["on_success"](
                {"access_token": "at-1", "refresh_token": "rt-1", "expires_in": 3600}
            )

        # state acak dibuat, diteruskan ke loopback DAN URL otorisasi
        self.assertEqual(len(created), 1)
        self.assertTrue(created[0].expected_state)
        self.assertTrue(opened)
        self.assertEqual(
            build_url.call_args.args[2], created[0].expected_state
        )
        # pekerjaan OAuth diserahkan ke thread latar, bukan dipanggil langsung
        self.assertIn("on_success", kwargs)
        exchange.assert_called_once()
        args, kwargs2 = exchange.call_args
        self.assertEqual(args[0], "build-id.apps.googleusercontent.com")
        self.assertEqual(kwargs2.get("client_secret"), "build-secret")
        save_tokens.assert_called_once()
        # status sukses diperbarui lewat callback
        self.assertIn("Terhubung", self.card.google_status.text())

    def test_connect_google_tanpa_kredensial_tidak_membuka_browser(self) -> None:
        self._pakai_kredensial_kosong()
        opened: list = []
        with patch(
            "ui.widgets.google_connection.QDesktopServices.openUrl",
            side_effect=lambda url: opened.append(url),
        ):
            self.card.connect_google()
        self.assertEqual(opened, [])
        self.assertIn("nonaktif", self.card.google_status.text().lower())

    def test_gagal_otorisasi_ditampilkan_tanpa_crash(self) -> None:
        created: list = []
        opened: list = []
        tasks: list = []
        with (
            patch(
                "ui.widgets.google_connection.LoopbackServer",
                _make_loopback_cls(created),
            ),
            patch(
                "ui.widgets.google_connection.create_pkce_pair",
                return_value=("verifier-1", "challenge-1"),
            ),
            patch(
                "ui.widgets.google_connection.build_authorization_url",
                return_value="https://accounts.example/auth",
            ),
            patch(
                "ui.widgets.google_connection.QDesktopServices.openUrl",
                side_effect=lambda url: opened.append(url),
            ),
            patch(
                "ui.widgets.google_connection.submit_task",
                side_effect=lambda fn, **kw: tasks.append((fn, kw)),
            ),
        ):
            self.card.connect_google()
        fn, kwargs = tasks[0]
        kwargs["on_error"]("koneksi ditolak")
        self.assertIn("koneksi ditolak", self.card.google_status.text())
        # tombol kembali aktif setelah selesai
        kwargs.get("on_finished", lambda: None)()
        self.assertTrue(self.card.google_connect_btn.isEnabled())

    def test_uji_akses_juga_lewat_thread_latar(self) -> None:
        tasks: list = []
        with (
            patch(
                "core.engine.google_credentials.get_access_token",
                return_value="token-uji",
            ),
            patch(
                "ui.widgets.google_connection.probe_sheets_access",
                return_value={"title": "Sheet Uji", "sheets": [1, 2]},
            ) as probe,
            patch(
                "ui.widgets.google_connection.submit_task",
                side_effect=lambda fn, **kw: tasks.append((fn, kw)),
            ),
        ):
            self.card.google_sheet_edit.setText(
                "https://docs.google.com/spreadsheets/d/ss-1ABCDEFGHIJKLMNOPQRSTU/edit"
            )
            self.card.test_google_access()
            self.assertEqual(len(tasks), 1)
            fn, kwargs = tasks[0]
            fn()
            kwargs["on_success"]({"title": "Sheet Uji", "sheets": [1, 2]})
        probe.assert_called_once_with("token-uji", "ss-1ABCDEFGHIJKLMNOPQRSTU")
        self.assertIn("Akses OK", self.card.google_status.text())

    def test_uji_akses_tanpa_spreadsheet_memberi_pesan_jelas(self) -> None:
        """Kesalahan validasi di pekerjaan tidak crash: lewat on_error."""
        tasks: list = []
        with patch(
            "ui.widgets.google_connection.submit_task",
            side_effect=lambda fn, **kw: tasks.append((fn, kw)),
        ):
            self.card.test_google_access()
        fn, kwargs = tasks[0]
        with self.assertRaises(Exception):
            fn()
        kwargs["on_error"]("Tautan spreadsheet tidak dikenali.")
        self.assertIn("Gagal uji akses", self.card.google_status.text())
        self.assertIn("Tautan spreadsheet", self.card.google_status.text())


class GlobalSettingsPlacementTests(unittest.TestCase):
    """Kartu Google harus berada di Pengaturan Global, bukan di Pengaturan Sekre."""

    def setUp(self) -> None:
        _app()
        patches = [
            patch(
                "core.engine.google_credentials.load_config",
                return_value=_cfg(
                    has_builtin_client_id=True, has_builtin_client_secret=True
                ),
            ),
            patch(
                "core.engine.google_credentials.resolve_client_credentials",
                return_value=("build-id.apps.googleusercontent.com", "build-secret"),
            ),
        ]
        for item in patches:
            item.start()
        self.addCleanup(lambda: [item.stop() for item in reversed(patches)])

    def test_pengaturan_global_memuat_kartu_google(self) -> None:
        from ui.pages.settings_global import SettingsGlobalPage

        page = SettingsGlobalPage()
        self.addCleanup(page.deleteLater)
        self.assertTrue(hasattr(page, "google_card"))
        self.assertIsInstance(page.google_card, GoogleConnectionCard)
        # kartu berada di dalam tab "Tampilan, OCR dan Data"
        names = [page.tabs.tabText(i) for i in range(page.tabs.count())]
        self.assertIn("Tampilan, OCR dan Data", names)
        idx = names.index("Tampilan, OCR dan Data")
        self.assertIn(page.google_card, page.tabs.widget(idx).findChildren(GoogleConnectionCard))

    def test_pengaturan_global_tombol_hubungkan_tersedia(self) -> None:
        from ui.pages.settings_global import SettingsGlobalPage

        page = SettingsGlobalPage()
        self.addCleanup(page.deleteLater)
        self.assertTrue(page.google_card.google_connect_btn.isEnabled())
        self.assertTrue(page.google_card.google_test_btn.isEnabled())
        # form kredensial tidak tampil karena kredensial sudah ditanam
        self.assertTrue(page.google_card.credentials_box.isHidden())


class SekreGoogleCardTests(unittest.TestCase):
    def setUp(self) -> None:
        _app()
        self._cfg_patch = patch(
            "core.engine.google_credentials.load_config",
            return_value=_cfg(configured=True, account_email="uji@example.com"),
        )
        self._cfg_patch.start()
        self.addCleanup(self._cfg_patch.stop)
        self.tab = SekreSettingsTab()
        self.addCleanup(self.tab.deleteLater)

    def test_sekre_tidak_ada_lagi_form_kredensial(self) -> None:
        """Form Client ID/secret tidak ada lagi di Pengaturan Sekre."""
        self.assertFalse(hasattr(self.tab, "google_client_edit"))
        self.assertFalse(hasattr(self.tab, "google_secret_edit"))
        self.assertFalse(hasattr(self.tab, "google_connect_btn"))
        self.assertFalse(hasattr(self.tab, "google_test_btn"))
        self.assertFalse(hasattr(self.tab, "google_save_btn"))
        self.assertFalse(hasattr(self.tab, "google_disconnect_btn"))
        self.assertFalse(hasattr(self.tab, "google_sheet_edit"))

    def test_sekre_memiliki_kartu_penunjuk_dengan_status(self) -> None:
        self.assertTrue(hasattr(self.tab, "google_card"))
        self.assertTrue(hasattr(self.tab, "google_open_settings_btn"))
        self.assertIn("Terhubung", self.tab.google_status.text())
        self.assertIn("uji@example.com", self.tab.google_status.text())

    def test_apps_script_card_tetap_aktif(self) -> None:
        # Jalur Apps Script tidak ikut dinonaktifkan.
        self.assertTrue(self.tab.test_sheets_btn.isEnabled())
        self.assertTrue(self.tab.save_sheets_btn.isEnabled())


if __name__ == "__main__":
    unittest.main()
