"""Kartu koneksi Google (OAuth Desktop + Sheets API langsung).

Dipakai di halaman **Pengaturan Global** (bukan per modul): koneksi Google
bersifat aplikasi, bukan milik modul Sekre. Client ID + Client secret sudah
ditanam saat build dari GitHub Secrets sehingga form isian TIDAK ditampilkan;
isian hanya muncul bila pengguna mencentang opsi lanjutan (menimpa kredensial
build) atau bila build tidak membawa kredensial.

Alur otorisasi dijalankan di thread latar (``submit_task``) agar jendela tidak
membeku saat menunggu callback browser; ``state`` OAuth diverifikasi oleh
``LoopbackServer``.
"""

from __future__ import annotations

from typing import Optional, Set

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.engine import google_credentials
from core.engine.google_sheets import (
    GoogleAuthError,
    LoopbackServer,
    build_authorization_url,
    create_pkce_pair,
    exchange_authorization_code,
    extract_spreadsheet_id,
    probe_sheets_access,
)
from ui.async_utils import FunctionTask, submit_task


class GoogleConnectionCard(QFrame):
    """Status + aksi OAuth Google dan uji akses spreadsheet."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._busy = False
        self._tasks: Set[FunctionTask] = set()
        self._builtin_available = False
        # Kredensial tersimpan/build di-cache sekali per refresh() supaya
        # textChanged (ketikan pengguna) tidak menyentuh SecretStore/keyring.
        self._stored_credentials: tuple[str, str] = ("", "")
        self.setProperty("card", True)
        self._build_ui()
        self.refresh()

    # ------------------------------------------------------------------
    # Konstruksi UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(8)

        title = QLabel("Hubungkan Google (Sheets API langsung)")
        title.setProperty("sectionTitle", True)
        layout.addWidget(title)

        self.guide_label = QLabel(
            "Kredensial OAuth Desktop sudah ditanam saat build dari GitHub "
            "Secrets, jadi tidak perlu diisi lagi. Token hanya disimpan di "
            "SecretStore/keyring, tidak pernah di settings.json atau log. Isian "
            "kredensial hanya muncul bila build tidak membawanya (build lokal)."
        )
        self.guide_label.setProperty("helper", True)
        self.guide_label.setWordWrap(True)
        layout.addWidget(self.guide_label)

        # Isian kredensial: hanya tampil bila perlu (build tanpa kredensial
        # atau pengguna membuka opsi lanjutan untuk menimpa).
        self.credentials_box = QWidget()
        credentials_layout = QVBoxLayout(self.credentials_box)
        credentials_layout.setContentsMargins(0, 0, 0, 0)
        credentials_layout.setSpacing(4)

        client_lbl = QLabel("OAuth Client ID (Desktop app)")
        client_lbl.setProperty("fieldLabel", True)
        self.google_client_edit = QLineEdit()
        self.google_client_edit.setPlaceholderText(
            "xxxxx.apps.googleusercontent.com"
        )
        self.google_client_edit.textChanged.connect(self._update_google_gating)
        credentials_layout.addWidget(client_lbl)
        credentials_layout.addWidget(self.google_client_edit)

        secret_lbl = QLabel("OAuth Client secret")
        secret_lbl.setProperty("fieldLabel", True)
        self.google_secret_edit = QLineEdit()
        self.google_secret_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.google_secret_edit.setPlaceholderText("Client secret OAuth Desktop")
        self.google_secret_edit.textChanged.connect(self._update_google_gating)
        credentials_layout.addWidget(secret_lbl)
        credentials_layout.addWidget(self.google_secret_edit)

        self.credentials_box.setVisible(False)
        layout.addWidget(self.credentials_box)

        sheet_lbl = QLabel("Tautan spreadsheet tujuan (satu spreadsheet)")
        sheet_lbl.setProperty("fieldLabel", True)
        self.google_sheet_edit = QLineEdit()
        self.google_sheet_edit.setPlaceholderText(
            "https://docs.google.com/spreadsheets/d/<ID>/edit"
        )
        layout.addWidget(sheet_lbl)
        layout.addWidget(self.google_sheet_edit)

        # QHBoxLayout (bukan FlowLayout) agar baris tombol selalu mendapat
        # tinggi dari layout vertikal induk; FlowLayout di dalam host QWidget
        # bisa berakhir 0 px sehingga tombol tidak tergambar.
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.google_connect_btn = QPushButton("Hubungkan Google")
        self.google_connect_btn.setProperty("role", "primary")
        self.google_connect_btn.setToolTip(
            "Buka browser untuk menyetujui akses drive.file + spreadsheets"
        )
        self.google_connect_btn.clicked.connect(self.connect_google)
        actions.addWidget(self.google_connect_btn)

        self.google_test_btn = QPushButton("Uji Akses Spreadsheet")
        self.google_test_btn.setProperty("role", "secondary")
        self.google_test_btn.clicked.connect(self.test_google_access)
        actions.addWidget(self.google_test_btn)

        self.google_save_btn = QPushButton("Simpan Tautan")
        self.google_save_btn.setProperty("role", "secondary")
        self.google_save_btn.clicked.connect(self.save_google_config)
        actions.addWidget(self.google_save_btn)

        self.google_disconnect_btn = QPushButton("Putuskan")
        self.google_disconnect_btn.setProperty("role", "dangerSoft")
        self.google_disconnect_btn.clicked.connect(self.disconnect_google)
        actions.addWidget(self.google_disconnect_btn)

        actions.addStretch(1)
        layout.addLayout(actions)

        self.google_status = QLabel("Belum terhubung ke Google")
        self.google_status.setProperty("helper", True)
        self.google_status.setWordWrap(True)
        layout.addWidget(self.google_status)

    # ------------------------------------------------------------------
    # Status & gating
    # ------------------------------------------------------------------
    def _set_status(self, text: str) -> None:
        self.google_status.setText(text)

    def _sync_credentials_visibility(self) -> None:
        """Tampilkan isian kredensial hanya bila build tidak membawa kredensial.

        Kredensial OAuth ditanam saat build dari GitHub Secrets; pengguna tidak
        boleh diminta mengisinya lagi. Form hanya muncul pada build tanpa
        kredensial (mis. build lokal/dev).
        """
        self.credentials_box.setVisible(not self._builtin_available)

    def refresh(self) -> None:
        """Muat status Google tanpa pernah menampilkan nilai rahasia."""
        try:
            cfg = google_credentials.load_config()
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"Gagal memuat konfigurasi Google: {exc}")
            return
        self._builtin_available = bool(
            cfg.get("has_builtin_client_id") and cfg.get("has_builtin_client_secret")
        )
        self._sync_credentials_visibility()

        try:
            self._stored_credentials = google_credentials.resolve_client_credentials()
        except Exception:  # noqa: BLE001 - jangan gagalkan seluruh kartu
            self._stored_credentials = ("", "")
        self.google_client_edit.setText(cfg.get("client_id") or "")
        self.google_sheet_edit.setText(cfg.get("spreadsheet_url") or "")
        self.google_secret_edit.clear()

        if cfg.get("configured"):
            email = cfg.get("account_email") or ""
            self._set_status(
                f"Terhubung{(' sebagai ' + email) if email else ''}. "
                f"Spreadsheet: {cfg.get('spreadsheet_url')}"
            )
        elif cfg.get("has_oauth_client"):
            self._set_status(
                "Siap: kredensial OAuth tersedia. Klik 'Hubungkan Google' untuk "
                "memberi izin akun."
            )
        elif cfg.get("has_client_id") or cfg.get("has_client_secret"):
            self._set_status(
                "Kredensial OAuth belum lengkap (Client ID dan Client secret)."
            )
        elif self._builtin_available:
            self._set_status("Belum terhubung ke Google.")
        else:
            self._set_status(
                "Fitur Google nonaktif: build ini tidak membawa Client ID/secret "
                "OAuth. Isi kredensial di atas (build lokal) atau pakai jalur "
                "Apps Script di Pengaturan modul Sekre."
            )
        self._update_google_gating()

    def _effective_google_credentials(self) -> tuple[str, str]:
        """Client ID + secret efektif: isian pengguna > cache tersimpan/build."""
        stored_id, stored_secret = self._stored_credentials
        return (
            self.google_client_edit.text().strip() or stored_id,
            self.google_secret_edit.text().strip() or stored_secret,
        )

    def _update_google_gating(self) -> None:
        """Aktifkan tombol OAuth hanya bila Client ID + secret tersedia."""
        client_id, client_secret = self._effective_google_credentials()
        enabled = bool(client_id and client_secret) and not self._busy
        self.google_connect_btn.setEnabled(enabled)
        self.google_test_btn.setEnabled(enabled)
        if not enabled:
            self.google_connect_btn.setToolTip(
                "Nonaktif: Client ID dan Client secret OAuth belum tersedia, atau "
                "proses lain sedang berjalan."
            )
            self.google_test_btn.setToolTip(
                "Nonaktif: Client ID dan Client secret OAuth belum tersedia."
            )
        else:
            self.google_connect_btn.setToolTip(
                "Buka browser untuk menyetujui akses drive.file + spreadsheets"
            )
            self.google_test_btn.setToolTip("Baca metadata dan nilai uji spreadsheet.")

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.google_connect_btn.setEnabled(not busy)
        self.google_test_btn.setEnabled(not busy)
        if not busy:
            self._update_google_gating()

    # ------------------------------------------------------------------
    # Aksi
    # ------------------------------------------------------------------
    def save_google_config(self) -> None:
        """Simpan tautan spreadsheet (dan kredensial hanya bila diisi)."""
        client_id = self.google_client_edit.text().strip()
        client_secret = self.google_secret_edit.text().strip()
        sheet_url = self.google_sheet_edit.text().strip()
        try:
            if sheet_url:
                extract_spreadsheet_id(sheet_url)
            if client_id:
                google_credentials.save_client_id(client_id)
            if client_secret:
                google_credentials.save_client_secret(client_secret)
            google_credentials.save_spreadsheet_url(sheet_url)
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"Gagal menyimpan: {exc}")
            return
        self.refresh()
        self._set_status("Tautan tersimpan. Klik 'Hubungkan Google' untuk otorisasi.")

    def connect_google(self) -> None:
        """OAuth Desktop + PKCE loopback di thread latar (UI tidak membeku)."""
        if self._busy:
            return
        from secrets import token_urlsafe

        client_id, client_secret = self._effective_google_credentials()
        if not (client_id and client_secret):
            self._set_status(
                "Fitur Google nonaktif: Client ID dan Client secret OAuth belum "
                "tersedia."
            )
            return
        try:
            verifier, challenge = create_pkce_pair()
            state = token_urlsafe(16)
            server = LoopbackServer()
            # Wajib: tanpa ini Google mengembalikan state acak dan verifikasi
            # '' != state membuat semua otorisasi ditolak.
            server.expected_state = state
            server.start()
            url = build_authorization_url(
                client_id, server.redirect_uri(), state, challenge
            )
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"Gagal memulai otorisasi: {exc}")
            return

        redirect_uri = server.redirect_uri()
        entered_id = self.google_client_edit.text().strip()
        entered_secret = self.google_secret_edit.text().strip()
        sheet_url = self.google_sheet_edit.text().strip()

        def work() -> dict:
            try:
                result = server.wait_result(timeout=180.0)
                return exchange_authorization_code(
                    client_id,
                    result["code"],
                    verifier,
                    redirect_uri,
                    client_secret=client_secret,
                )
            finally:
                server.stop()

        def on_success(tokens: dict) -> None:
            try:
                if entered_id:
                    google_credentials.save_client_id(entered_id)
                if entered_secret:
                    google_credentials.save_client_secret(entered_secret)
                if sheet_url:
                    google_credentials.save_spreadsheet_url(sheet_url)
                google_credentials.save_tokens(tokens)
            except Exception as exc:  # noqa: BLE001
                self._set_status(f"Gagal menyimpan token Google: {exc}")
            else:
                self._set_status("Terhubung ke Google. Token tersimpan di SecretStore.")

        def on_error(message: str) -> None:
            self._set_status(f"Gagal menghubungkan Google: {message}")

        self._set_busy(True)
        self._set_status("Menunggu otorisasi di browser…")
        QDesktopServices.openUrl(QUrl(url))
        submit_task(
            work,
            on_success=on_success,
            on_error=on_error,
            on_finished=self._on_google_finished,
            keep_alive=self._tasks,
        )

    def test_google_access(self) -> None:
        """Baca metadata + nilai uji pada spreadsheet terpilih (thread latar)."""
        if self._busy:
            return
        client_id, client_secret = self._effective_google_credentials()
        if not (client_id and client_secret):
            self._set_status(
                "Fitur Google nonaktif: Client ID dan Client secret OAuth belum "
                "tersedia."
            )
            return
        sheet_url = self.google_sheet_edit.text().strip()

        def work() -> dict:
            sid = extract_spreadsheet_id(sheet_url)
            access = google_credentials.get_access_token()
            return probe_sheets_access(access, sid)

        def on_success(data: dict) -> None:
            self._set_status(
                f"Akses OK: {data.get('title', '-')} "
                f"({len(data.get('sheets') or [])} sheet; uji baca "
                f"{data.get('probe_range')})"
            )

        def on_error(message: str) -> None:
            self._set_status(f"Gagal uji akses: {message}")

        self._set_busy(True)
        self._set_status("Menguji akses spreadsheet…")
        submit_task(
            work,
            on_success=on_success,
            on_error=on_error,
            on_finished=self._on_google_finished,
            keep_alive=self._tasks,
        )

    def disconnect_google(self) -> None:
        try:
            google_credentials.disconnect()
            self._set_status("Token Google dihapus dari SecretStore.")
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"Gagal memutus: {exc}")
        self.refresh()

    def _on_google_finished(self) -> None:
        self._set_busy(False)


__all__ = ["GoogleConnectionCard", "GoogleAuthError"]
