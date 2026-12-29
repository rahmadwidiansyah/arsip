"""Tab Baris Tersimpan DIB: tabel paginasi, filter, ekspor TSV/XLSX, reset."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modules.tu import service as tu_service
from ui.async_utils import submit_task
from ui.pages.tu.tsv_dialog import TsvExportDialog

PAGE_SIZE = 50
_MSG_YES = QMessageBox.StandardButton.Yes
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class TuSavedRowsTab(QWidget):
    """Tabel baris DIB tersimpan dengan pencarian, filter tanggal, dan ekspor."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._rows: List[Dict[str, Any]] = []
        self._total: int = 0
        self._page: int = 1
        self._total_pages: int = 1
        self._build_ui()
        self.refresh()

    # ------------------------------------------------------------------
    # Konstruksi
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(12)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Cari no. berkas/uraian…")
        self.search_edit.setMaximumWidth(260)
        self.search_edit.textChanged.connect(self.apply_filters)
        self.date_edit = QLineEdit()
        self.date_edit.setPlaceholderText("Tanggal (YYYY-MM-DD)")
        self.date_edit.setMaximumWidth(160)
        self.date_edit.textChanged.connect(self.apply_filters)
        self.tsv_btn = QPushButton("Salin TSV…")
        self.tsv_btn.setProperty("role", "secondary")
        self.tsv_btn.clicked.connect(self.open_tsv_dialog)
        self.export_btn = QPushButton("Ekspor XLSX")
        self.export_btn.setProperty("role", "secondary")
        self.export_btn.clicked.connect(self.export_xlsx)
        self.reset_btn = QPushButton("Reset output")
        self.reset_btn.setProperty("role", "danger")
        self.reset_btn.clicked.connect(self.reset_output)
        toolbar.addWidget(self.search_edit)
        toolbar.addWidget(self.date_edit)
        toolbar.addStretch(1)
        toolbar.addWidget(self.tsv_btn)
        toolbar.addWidget(self.export_btn)
        toolbar.addWidget(self.reset_btn)
        layout.addLayout(toolbar)

        card = QFrame()
        card.setProperty("card", True)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(12, 10, 12, 10)
        card_layout.setSpacing(8)

        self.rows_table = QTableWidget(0, 6)
        self.rows_table.setHorizontalHeaderLabels(
            ["Baris", "No. Berkas", "Kode", "Uraian", "Tanggal", "Jumlah"]
        )
        self.rows_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.rows_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.rows_table.verticalHeader().setVisible(False)
        self.rows_table.setAlternatingRowColors(True)
        self.rows_table.setShowGrid(False)
        header = self.rows_table.horizontalHeader()
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        for col in (0, 1, 2, 4, 5):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        card_layout.addWidget(self.rows_table)

        pager = QHBoxLayout()
        self.prev_btn = QPushButton("< Sebelumnya")
        self.prev_btn.setProperty("role", "secondary")
        self.prev_btn.clicked.connect(self.prev_page)
        self.next_btn = QPushButton("Berikutnya >")
        self.next_btn.setProperty("role", "secondary")
        self.next_btn.clicked.connect(self.next_page)
        self.page_label = QLabel("Halaman 1 / 1")
        self.page_label.setProperty("helper", True)
        self.total_label = QLabel("0 baris")
        self.total_label.setProperty("helper", True)
        pager.addWidget(self.prev_btn)
        pager.addWidget(self.page_label)
        pager.addWidget(self.next_btn)
        pager.addStretch(1)
        pager.addWidget(self.total_label)
        card_layout.addLayout(pager)
        layout.addWidget(card, 1)

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def refresh(self) -> None:
        """Muat halaman saat ini dari database DIB."""
        try:
            result = tu_service.list_saved_rows(page=self._page, per_page=PAGE_SIZE)
        except Exception as exc:  # noqa: BLE001
            self.total_label.setText(f"Gagal memuat baris: {exc}")
            return
        self._rows = list(result.get("rows") or [])
        self._total = int(result.get("total") or 0)
        self._total_pages = max(1, int(result.get("total_pages") or 1))
        self._page = max(1, min(self._page, self._total_pages))
        self.apply_filters()

    def apply_filters(self) -> None:
        """Terapkan pencarian teks dan filter tanggal pada baris yang sudah dimuat."""
        needle = self.search_edit.text().strip().lower()
        date_text = self.date_edit.text().strip()
        date_valid = DATE_RE.match(date_text) if date_text else None

        self.rows_table.setRowCount(0)
        for row in self._rows:
            uraian = str(row.get("uraian") or "")
            no_berkas = str(row.get("no_berkas") or "")
            kode = str(row.get("kode") or "")
            if needle and needle not in uraian.lower() and needle not in no_berkas.lower() and needle not in kode.lower():
                continue
            if date_valid and str(row.get("tanggal") or "") != date_text:
                continue
            index = self.rows_table.rowCount()
            self.rows_table.insertRow(index)
            values = [
                str(row.get("row_number") or ""),
                no_berkas,
                kode,
                uraian,
                str(row.get("tanggal") or ""),
                str(row.get("jumlah") or ""),
            ]
            for col, value in enumerate(values):
                self.rows_table.setItem(index, col, QTableWidgetItem(value))

        self.page_label.setText(f"Halaman {self._page} / {self._total_pages}")
        self.total_label.setText(f"{self._total} baris tersimpan")
        self.prev_btn.setEnabled(self._page > 1)
        self.next_btn.setEnabled(self._page < self._total_pages)

    def open_tsv_dialog(self) -> None:
        dialog = TsvExportDialog(parent=self)
        dialog.exec()

    def export_xlsx(self) -> None:
        """Bangun ulang workbook output; dijalankan lewat worker thread agar UI tidak beku."""
        submit_task(
            tu_service.export_workbook,
            on_success=self._on_export_done,
            on_error=self._on_export_failed,
        )

    def reset_output(self) -> None:
        if (
            QMessageBox.question(
                self,
                "Reset output",
                "Reset file output XLSX? Data DIB di database tetap aman.",
            )
            != _MSG_YES
        ):
            return
        try:
            tu_service.reset_output()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal reset output", str(exc))
        self.refresh()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def prev_page(self) -> None:
        if self._page > 1:
            self._page -= 1
            self.refresh()

    def next_page(self) -> None:
        if self._page < self._total_pages:
            self._page += 1
            self.refresh()

    def _on_export_done(self, path: Any) -> None:
        QMessageBox.information(self, "XLSX siap", f"Workbook diperbarui:\n{path}")

    def _on_export_failed(self, message: str) -> None:
        QMessageBox.warning(self, "Gagal ekspor XLSX", message)
