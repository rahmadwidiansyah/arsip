"""Tab Tugas modul TU: filter, tabel job, detail, dan aksi per job."""

from __future__ import annotations

import datetime as _dt
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modules.tu import service as tu_service

_MSG_YES = QMessageBox.StandardButton.Yes

STATUS_LABELS = {
    "queued": "Antre",
    "running": "Diproses",
    "review": "Perlu review",
    "completed": "Selesai",
    "failed": "Gagal",
    "cancelled": "Dibatalkan",
}


def _status_text(status: str) -> str:
    return STATUS_LABELS.get(status, status or "-")


def _fmt_time(value: Any) -> str:
    try:
        ts = float(value)
        if ts <= 0:
            return "-"
        return _dt.datetime.fromtimestamp(ts).strftime("%d/%m %H:%M")
    except Exception:
        return "-"


class TuTasksTab(QWidget):
    """Daftar job TU dengan pencarian, filter status, dan panel detail."""

    open_review_requested = Signal(str, bool)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._jobs: List[Dict[str, Any]] = []
        self._selected_id: str = ""
        self._build_ui()
        self.refresh()

        # Polling hanya saat tab terlihat (dihentikan saat disembunyikan).
        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()

    # ------------------------------------------------------------------
    # Konstruksi
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(12)

        filters = QHBoxLayout()
        filters.setSpacing(8)
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("Cari nama/label/file…")
        self.filter_edit.setMaximumWidth(280)
        self.filter_edit.textChanged.connect(self.apply_filters)
        self.status_filter = QComboBox()
        self.status_filter.addItems(
            ["Semua", "Antre", "Diproses", "Perlu review", "Selesai", "Gagal", "Dibatalkan"]
        )
        self.status_filter.currentTextChanged.connect(self.apply_filters)
        filters.addWidget(self.filter_edit)
        filters.addWidget(self.status_filter)
        filters.addStretch(1)
        layout.addLayout(filters)

        splitter_layout = QHBoxLayout()
        splitter_layout.setSpacing(12)
        splitter_layout.addWidget(self._build_table_card(), 3)
        splitter_layout.addWidget(self._build_detail_card(), 2)
        layout.addLayout(splitter_layout, 1)

        layout.addWidget(self._build_cleanup_panel())

    def _build_table_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("card", True)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        self.jobs_table = QTableWidget(0, 5)
        self.jobs_table.setHorizontalHeaderLabels(
            ["Nama", "Status", "Tahap", "Progres", "Diperbarui"]
        )
        self.jobs_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.jobs_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.jobs_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.jobs_table.verticalHeader().setVisible(False)
        self.jobs_table.setAlternatingRowColors(True)
        self.jobs_table.setShowGrid(False)
        header = self.jobs_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 5):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.jobs_table.itemSelectionChanged.connect(self._on_row_selected)
        layout.addWidget(self.jobs_table)
        return card

    def _build_detail_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("card", True)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        title = QLabel("Detail Tugas")
        title.setProperty("sectionTitle", True)
        layout.addWidget(title)

        self.detail_label = QLabel("Pilih tugas untuk melihat detail.")
        self.detail_label.setProperty("helper", True)
        self.detail_label.setWordWrap(True)
        layout.addWidget(self.detail_label)

        label_row = QHBoxLayout()
        label_row.addWidget(QLabel("Label"))
        self.label_edit = QLineEdit()
        self.label_edit.setPlaceholderText("Label bebas untuk tugas ini")
        save_label_btn = QPushButton("Simpan Label")
        save_label_btn.setProperty("role", "secondary")
        save_label_btn.clicked.connect(self.save_label)
        label_row.addWidget(self.label_edit, 1)
        label_row.addWidget(save_label_btn)
        layout.addLayout(label_row)

        self.stage_label = QLabel("Tahap: -")
        self.stage_label.setProperty("helper", True)
        self.routing_label = QLabel("Routing: -")
        self.routing_label.setProperty("helper", True)
        self.routing_label.setWordWrap(True)
        layout.addWidget(self.stage_label)
        layout.addWidget(self.routing_label)

        self.events_box = QPlainTextEdit()
        self.events_box.setReadOnly(True)
        self.events_box.setPlaceholderText("Log peristiwa tugas tampil di sini.")
        layout.addWidget(self.events_box, 1)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.cancel_btn = QPushButton("Batalkan")
        self.cancel_btn.setProperty("role", "secondary")
        self.cancel_btn.clicked.connect(self.cancel_selected)
        self.retry_btn = QPushButton("Ulangi")
        self.retry_btn.setProperty("role", "secondary")
        self.retry_btn.clicked.connect(self.retry_selected)
        self.delete_btn = QPushButton("Hapus")
        self.delete_btn.setProperty("role", "danger")
        self.delete_btn.clicked.connect(self.delete_selected)
        self.save_direct_btn = QPushButton("Simpan Langsung")
        self.save_direct_btn.setProperty("role", "secondary")
        self.save_direct_btn.clicked.connect(self.save_direct)
        self.review_btn = QPushButton("Buka Review")
        self.review_btn.setProperty("role", "primary")
        self.review_btn.clicked.connect(lambda: self.request_review(preview=False))
        self.preview_btn = QPushButton("Preview")
        self.preview_btn.setProperty("role", "secondary")
        self.preview_btn.clicked.connect(lambda: self.request_review(preview=True))
        for btn in (
            self.cancel_btn,
            self.retry_btn,
            self.delete_btn,
            self.save_direct_btn,
            self.review_btn,
            self.preview_btn,
        ):
            actions.addWidget(btn)
        layout.addLayout(actions)
        return card

    def _build_cleanup_panel(self) -> QFrame:
        panel = QFrame()
        panel.setProperty("card", True)
        row = QHBoxLayout(panel)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(10)
        self.cleanup_check = QCheckBox("Hapus juga berkas cache PDF")
        self.cleanup_btn = QPushButton("Bersihkan tugas selesai")
        self.cleanup_btn.setProperty("role", "secondary")
        self.cleanup_btn.clicked.connect(self.run_cleanup)
        self.cleanup_result = QLabel("")
        self.cleanup_result.setProperty("helper", True)
        row.addWidget(self.cleanup_check)
        row.addWidget(self.cleanup_btn)
        row.addWidget(self.cleanup_result, 1)
        return panel

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def refresh(self) -> None:
        try:
            jobs = tu_service.list_jobs(limit=100) or []
        except Exception as exc:  # noqa: BLE001
            self.detail_label.setText(f"Gagal memuat tugas: {exc}")
            return
        self._jobs = jobs
        self.apply_filters()
        if self._selected_id:
            for index, job in enumerate(self._jobs):
                if job.get("id") == self._selected_id:
                    self.jobs_table.selectRow(index)
                    self._load_detail(job)
                    return

    def apply_filters(self) -> None:
        needle = self.filter_edit.text().strip().lower()
        status_choice = self.status_filter.currentText()

        self.jobs_table.setRowCount(0)
        for job in self._jobs:
            name = str(job.get("label") or job.get("name") or "")
            file_id = str(job.get("file_id") or "")
            if needle and needle not in name.lower() and needle not in file_id.lower():
                continue
            status_text = _status_text(str(job.get("status") or ""))
            if status_choice != "Semua" and status_text != status_choice:
                continue
            row = self.jobs_table.rowCount()
            self.jobs_table.insertRow(row)
            values = [
                name or str(job.get("id", "-")),
                status_text,
                str(job.get("stage") or "-"),
                f"{int(job.get('progress') or 0)}%",
                _fmt_time(job.get("updated_at")),
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col == 0:
                    item.setData(Qt.ItemDataRole.UserRole, str(job.get("id") or ""))
                self.jobs_table.setItem(row, col, item)

    def request_review(self, preview: bool = False) -> None:
        job = self._current_job()
        if job is None:
            QMessageBox.information(self, "Tata Usaha", "Pilih tugas terlebih dahulu.")
            return
        self.open_review_requested.emit(str(job.get("id") or ""), bool(preview))

    # ------------------------------------------------------------------
    # Aksi
    # ------------------------------------------------------------------
    def save_label(self) -> None:
        job = self._current_job()
        if job is None:
            return
        job_id = str(job.get("id") or "")
        label = self.label_edit.text().strip()
        try:
            tu_service.update_label(job_id, label)
            self._show_detail_info(f"Label disimpan: {label}")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal menyimpan label", str(exc))

    def cancel_selected(self) -> None:
        job = self._current_job()
        if job is None:
            return
        try:
            tu_service.cancel_job(str(job.get("id") or ""))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal membatalkan", str(exc))
        self.refresh()

    def retry_selected(self) -> None:
        job = self._current_job()
        if job is None:
            return
        try:
            tu_service.retry_job(str(job.get("id") or ""))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal mengulang", str(exc))
        self.refresh()

    def delete_selected(self) -> None:
        job = self._current_job()
        if job is None:
            return
        if (
            QMessageBox.question(self, "Hapus tugas", "Hapus tugas ini dari daftar?")
            != _MSG_YES
        ):
            return
        try:
            tu_service.delete_job(str(job.get("id") or ""))
            if self._selected_id == job.get("id"):
                self._selected_id = ""
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal menghapus", str(exc))
        self.refresh()

    def save_direct(self) -> None:
        job = self._current_job()
        if job is None:
            return
        job_id = str(job.get("id") or "")
        try:
            result = tu_service.save_job_result(job_id)
            self._show_detail_info(
                f"Hasil disimpan langsung: berkas {result.get('no_berkas', '')} "
                f"({result.get('item_count', 0)} item)."
            )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal menyimpan langsung", str(exc))
        self.refresh()

    def run_cleanup(self) -> None:
        try:
            result = tu_service.cleanup_jobs(
                statuses=["completed"],
                remove_cache=self.cleanup_check.isChecked(),
            )
            self.cleanup_result.setText(
                f"{result.get('deleted_jobs', 0)} tugas dihapus, "
                f"{len(result.get('deleted_files') or [])} berkas cache dibersihkan."
            )
        except Exception as exc:  # noqa: BLE001
            self.cleanup_result.setText(f"Gagal membersihkan: {exc}")
        self.refresh()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _current_job(self) -> Optional[Dict[str, Any]]:
        row = self.jobs_table.currentRow()
        if row < 0:
            return None
        item = self.jobs_table.item(row, 0)
        if item is None:
            return None
        job_id = str(item.data(Qt.ItemDataRole.UserRole) or "")
        for job in self._jobs:
            if str(job.get("id") or "") == job_id:
                return job
        return None

    def _on_row_selected(self) -> None:
        job = self._current_job()
        if job is None:
            return
        self._selected_id = str(job.get("id") or "")
        self._load_detail(job)

    def _load_detail(self, job: Dict[str, Any]) -> None:
        name = str(job.get("label") or job.get("name") or "-")
        self.detail_label.setText(name)
        self.label_edit.setText(str(job.get("label") or ""))
        stage = str(job.get("stage") or "-")
        progress = int(job.get("progress") or 0)
        self.stage_label.setText(f"Tahap: {stage} ({progress}%)")
        if job.get("error"):
            self.stage_label.setText(
                f"{self.stage_label.text()} • Error: {str(job['error'])[:160]}"
            )

        routing = job.get("routing") or {}
        if routing.get("status") == "success":
            self.routing_label.setText(
                f"Routing AI: {routing.get('selected_account')} / {routing.get('selected_model')}"
            )
        else:
            self.routing_label.setText("Routing: -")

        events = job.get("events") or []
        lines = []
        for event in events:
            stage_txt = str(event.get("stage") or "-")
            status_txt = str(event.get("status") or "-")
            detail_txt = str(event.get("detail") or "")
            lines.append(f"[{status_txt}] {stage_txt} {detail_txt}".strip())
        self.events_box.setPlainText("\n".join(lines))

    def _show_detail_info(self, message: str) -> None:
        self.detail_label.setText(message)

    def showEvent(self, event) -> None:  # noqa: N802
        if hasattr(self, "_timer"):
            self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802
        if hasattr(self, "_timer"):
            self._timer.stop()
        super().hideEvent(event)
