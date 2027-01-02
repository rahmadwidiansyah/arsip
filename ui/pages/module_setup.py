"""Setup per modul: TU (master & skill) dan Sekre (pengaturan dasar).

Akun AI, katalog model, dan routing tetap GLOBAL di Pengaturan Global;
dialog di sini hanya menautkan ke sana, tidak menduplikasi pengaturannya.
"""

from __future__ import annotations

import shutil
from typing import Callable, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.paths import MASTER_XLSX_FILE
from core.references import check_master_reference
from core.settings import load_public_settings, save_settings
from core.engine.skills_store import read_skill, reset_skill, write_skill

SETUP_KEY = {"tu": "tu_setup_completed", "sekre": "sekre_setup_completed"}
# Only modules whose setup is genuinely required may nag with a banner. Sekre
# defaults (no. berkas terakhir, unit, lokasi, pemisah TSV) all have safe
# fallbacks, so the banner is never shown for it.
SETUP_MANDATORY = {"tu": True, "sekre": False}
SETUP_TITLES = {
    "tu": "Setup Modul Tata Usaha",
    "sekre": "Setup Modul Sekretariat",
}


def is_setup_completed(module: str) -> bool:
    key = SETUP_KEY.get(str(module or "").strip().lower())
    if not key:
        return True
    try:
        return bool(load_public_settings().get(key))
    except Exception:  # noqa: BLE001 - status setup tidak boleh memblokir UI
        return False


def is_setup_mandatory(module: str) -> bool:
    """Setup modul ini wajib dituntaskan (banner hanya untuk modul wajib)."""
    return SETUP_MANDATORY.get(str(module or "").strip().lower(), False)


def mark_setup_completed(module: str, completed: bool = True) -> None:
    key = SETUP_KEY.get(str(module or "").strip().lower())
    if not key:
        return
    settings = load_public_settings()
    settings[key] = bool(completed)
    save_settings(settings)


