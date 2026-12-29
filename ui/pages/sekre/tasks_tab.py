"""Tab Tugas Sekre: sumber PDF, proses async, daftar sesi terakhir."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from modules.sekre.service import service as sekre_service
from src import drive_fetcher
from ui.async_utils import submit_task


class SekreTasksTab(QWidget):
    """Pilih PDF/URL, proses OCR + AI di thread pool, daftar sesi terakhir."""

    result_ready = Signal(dict)
    process_failed = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._busy = False
        self._last_pdf = ""
        self._build_ui()

    # ------------------------------------------------------------------
    # Konstruksi UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 4, 12, 4)
        layout.setSpacing(10)

        source_card = QHBoxLayout()
        source_card.setSpacing(8)
        self.source_edit = QLineEdit()
        self.source_edit.setPlaceholderText(
            "Jalur PDF lokal atau URL Google Drive (https://drive.google.com/file/d/…)"
        )
        browse_btn = QPushButton("Pilih PDF")
        browse_btn.setProperty("role", "secondary")
        browse_btn.clicked.connect(self.pick_pdf)
        self.process_btn = QPushButton("Proses PDF")
        self.process_btn.setProperty("role", "primary")
        self.process_btn.clicked.connect(self.process)
        source_card.addWidget(self.source_edit, 1)
        source_card.addWidget(browse_btn)
        source_card.addWidget(self.process_btn)
        layout.addLayout(source_card)

        self.busy_banner = QLabel("Memproses PDF (OCR + AI) di latar belakang…")
        self.busy_banner.setProperty("busyBanner", True)
        self.busy_banner.setWordWrap(True)
        self.busy_banner.setVisible(False)
        layout.addWidget(self.busy_banner)

        self.status_label = QLabel("Belum ada sesi.")
        self.status_label.setProperty("helper", True)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        sessions_title = QLabel("Sesi terakhir")
        sessions_title.setProperty("sectionTitle", True)
        layout.addWidget(sessions_title)
        self.session_list = QListWidget()
        self.session_list.setMaximumHeight(160)
        layout.addWidget(self.session_list, 1)

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def is_busy(self) -> bool:
        return self._busy

    def status_text(self) -> str:
        return self.status_label.text()

    def session_count(self) -> int:
        return self.session_list.count()

    def process(self) -> None:
        """Jalankan proses_pdf di thread pool (non-blocking)."""
        source = self.source_edit.text().strip()
        if not source:
            self.status_label.setText("Pilih file PDF dulu.")
            return
        if self._busy:
            return

        self._busy = True
        self._last_pdf = ""
        self.busy_banner.setVisible(True)
        self.process_btn.setEnabled(False)
        self.status_label.setText("Memproses…")

        def run() -> Dict[str, Any]:
            if source.lower().startswith("http"):
                local, _file_id, _name = drive_fetcher.resolve_pdf_source(source)
            else:
                local = Path(source)
            self._last_pdf = str(local)
            return sekre_service.process_pdf(str(local), source_name=Path(str(local)).name)

        submit_task(
            run,
            on_success=self._on_success,
            on_error=self._on_error,
            on_finished=self._on_finished,
        )

    def pick_pdf(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Pilih PDF", str(Path.home()), "PDF (*.pdf)"
        )
        if path:
            self.source_edit.setText(path)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _on_success(self, result: Dict[str, Any]) -> None:
        result = result or {}
        bundle = result.get("bundle") or {}
        meta = result.get("ocr_meta") or {}
        agenda = str(bundle.get("agenda_number") or "?")
        name = Path(self._last_pdf).name if self._last_pdf else "PDF"
        self.session_list.insertItem(0, f"Agenda {agenda} • {meta.get('total_pages', '?')} hal • {name}")
        self.status_label.setText(
            f"Selesai. Agenda {agenda}, {meta.get('total_pages', '?')} hal. Periksa di tab Review."
        )
        self.result_ready.emit(
            {
                "bundle": bundle,
                "pdf_path": self._last_pdf,
                "result": result.get("result") or {},
            }
        )

    def _on_error(self, message: str) -> None:
        self.status_label.setText(f"Gagal memproses PDF: {message}")
        self.process_failed.emit(message)

    def _on_finished(self) -> None:
        self._busy = False
        self.busy_banner.setVisible(False)
        self.process_btn.setEnabled(True)
