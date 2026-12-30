"""Dialog pembuatan job TU: batch Drive (maks 10) + PDF lokal."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from modules.tu import service as tu_service

MAX_DRIVE_ROWS = 10


class _DriveRow(QFrame):
    def __init__(self, index: int, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setProperty("card", True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)
        self._index = index
        number = QLabel(f"{index + 1}.")
        number.setStyleSheet("font-weight: 700;")
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText(
            "Tempel tautan Google Drive PDF (https://drive.google.com/file/d/...)"
        )
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Nama (opsional)")
        self.name_edit.setMaximumWidth(180)
        self.berkas_edit = QLineEdit()
        self.berkas_edit.setPlaceholderText("No. berkas (opsional)")
        self.berkas_edit.setMaximumWidth(120)
        remove = QPushButton("Hapus")
        remove.setProperty("role", "danger")
        layout.addWidget(number)
        layout.addWidget(self.url_edit, 1)
        layout.addWidget(self.name_edit)
        layout.addWidget(self.berkas_edit)
        layout.addWidget(remove)

        self.remove_button = remove
        self.remove_requested = None  # diset oleh dialog pemilik

    def values(self) -> Dict[str, str]:
        return {
            "source": self.url_edit.text().strip(),
            "name": self.name_edit.text().strip(),
            "no_berkas_override": self.berkas_edit.text().strip(),
        }


class NewJobDialog(QDialog):
    """Dialog tugas baru: baris Drive hingga 10 + daftar file PDF lokal."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Tugas Baru - Tata Usaha")
        self.setModal(True)
        self.setMinimumSize(720, 520)
        self._created_jobs: List[Dict[str, Any]] = []
        self._local_files: List[str] = []
        self._rows: List[_DriveRow] = []
        self._build_ui()

    # ------------------------------------------------------------------
    # Konstruksi
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        drive_header = QHBoxLayout()
        title = QLabel("Tautan Google Drive (maksimal 10)")
        title.setProperty("sectionTitle", True)
        add_row_btn = QPushButton("Tambah baris")
        add_row_btn.setProperty("role", "secondary")
        add_row_btn.clicked.connect(self.add_drive_row)
        drive_header.addWidget(title)
        drive_header.addStretch(1)
        drive_header.addWidget(add_row_btn)
        layout.addLayout(drive_header)

        self._rows_scroll = QScrollArea()
        self._rows_scroll.setWidgetResizable(True)
        self._rows_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._rows_host = QWidget()
        self._rows_layout = QVBoxLayout(self._rows_host)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)
        self._rows_layout.setSpacing(6)
        self._rows_layout.addStretch(1)
        self._rows_scroll.setWidget(self._rows_host)
        layout.addWidget(self._rows_scroll, 2)

        local_header = QHBoxLayout()
        local_title = QLabel("File PDF lokal")
        local_title.setProperty("sectionTitle", True)
        pick_btn = QPushButton("Pilih file PDF")
        pick_btn.setProperty("role", "secondary")
        pick_btn.clicked.connect(self.pick_local_files)
        local_header.addWidget(local_title)
        local_header.addStretch(1)
        local_header.addWidget(pick_btn)
        layout.addLayout(local_header)

        self._local_list = QListWidget()
        self._local_list.setMaximumHeight(120)
        layout.addWidget(self._local_list)

        self.force_check = QPushButton("Unduh ulang paksa")
        self.force_check.setCheckable(True)
        self.force_check.setProperty("role", "secondary")
        layout.addWidget(self.force_check)

        self.duplicate_warning = QLabel("")
        self.duplicate_warning.setProperty("tone", "danger")
        self.duplicate_warning.setWordWrap(True)
        self.duplicate_warning.hide()
        layout.addWidget(self.duplicate_warning)

        self.error_label = QLabel("")
        self.error_label.setProperty("tone", "danger")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        layout.addWidget(self.error_label)

        nav = QHBoxLayout()
        cancel = QPushButton("Batal")
        cancel.setProperty("role", "ghost")
        cancel.clicked.connect(self.reject)
        self._next_btn = QPushButton("Buat Tugas")
        self._next_btn.setProperty("role", "primary")
        self._next_btn.clicked.connect(self._on_create_clicked)
        nav.addStretch(1)
        nav.addWidget(cancel)
        nav.addWidget(self._next_btn)
        layout.addLayout(nav)

    # ------------------------------------------------------------------
    # API publik (untuk pengujian & kontrol programatik)
    # ------------------------------------------------------------------
    def drive_rows_count(self) -> int:
        return len(self._rows)

    def local_files_count(self) -> int:
        return len(self._local_files)

    def local_files_summary(self) -> str:
        return "\n".join(self._local_files)

    def created_jobs(self) -> List[Dict[str, Any]]:
        return list(self._created_jobs)

    def has_duplicate_warning(self) -> bool:
        return self.duplicate_warning.isVisibleTo(self)

    def add_drive_row(self) -> None:
        if len(self._rows) >= MAX_DRIVE_ROWS:
            return
        row = _DriveRow(len(self._rows))
        row.remove_requested = lambda r=row: self.remove_drive_row(r)
        row.remove_button.clicked.connect(lambda _checked=False, r=row: self.remove_drive_row(r))
        row.url_edit.textChanged.connect(self._validate_entries)
        self._rows.append(row)
        self._rows_layout.insertWidget(self._rows_layout.count() - 1, row)
        self._validate_entries()

    def remove_drive_row(self, row: _DriveRow) -> None:
        if row in self._rows:
            self._rows.remove(row)
            row.setParent(None)
            row.deleteLater()
            for index, remaining in enumerate(self._rows):
                pass  # nomor baris dibiarkan apa adanya agar sederhana
        self._validate_entries()

    def add_local_files(self, paths: List[str]) -> None:
        for raw in paths:
            path = Path(str(raw))
            if not path.exists() or not path.is_file() or path.suffix.lower() != ".pdf":
                self._show_error(f"File bukan PDF valid atau tidak ditemukan: {path.name}")
                continue
            text = str(path)
            if text not in self._local_files:
                self._local_files.append(text)
                self._local_list.addItem(path.name)
        self._validate_entries()

    def pick_local_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "Pilih file PDF", str(Path.home()), "PDF (*.pdf)"
        )
        if files:
            self.add_local_files(list(files))

    # ------------------------------------------------------------------
    # Validasi
    # ------------------------------------------------------------------
    def _entries(self) -> List[Dict[str, Any]]:
        entries: List[Dict[str, Any]] = []
        for row in self._rows:
            values = row.values()
            if values["source"]:
                entries.append(
                    {
                        "source": values["source"],
                        "name": values["name"],
                        "no_berkas_override": values["no_berkas_override"],
                        "force_redownload": self.force_check.isChecked(),
                    }
                )
        for path in self._local_files:
            entries.append({"source": path, "name": Path(path).name})
        return entries

    def _validate_entries(self) -> None:
        self._show_error("")
        self.duplicate_warning.hide()

        from src.drive_fetcher import extract_drive_file_id

        seen_ids: List[str] = []
        duplicates: List[str] = []
        for row in self._rows:
            url = row.url_edit.text().strip()
            if not url:
                continue
            if not url.startswith("http"):
                continue
            try:
                file_id = extract_drive_file_id(url)
            except ValueError:
                continue
            if file_id in seen_ids and file_id not in duplicates:
                duplicates.append(file_id)
            seen_ids.append(file_id)

        if duplicates:
            self.duplicate_warning.setText(
                "Ada tautan Drive dengan file_id sama (duplikat): "
                + ", ".join(duplicates)
                + ". Hapus baris duplikat sebelum membuat tugas."
            )
            self.duplicate_warning.show()

        has_input = bool(self._entries())
        self._next_btn.setEnabled(has_input and not duplicates)

    def _show_error(self, message: str) -> None:
        if message:
            self.error_label.setText(message)
            self.error_label.show()
        else:
            self.error_label.clear()
            self.error_label.hide()

    # ------------------------------------------------------------------
    # Buat job
    # ------------------------------------------------------------------
    def _on_create_clicked(self) -> None:
        if self._create_jobs():
            self.accept()

    def _create_jobs(self) -> bool:
        self._show_error("")
        entries = self._entries()
        if not entries:
            self._show_error("Isi minimal satu tautan Drive atau satu file PDF lokal.")
            return False
        if len(entries) > 10:
            self._show_error("Maksimal 10 file per batch.")
            return False
        try:
            jobs = tu_service.create_jobs_batch(entries)
        except Exception as exc:  # noqa: BLE001
            self._show_error(f"Gagal membuat tugas: {exc}")
            return False
        self._created_jobs = list(jobs or [])
        return True

    # ------------------------------------------------------------------
    # Drag & drop file lokal
    # ------------------------------------------------------------------
    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:  # noqa: N802
        paths = [url.toLocalFile() for url in event.mimeData().urls()]
        pdfs = [p for p in paths if p.lower().endswith(".pdf")]
        if pdfs:
            self.add_local_files(pdfs)
            event.acceptProposedAction()
        else:
            event.ignore()
