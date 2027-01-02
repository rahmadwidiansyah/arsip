"""Tab Pengaturan Sekre: nomor berkas, uraian disposisi, pemisah TSV, & template Apps Script."""

from __future__ import annotations

from typing import Any, Dict, Optional

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.settings import load_settings, save_settings
from modules.sekre import sheets_client
from modules.sekre.service import service as sekre_service
from core.engine import google_credentials
from core.engine.skills_store import read_skill, reset_skill, write_skill
from ui.async_utils import submit_task
from ui.widgets.flow_layout import FlowLayout


class SekreSettingsTab(QWidget):
    """Pengaturan Sekre: penomoran, format TSV, dan integrasi template Apps Script."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._testing = False
        self._build_ui()
        self.refresh()

    # ------------------------------------------------------------------
    # Konstruksi UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 8, 8)
        layout.setSpacing(16)

        # ---- Skill & Prompt Ekstraksi (di depan agar mudah ditemukan) ----
        skill_card = QFrame()
        self.skill_card = skill_card
        skill_card.setProperty("card", True)
        skill_layout = QVBoxLayout(skill_card)
        skill_layout.setContentsMargins(20, 16, 20, 16)
        skill_layout.setSpacing(12)

        skill_title = QLabel("Skill dan Prompt Ekstraksi")
        skill_title.setProperty("sectionTitle", True)
        skill_layout.addWidget(skill_title)

        self.skill_status_label = QLabel("")
        self.skill_status_label.setProperty("helper", True)
        self.skill_status_label.setWordWrap(True)
        skill_layout.addWidget(self.skill_status_label)

        self.skill_edit = QPlainTextEdit()
        self.skill_edit.setProperty("mono", True)
        self.skill_edit.setMinimumHeight(200)
        self.skill_edit.setPlaceholderText("Isi skill (prompt) agent ekstraksi")
        skill_layout.addWidget(self.skill_edit, 1)

        self.skill_note_label = QLabel("")
        self.skill_note_label.setProperty("helper", True)
        self.skill_note_label.setWordWrap(True)
        skill_layout.addWidget(self.skill_note_label)

        skill_actions = QHBoxLayout()
        skill_actions.setSpacing(8)
        save_skill_btn = QPushButton("Simpan Skill")
        save_skill_btn.setProperty("role", "secondary")
        save_skill_btn.clicked.connect(self.save_skill)
        reload_skill_btn = QPushButton("Muat Ulang")
        reload_skill_btn.setProperty("role", "secondary")
        reload_skill_btn.clicked.connect(self.refresh_skill)
        reset_skill_btn = QPushButton("Kembalikan ke Bawaan")
        reset_skill_btn.setProperty("role", "secondary")
        reset_skill_btn.clicked.connect(self.reset_skill)
        skill_actions.addWidget(save_skill_btn)
        skill_actions.addWidget(reload_skill_btn)
        skill_actions.addWidget(reset_skill_btn)
        skill_actions.addStretch(1)
        skill_layout.addLayout(skill_actions)
        layout.addWidget(skill_card)

        num_card = QFrame()
        num_card.setProperty("card", True)
        num_layout = QVBoxLayout(num_card)
        num_layout.setContentsMargins(20, 16, 20, 16)
        num_layout.setSpacing(12)

        num_title = QLabel("Penomoran Agenda dan Berkas")
        num_title.setProperty("sectionTitle", True)
        num_layout.addWidget(num_title)

        num_label = QLabel("No. berkas terakhir")
        num_label.setProperty("fieldLabel", True)
        num_layout.addWidget(num_label)

        num_row = QHBoxLayout()
        num_row.setSpacing(8)
        self.last_berkas_spin = QSpinBox()
        self.last_berkas_spin.setRange(0, 999999)
        self.last_berkas_spin.setMaximumWidth(200)
        save_btn = QPushButton("Simpan Nomor")
        save_btn.setProperty("role", "primary")
        save_btn.clicked.connect(self.save_last_berkas)
        num_row.addWidget(self.last_berkas_spin)
        num_row.addWidget(save_btn)
        num_row.addStretch(1)
        num_layout.addLayout(num_row)

        self.next_info = QLabel("Agenda berikutnya: - | Berkas berikutnya: -")
        self.next_info.setProperty("helper", True)
        num_layout.addWidget(self.next_info)
        layout.addWidget(num_card)

        uraian_card = QFrame()
        uraian_card.setProperty("card", True)
        uraian_layout = QVBoxLayout(uraian_card)
        uraian_layout.setContentsMargins(20, 16, 20, 16)
        uraian_layout.setSpacing(8)

        uraian_title = QLabel("Format Uraian & TSV")
        uraian_title.setProperty("sectionTitle", True)
        uraian_layout.addWidget(uraian_title)

        opts_row = QHBoxLayout()
        opts_row.setSpacing(16)

        u_col = QVBoxLayout()
        u_lbl = QLabel("Uraian disposisi memakai")
        u_lbl.setProperty("fieldLabel", True)
        self.uraian_combo = QComboBox()
        self.uraian_combo.addItem("Nomor surat", "nomor_surat")
        self.uraian_combo.addItem("Nomor agenda", "nomor_agenda")
        self.uraian_combo.setMinimumWidth(200)
        self.uraian_combo.currentIndexChanged.connect(self._save_uraian_setting)
        u_col.addWidget(u_lbl)
        u_col.addWidget(self.uraian_combo)
        opts_row.addLayout(u_col)

        s_col = QVBoxLayout()
        s_lbl = QLabel("Pemisah rumus TSV")
        s_lbl.setProperty("fieldLabel", True)
        self.sep_combo = QComboBox()
        self.sep_combo.addItem("; (Lokal Indonesia)", ";")
        self.sep_combo.addItem(", (Lokal Inggris/US)", ",")
        self.sep_combo.setMinimumWidth(200)
        self.sep_combo.currentIndexChanged.connect(self._save_separator_setting)
        s_col.addWidget(s_lbl)
        s_col.addWidget(self.sep_combo)
        opts_row.addLayout(s_col)
        opts_row.addStretch(1)
        uraian_layout.addLayout(opts_row)
        layout.addWidget(uraian_card)

        # ---- Default Nilai Sekre (KK & DIB) ----
        defaults_card = QFrame()
        defaults_card.setProperty("card", True)
        defaults_layout = QVBoxLayout(defaults_card)
        defaults_layout.setContentsMargins(20, 16, 20, 16)
        defaults_layout.setSpacing(8)

        defaults_title = QLabel("Default Nilai Sekre (KK & DIB)")
        defaults_title.setProperty("sectionTitle", True)
        defaults_layout.addWidget(defaults_title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        def add_default_field(
            r: int, c: int, label_text: str, widget: QWidget, span: int = 1
        ) -> None:
            box = QVBoxLayout()
            box.setSpacing(4)
            lbl = QLabel(label_text)
            lbl.setProperty("fieldLabel", True)
            box.addWidget(lbl)
            box.addWidget(widget)
            grid.addLayout(box, r, c, 1, span)

        self.def_unit_edit = QLineEdit()
        self.def_lokasi_edit = QLineEdit()
        self.def_tingkat_combo = QComboBox()
        self.def_tingkat_combo.addItems(["Asli", "Copy", "Asli & Copy"])
        self.def_bentuk_combo = QComboBox()
        self.def_bentuk_combo.addItems(["Pdf", "Fisik", "Pdf & Fisik"])
        self.def_kategori_combo = QComboBox()
        self.def_kategori_combo.addItems(["Intern", "Ekstern"])
        self.def_disp_from_edit = QLineEdit()
        self.def_rak_edit = QLineEdit()
        self.def_box_edit = QLineEdit()
        self.def_folder_edit = QLineEdit()
        self.def_ket_edit = QLineEdit()
        self.sheet_kk_example_spin = QSpinBox()
        self.sheet_kk_example_spin.setRange(1, 10000)
        self.sheet_kk_example_spin.setValue(2)
        self.sheet_kk_example_spin.setMaximumWidth(200)
        self.sheet_kk_example_spin.setToolTip(
            "Baris contoh DISPOSISI untuk menyalin dropdown & format ke baris baru."
        )
        self.sheet_dib_example_spin = QSpinBox()
        self.sheet_dib_example_spin.setRange(1, 10000)
        self.sheet_dib_example_spin.setValue(17)
        self.sheet_dib_example_spin.setMaximumWidth(200)
        self.sheet_dib_example_spin.setToolTip(
            "Baris contoh Master DIB untuk menyalin dropdown & format ke baris baru."
        )
        # Tautan spreadsheet KK per tahun format (agenda 2026/2027).
        self.kk_url_2026_edit = QLineEdit()
        self.kk_url_2026_edit.setPlaceholderText(
            "https://docs.google.com/spreadsheets/d/.../edit"
        )
        self.kk_url_2027_edit = QLineEdit()
        self.kk_url_2027_edit.setPlaceholderText(
            "https://docs.google.com/spreadsheets/d/.../edit"
        )

        add_default_field(0, 0, "Unit pengolah bawaan", self.def_unit_edit)
        add_default_field(0, 1, "Lokasi simpan bawaan", self.def_lokasi_edit)
        add_default_field(1, 0, "Tingkat perkembangan bawaan", self.def_tingkat_combo)
        add_default_field(1, 1, "Bentuk surat bawaan", self.def_bentuk_combo)
        add_default_field(2, 0, "Kategori bawaan", self.def_kategori_combo)
        add_default_field(2, 1, "Pejabat disposisi (bawaan)", self.def_disp_from_edit)
        add_default_field(3, 0, "No. rak bawaan", self.def_rak_edit)
        add_default_field(3, 1, "No. box bawaan", self.def_box_edit)
        add_default_field(4, 0, "No. folder bawaan", self.def_folder_edit)
        add_default_field(4, 1, "Keterangan bawaan", self.def_ket_edit)
        add_default_field(
            5, 0, "Baris contoh dropdown KK (DISPOSISI)", self.sheet_kk_example_spin
        )
        add_default_field(
            5, 1, "Baris contoh dropdown DIB (Master DIB)", self.sheet_dib_example_spin
        )
        add_default_field(6, 0, "Tautan spreadsheet KK 2026", self.kk_url_2026_edit)
        add_default_field(6, 1, "Tautan spreadsheet KK 2027", self.kk_url_2027_edit)
        defaults_layout.addLayout(grid)

        def_btn_row = QHBoxLayout()
        save_def_btn = QPushButton("Simpan Default")
        save_def_btn.setProperty("role", "primary")
        save_def_btn.clicked.connect(self.save_defaults)
        def_btn_row.addWidget(save_def_btn)
        def_btn_row.addStretch(1)
        defaults_layout.addLayout(def_btn_row)
        layout.addWidget(defaults_card)

        # ---- Google: koneksi aplikasi dikelola di Pengaturan Global ----
        google_card = QFrame()
        self.google_card = google_card
        google_card.setProperty("card", True)
        google_layout = QVBoxLayout(google_card)
        google_layout.setContentsMargins(20, 16, 20, 16)
        google_layout.setSpacing(8)

        google_title = QLabel("Hubungkan Google (Sheets API langsung)")
        google_title.setProperty("sectionTitle", True)
        google_layout.addWidget(google_title)

        google_guide = QLabel(
            "Koneksi Google bersifat aplikasi (satu akun untuk semua modul), jadi "
            "Client ID/secret dan tautan spreadsheet diatur sekali di "
            "Pengaturan Global → Tampilan, OCR dan Data. Kredensial sudah ditanam "
            "saat build dari GitHub Secrets sehingga tidak perlu diisi lagi. "
            "Token hanya disimpan di SecretStore/keyring. Bila belum terhubung, "
            "jalur Apps Script di bawah tetap bisa dipakai."
        )
        google_guide.setProperty("helper", True)
        google_guide.setWordWrap(True)
        google_layout.addWidget(google_guide)

        google_actions = QHBoxLayout()
        google_actions.setSpacing(8)
        self.google_open_settings_btn = QPushButton("Buka Pengaturan Global")
        self.google_open_settings_btn.setProperty("role", "primary")
        self.google_open_settings_btn.setToolTip(
            "Atur koneksi Google, tautan spreadsheet, dan uji akses di sana."
        )
        self.google_open_settings_btn.clicked.connect(self.open_google_settings)
        google_actions.addWidget(self.google_open_settings_btn)
        google_actions.addStretch(1)
        google_layout.addLayout(google_actions)

        self.google_status = QLabel("Belum terhubung ke Google")
        self.google_status.setProperty("helper", True)
        self.google_status.setWordWrap(True)
        google_layout.addWidget(self.google_status)
        layout.addWidget(google_card)

        # ---- Template Apps Script API (legacy, tetap tersedia sebagai cadangan) ----
        sheets_card = QFrame()
        sheets_card.setProperty("card", True)
        sheets_layout = QVBoxLayout(sheets_card)
        sheets_layout.setContentsMargins(20, 16, 20, 16)
        sheets_layout.setSpacing(8)

        sheets_title = QLabel("Integrasi Google Sheets (Template Apps Script)")
        sheets_title.setProperty("sectionTitle", True)
        sheets_layout.addWidget(sheets_title)

        guide = QLabel(
            "1. Klik 'Salin Template Apps Script', lalu paste di spreadsheet (Extensions → Apps Script).\n"
            "2. Isi Script Properties: KK_SPREADSHEET_ID, DIB_SPREADSHEET_ID, SEKRE_API_TOKEN.\n"
            "3. Deploy → New deployment → Web app (Execute as: Me, Access: Anyone).\n"
            "4. Tempel Web App URL (.../exec) & Token di bawah, simpan, lalu Tes Koneksi."
        )
        guide.setProperty("helper", True)
        guide.setWordWrap(True)
        sheets_layout.addWidget(guide)

        url_lbl = QLabel("Web App URL Apps Script")
        url_lbl.setProperty("fieldLabel", True)
        self.apps_url_edit = QLineEdit()
        self.apps_url_edit.setPlaceholderText(
            "https://script.google.com/macros/s/.../exec"
        )
        sheets_layout.addWidget(url_lbl)
        sheets_layout.addWidget(self.apps_url_edit)

        token_lbl = QLabel("Token API (disimpan terenkripsi di SecretStore)")
        token_lbl.setProperty("fieldLabel", True)
        sheets_layout.addWidget(token_lbl)
        token_row = QHBoxLayout()
        token_row.setSpacing(8)
        self.apps_token_edit = QLineEdit()
        self.apps_token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.apps_token_edit.setPlaceholderText("Masukkan token rahasia")
        gen_token_btn = QPushButton("Buat Token")
        gen_token_btn.setProperty("role", "secondary")
        gen_token_btn.clicked.connect(self.generate_token)
        token_row.addWidget(self.apps_token_edit, 1)
        token_row.addWidget(gen_token_btn)
        sheets_layout.addLayout(token_row)

        sheets_actions = FlowLayout(margin=0, hspacing=8, vspacing=8)
        self.save_sheets_btn = QPushButton("Simpan Konfigurasi")
        self.save_sheets_btn.setProperty("role", "primary")
        self.save_sheets_btn.clicked.connect(self.save_sheets_config)
        sheets_actions.addWidget(self.save_sheets_btn)

        self.test_sheets_btn = QPushButton("Tes Koneksi")
        self.test_sheets_btn.setProperty("role", "secondary")
        self.test_sheets_btn.clicked.connect(self.test_sheets_connection)
        sheets_actions.addWidget(self.test_sheets_btn)

        copy_tpl_btn = QPushButton("Salin Template Apps Script")
        copy_tpl_btn.setProperty("role", "accentSoft")
        copy_tpl_btn.clicked.connect(self.copy_template)
        sheets_actions.addWidget(copy_tpl_btn)

        actions_host = QWidget()
        actions_host.setLayout(sheets_actions)
        sheets_layout.addWidget(actions_host)

        self.sheets_status = QLabel("Belum terhubung")
        self.sheets_status.setProperty("helper", True)
        self.sheets_status.setWordWrap(True)
        sheets_layout.addWidget(self.sheets_status)
        layout.addWidget(sheets_card)

        self.status_label = QLabel("")
        self.status_label.setProperty("helper", True)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        layout.addStretch(1)

        scroll.setWidget(host)
        outer.addWidget(scroll)

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def refresh(self) -> None:
        self.refresh_skill()
        try:
            nums = sekre_service.get_next_numbers()
            self.last_berkas_spin.setValue(int(nums.get("last_no_berkas", 0)))
            next_2026 = sekre_service.get_next_numbers(2026).get("next_agenda")
            next_2027 = sekre_service.get_next_numbers(2027).get("next_agenda")
            self.next_info.setText(
                f"Agenda berikutnya: 2026 → {next_2026} | 2027 → {next_2027} | "
                f"Berkas berikutnya: {nums.get('next_no_berkas')}"
            )
        except Exception as exc:  # noqa: BLE001
            self.next_info.setText(f"Gagal memuat nomor: {exc}")

        settings = load_settings() or {}
        mode = str(settings.get("sekre_uraian_disposisi_nomor", "nomor_surat"))
        index = self.uraian_combo.findData(mode)
        if index >= 0:
            self.uraian_combo.blockSignals(True)
            self.uraian_combo.setCurrentIndex(index)
            self.uraian_combo.blockSignals(False)

        sep = "," if str(settings.get("sekre_tsv_separator", ";")) == "," else ";"
        sep_idx = self.sep_combo.findData(sep)
        if sep_idx >= 0:
            self.sep_combo.blockSignals(True)
            self.sep_combo.setCurrentIndex(sep_idx)
            self.sep_combo.blockSignals(False)

        self.def_unit_edit.setText(
            str(settings.get("sekre_default_unit", "Tata Usaha") or "")
        )
        self.def_lokasi_edit.setText(
            str(settings.get("sekre_default_lokasi", "Drive Kesekretariatan") or "")
        )
        self.def_disp_from_edit.setText(
            str(
                settings.get(
                    "sekre_default_disposition_from", "Kepala TVRI Stasiun Jawa Tengah"
                )
                or ""
            )
        )
        self.def_rak_edit.setText(str(settings.get("sekre_default_rak", "") or ""))
        self.def_box_edit.setText(str(settings.get("sekre_default_box", "") or ""))
        self.def_folder_edit.setText(
            str(settings.get("sekre_default_folder", "") or "")
        )
        self.def_ket_edit.setText(
            str(settings.get("sekre_default_keterangan", "") or "")
        )
        try:
            kk_example_row = max(
                1, int(settings.get("sekre_sheet_kk_example_row", 2) or 2)
            )
        except (TypeError, ValueError):
            kk_example_row = 2
        try:
            dib_example_row = max(
                1, int(settings.get("sekre_sheet_dib_example_row", 17) or 17)
            )
        except (TypeError, ValueError):
            dib_example_row = 17
        self.sheet_kk_example_spin.setValue(kk_example_row)
        self.sheet_dib_example_spin.setValue(dib_example_row)
        self.kk_url_2026_edit.setText(
            str(settings.get("sekre_sheet_kk_url_2026", "") or "")
        )
        self.kk_url_2027_edit.setText(
            str(settings.get("sekre_sheet_kk_url_2027", "") or "")
        )
        for combo, key, fallback in (
            (self.def_tingkat_combo, "sekre_default_tingkat", "Asli"),
            (self.def_bentuk_combo, "sekre_default_bentuk", "Pdf"),
            (self.def_kategori_combo, "sekre_default_kategori", "Intern"),
        ):
            val = str(settings.get(key, fallback) or fallback)
            idx = combo.findText(val)
            if idx >= 0:
                combo.setCurrentIndex(idx)

        try:
            google_cfg = google_credentials.load_config()
            if google_cfg.get("configured"):
                email = google_cfg.get("account_email") or ""
                self.google_status.setText(
                    f"Terhubung{(' sebagai ' + email) if email else ''}. "
                    f"Spreadsheet: {google_cfg.get('spreadsheet_url')}"
                )
            elif google_cfg.get("has_oauth_client"):
                self.google_status.setText(
                    "Kredensial OAuth siap; hubungkan akun dari Pengaturan Global."
                )
            else:
                self.google_status.setText("Belum terhubung ke Google")
        except Exception as exc:  # noqa: BLE001
            self.google_status.setText(f"Gagal memuat konfigurasi Google: {exc}")

        try:
            cfg = sheets_client.load_config()
            self.apps_url_edit.setText(cfg.get("url", ""))
            self.apps_token_edit.clear()
            if cfg.get("has_token"):
                self.apps_token_edit.setPlaceholderText(
                    "Token tersimpan (isi untuk mengganti)"
                )
                self.sheets_status.setText(
                    "Siap diuji."
                    if cfg.get("url")
                    else "Token tersimpan; Web App URL belum diisi."
                )
            else:
                self.apps_token_edit.setPlaceholderText("Masukkan token rahasia")
                self.sheets_status.setText(
                    "Belum terhubung. Tempel URL Web App & Token."
                )
        except Exception as exc:  # noqa: BLE001
            self.sheets_status.setText(f"Gagal memuat konfigurasi Sheets: {exc}")

    def refresh_skill(self) -> None:
        try:
            skill = read_skill()
        except Exception as exc:  # noqa: BLE001
            self.skill_status_label.setText(f"Skill tidak tersedia: {exc}")
            self.skill_note_label.setText("")
            return
        self.skill_edit.setPlainText(str(skill.get("content") or ""))
        description = (
            f" | {skill.get('description')}" if skill.get("description") else ""
        )
        self.skill_status_label.setText(
            f"Skill {skill.get('name', '-')} (diperbarui {skill.get('updated_at', '-')}{description})"
        )
        self.skill_note_label.setText(str(skill.get("locked_footer_note") or ""))

    def save_skill(self) -> None:
        try:
            result = write_skill(self.skill_edit.toPlainText())
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal menyimpan skill: {exc}")
            return
        self.refresh_skill()
        self.status_label.setText(f"Skill tersimpan ({result.get('size', 0)} bytes)")

    def reset_skill(self) -> None:
        try:
            result = reset_skill()
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal mereset skill: {exc}")
            return
        self.skill_edit.setPlainText(str(result.get("content") or ""))
        self.refresh_skill()
        self.status_label.setText("Skill dikembalikan ke bawaan")

    def save_last_berkas(self) -> None:
        try:
            res = sekre_service.set_last_no_berkas(int(self.last_berkas_spin.value()))
            self.refresh()
            self.status_label.setText(
                f"No. berkas terakhir disimpan ({res.get('last_no_berkas')})"
            )
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal menyimpan nomor: {exc}")

    def save_defaults(self) -> None:
        settings = load_settings() or {}
        settings.update(
            {
                "sekre_default_unit": self.def_unit_edit.text().strip(),
                "sekre_default_lokasi": self.def_lokasi_edit.text().strip(),
                "sekre_default_tingkat": self.def_tingkat_combo.currentText(),
                "sekre_default_bentuk": self.def_bentuk_combo.currentText(),
                "sekre_default_kategori": self.def_kategori_combo.currentText(),
                "sekre_default_disposition_from": self.def_disp_from_edit.text().strip(),
                "sekre_default_rak": self.def_rak_edit.text().strip(),
                "sekre_default_box": self.def_box_edit.text().strip(),
                "sekre_default_folder": self.def_folder_edit.text().strip(),
                "sekre_default_keterangan": self.def_ket_edit.text().strip(),
                "sekre_sheet_kk_example_row": self.sheet_kk_example_spin.value(),
                "sekre_sheet_dib_example_row": self.sheet_dib_example_spin.value(),
                "sekre_sheet_kk_url_2026": self.kk_url_2026_edit.text().strip(),
                "sekre_sheet_kk_url_2027": self.kk_url_2027_edit.text().strip(),
            }
        )
        save_settings(settings)
        self.status_label.setText("Default nilai Sekre disimpan.")

    def generate_token(self) -> None:
        token = sheets_client.generate_token()
        self.apps_token_edit.setText(token)
        QGuiApplication.clipboard().setText(token)
        self.sheets_status.setText(
            "Token baru dibuat dan disalin ke clipboard. Paste ke Script Property "
            "SEKRE_API_TOKEN lalu klik 'Simpan Konfigurasi'."
        )

    def copy_template(self) -> None:
        try:
            text = sheets_client.get_template_text()
        except Exception as exc:  # noqa: BLE001
            self.sheets_status.setText(f"Gagal membaca template: {exc}")
            return
        QGuiApplication.clipboard().setText(text)
        self.sheets_status.setText(
            "Template Apps Script disalin ke clipboard. Paste ke Extensions → Apps Script."
        )

    def save_sheets_config(self) -> None:
        url = self.apps_url_edit.text().strip()
        token = self.apps_token_edit.text().strip() or None
        try:
            cfg = sheets_client.save_config(url=url, token=token)
        except Exception as exc:  # noqa: BLE001
            self.sheets_status.setText(f"Gagal menyimpan konfigurasi: {exc}")
            return
        if token:
            self.apps_token_edit.clear()
            self.apps_token_edit.setPlaceholderText(
                "Token tersimpan (isi untuk mengganti)"
            )
        self.sheets_status.setText(
            "Konfigurasi tersimpan. Klik 'Tes Koneksi' untuk verifikasi."
            if cfg.get("configured")
            else "Tersimpan (lengkapi URL dan Token agar bisa terhubung)."
        )

    def open_google_settings(self) -> None:
        """Buka Pengaturan Global (koneksi Google dikelola di tingkat aplikasi)."""
        from PySide6.QtWidgets import QApplication

        window = self.window()
        open_settings = getattr(window, "open_settings", None)
        if callable(open_settings):
            open_settings()
            return
        # Fallback (misal diuji tanpa MainWindow): beri tahu lokasinya.
        app = QApplication.instance()
        if app is not None:
            QGuiApplication  # noqa: B018 - jaga impor tetap terpakai
        self.google_status.setText(
            "Buka Pengaturan Global → Tampilan, OCR dan Data untuk mengatur Google."
        )

    def test_sheets_connection(self) -> None:
        if self._testing:
            return
        url = self.apps_url_edit.text().strip()
        token = self.apps_token_edit.text().strip() or None
        self._testing = True
        self.test_sheets_btn.setEnabled(False)
        self.sheets_status.setText("Menghubungi Apps Script…")

        submit_task(
            lambda: sheets_client.test_connection(url=url, token=token),
            on_success=self._on_test_success,
            on_error=self._on_test_error,
            on_finished=self._on_test_finished,
        )

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _on_test_success(self, data: Dict[str, Any]) -> None:
        kk = data.get("kk") or {}
        dib = data.get("dib") or {}
        self.sheets_status.setText(
            f"Terhubung. KK: {kk.get('spreadsheetName', '-')} / {kk.get('sheetName', '-')} "
            f"(baris berikut: {kk.get('nextRow', '-')}, agenda berikut: {kk.get('nextNumber', '-')}) | "
            f"DIB: {dib.get('spreadsheetName', '-')} / {dib.get('sheetName', '-')} "
            f"(baris berikut: {dib.get('nextRow', '-')}, berkas berikut: {dib.get('nextNumber', '-')})."
        )

    def _on_test_error(self, message: str) -> None:
        self.sheets_status.setText(f"Gagal terhubung: {message}")

    def _on_test_finished(self) -> None:
        self._testing = False
        self.test_sheets_btn.setEnabled(True)

    def _save_uraian_setting(self) -> None:
        mode = str(self.uraian_combo.currentData() or "nomor_surat")
        settings = load_settings() or {}
        settings["sekre_uraian_disposisi_nomor"] = mode
        save_settings(settings)
        self.status_label.setText(f"Pengaturan uraian disposisi disimpan: {mode}")

    def _save_separator_setting(self) -> None:
        sep = str(self.sep_combo.currentData() or ";")
        settings = load_settings() or {}
        settings["sekre_tsv_separator"] = sep
        save_settings(settings)
        self.status_label.setText(f"Pemisah rumus TSV default disimpan: {sep}")
