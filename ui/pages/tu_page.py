"""Halaman modul Tata Usaha (desktop)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modules.tu import TuInvalidStateError, TuNotFoundError, service as tu_service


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


class TuPage(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._jobs: List[Dict[str, Any]] = []
        self._selected_job_id: str = ""
        self._master: Dict[str, Any] = {"classifications": [], "indexes2": [], "units": []}
        self._build_ui()
        self._load_master()
        self.refresh_jobs()

        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self.refresh_jobs)
        self._timer.start()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        root.addWidget(self._build_add_card())

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._build_jobs_card())
        splitter.addWidget(self._build_detail_card())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 4)
        root.addWidget(splitter, 1)

        root.addWidget(self._build_output_card())

    def _build_add_card(self) -> QWidget:
        card = QFrame()
        card.setProperty("card", True)
        layout = QHBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Tempel tautan Google Drive PDF (https://drive.google.com/file/d/...) ")
        self.url_input.returnPressed.connect(self.add_job)
        layout.addWidget(self.url_input, 1)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Nama (opsional)")
        self.name_input.setMaximumWidth(220)
        layout.addWidget(self.name_input)

        self.add_btn = QPushButton("Tambah ke antrean")
        self.add_btn.setProperty("role", "primary")
        self.add_btn.clicked.connect(self.add_job)
        layout.addWidget(self.add_btn)

        self.refresh_btn = QPushButton("Muat ulang")
        self.refresh_btn.setProperty("role", "ghost")
        self.refresh_btn.clicked.connect(self.refresh_jobs)
        layout.addWidget(self.refresh_btn)
        return card

    def _build_jobs_card(self) -> QWidget:
        card = QFrame()
        card.setProperty("card", True)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("Antrean / Riwayat Job")
        title.setProperty("sectionTitle", True)
        self.jobs_count = QLabel("")
        self.jobs_count.setProperty("helper", True)
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.jobs_count)
        layout.addLayout(header)

        self.jobs_table = QTableWidget(0, 5)
        self.jobs_table.setHorizontalHeaderLabels(["Nama", "Status", "Tahap", "Progres", "Diperbarui"])
        self.jobs_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.jobs_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.jobs_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.jobs_table.verticalHeader().setVisible(False)
        self.jobs_table.setAlternatingRowColors(True)
        self.jobs_table.setShowGrid(False)
        hh = self.jobs_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 5):
            hh.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.jobs_table.itemSelectionChanged.connect(self._on_job_selected)
        layout.addWidget(self.jobs_table, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.cancel_btn = QPushButton("Batalkan")
        self.cancel_btn.setProperty("role", "secondary")
        self.cancel_btn.clicked.connect(self.cancel_selected)
        self.retry_btn = QPushButton("Ulangi")
        self.retry_btn.setProperty("role", "secondary")
        self.retry_btn.clicked.connect(self.retry_selected)
        self.delete_btn = QPushButton("Hapus")
        self.delete_btn.setProperty("role", "danger")
        self.delete_btn.clicked.connect(self.delete_selected)
        for b in (self.cancel_btn, self.retry_btn, self.delete_btn):
            actions.addWidget(b)
        actions.addStretch(1)
        layout.addLayout(actions)
        return card

    def _build_detail_card(self) -> QWidget:
        card = QFrame()
        card.setProperty("card", True)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        title = QLabel("Detail / Review")
        title.setProperty("sectionTitle", True)
        layout.addWidget(title)

        self.detail_info = QLabel("Pilih job untuk melihat detail.")
        self.detail_info.setProperty("helper", True)
        self.detail_info.setWordWrap(True)
        layout.addWidget(self.detail_info)

        form = QGridLayout()
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(8)
        self.no_berkas_edit = QLineEdit()
        self.kode_edit = QLineEdit()
        self.indeks2_edit = QLineEdit()
        self.indeks1_edit = QLineEdit()
        self.unit_edit = QLineEdit()
        self.location_edit = QLineEdit()
        self.rack_edit = QLineEdit()
        self.dev_combo = QComboBox()
        self.dev_combo.addItems(["Copy", "Asli"])

        fields = [
            ("No. berkas", self.no_berkas_edit),
            ("Kode klasifikasi", self.kode_edit),
            ("Indeks 2", self.indeks2_edit),
            ("Indeks 1 (saran)", self.indeks1_edit),
            ("Unit pengolah", self.unit_edit),
            ("Lokasi simpan", self.location_edit),
            ("No. rak", self.rack_edit),
            ("Tingkat perkembangan", self.dev_combo),
        ]
        for i, (label, widget) in enumerate(fields):
            row = i // 2
            col = (i % 2) * 2
            lab = QLabel(label)
            lab.setStyleSheet("font-size:12px; color:#33413C; font-weight:600;")
            form.addWidget(lab, row, col)
            form.addWidget(widget, row, col + 1)
        layout.addLayout(form)

        self.items_table = QTableWidget(0, 5)
        self.items_table.setHorizontalHeaderLabels(["Jenis", "Nomor", "Tanggal (ISO)", "Jml", "Uraian informasi"])
        self.items_table.verticalHeader().setVisible(False)
        self.items_table.setAlternatingRowColors(True)
        self.items_table.setShowGrid(False)
        ih = self.items_table.horizontalHeader()
        ih.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        ih.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        ih.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        ih.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        ih.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.items_table, 1)

        self.error_box = QPlainTextEdit()
        self.error_box.setPlaceholderText("Pesan error/review akan muncul di sini.")
        self.error_box.setMaximumHeight(90)
        self.error_box.setReadOnly(True)
        layout.addWidget(self.error_box)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.save_btn = QPushButton("Simpan ke DIB")
        self.save_btn.setProperty("role", "primary")
        self.save_btn.clicked.connect(self.save_selected_review)
        self.copy_tsv_btn = QPushButton("Salin TSV hasil job")
        self.copy_tsv_btn.setProperty("role", "secondary")
        self.copy_tsv_btn.clicked.connect(self.copy_selected_tsv)
        actions.addWidget(self.save_btn)
        actions.addWidget(self.copy_tsv_btn)
        actions.addStretch(1)
        layout.addLayout(actions)
        return card

    def _build_output_card(self) -> QWidget:
        card = QFrame()
        card.setProperty("card", True)
        layout = QHBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(10)

        self.output_info = QLabel("Output DIB: -")
        self.output_info.setProperty("helper", True)
        layout.addWidget(self.output_info, 1)

        self.export_btn = QPushButton("Ekspor XLSX")
        self.export_btn.setProperty("role", "secondary")
        self.export_btn.clicked.connect(self.export_xlsx)
        self.copy_all_tsv_btn = QPushButton("Salin TSV semua")
        self.copy_all_tsv_btn.setProperty("role", "secondary")
        self.copy_all_tsv_btn.clicked.connect(self.copy_all_tsv)
        self.reset_btn = QPushButton("Reset output XLSX")
        self.reset_btn.setProperty("role", "danger")
        self.reset_btn.clicked.connect(self.reset_output)
        for b in (self.export_btn, self.copy_all_tsv_btn, self.reset_btn):
            layout.addWidget(b)
        return card

    # ---------- Data ----------
    def _load_master(self) -> None:
        try:
            self._master = tu_service.get_master_data()
        except Exception:
            self._master = {"classifications": [], "indexes2": [], "units": []}

    def refresh_jobs(self) -> None:
        try:
            jobs = tu_service.list_jobs(limit=100)
            state = tu_service.get_state()
        except Exception as exc:
            self.detail_info.setText(f"Gagal memuat data: {exc}")
            return
        self._jobs = jobs
        self._render_jobs()
        total = state.get("total_rows", 0)
        last = state.get("last_row")
        self.output_info.setText(
            f"Output DIB: {total} baris tersimpan" + (f" (baris terakhir {last})" if last else "")
        )
        if self._selected_job_id:
            self._refresh_selected_job()

    def _render_jobs(self) -> None:
        selected = self._selected_job_id
        self.jobs_table.setRowCount(0)
        for job in self._jobs:
            row = self.jobs_table.rowCount()
            self.jobs_table.insertRow(row)
            name = job.get("label") or job.get("name") or job.get("file_id") or job.get("id")
            values = [
                name,
                _status_text(str(job.get("status") or "")),
                str(job.get("stage") or ""),
                f"{int(job.get('progress') or 0)}%",
                self._fmt_time(job.get("updated_at")),
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                if col == 0:
                    item.setData(Qt.ItemDataRole.UserRole, job.get("id"))
                self.jobs_table.setItem(row, col, item)
            if job.get("id") == selected:
                self.jobs_table.selectRow(row)
        self.jobs_count.setText(f"{len(self._jobs)} job")
        if selected and not any(j.get("id") == selected for j in self._jobs):
            self._selected_job_id = ""
            self._clear_detail()

    def _fmt_time(self, value: Any) -> str:
        try:
            import datetime as _dt

            ts = float(value)
            if ts <= 0:
                return "-"
            return _dt.datetime.fromtimestamp(ts).strftime("%H:%M:%S")
        except Exception:
            return "-"

    def _selected_job(self) -> Optional[Dict[str, Any]]:
        row = self.jobs_table.currentRow()
        if row < 0:
            return None
        item = self.jobs_table.item(row, 0)
        if item is None:
            return None
        job_id = str(item.data(Qt.ItemDataRole.UserRole) or "")
        for job in self._jobs:
            if job.get("id") == job_id:
                return job
        return None

    def _on_job_selected(self) -> None:
        job = self._selected_job()
        if job is None:
            return
        self._selected_job_id = str(job.get("id") or "")
        self._load_job_detail(self._selected_job_id)

    def _refresh_selected_job(self) -> None:
        # update detail only when selected job is in current list
        job = self._selected_job()
        if job is None:
            return
        # keep edits if user is reviewing? only refresh info/error/progress display
        self.detail_info.setText(self._job_summary(job))
        err = str(job.get("error") or "")
        if err and self.error_box.toPlainText() != err:
            # don't overwrite while user may be reading other text; show latest error
            if job.get("status") == "failed":
                self.error_box.setPlainText(err)

    def _job_summary(self, job: Dict[str, Any]) -> str:
        name = job.get("label") or job.get("name") or "-"
        status = _status_text(str(job.get("status") or ""))
        stage = job.get("stage") or "-"
        prog = int(job.get("progress") or 0)
        file_id = job.get("file_id") or "-"
        flags = []
        result = job.get("result") or {}
        if isinstance(result, dict):
            flags = result.get("review_flags") or []
        flag_text = f" | Flag: {', '.join(flags)}" if flags else ""
        return f"{name} | Status: {status} | Tahap: {stage} | {prog}% | File: {file_id}{flag_text}"

    def _clear_detail(self) -> None:
        self.detail_info.setText("Pilih job untuk melihat detail.")
        for w in (self.no_berkas_edit, self.kode_edit, self.indeks2_edit, self.indeks1_edit, self.unit_edit, self.location_edit, self.rack_edit):
            w.clear()
        self.items_table.setRowCount(0)
        self.error_box.clear()

    def _load_job_detail(self, job_id: str) -> None:
        try:
            job = tu_service.get_job(job_id)
        except Exception as exc:
            self.detail_info.setText(f"Gagal memuat job: {exc}")
            return
        self.detail_info.setText(self._job_summary(job))
        self.error_box.setPlainText(str(job.get("error") or ""))

        result = job.get("result") or {}
        review_payload = job.get("review_payload") or {}
        source = review_payload if isinstance(review_payload, dict) and review_payload.get("items") else result
        if not isinstance(source, dict):
            source = {}

        settings = {}
        try:
            settings = tu_service.get_init_data().get("settings", {})
        except Exception:
            settings = {}

        self.no_berkas_edit.setText(str(source.get("no_berkas") or ""))
        self.kode_edit.setText(str(source.get("kode_klasifikasi") or ""))
        self.indeks2_edit.setText(str(source.get("indeks_2") or ""))
        self.indeks1_edit.setText(str(source.get("suggested_indeks_1") or ""))
        self.unit_edit.setText(str(source.get("unit_pengolah") or settings.get("default_unit", "Kasubbag TU")))
        self.location_edit.setText(str(source.get("lokasi_simpan") or settings.get("default_location", "Ruang Subbag TU")))
        self.rack_edit.setText(str(source.get("no_rak") or settings.get("default_rack", "1")))
        dev = str(source.get("tingkat_perkembangan") or settings.get("default_development", "Copy"))
        idx = self.dev_combo.findText(dev)
        self.dev_combo.setCurrentIndex(idx if idx >= 0 else 0)

        items = source.get("items") or []
        self.items_table.setRowCount(0)
        for it in items:
            if not isinstance(it, dict):
                continue
            row = self.items_table.rowCount()
            self.items_table.insertRow(row)
            values = [
                str(it.get("jenis_dokumen") or ""),
                str(it.get("nomor_dokumen") or ""),
                str(it.get("tanggal_iso") or ""),
                str(it.get("jumlah") or 1),
                str(it.get("uraian_informasi") or ""),
            ]
            for col, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if col == 3:
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.items_table.setItem(row, col, cell)
            # simpan payload item asli untuk field yang tidak diedit di tabel
            self.items_table.item(row, 0).setData(Qt.ItemDataRole.UserRole, it)

    # ---------- Actions ----------
    def add_job(self) -> None:
        url = self.url_input.text().strip()
        name = self.name_input.text().strip()
        if not url:
            QMessageBox.warning(self, "OCR Arsip", "Tautan Google Drive belum diisi.")
            return
        try:
            tu_service.create_job(url, name=name)
            self.url_input.clear()
            self.name_input.clear()
            self.refresh_jobs()
        except Exception as exc:
            QMessageBox.warning(self, "Gagal menambah job", str(exc))

    def _require_selected_job_id(self) -> Optional[str]:
        job = self._selected_job()
        if job is None:
            QMessageBox.information(self, "OCR Arsip", "Pilih job terlebih dahulu.")
            return None
        return str(job.get("id") or "")

    def cancel_selected(self) -> None:
        job_id = self._require_selected_job_id()
        if not job_id:
            return
        try:
            tu_service.cancel_job(job_id)
            self.refresh_jobs()
        except Exception as exc:
            QMessageBox.warning(self, "Gagal membatalkan", str(exc))

    def retry_selected(self) -> None:
        job_id = self._require_selected_job_id()
        if not job_id:
            return
        try:
            tu_service.retry_job(job_id)
            self.refresh_jobs()
        except Exception as exc:
            QMessageBox.warning(self, "Gagal mengulang", str(exc))

    def delete_selected(self) -> None:
        job_id = self._require_selected_job_id()
        if not job_id:
            return
        if QMessageBox.question(self, "Hapus job", "Hapus job ini dari daftar?") != QMessageBox.StandardButton.Yes:
            return
        try:
            tu_service.delete_job(job_id)
            if self._selected_job_id == job_id:
                self._selected_job_id = ""
                self._clear_detail()
            self.refresh_jobs()
        except Exception as exc:
            QMessageBox.warning(self, "Gagal menghapus", str(exc))

    def _collect_payload(self, job: Dict[str, Any]) -> Dict[str, Any]:
        result = job.get("result") or {}
        if not isinstance(result, dict):
            result = {}
        items: List[Dict[str, Any]] = []
        for row in range(self.items_table.rowCount()):
            base_item = {}
            first = self.items_table.item(row, 0)
            if first is not None:
                raw = first.data(Qt.ItemDataRole.UserRole)
                if isinstance(raw, dict):
                    base_item = dict(raw)
            base_item["jenis_dokumen"] = self.items_table.item(row, 0).text().strip() if self.items_table.item(row, 0) else base_item.get("jenis_dokumen", "")
            base_item["nomor_dokumen"] = self.items_table.item(row, 1).text().strip() if self.items_table.item(row, 1) else ""
            base_item["tanggal_iso"] = self.items_table.item(row, 2).text().strip() if self.items_table.item(row, 2) else ""
            try:
                base_item["jumlah"] = max(1, int((self.items_table.item(row, 3).text() if self.items_table.item(row, 3) else "1") or "1"))
            except ValueError:
                base_item["jumlah"] = 1
            base_item["uraian_informasi"] = self.items_table.item(row, 4).text().strip() if self.items_table.item(row, 4) else ""
            base_item["no_item"] = row + 1
            items.append(base_item)

        return {
            "no_berkas": self.no_berkas_edit.text().strip(),
            "kode_klasifikasi": self.kode_edit.text().strip(),
            "indeks_2": self.indeks2_edit.text().strip(),
            "suggested_indeks_1": self.indeks1_edit.text().strip(),
            "save_new_index2": bool(result.get("is_new_index2")),
            "tingkat_perkembangan": self.dev_combo.currentText().strip() or "Copy",
            "unit_pengolah": self.unit_edit.text().strip() or "Kasubbag TU",
            "lokasi_simpan": self.location_edit.text().strip() or "Ruang Subbag TU",
            "no_rak": self.rack_edit.text().strip() or "1",
            "no_box": "",
            "no_folder": "",
            "drive_url": job.get("drive_url", ""),
            "row_override": None,
            "items": items,
        }

    def save_selected_review(self) -> None:
        job_id = self._require_selected_job_id()
        if not job_id:
            return
        try:
            job = tu_service.get_job(job_id)
            if job.get("status") != "review":
                QMessageBox.warning(self, "Belum siap", "Job harus berstatus review sebelum disimpan.")
                return
            payload = self._collect_payload(job)
            res = tu_service.save_job(job_id, payload)
            self.refresh_jobs()
            QMessageBox.information(
                self,
                "Tersimpan",
                f"Berkas {res.get('no_berkas', '')} disimpan ({res.get('item_count', 0)} item).",
            )
        except (TuNotFoundError, TuInvalidStateError) as exc:
            QMessageBox.warning(self, "Gagal menyimpan", str(exc))
        except Exception as exc:
            QMessageBox.warning(self, "Gagal menyimpan", str(exc))

    def copy_selected_tsv(self) -> None:
        job = self._selected_job()
        if job is None:
            QMessageBox.information(self, "OCR Arsip", "Pilih job terlebih dahulu.")
            return
        try:
            payload = self._collect_payload(job)
            # build TSV dari payload tunggal? paling sederhana: gunakan build_rows via save preview tidak ada.
            # jadi salin TSV dari DB untuk semua rows tidak tepat; kita buat TSV dari payload ini saja.
            from src.dib_export import build_rows

            rows, tsv, _entry = build_rows(payload)
            if not rows:
                QMessageBox.warning(self, "TSV kosong", "Tidak ada baris untuk disalin.")
                return
            QGuiApplication.clipboard().setText(tsv)
            QMessageBox.information(self, "TSV disalin", f"{len(rows)} baris TSV disalin ke clipboard.")
        except Exception as exc:
            QMessageBox.warning(self, "Gagal menyalin TSV", str(exc))

    def copy_all_tsv(self) -> None:
        try:
            result = tu_service.build_tsv(separator="semicolon")
            tsv = str(result.get("tsv") or "")
            QGuiApplication.clipboard().setText(tsv)
            QMessageBox.information(self, "TSV disalin", f"{result.get('row_count', 0)} baris TSV disalin.")
        except Exception as exc:
            QMessageBox.warning(self, "Gagal menyalin TSV", str(exc))

    def export_xlsx(self) -> None:
        try:
            path = tu_service.export_workbook()
            QMessageBox.information(self, "XLSX siap", f"Workbook diperbarui:\n{path}")
        except Exception as exc:
            QMessageBox.warning(self, "Gagal ekspor XLSX", str(exc))

    def reset_output(self) -> None:
        if QMessageBox.question(
            self,
            "Reset output XLSX",
            "Reset file output XLSX? Data DIB di database tetap aman.",
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            tu_service.reset_output()
            self.refresh_jobs()
        except Exception as exc:
            QMessageBox.warning(self, "Gagal reset output", str(exc))
