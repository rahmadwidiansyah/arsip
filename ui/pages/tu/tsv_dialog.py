"""Dialog ekspor TSV DIB: pemisah rumus + rentang baris."""

from __future__ import annotations

from typing import Optional

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from modules.tu import service as tu_service


class TsvExportDialog(QDialog):
    """Pilih pemisah rumus dan rentang baris, lalu salin TSV ke clipboard."""

    SEPARATORS = {
        "Titik koma ( ; )": "semicolon",
        "Koma ( , )": "comma",
    }

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Ekspor TSV DIB")
        self.setModal(True)
        self.setMinimumSize(560, 420)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        form = QFormLayout()
        self.separator_combo = QComboBox()
        self.separator_combo.addItems(list(self.SEPARATORS.keys()))
        self.row_from_spin = QSpinBox()
        self.row_from_spin.setRange(0, 999999)
        self.row_to_spin = QSpinBox()
        self.row_to_spin.setRange(0, 999999)
        form.addRow("Pemisah rumus", self.separator_combo)
        form.addRow("Dari baris", self.row_from_spin)
        form.addRow("Sampai baris", self.row_to_spin)
        layout.addLayout(form)

        note = QLabel(
            "Baris mengacu pada nomor urut data di database (1-based). "
            "Kosongkan (0) untuk mengambil semua baris."
        )
        note.setProperty("helper", True)
        note.setWordWrap(True)
        layout.addWidget(note)

        self.result_box = QPlainTextEdit()
        self.result_box.setReadOnly(True)
        self.result_box.setProperty("mono", True)
        self.result_box.setPlaceholderText("Hasil TSV tampil di sini setelah dibangun")
        layout.addWidget(self.result_box, 1)

        actions = QHBoxLayout()
        build_btn = QPushButton("Bangun TSV")
        build_btn.setProperty("role", "secondary")
        build_btn.clicked.connect(self.build_tsv)
        copy_btn = QPushButton("Salin ke Clipboard")
        copy_btn.setProperty("role", "secondary")
        copy_btn.clicked.connect(self.copy_tsv)
        close_btn = QPushButton("Tutup")
        close_btn.setProperty("role", "ghost")
        close_btn.clicked.connect(self.close)
        actions.addWidget(build_btn)
        actions.addWidget(copy_btn)
        actions.addStretch(1)
        actions.addWidget(close_btn)
        layout.addLayout(actions)

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def separator_value(self) -> str:
        return self.SEPARATORS.get(self.separator_combo.currentText(), "semicolon")

    def row_from(self) -> int:
        value = self.row_from_spin.value()
        return value if value > 0 else None

    def row_to(self) -> int:
        value = self.row_to_spin.value()
        return value if value > 0 else None

    def build_tsv(self) -> str:
        try:
            result = tu_service.build_tsv(
                separator=self.separator_value(),
                row_from=self.row_from(),
                row_to=self.row_to(),
            )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal membangun TSV", str(exc))
            return ""
        tsv = str(result.get("tsv") or "")
        self.result_box.setPlainText(tsv[:50000])
        return tsv

    def build_and_copy(self) -> str:
        tsv = self.build_tsv()
        if tsv:
            QGuiApplication.clipboard().setText(tsv)
        return tsv

    def copy_tsv(self) -> None:
        text = self.result_box.toPlainText()
        if not text:
            text = self.build_tsv()
        if text:
            QGuiApplication.clipboard().setText(text)
