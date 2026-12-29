"""Tab Pengaturan Sekre: nomor berkas, uraian disposisi, kesiapan Apps Script."""

from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QLabel,
    QSpinBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.settings import load_settings, save_settings
from modules.sekre.service import service as sekre_service


class SekreSettingsTab(QWidget):
    """Pengaturan lokal Sekre (tidak ada panggilan jaringan)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._build_ui()
        self.refresh()

    # ------------------------------------------------------------------
    # Konstruksi UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 4, 12, 4)
        layout.setSpacing(12)

        numbers = QGridLayout()
        numbers.setHorizontalSpacing(8)
        numbers.setVerticalSpacing(6)
        numbers.addWidget(QLabel("No. berkas terakhir"), 0, 0)
        self.last_berkas_spin = QSpinBox()
        self.last_berkas_spin.setRange(0, 999999)
        numbers.addWidget(self.last_berkas_spin, 1, 0)
        save_btn = QPushButton("Simpan Nomor")
        save_btn.setProperty("role", "secondary")
        save_btn.clicked.connect(self.save_last_berkas)
        numbers.addWidget(save_btn, 2, 0)
        self.next_info = QLabel("Agenda berikutnya: - | Berkas berikutnya: -")
        self.next_info.setProperty("helper", True)
        numbers.addWidget(self.next_info, 3, 0)
        layout.addLayout(numbers)

        uraian_row = QVBoxLayout()
        uraian_title = QLabel("Uraian disposisi memakai")
        uraian_title.setProperty("sectionTitle", True)
        uraian_row.addWidget(uraian_title)
        self.uraian_combo = QComboBox()
        self.uraian_combo.addItem("Nomor surat", "nomor_surat")
        self.uraian_combo.addItem("Nomor agenda", "nomor_agenda")
        self.uraian_combo.currentIndexChanged.connect(self._save_uraian_setting)
        uraian_row.addWidget(self.uraian_combo)
        layout.addLayout(uraian_row)

        apps_script = QLabel(
            "Kesiapan Apps Script: sinkronisasi ke spreadsheet belum terhubung. "
            "Data tersimpan di DB lokal; hasil TSV KK/DIB siap disalin manual ke "
            "spreadsheet kantor. Tab ini tidak memanggil jaringan."
        )
        apps_script.setProperty("helper", True)
        apps_script.setWordWrap(True)
        layout.addWidget(apps_script)

        self.status_label = QLabel("")
        self.status_label.setProperty("helper", True)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        layout.addStretch(1)

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def refresh(self) -> None:
        try:
            nums = sekre_service.get_next_numbers()
            self.last_berkas_spin.setValue(int(nums.get("last_no_berkas", 0)))
            self.next_info.setText(
                f"Agenda berikutnya: {nums.get('next_agenda')} | Berkas berikutnya: {nums.get('next_no_berkas')}"
            )
        except Exception as exc:  # noqa: BLE001
            self.next_info.setText(f"Gagal memuat nomor: {exc}")

        settings = load_settings()
        mode = str(settings.get("sekre_uraian_disposisi_nomor", "nomor_surat"))
        index = self.uraian_combo.findData(mode)
        if index >= 0:
            self.uraian_combo.blockSignals(True)
            self.uraian_combo.setCurrentIndex(index)
            self.uraian_combo.blockSignals(False)

    def save_last_berkas(self) -> None:
        try:
            res = sekre_service.set_last_no_berkas(int(self.last_berkas_spin.value()))
            self.refresh()
            self.status_label.setText(f"No. berkas terakhir disimpan ({res.get('last_no_berkas')}).")
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal menyimpan nomor: {exc}")

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _save_uraian_setting(self) -> None:
        mode = str(self.uraian_combo.currentData() or "nomor_surat")
        settings = load_settings()
        settings["sekre_uraian_disposisi_nomor"] = mode
        save_settings(settings)
        self.status_label.setText(f"Pengaturan uraian disposisi disimpan: {mode}.")
