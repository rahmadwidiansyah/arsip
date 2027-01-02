"""Widget bersama dialog "Tugas Baru" untuk modul TU dan Sekre.

Mendukung campuran tautan Google Drive dan file PDF lokal (maksimal 10 entri),
tempel banyak tautan sekaligus, serta validasi per baris tanpa membatalkan
baris lain saat pembuatan job.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from modules import job_service

MAX_DRIVE_ROWS = 10
MAX_BATCH_ITEMS = job_service.MAX_BATCH_ITEMS

MODULE_TITLES = {
    "tu": "Tugas Baru - Tata Usaha",
    "sekre": "Tugas Baru - Sekretariat",
}


def _service_for_module(module: str):
    if module == "sekre":
        from modules.sekre import service as sekre_service

        return sekre_service
    from modules.tu import service as tu_service

    return tu_service


class _DriveRow(QFrame):
    def __init__(self, index: int, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setProperty("card", True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(4)
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self._index = index
        self.number_label = QLabel(f"{index + 1}.")
        self.number_label.setStyleSheet("font-weight: 700;")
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
        layout.addWidget(self.number_label)
        layout.addWidget(self.url_edit, 1)
        layout.addWidget(self.name_edit)
        layout.addWidget(self.berkas_edit)
        layout.addWidget(remove)
        outer.addLayout(layout)

        self.error_label = QLabel("")
        self.error_label.setProperty("tone", "danger")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        outer.addWidget(self.error_label)

        self.remove_button = remove
        self.remove_requested = None  # diset oleh dialog pemilik

    def values(self) -> Dict[str, str]:
        return {
            "source": self.url_edit.text().strip(),
            "name": self.name_edit.text().strip(),
            "no_berkas_override": self.berkas_edit.text().strip(),
        }

    def set_error(self, message: str) -> None:
        if message:
            self.error_label.setText(message)
            self.error_label.show()
            self.url_edit.setProperty("invalid", True)
        else:
            self.error_label.clear()
            self.error_label.hide()
            self.url_edit.setProperty("invalid", False)
        style = self.url_edit.style()
        if style is not None:
            style.unpolish(self.url_edit)
            style.polish(self.url_edit)


class _LocalFileRow(QFrame):
    """Satu baris file PDF lokal dengan input nama & nomor berkas opsional."""

    def __init__(self, path: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setProperty("card", True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(4)
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.path = str(path)
        path_label = QLabel(Path(self.path).name)
        path_label.setToolTip(self.path)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Nama (opsional)")
        self.name_edit.setMaximumWidth(180)
        self.berkas_edit = QLineEdit()
        self.berkas_edit.setPlaceholderText("No. berkas (opsional)")
        self.berkas_edit.setMaximumWidth(120)
        remove = QPushButton("Hapus")
        remove.setProperty("role", "danger")
        layout.addWidget(path_label, 1)
        layout.addWidget(self.name_edit)
        layout.addWidget(self.berkas_edit)
        layout.addWidget(remove)
        outer.addLayout(layout)

        self.error_label = QLabel("")
        self.error_label.setProperty("tone", "danger")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        outer.addWidget(self.error_label)

        self.remove_button = remove
        self.remove_requested = None  # diset oleh dialog pemilik

    def values(self) -> Dict[str, str]:
        return {
            "source": self.path,
            "name": self.name_edit.text().strip(),
            "no_berkas_override": self.berkas_edit.text().strip(),
        }

    def set_error(self, message: str) -> None:
        if message:
            self.error_label.setText(message)
            self.error_label.show()
        else:
            self.error_label.clear()
            self.error_label.hide()


class NewJobDialog(QDialog):
    """Shared dialog tugas baru; konfigurasi modul lewat ``module`` (tu/sekre)."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        module: str = "tu",
    ) -> None:
        super().__init__(parent)
        self.module = (
            job_service.normalize_module(module)
            if hasattr(job_service, "normalize_module")
            else str(module or "tu").strip().lower()
        )
        self.setWindowTitle(MODULE_TITLES.get(self.module, "Tugas Baru"))
        self.setModal(True)
        self.setMinimumSize(720, 540)
        self._created_jobs: List[Dict[str, Any]] = []
        self._last_batch_result: Dict[str, Any] = {}
        self._local_rows: List[_LocalFileRow] = []
        self._local_errors: List[str] = []
        self._rows: List[_DriveRow] = []
        self._distributing_links = False
        self.setAcceptDrops(True)
        self._build_ui()

    # ------------------------------------------------------------------
    # Konstruksi
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        intro = QLabel(
            "Campur tautan Google Drive dan file PDF lokal, maksimal 10 entri per batch. "
            "Tempel beberapa tautan sekaligus ke baris pertama untuk mengisi beberapa baris."
        )
        intro.setProperty("helper", True)
        intro.setWordWrap(True)
        layout.addWidget(intro)

        drive_header = QHBoxLayout()
        title = QLabel("Tautan Google Drive (maksimal 10)")
        title.setProperty("sectionTitle", True)
        paste_btn = QPushButton("Tempel banyak tautan")
        paste_btn.setProperty("role", "secondary")
        paste_btn.clicked.connect(self.paste_links_dialog)
        add_row_btn = QPushButton("Tambah baris")
        add_row_btn.setProperty("role", "success")
        add_row_btn.clicked.connect(self.add_drive_row)
        drive_header.addWidget(title)
        drive_header.addStretch(1)
        drive_header.addWidget(paste_btn)
        drive_header.addWidget(add_row_btn)
        layout.addLayout(drive_header)

        self._rows_scroll = QScrollArea()
        self._rows_scroll.setWidgetResizable(True)
        self._rows_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._rows_host = QWidget()
        self._rows_layout = QVBoxLayout(self._rows_host)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)
        self._rows_layout.setSpacing(8)
        self._rows_layout.addStretch(1)
        self._empty_rows_label = QLabel(
            'Belum ada tautan Google Drive.\nTempel tautan atau klik "Tambah baris".'
        )
        self._empty_rows_label.setProperty("helper", True)
        self._empty_rows_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_rows_label.setWordWrap(True)
        self._rows_layout.addWidget(self._empty_rows_label)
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

        self._local_scroll = QScrollArea()
        self._local_scroll.setWidgetResizable(True)
        self._local_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._local_scroll.setMaximumHeight(140)
        self._local_host = QWidget()
        self._local_layout = QVBoxLayout(self._local_host)
        self._local_layout.setContentsMargins(0, 0, 0, 0)
        self._local_layout.setSpacing(8)
        self._local_layout.addStretch(1)
        self._local_scroll.setWidget(self._local_host)
        layout.addWidget(self._local_scroll)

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
        cancel.setProperty("role", "warning")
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
        return len(self._local_rows)

    def local_files_summary(self) -> str:
        return "\n".join(row.path for row in self._local_rows)

    def local_file_row(self, index: int) -> Optional[_LocalFileRow]:
        if 0 <= index < len(self._local_rows):
            return self._local_rows[index]
        return None

    def created_jobs(self) -> List[Dict[str, Any]]:
        return list(self._created_jobs)

    def last_batch_result(self) -> Dict[str, Any]:
        return dict(self._last_batch_result)

    def has_duplicate_warning(self) -> bool:
        return self.duplicate_warning.isVisibleTo(self)

    def add_drive_row(self) -> None:
        if len(self._rows) >= MAX_DRIVE_ROWS:
            return
        row = _DriveRow(len(self._rows))
        row.remove_requested = lambda r=row: self.remove_drive_row(r)
        row.remove_button.clicked.connect(
            lambda _checked=False, r=row: self.remove_drive_row(r)
        )
        row.url_edit.textChanged.connect(
            lambda text, r=row: self._on_row_url_changed(r, text)
        )
        self._rows.append(row)
        self._rows_layout.insertWidget(len(self._rows) - 1, row)
        self._sync_empty_rows_state()
        self._validate_entries()

    def _sync_empty_rows_state(self) -> None:
        label = getattr(self, "_empty_rows_label", None)
        if label is not None:
            label.setVisible(not self._rows)

    def remove_drive_row(self, row: _DriveRow) -> None:
        if row in self._rows:
            self._rows.remove(row)
            row.setParent(None)
            row.deleteLater()
        self._sync_empty_rows_state()
        self._validate_entries()

    def add_local_files(self, paths: List[str]) -> None:
        self._local_errors = []
        for raw in paths:
            path = Path(str(raw))
            if not path.exists() or not path.is_file() or path.suffix.lower() != ".pdf":
                message = f"File bukan PDF valid atau tidak ditemukan: {path.name}"
                self._local_errors.append(message)
                continue
            text = str(path)
            if any(row.path == text for row in self._local_rows):
                continue
            row = _LocalFileRow(text)
            row.remove_requested = lambda r=row: self.remove_local_file(r)
            row.remove_button.clicked.connect(
                lambda _checked=False, r=row: self.remove_local_file(r)
            )
            self._local_rows.append(row)
            self._local_layout.insertWidget(self._local_layout.count() - 1, row)
        self._validate_entries()

    def remove_local_file(self, row: _LocalFileRow) -> None:
        if row in self._local_rows:
            self._local_rows.remove(row)
            row.setParent(None)
            row.deleteLater()
        self._validate_entries()

    def pick_local_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "Pilih file PDF", str(Path.home()), "PDF (*.pdf)"
        )
        if files:
            self.add_local_files(list(files))

    # ------------------------------------------------------------------
    # Tempel banyak tautan
    # ------------------------------------------------------------------
    def paste_links_dialog(self) -> None:
        text, ok = QInputDialog.getMultiLineText(
            self,
            "Tempel banyak tautan",
            "Tempel satu atau beberapa tautan Google Drive (satu per baris):",
            "",
        )
        if ok and text.strip():
            self.paste_links(text)

    def paste_links(self, text: str) -> int:
        """Pisahkan tempelan menjadi baris-baris tautan dan validasi tiap baris."""
        links = job_service.split_pasted_links(text)
        if not links:
            return 0
        if self._distributing_links:
            return 0
        self._distributing_links = True
        try:
            added = 0
            overflow = 0
            for link in links:
                target: Optional[_DriveRow] = next(
                    (row for row in self._rows if not row.url_edit.text().strip()),
                    None,
                )
                if target is None:
                    if len(self._rows) >= MAX_DRIVE_ROWS:
                        overflow += 1
                        continue
                    self.add_drive_row()
                    target = self._rows[-1]
                target.url_edit.setText(link)
                added += 1
            if added == 0 and self._rows:
                # Tidak ada baris kosong: isi baris terakhir yang masih kosong/ganti.
                pass
            self._validate_entries()
            if overflow:
                self._show_error(
                    f"Maksimal {MAX_BATCH_ITEMS} tautan per batch; {overflow} tautan tidak ditambahkan."
                )
            return added
        finally:
            self._distributing_links = False

    add_pasted_links = paste_links

    def _on_row_url_changed(self, row: _DriveRow, text: str) -> None:
        if self._distributing_links:
            return
        raw = str(text or "")
        overflow = False
        if "\n" in raw or len(job_service.split_pasted_links(raw)) > 1:
            links = job_service.split_pasted_links(raw)
            if len(links) > 1:
                # Tulis tautan pertama ke baris ini lalu sebar sisanya.
                self._distributing_links = True
                try:
                    row.url_edit.setText(links[0])
                finally:
                    self._distributing_links = False
                for link in links[1:]:
                    target = next(
                        (
                            r
                            for r in self._rows
                            if r is not row and not r.url_edit.text().strip()
                        ),
                        None,
                    )
                    if target is None:
                        if len(self._rows) >= MAX_DRIVE_ROWS:
                            overflow = True
                            break
                        self.add_drive_row()
                        target = self._rows[-1]
                    self._distributing_links = True
                    try:
                        target.url_edit.setText(link)
                    finally:
                        self._distributing_links = False
        self._validate_entries()
        if overflow:
            self._show_error(
                f"Maksimal {MAX_BATCH_ITEMS} tautan per batch; sebagian tautan diabaikan."
            )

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
        for row in self._local_rows:
            values = row.values()
            entries.append(
                {
                    "source": values["source"],
                    "name": values["name"] or Path(values["source"]).name,
                    "no_berkas_override": values["no_berkas_override"],
                }
            )
        return entries

    def _validation_error_summary(self, validations: List[Dict[str, Any]]) -> str:
        lines: List[str] = []
        for item in validations:
            if item.get("valid"):
                continue
            error = str(item.get("error") or "")
            if not error:
                continue
            lines.append(f"Baris {int(item.get('index', 0)) + 1}: {error}")
        if len(lines) > 4:
            lines = lines[:4] + [f"… dan {len(lines) - 4} masalah lain."]
        return "\n".join(lines)

    def _validate_entries(self) -> List[Dict[str, Any]]:
        if self._distributing_links:
            return []
        self._show_error("")
        self.duplicate_warning.hide()
        for row in self._rows:
            row.set_error("")

        entries = self._entries()
        validations = job_service.validate_entries(entries) if entries else []

        # Petakan hasil validasi kembali ke baris Drive / daftar file lokal.
        validation_iter = iter(validations)
        for row in self._rows:
            if not row.url_edit.text().strip():
                continue
            item = next(validation_iter, None)
            if item is not None and not item.get("valid"):
                row.set_error(str(item.get("error") or "Tautan tidak valid."))
        for row in self._local_rows:
            item = next(validation_iter, None)
            if item is None:
                break
            if not item.get("valid"):
                row.set_error(str(item.get("error") or "File PDF lokal tidak valid."))
            else:
                row.set_error("")

        duplicates = [item for item in validations if item.get("duplicate")]
        if duplicates:
            labels: List[str] = []
            for item in duplicates:
                if item.get("kind") == "drive":
                    labels.append(str(item.get("file_id") or item.get("source") or ""))
                else:
                    labels.append(Path(str(item.get("source") or "")).name)
            self.duplicate_warning.setText(
                "Baris duplikat akan DILEWATI saat membuat tugas: "
                + ", ".join(label for label in labels if label)
                + ". Baris lain tetap dibuat."
            )
            self.duplicate_warning.show()
        elif len(entries) > MAX_BATCH_ITEMS:
            self._show_error(f"Maksimal {MAX_BATCH_ITEMS} file per batch.")
        else:
            invalid_summary = self._validation_error_summary(validations)
            non_duplicate_errors = [
                item
                for item in validations
                if not item.get("valid") and not item.get("duplicate")
            ]
            error_lines: List[str] = list(self._local_errors)
            if non_duplicate_errors and invalid_summary:
                # Baris rusak tetap ditandai, tetapi baris valid lain boleh lanjut.
                error_lines.append(invalid_summary)
            if error_lines:
                self._show_error("\n".join(error_lines))

        has_valid = any(item.get("valid") for item in validations)
        has_input = bool(entries)
        # Baris duplikat tidak lagi memblokir: baris itu dilewati saat membuat
        # tugas, baris valid lainnya tetap diproses.
        self._next_btn.setEnabled(
            has_input and len(entries) <= MAX_BATCH_ITEMS and has_valid
        )
        return validations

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
        if len(entries) > MAX_BATCH_ITEMS:
            self._show_error(f"Maksimal {MAX_BATCH_ITEMS} file per batch.")
            return False
        # Duplikat tidak memblokir batch: baris duplikat dilewati oleh
        # create_jobs_batch_detailed (sudah berlaku sejak Fase 2), sisanya
        # tetap dibuat. Peringatan tetap ditampilkan agar pengguna tahu.
        job_service.validate_entries(entries)
        service = _service_for_module(self.module)
        last_batch_result: Dict[str, Any] = {}
        service_state = getattr(service, "__dict__", {})
        service_state.pop("last_batch_errors", None)
        service_state.pop("last_batch_results", None)
        try:
            jobs = service.create_jobs_batch(entries)
        except Exception as exc:  # noqa: BLE001 - error service ditampilkan di dialog
            self._show_error(f"Gagal membuat tugas: {exc}")
            return False
        jobs = list(jobs or [])
        self._created_jobs = jobs
        failed = service_state.get("last_batch_errors") or []
        if not isinstance(failed, list):
            failed = []
        results = service_state.get("last_batch_results") or []
        if not isinstance(results, list):
            results = []
        if failed or results:
            last_batch_result = {
                "jobs": jobs,
                "failed": failed,
                "results": results,
            }
        self._last_batch_result = last_batch_result
        if failed:
            # Sebagian baris gagal: job valid tetap dibuat, error baris ditampilkan.
            # Baris duplikat disebut terpisah karena memang sengaja dilewati.
            duplicates = [item for item in failed if item.get("duplicate")]
            others = [item for item in failed if not item.get("duplicate")]
            lines: List[str] = []
            if duplicates:
                skipped = ", ".join(
                    f"baris {int(item.get('index', 0)) + 1}" for item in duplicates[:4]
                )
                lines.append(f"{len(duplicates)} baris duplikat dilewati ({skipped}).")
            if others:
                error_lines = [
                    f"Baris {int(item.get('index', 0)) + 1}: {item.get('error') or 'gagal'}"
                    for item in others[:4]
                ]
                lines.append(f"{len(others)} baris gagal:\n" + "\n".join(error_lines))
            self._show_error(f"{len(jobs)} tugas dibuat.\n" + "\n".join(lines))
        return bool(jobs)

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


__all__ = [
    "MAX_BATCH_ITEMS",
    "MAX_DRIVE_ROWS",
    "NewJobDialog",
    "_DriveRow",
]