class _AiAccountSummary(QWidget):
    """Ringkasan akun AI global; tidak menyimpan kredensial di sini."""

    def __init__(
        self,
        open_global_settings: Optional[Callable[[], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._open_global_settings = open_global_settings
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(12)
        title = QLabel("Akun AI (pengaturan global)")
        title.setProperty("sectionTitle", True)
        desc = QLabel(
            "Akun AI, katalog model, dan routing diatur sekali untuk semua modul "
            "di menu Pengaturan Global. Setup modul ini tidak menyalin pengaturan itu."
        )
        desc.setWordWrap(True)
        desc.setProperty("helper", True)
        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        button = QPushButton("Buka Pengaturan Global")
        button.setProperty("role", "secondary")
        button.clicked.connect(self._open_settings)
        layout.addWidget(title)
        layout.addWidget(desc)
        layout.addWidget(self.status_label)
        layout.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(1)
        self.refresh()

    def _open_settings(self) -> None:
        if self._open_global_settings is not None:
            self._open_global_settings()

    def refresh(self) -> None:
        try:
            from core.engine.llm.pool import manager as ai_manager

            accounts = ai_manager.list_accounts() or []
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Status akun AI tidak dapat dibaca: {exc}")
            return
        active = [item for item in accounts if item.get("is_active")]
        if not accounts:
            self.status_label.setText(
                "Belum ada akun AI. Tambahkan di Pengaturan Global sebelum memproses arsip."
            )
        elif not active:
            self.status_label.setText(
                f"{len(accounts)} akun terdaftar, tetapi belum ada yang aktif. "
                "Aktifkan salah satu di Pengaturan Global."
            )
        else:
            aliases = ", ".join(str(item.get("alias") or "-") for item in active[:3])
            self.status_label.setText(f"{len(active)} akun aktif: {aliases}")


class ModuleSetupDialog(QDialog):
    """Wizard setup per modul dengan jalur lewati dan status tersimpan."""

    finished_setup = Signal(str)

    def __init__(
        self,
        module: str,
        parent: Optional[QWidget] = None,
        open_global_settings: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent)
        self.module = str(module or "tu").strip().lower()
        self.setWindowTitle(SETUP_TITLES.get(self.module, "Setup Modul"))
        self.setModal(True)
        self.setMinimumSize(560, 420)
        self._open_global_settings = open_global_settings
        self._skipped = False
        self._build_ui()
        self._show_step(0)

    # ------------------------------------------------------------------
    # Konstruksi
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.stack = QStackedWidget()
        summary = _AiAccountSummary(self._open_global_settings)
        self.ai_summary = summary
        self.stack.addWidget(summary)
        if self.module == "sekre":
            self.stack.addWidget(self._build_sekre_step())
        else:
            self.stack.addWidget(self._build_master_step())
            self.stack.addWidget(self._build_skill_step())
        self.stack.addWidget(self._build_done_step())
        layout.addWidget(self.stack, 1)

        nav = QWidget()
        nav.setObjectName("wizardNav")
        row = QHBoxLayout(nav)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(8)
        self._skip_btn = QPushButton("Lewati")
        self._skip_btn.setProperty("role", "ghost")
        self._skip_btn.clicked.connect(self.skip_setup)
        self._back_btn = QPushButton("Kembali")
        self._back_btn.setProperty("role", "ghost")
        self._back_btn.clicked.connect(lambda: self._show_step(self.current_step() - 1))
        self._next_btn = QPushButton("Lanjut")
        self._next_btn.setProperty("role", "primary")
        self._next_btn.clicked.connect(self._next_step)
        row.addWidget(self._skip_btn)
        row.addStretch(1)
        row.addWidget(self._back_btn)
        row.addWidget(self._next_btn)
        layout.addWidget(nav)

    def _page(self, title: str, description: str) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(12)
        heading = QLabel(title)
        heading.setProperty("sectionTitle", True)
        desc = QLabel(description)
        desc.setWordWrap(True)
        desc.setProperty("helper", True)
        layout.addWidget(heading)
        layout.addWidget(desc)
        return page, layout

    def _build_master_step(self) -> QWidget:
        page, layout = self._page(
            "Master referensi TU",
            "Pilih workbook master berisi sheet Master Klas JRA SKKAAD, Master UP, "
            "Master Indeks 2, dan Master DIB. Peringatan master hanya berlaku untuk TU.",
        )
        self.master_status_label = QLabel("")
        self.master_status_label.setWordWrap(True)
        pick_btn = QPushButton("Pilih file master XLSX")
        pick_btn.setProperty("role", "secondary")
        pick_btn.clicked.connect(self.pick_master)
        self.master_pick_btn = pick_btn
        layout.addWidget(pick_btn, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.master_status_label)
        layout.addStretch(1)
        self._refresh_master_status()
        return page

    def _build_skill_step(self) -> QWidget:
        page, layout = self._page(
            "Skill dan prompt ekstraksi",
            "Skill dipakai agent ekstraksi pada job berikutnya. Bagian keamanan dan "
            "kontrak skema JSON selalu ditambahkan aplikasi dan tidak diedit di sini.",
        )
        self.skill_edit = QPlainTextEdit()
        self.skill_edit.setProperty("mono", True)
        self.skill_edit.setMinimumHeight(160)
        self.skill_status_label = QLabel("")
        self.skill_status_label.setProperty("helper", True)
        self.skill_status_label.setWordWrap(True)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.save_skill_btn = QPushButton("Simpan Skill")
        self.save_skill_btn.setProperty("role", "primary")
        self.save_skill_btn.clicked.connect(self.save_skill)
        self.reset_skill_btn = QPushButton("Kembalikan ke Bawaan")
        self.reset_skill_btn.setProperty("role", "warning")
        self.reset_skill_btn.clicked.connect(self.reset_skill)
        actions.addWidget(self.save_skill_btn)
        actions.addWidget(self.reset_skill_btn)
        actions.addStretch(1)
        layout.addWidget(self.skill_edit, 1)
        layout.addLayout(actions)
        layout.addWidget(self.skill_status_label)
        self._refresh_skill()
        return page

    def _build_sekre_step(self) -> QWidget:
        page, layout = self._page(
            "Pengaturan dasar Sekretariat",
            "Nomor berkas terakhir dan nilai bawaan dipakai saat menyimpan agenda "
            "ke KK/DIB. Nilai lain dapat diubah kapan saja di tab Pengaturan.",
        )
        settings = load_public_settings()
        self.last_berkas_spin = QSpinBox()
        self.last_berkas_spin.setRange(0, 999999)
        self.last_berkas_spin.setValue(
            int(settings.get("sekre_no_berkas_terakhir") or 0)
        )
        self.unit_edit = QLineEdit(str(settings.get("sekre_default_unit") or ""))
        self.lokasi_edit = QLineEdit(str(settings.get("sekre_default_lokasi") or ""))
        self.sep_combo = QComboBox()
        self.sep_combo.addItem("Titik koma (;)", ";")
        self.sep_combo.addItem("Koma (,)", ",")
        sep = "," if str(settings.get("sekre_tsv_separator", ";")) == "," else ";"
        index = self.sep_combo.findData(sep)
        if index >= 0:
            self.sep_combo.setCurrentIndex(index)

        for label_text, widget in (
            ("No. berkas terakhir", self.last_berkas_spin),
            ("Unit pengolah bawaan", self.unit_edit),
            ("Lokasi simpan bawaan", self.lokasi_edit),
            ("Pemisah TSV", self.sep_combo),
        ):
            label = QLabel(label_text)
            label.setProperty("fieldLabel", True)
            layout.addWidget(label)
            layout.addWidget(widget)
        layout.addStretch(1)
        return page

    def _build_done_step(self) -> QWidget:
        page, layout = self._page(
            "Setup selesai",
            "Status setup disimpan per modul. Anda dapat menjalankan ulang setup "
            "kapan saja dari tab Pengaturan modul.",
        )
        self.done_label = QLabel("")
        self.done_label.setWordWrap(True)
        layout.addWidget(self.done_label)
        layout.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # API publik (juga dipakai pengujian)
    # ------------------------------------------------------------------
    def current_step(self) -> int:
        return self.stack.currentIndex()

    def step_count(self) -> int:
        return self.stack.count()

    def skip_button(self) -> QPushButton:
        return self._skip_btn

    def next_button(self) -> QPushButton:
        return self._next_btn

    def back_button(self) -> QPushButton:
        return self._back_btn

    def was_skipped(self) -> bool:
        return self._skipped

    def skip_setup(self) -> None:
        """Lewati setup: status ditandai selesai agar tidak muncul terus."""
        self._skipped = True
        mark_setup_completed(self.module, True)
        self.finished_setup.emit(self.module)
        self.accept()

    def pick_master(self, path: Optional[str] = None) -> None:
        if path is None:
            start = str(MASTER_XLSX_FILE.parent)
            path, _ = QFileDialog.getOpenFileName(
                self, "Pilih workbook master", start, "Excel (*.xlsx)"
            )
        if not path:
            return
        try:
            MASTER_XLSX_FILE.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, MASTER_XLSX_FILE)
        except Exception as exc:  # noqa: BLE001
            self.master_status_label.setText(f"Gagal menyalin master: {exc}")
            return
        self._refresh_master_status()

    def save_skill(self, content: Optional[str] = None) -> None:
        text = self.skill_edit.toPlainText() if content is None else str(content)
        try:
            written = write_skill(text)
        except Exception as exc:  # noqa: BLE001
            self.skill_status_label.setText(f"Gagal menyimpan skill: {exc}")
            return
        self.skill_status_label.setText(
            f"Skill tersimpan ({written.get('updated_at', '-')})"
        )

    def reset_skill(self) -> None:
        try:
            skill = reset_skill()
        except Exception as exc:  # noqa: BLE001
            self.skill_status_label.setText(f"Gagal mengembalikan skill: {exc}")
            return
        self.skill_edit.setPlainText(str(skill.get("content") or ""))
        self.skill_status_label.setText("Skill dikembalikan ke bawaan")

    def save_sekre_defaults(self) -> None:
        settings = load_public_settings()
        settings["sekre_no_berkas_terakhir"] = str(int(self.last_berkas_spin.value()))
        settings["sekre_default_unit"] = self.unit_edit.text().strip()
        settings["sekre_default_lokasi"] = self.lokasi_edit.text().strip()
        settings["sekre_tsv_separator"] = str(self.sep_combo.currentData() or ";")
        save_settings(settings)

    def finish_setup(self) -> None:
        if self.module == "sekre":
            self.save_sekre_defaults()
        mark_setup_completed(self.module, True)
        self.finished_setup.emit(self.module)
        self.accept()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _refresh_master_status(self) -> None:
        status = check_master_reference()
        text = "Master referensi siap dipakai." if status.exists else status.message
        if not status.exists and status.guidance:
            text = f"{text} {status.guidance}"
        self.master_status_label.setText(text)

    def _refresh_skill(self) -> None:
        try:
            skill = read_skill()
        except Exception as exc:  # noqa: BLE001
            self.skill_status_label.setText(f"Skill tidak tersedia: {exc}")
            return
        self.skill_edit.setPlainText(str(skill.get("content") or ""))
        self.skill_status_label.setText(
            f"Skill {skill.get('name', '-')} (diperbarui {skill.get('updated_at', '-')})"
        )

    def _show_step(self, index: int) -> None:
        last = self.stack.count() - 1
        self.stack.setCurrentIndex(max(0, min(index, last)))
        step = self.stack.currentIndex()
        self._back_btn.setVisible(step > 0)
        self._next_btn.setText("Selesai" if step == last else "Lanjut")

    def _next_step(self) -> None:
        if self.stack.currentIndex() >= self.stack.count() - 1:
            self.finish_setup()
            return
        self._show_step(self.stack.currentIndex() + 1)
        if self.stack.currentIndex() == self.stack.count() - 1:
            self.done_label.setText(self._completion_summary())

    def _completion_summary(self) -> str:
        if self.module == "sekre":
            nums = ""
            try:
                from modules.sekre.service import service as sekre_service

                data = sekre_service.get_next_numbers()
                nums = (
                    f"Agenda berikutnya: {data.get('next_agenda')} | "
                    f"Berkas berikutnya: {data.get('next_no_berkas')}"
                )
            except Exception:  # noqa: BLE001
                nums = ""
            return nums or "Pengaturan dasar Sekretariat tersimpan."
        status = check_master_reference()
        master = (
            "Master referensi siap." if status.exists else "Master referensi belum ada."
        )
        return f"{master} Skill ekstraksi dapat diubah di tab Pengaturan modul TU."


class ModuleSetupBanner(QFrame):
    """Pengumuman setup modul yang belum selesai; disembunyikan setelah selesai."""

    setup_requested = Signal(str)
    skip_requested = Signal(str)

    def __init__(
        self,
        module: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.module = str(module or "tu").strip().lower()
        self._force_hidden = False
        self.setObjectName("setupBanner")
        self.setProperty("card", True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)
        text_box = QVBoxLayout()
        text_box.setSpacing(4)
        title = QLabel("Setup modul belum selesai")
        title.setStyleSheet("font-weight: 600;")
        self.detail_label = QLabel(
            "Lengkapi master, skill, dan pengaturan dasar agar modul siap dipakai."
        )
        self.detail_label.setWordWrap(True)
        self.detail_label.setProperty("helper", True)
        text_box.addWidget(title)
        text_box.addWidget(self.detail_label)
        layout.addLayout(text_box, 1)
        self.start_button = QPushButton("Jalankan setup")
        self.start_button.setProperty("role", "primary")
        self.start_button.clicked.connect(
            lambda: self.setup_requested.emit(self.module)
        )
        self.skip_button = QPushButton("Lewati")
        self.skip_button.setProperty("role", "ghost")
        self.skip_button.clicked.connect(lambda: self.skip_requested.emit(self.module))
        layout.addWidget(self.skip_button, 0)
        layout.addWidget(self.start_button, 0)
        self.refresh()

    def set_review_mode(self, active: bool) -> None:
        """Sembunyikan banner saat pengguna berada di tab Review."""
        self._force_hidden = bool(active)
        self.refresh()

    def refresh(self) -> None:
        if self._force_hidden:
            self.setVisible(False)
            return
        if not is_setup_mandatory(self.module):
            # Modul tanpa setup wajib tidak menampilkan banner pengingat.
            self.setVisible(False)
            return
        self.setVisible(not is_setup_completed(self.module))


__all__ = [
    "ModuleSetupBanner",
    "ModuleSetupDialog",
    "is_setup_completed",
    "is_setup_mandatory",
    "mark_setup_completed",
]
