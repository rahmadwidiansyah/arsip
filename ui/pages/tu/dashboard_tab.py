"""Tab Dashboard modul TU: ringkasan tugas dan aksi cepat."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from modules.tu import service as tu_service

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


class _StatCard(QFrame):
    def __init__(self, title: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setProperty("card", True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(4)
        self._title = QLabel(title)
        self._title.setProperty("helper", True)
        self._value = QLabel("0")
        self._value.setStyleSheet("font-size: 22px; font-weight: 700;")
        layout.addWidget(self._title)
        layout.addWidget(self._value)

    def set_value(self, text: str) -> None:
        self._value.setText(text)


class TuDashboardTab(QWidget):
    """Ringkasan TU: jumlah job per status + daftar tugas terakhir."""

    new_job_requested = Signal()
    view_tasks_requested = Signal()
    open_job_requested = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._jobs: List[Dict[str, Any]] = []
        self._build_ui()
        self.refresh()

    # ------------------------------------------------------------------
    # Konstruksi
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(14)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self._new_job_btn = QPushButton("Tugas Baru")
        self._new_job_btn.setProperty("role", "primary")
        self._new_job_btn.clicked.connect(self.new_job_requested.emit)
        self._view_tasks_btn = QPushButton("Lihat Semua Tugas")
        self._view_tasks_btn.setProperty("role", "secondary")
        self._view_tasks_btn.clicked.connect(self.view_tasks_requested.emit)
        actions.addWidget(self._new_job_btn)
        actions.addWidget(self._view_tasks_btn)
        actions.addStretch(1)
        layout.addLayout(actions)

        stats = QGridLayout()
        stats.setHorizontalSpacing(12)
        stats.setVerticalSpacing(12)
        self.card_total = _StatCard("Total tugas")
        self.card_queued = _StatCard("Antre / diproses")
        self.card_review = _StatCard("Menunggu review")
        self.card_done = _StatCard("Selesai")
        stats.addWidget(self.card_total, 0, 0)
        stats.addWidget(self.card_queued, 0, 1)
        stats.addWidget(self.card_review, 0, 2)
        stats.addWidget(self.card_done, 0, 3)
        layout.addLayout(stats)

        recent_card = QFrame()
        recent_card.setProperty("card", True)
        recent_layout = QVBoxLayout(recent_card)
        recent_layout.setContentsMargins(16, 12, 16, 12)
        recent_layout.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("Tugas Terakhir")
        title.setProperty("sectionTitle", True)
        self.jobs_count_label = QLabel("")
        self.jobs_count_label.setProperty("helper", True)
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.jobs_count_label)
        recent_layout.addLayout(header)

        self.recent_list = QListWidget()
        self.recent_list.itemDoubleClicked.connect(
            lambda item: self.open_job_requested.emit(str(item.data(Qt.ItemDataRole.UserRole) or ""))
        )
        recent_layout.addWidget(self.recent_list, 1)
        layout.addWidget(recent_card, 1)

        self.pending_label = QLabel("")
        self.pending_label.setProperty("helper", True)
        layout.addWidget(self.pending_label)

    def new_job_button(self) -> QPushButton:
        return self._new_job_btn

    def view_tasks_button(self) -> QPushButton:
        return self._view_tasks_btn

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def refresh(self) -> None:
        """Muat ulang ringkasan dari layanan TU."""
        try:
            jobs = tu_service.list_jobs(limit=100) or []
        except Exception as exc:  # noqa: BLE001
            self.pending_label.setText(f"Gagal memuat ringkasan: {exc}")
            return
        self._jobs = jobs

        counts = {
            "queued": 0,
            "running": 0,
            "review": 0,
            "completed": 0,
            "failed": 0,
            "cancelled": 0,
        }
        for job in jobs:
            status = str(job.get("status") or "")
            if status in counts:
                counts[status] += 1

        self.card_total.set_value(str(len(jobs)))
        self.card_queued.set_value(str(counts["queued"] + counts["running"]))
        self.card_review.set_value(str(counts["review"]))
        self.card_done.set_value(str(counts["completed"]))
        self.jobs_count_label.setText(f"{len(jobs)} tugas")
        self.pending_label.setText(f"{counts['review']} tugas menunggu review")

        self.recent_list.clear()
        for job in jobs[:5]:
            label = job.get("label") or job.get("name") or job.get("id", "-")
            status = _status_text(str(job.get("status") or ""))
            item = QListWidgetItem(f"{label}  •  {status}")
            item.setData(Qt.ItemDataRole.UserRole, str(job.get("id") or ""))
            self.recent_list.addItem(item)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _open_recent_job(self, item: QListWidgetItem) -> None:
        job_id = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if job_id:
            self.open_job_requested.emit(job_id)
