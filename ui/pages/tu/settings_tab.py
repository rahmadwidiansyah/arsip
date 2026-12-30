"""Tab Pengaturan TU: default arsip, ambang OCR/AI, master, editor skill."""

from __future__ import annotations

import shutil
from typing import Any, Dict, Optional

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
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

from core.paths import MASTER_XLSX_FILE
from core.references import check_master_reference
from core.settings import load_public_settings, save_settings
from src.master_loader import load_master_data
from src.skills_store import read_skill, reset_skill, write_skill

DEV_CHOICES = ["Copy", "Asli", "Asli & Copy"]


class TuSettingsTab(QWidget):
    """Pengaturan modul TU yang memengaruhi job berikutnya."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._build_ui()
        self.refresh()

    # ------------------------------------------------------------------
    # Konstruksi UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll, 1)

        host = QWidget()
        scroll.setWidget(host)
        layout = QVBoxLayout(host)
        layout.setContentsMargins(0, 0, 8, 12)
        layout.setSpacing(16)
        layout.addWidget(self._build_defaults_group())
        layout.addWidget(self._build_ocr_group())
        layout.addWidget(self._build_master_group())
        layout.addWidget(self._build_skill_group())
        layout.addStretch(1)

        footer = QHBoxLayout()
        footer.setSpacing(12)
        self.status_label = QLabel("")
        self.status_label.setProperty("helper", True)
        self.status_label.setWordWrap(True)
        footer.addWidget(self.status_label, 1)
        self.save_defaults_btn = QPushButton("Simpan Pengaturan")
        self.save_defaults_btn.setProperty("role", "primary")
        self.save_defaults_btn.clicked.connect(self.save_defaults)
        footer.addWidget(self.save_defaults_btn, 0)
        outer.addLayout(footer)

    def _build_defaults_group(self) -> QGroupBox:
        group = QGroupBox("Default Arsip")
        grid = QGridLayout(group)
        grid.setContentsMargins(16, 12, 16, 16)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(12)

        self.default_unit_edit = QLineEdit()
        self.default_location_edit = QLineEdit()
        self.default_rack_edit = QLineEdit()
        self.default_disposition_from_edit = QLineEdit()
        self.default_disposition_to_edit = QLineEdit()
        self.default_development_combo = QComboBox()
        self.default_development_combo.addItems(DEV_CHOICES)

        def add_cell(r: int, c: int, label_text: str, widget: QWidget) -> None:
            box = QVBoxLayout()
            box.setSpacing(4)
            label = QLabel(label_text)
            label.setProperty("fieldLabel", True)
            box.addWidget(label)
            box.addWidget(widget)
            grid.addLayout(box, r, c)

        add_cell(0, 0, "Unit pengolah bawaan", self.default_unit_edit)
        add_cell(0, 1, "Lokasi simpan bawaan", self.default_location_edit)
        add_cell(1, 0, "No. rak bawaan", self.default_rack_edit)
        add_cell(1, 1, "Tingkat perkembangan bawaan", self.default_development_combo)
        add_cell(2, 0, "Disposisi dari (bawaan)", self.default_disposition_from_edit)
        add_cell(2, 1, "Disposisi kepada (bawaan)", self.default_disposition_to_edit)
        return group

    def _build_ocr_group(self) -> QGroupBox:
        group = QGroupBox("OCR dan AI")
        form = QVBoxLayout(group)
        form.setContentsMargins(16, 12, 16, 16)
        form.setSpacing(12)

        nums = QHBoxLayout()
        nums.setSpacing(16)
        self.confidence_spin = QDoubleSpinBox()
        self.confidence_spin.setRange(0.0, 1.0)
        self.confidence_spin.setSingleStep(0.05)
        self.confidence_spin.setDecimals(2)
        self.confidence_spin.setMaximumWidth(180)

        self.llm_timeout_spin = QSpinBox()
        self.llm_timeout_spin.setRange(1, 3600)
        self.llm_timeout_spin.setSuffix(" detik")
        self.llm_timeout_spin.setMaximumWidth(180)

        for label_text, widget in (
            ("Ambang kepercayaan OCR", self.confidence_spin),
            ("Timeout AI", self.llm_timeout_spin),
        ):
            box = QVBoxLayout()
            box.setSpacing(4)
            label = QLabel(label_text)
            label.setProperty("fieldLabel", True)
            box.addWidget(label)
            box.addWidget(widget)
            nums.addLayout(box)
        nums.addStretch(1)
        form.addLayout(nums)

        self.vision_check = QCheckBox("Kirim halaman 1 ke vision model")
        self.notification_check = QCheckBox("Notifikasi desktop saat job selesai")
        form.addWidget(self.vision_check)
        form.addWidget(self.notification_check)
        return group

    def _build_master_group(self) -> QGroupBox:
        group = QGroupBox("Master Referensi")
        form = QVBoxLayout(group)
        form.setContentsMargins(16, 12, 16, 16)
        form.setSpacing(12)

        self.master_status_label = QLabel("")
        self.master_status_label.setProperty("helper", True)
        self.master_status_label.setWordWrap(True)
        form.addWidget(self.master_status_label)

        row = QHBoxLayout()
        row.setSpacing(8)
        pick_btn = QPushButton("Pilih file master XLSX")
        pick_btn.setProperty("role", "secondary")
        pick_btn.clicked.connect(self.pick_master)
        reload_btn = QPushButton("Muat ulang master")
        reload_btn.setProperty("role", "secondary")
        reload_btn.clicked.connect(self.reload_master)
        row.addWidget(pick_btn)
        row.addWidget(reload_btn)
        row.addStretch(1)
        form.addLayout(row)
        return group

    def _build_skill_group(self) -> QGroupBox:
        group = QGroupBox("Skill dan Prompt Ekstraksi")
        form = QVBoxLayout(group)
        form.setContentsMargins(16, 12, 16, 16)
        form.setSpacing(12)

        self.skill_status_label = QLabel("")
        self.skill_status_label.setProperty("helper", True)
        self.skill_status_label.setWordWrap(True)
        form.addWidget(self.skill_status_label)

        self.skill_edit = QPlainTextEdit()
        self.skill_edit.setProperty("mono", True)
        self.skill_edit.setMinimumHeight(200)
        self.skill_edit.setPlaceholderText("Isi skill (prompt) agent ekstraksi")
        form.addWidget(self.skill_edit, 1)

        row = QHBoxLayout()
        row.setSpacing(8)
        save_skill_btn = QPushButton("Simpan Skill")
        save_skill_btn.setProperty("role", "secondary")
        save_skill_btn.clicked.connect(self.save_skill)
        reset_skill_btn = QPushButton("Kembalikan Skill Bawaan")
        reset_skill_btn.setProperty("role", "secondary")
        reset_skill_btn.clicked.connect(self.reset_skill)
        row.addWidget(save_skill_btn)
        row.addWidget(reset_skill_btn)
        row.addStretch(1)
        form.addLayout(row)
        return group

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def refresh(self) -> None:
        """Muat ulang nilai form dari pengaturan, master, dan file skill."""
        settings = self._load_public()
        self._populate_settings(settings)
        self._update_master_status(check_master_reference())
        self._update_skill_status()

    def save_defaults(self) -> None:
        """Simpan semua field pengaturan (default arsip + OCR/AI)."""
        settings = self._load_public()
        settings["default_unit"] = self.default_unit_edit.text().strip()
        settings["default_location"] = self.default_location_edit.text().strip()
        settings["default_rack"] = self.default_rack_edit.text().strip()
        settings["default_development"] = self.default_development_combo.currentText().strip()
        settings["default_disposition_from"] = self.default_disposition_from_edit.text().strip()
        settings["default_disposition_to"] = self.default_disposition_to_edit.text().strip()
        settings["confidence_threshold"] = float(self.confidence_spin.value())
        settings["llm_timeout"] = int(self.llm_timeout_spin.value())
        settings["send_vision_page1"] = bool(self.vision_check.isChecked())
        settings["desktop_notification"] = bool(self.notification_check.isChecked())
        save_settings(settings)
        self.status_label.setText("Pengaturan tersimpan. Job berikutnya memakai nilai baru")

    def pick_master(self) -> None:
        start = str(MASTER_XLSX_FILE.parent)
        path, _ = QFileDialog.getOpenFileName(self, "Pilih workbook master", start, "Excel (*.xlsx)")
        if not path:
            return
        try:
            MASTER_XLSX_FILE.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, MASTER_XLSX_FILE)
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal menyalin master: {exc}")
            return
        self._update_master_status(check_master_reference(MASTER_XLSX_FILE))

    def reload_master(self) -> None:
        try:
            master = load_master_data()
            count = len(master.get("classifications") or [])
            self.status_label.setText(f"Master dimuat ulang: {count} kode klasifikasi")
            self._update_master_status(check_master_reference())
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal memuat ulang master: {exc}")

    def save_skill(self) -> None:
        try:
            result = write_skill(self.skill_edit.toPlainText())
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal menyimpan skill: {exc}")
            return
        self._update_skill_status()
        self.status_label.setText(f"Skill tersimpan ({result.get('size', 0)} bytes)")

    def reset_skill(self) -> None:
        try:
            result = reset_skill()
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal mereset skill: {exc}")
            return
        self.skill_edit.setPlainText(str(result.get("content") or ""))
        self._update_skill_status()
        self.status_label.setText("Skill dikembalikan ke bawaan")

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _load_public(self) -> Dict[str, Any]:
        return load_public_settings()

    def _populate_settings(self, settings: Dict[str, Any]) -> None:
        self._updating = True
        try:
            self.default_unit_edit.setText(str(settings.get("default_unit") or ""))
            self.default_location_edit.setText(str(settings.get("default_location") or ""))
            self.default_rack_edit.setText(str(settings.get("default_rack") or ""))
            self.default_disposition_from_edit.setText(
                str(settings.get("default_disposition_from") or "")
            )
            self.default_disposition_to_edit.setText(
                str(settings.get("default_disposition_to") or "")
            )
            dev = str(settings.get("default_development") or "Copy")
            index = self.default_development_combo.findText(dev)
            self.default_development_combo.setCurrentIndex(index if index >= 0 else 0)
            self.confidence_spin.setValue(float(settings.get("confidence_threshold", 0.85)))
            self.llm_timeout_spin.setValue(int(settings.get("llm_timeout", 120)))
            self.vision_check.setChecked(bool(settings.get("send_vision_page1", True)))
            self.notification_check.setChecked(bool(settings.get("desktop_notification", True)))
        finally:
            self._updating = False

    def _update_master_status(self, status: Any) -> None:
        if status.exists:
            self.master_status_label.setText(f"Master siap: {status.path}")
        else:
            self.master_status_label.setText(f"{status.message} {status.guidance}")

    def _update_skill_status(self) -> None:
        try:
            skill = read_skill()
        except Exception as exc:  # noqa: BLE001
            self.skill_status_label.setText(f"Skill tidak tersedia: {exc}")
            return
        self.skill_edit.setPlainText(str(skill.get("content") or ""))
        description = f" | {skill.get('description')}" if skill.get("description") else ""
        self.skill_status_label.setText(
            f"Skill {skill.get('name', '-')} (diperbarui {skill.get('updated_at', '-')}{description})"
        )
