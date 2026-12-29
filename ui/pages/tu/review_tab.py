"""Tab Review TU: pratinjau PDF + editor item/berkas, lalu simpan ke DIB."""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QCompleter,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from modules.tu import service as tu_service
from src import drive_fetcher
from src.archive_agent import build_uraian_informasi
from src.config import load_settings
from src.dib_export import build_rows
from ui.widgets.pdf_viewer import PdfViewerWidget

DEV_CHOICES = ["Copy", "Asli", "Asli & Copy"]

_DETAIL_FIELDS = (
    "jenis_dokumen",
    "nama_jenis_surat",
    "nomor_dokumen",
    "tanggal_iso",
    "dari",
    "kepada",
    "perihal",
)


class TuReviewTab(QWidget):
    """Review hasil ekstraksi: PDF kiri, form kanan, simpan ke DIB."""

    saved = Signal(str)
    back_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._job_id = ""
        self._job: Dict[str, Any] = {}
        self._items: List[Dict[str, Any]] = []
        self._current = 0
        self._manual_uraian = False
        self._preview = False
        self._updating = False
        self._build_ui()

    # ------------------------------------------------------------------
    # Konstruksi UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(10)

        self.job_info_label = QLabel("Pilih tugas berstatus review di tab Tugas.")
        self.job_info_label.setProperty("helper", True)
        self.job_info_label.setWordWrap(True)
        layout.addWidget(self.job_info_label)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.viewer = PdfViewerWidget()
        splitter.addWidget(self.viewer)
        splitter.addWidget(self._build_form_scroll())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.preview_btn = QPushButton("Pratinjau baris DIB")
        self.preview_btn.setProperty("role", "secondary")
        self.preview_btn.clicked.connect(self._on_preview_clicked)
        self.save_btn = QPushButton("Simpan ke DIB")
        self.save_btn.setProperty("role", "primary")
        self.save_btn.clicked.connect(self.save)
        self.back_btn = QPushButton("Kembali")
        self.back_btn.setProperty("role", "ghost")
        self.back_btn.clicked.connect(self.back_requested.emit)
        footer.addWidget(self.preview_btn)
        footer.addWidget(self.save_btn)
        footer.addStretch(1)
        footer.addWidget(self.back_btn)
        layout.addLayout(footer)

        save_shortcut = QShortcut(QKeySequence("Ctrl+S"), self)
        save_shortcut.activated.connect(self.save)
        left_shortcut = QShortcut(QKeySequence("Alt+Left"), self)
        left_shortcut.activated.connect(self._prev_item)
        right_shortcut = QShortcut(QKeySequence("Alt+Right"), self)
        right_shortcut.activated.connect(self._next_item)
        pgup_shortcut = QShortcut(QKeySequence("PgUp"), self)
        pgup_shortcut.activated.connect(self._prev_item)
        pgdown_shortcut = QShortcut(QKeySequence("PgDown"), self)
        pgdown_shortcut.activated.connect(self._next_item)

    def _build_form_scroll(self) -> QWidget:
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(12, 4, 12, 4)
        layout.setSpacing(10)

        # --- Berkas ---
        berkas = QGridLayout()
        berkas.setHorizontalSpacing(8)
        berkas.setVerticalSpacing(6)
        self.no_berkas_edit = QLineEdit()
        self.kode_edit = QLineEdit()
        self.indeks2_edit = QLineEdit()
        self._kode_completer = QCompleter([], self)
        self._kode_completer.setCompletionMode(
            QCompleter.CompletionMode.UnfilteredPopupCompletion
        )
        self._indeks2_completer = QCompleter([], self)
        self._indeks2_completer.setCompletionMode(
            QCompleter.CompletionMode.UnfilteredPopupCompletion
        )
        self.kode_edit.setCompleter(self._kode_completer)
        self.indeks2_edit.setCompleter(self._indeks2_completer)
        self.indeks1_edit = QLineEdit()
        self.unit_combo = QComboBox()
        self.dev_combo = QComboBox()
        self.dev_combo.addItems(DEV_CHOICES)
        self.location_edit = QLineEdit()
        self.rack_edit = QLineEdit()
        self.no_box_edit = QLineEdit()
        self.no_folder_edit = QLineEdit()
        self.save_index2_check = QCheckBox("Simpan indeks 2 baru ke master")

        def add_field(row: int, col: int, label_text: str, widget: QWidget) -> None:
            label = QLabel(label_text)
            label.setStyleSheet("font-size:12px; font-weight:600;")
            berkas.addWidget(label, row, col)
            berkas.addWidget(widget, row, col + 1)

        add_field(0, 0, "No. berkas", self.no_berkas_edit)
        add_field(0, 2, "Kode klasifikasi", self.kode_edit)
        add_field(1, 0, "Indeks 2", self.indeks2_edit)
        add_field(1, 2, "Indeks 1 (saran)", self.indeks1_edit)
        add_field(2, 0, "Unit pengolah", self.unit_combo)
        add_field(2, 2, "Tingkat perkembangan", self.dev_combo)
        add_field(3, 0, "Lokasi simpan", self.location_edit)
        add_field(3, 2, "No. rak", self.rack_edit)
        add_field(4, 0, "No. box", self.no_box_edit)
        add_field(4, 2, "No. folder", self.no_folder_edit)
        layout.addLayout(berkas)
        layout.addWidget(self.save_index2_check)

        # --- Item ---
        item_header = QHBoxLayout()
        item_title = QLabel("Item Dokumen")
        item_title.setProperty("sectionTitle", True)
        item_header.addWidget(item_title)
        item_header.addStretch(1)
        layout.addLayout(item_header)

        item_row = QHBoxLayout()
        self.item_list = QListWidget()
        self.item_list.setMaximumHeight(120)
        self.prev_item_btn = QPushButton("<")
        self.prev_item_btn.setToolTip("Item sebelumnya (Alt+Kiri)")
        self.next_item_btn = QPushButton(">")
        self.next_item_btn.setToolTip("Item berikutnya (Alt+Kanan)")
        self.prev_item_btn.clicked.connect(self._prev_item)
        self.next_item_btn.clicked.connect(self._next_item)
        item_row.addWidget(self.item_list, 3)
        item_row.addWidget(self.prev_item_btn)
        item_row.addWidget(self.next_item_btn)
        layout.addLayout(item_row)

        item_actions = QHBoxLayout()
        self.add_item_btn = QPushButton("Tambah Item")
        self.add_item_btn.setProperty("role", "secondary")
        self.remove_item_btn = QPushButton("Hapus Item")
        self.remove_item_btn.setProperty("role", "secondary")
        self.merge_item_btn = QPushButton("Gabung ke Sebelumnya")
        self.merge_item_btn.setProperty("role", "secondary")
        self.split_item_btn = QPushButton("Pisah Halaman")
        self.split_item_btn.setProperty("role", "secondary")
        self.rebuild_uraian_btn = QPushButton("Susun Ulang Uraian")
        self.rebuild_uraian_btn.setProperty("role", "secondary")
        self.rebuild_uraian_btn.clicked.connect(self.rebuild_uraian)
        for btn in (
            self.add_item_btn,
            self.remove_item_btn,
            self.merge_item_btn,
            self.split_item_btn,
            self.rebuild_uraian_btn,
        ):
            item_actions.addWidget(btn)
        item_actions.addStretch(1)
        layout.addLayout(item_actions)
        self.add_item_btn.clicked.connect(self.add_item)
        self.remove_item_btn.clicked.connect(self.remove_item)
        self.merge_item_btn.clicked.connect(self.merge_item)
        self.split_item_btn.clicked.connect(self.split_item)

        form = QGridLayout()
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(6)
        self.jenis_combo = QComboBox()
        self.jenis_combo.setEditable(True)
        self.nama_jenis_edit = QLineEdit()
        self.nomor_edit = QLineEdit()
        self.tanggal_edit = QLineEdit()
        self.page_start_spin = QSpinBox()
        self.page_start_spin.setRange(0, 100000)
        self.page_end_spin = QSpinBox()
        self.page_end_spin.setRange(0, 100000)
        self.jumlah_spin = QSpinBox()
        self.jumlah_spin.setRange(1, 100000)
        self.dari_edit = QLineEdit()
        self.kepada_edit = QLineEdit()
        self.perihal_edit = QLineEdit()
        self.uraian_edit = QPlainTextEdit()
        self.uraian_edit.setPlainText(" ")
        self.uraian_edit.setFixedHeight(84)

        def form_field(row: int, col: int, label_text: str, widget: QWidget) -> None:
            label = QLabel(label_text)
            label.setStyleSheet("font-size:12px; font-weight:600;")
            form.addWidget(label, row, col)
            form.addWidget(widget, row, col + 1)

        form_field(0, 0, "Jenis dokumen", self.jenis_combo)
        form_field(0, 2, "Nama jenis", self.nama_jenis_edit)
        form_field(1, 0, "Nomor dokumen", self.nomor_edit)
        form_field(1, 2, "Tanggal ISO", self.tanggal_edit)
        form_field(2, 0, "Hal mulai", self.page_start_spin)
        form_field(2, 2, "Hal akhir", self.page_end_spin)
        form_field(3, 0, "Jumlah", self.jumlah_spin)
        form_field(3, 2, "Dari", self.dari_edit)
        form_field(4, 0, "Kepada", self.kepada_edit)
        form_field(5, 0, "Perihal", self.perihal_edit)
        form.addWidget(QLabel("Uraian informasi"), 6, 0)
        form.addWidget(self.uraian_edit, 6, 1, 1, 3)
        layout.addLayout(form)

        for edit in (self.nomor_edit, self.tanggal_edit, self.dari_edit, self.kepada_edit, self.perihal_edit, self.nama_jenis_edit):
            edit.textChanged.connect(self._on_detail_changed)
        self.uraian_edit.textChanged.connect(self._on_uraian_changed)
        self.jenis_combo.editTextChanged.connect(self._on_detail_changed)

        self.preview_box = QPlainTextEdit()
        self.preview_box.setReadOnly(True)
        self.preview_box.setPlaceholderText("Pratinjau baris DIB tampil di sini.")
        self.preview_box.setFixedHeight(110)
        layout.addWidget(self.preview_box)

        self.post_save_tsv_edit = QPlainTextEdit()
        self.post_save_tsv_edit.setReadOnly(True)
        self.post_save_tsv_edit.setPlaceholderText("TSV hasil simpan tampil di sini.")
        self.post_save_tsv_edit.setFixedHeight(110)
        layout.addWidget(self.post_save_tsv_edit)

        self._field_widgets = {
            "no_berkas": self.no_berkas_edit,
            "kode_klasifikasi": self.kode_edit,
            "indeks_2": self.indeks2_edit,
            "perihal": self.perihal_edit,
            "uraian_informasi": self.uraian_edit,
        }
        self._editable_widgets: List[QWidget] = [
            self.no_berkas_edit,
            self.kode_edit,
            self.indeks2_edit,
            self.indeks1_edit,
            self.unit_combo,
            self.dev_combo,
            self.location_edit,
            self.rack_edit,
            self.no_box_edit,
            self.no_folder_edit,
            self.save_index2_check,
            self.add_item_btn,
            self.remove_item_btn,
            self.merge_item_btn,
            self.split_item_btn,
            self.rebuild_uraian_btn,
            self.prev_item_btn,
            self.next_item_btn,
            self.jenis_combo,
            self.nama_jenis_edit,
            self.nomor_edit,
            self.tanggal_edit,
            self.page_start_spin,
            self.page_end_spin,
            self.jumlah_spin,
            self.dari_edit,
            self.kepada_edit,
            self.perihal_edit,
            self.uraian_edit,
        ]

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(host)
        return scroll

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def load_job(self, job_id: str, preview: bool = False) -> None:
        """Muat job ke form review; ``preview`` mengunci input (read-only)."""
        job = tu_service.get_job(job_id)
        self._job = dict(job)
        self._job_id = str(job.get("id") or job_id)

        result = self._job.get("result") or {}
        review_payload = self._job.get("review_payload") or {}
        source = review_payload if isinstance(review_payload, dict) and review_payload.get("items") else result
        if not isinstance(source, dict):
            source = {}

        settings: Dict[str, Any] = {}
        try:
            settings = load_settings() or {}
        except Exception:  # noqa: BLE001
            settings = {}

        self._items = [
            copy.deepcopy(item)
            for item in (source.get("items") or [])
            if isinstance(item, dict)
        ]
        self._current = 0
        self._manual_uraian = False
        self._preview = bool(preview)

        self.no_berkas_edit.setText(str(source.get("no_berkas") or ""))
        self.kode_edit.setText(str(source.get("kode_klasifikasi") or ""))
        self.indeks2_edit.setText(str(source.get("indeks_2") or ""))
        self.indeks1_edit.setText(str(source.get("suggested_indeks_1") or ""))
        self.location_edit.setText(
            str(source.get("lokasi_simpan") or settings.get("default_location", "Ruang Subbag TU"))
        )
        self.rack_edit.setText(str(source.get("no_rak") or settings.get("default_rack", "1")))
        dev = str(source.get("tingkat_perkembangan") or settings.get("default_development", "Copy"))
        idx = self.dev_combo.findText(dev)
        self.dev_combo.setCurrentIndex(idx if idx >= 0 else 0)

        self._refresh_master_widgets(settings.get("default_unit", "Kasubbag TU"))

        self._rebuild_item_list()
        self._populate_item_widgets()

        file_id = str(self._job.get("file_id") or "")
        on_redownload = self._redownload_pdf if self._job.get("drive_url", "").startswith("http") and file_id else None
        pdf_path = drive_fetcher.CACHE_DIR / f"{file_id}.pdf" if file_id else None
        self.viewer.load_pdf(
            pdf_path,
            missing_hint="PDF cache tidak ditemukan.",
            on_redownload=on_redownload,
        )

        name = self._job.get("label") or self._job.get("name") or self._job_id
        flags = (result.get("review_flags") or []) if isinstance(result, dict) else []
        flag_text = f" | Flag: {', '.join(map(str, flags))}" if flags else ""
        self.job_info_label.setText(f"{name} • {len(self._items)} item{flag_text}")

        self.set_preview_mode(self._preview)
        self.post_save_tsv_edit.clear()
        self._refresh_preview()

    def current_job_id(self) -> str:
        return self._job_id

    def preview_mode(self) -> bool:
        return self._preview

    def set_preview_mode(self, preview: bool) -> None:
        self._preview = bool(preview)
        enabled = not self._preview
        for widget in self._editable_widgets:
            widget.setEnabled(enabled)
        self.save_btn.setEnabled(enabled and bool(self._items))

    def item_count(self) -> int:
        return len(self._items)

    def select_item(self, index: int) -> None:
        if index < 0 or index >= len(self._items):
            return
        self._current = index
        self._manual_uraian = False
        self._populate_item_widgets()
        item = self._items[index]
        self.viewer.set_page(int(item.get("page_start") or 1))
        self.item_list.setCurrentRow(index)
        self._refresh_preview()

    def item_field(self, field: str) -> Any:
        if not self._items:
            return ""
        return self._items[self._current].get(field, "")

    def set_item_field(self, field: str, value: Any) -> None:
        if not self._items:
            return
        item = self._items[self._current]
        item[field] = value
        if field == "uraian_informasi":
            self._manual_uraian = True
        elif field in _DETAIL_FIELDS and not self._manual_uraian:
            self._rebuild_current_uraian()
        self._populate_item_widgets()
        self._refresh_preview()

    def field_widget(self, name: str) -> QWidget:
        return self._field_widgets[name]

    def rebuild_uraian(self) -> None:
        if not self._items:
            return
        self._manual_uraian = False
        self._rebuild_current_uraian()
        self._populate_item_widgets()
        self._refresh_preview()

    def add_item(self) -> None:
        base = copy.deepcopy(self._items[self._current]) if self._items else {}
        new_item: Dict[str, Any] = {
            "jenis_dokumen": base.get("jenis_dokumen", "SURAT"),
            "nama_jenis_surat": base.get("nama_jenis_surat", ""),
            "nomor_dokumen": base.get("nomor_dokumen", ""),
            "tanggal_iso": base.get("tanggal_iso", ""),
            "page_start": int(base.get("page_end") or 1) + 1 if base else 1,
            "page_end": int(base.get("page_end") or 1) + 1 if base else 1,
            "jumlah": 1,
            "dari": base.get("dari", ""),
            "kepada": base.get("kepada", ""),
            "perihal": base.get("perihal", ""),
            "uraian_informasi": "",
        }
        self._items.append(new_item)
        self._manual_uraian = False
        self._rebuild_item_list()
        self.select_item(len(self._items) - 1)

    def remove_item(self) -> None:
        if len(self._items) <= 1:
            return
        del self._items[self._current]
        self._current = max(0, min(self._current, len(self._items) - 1))
        self._manual_uraian = False
        self._rebuild_item_list()
        self.select_item(self._current)

    def merge_item(self) -> bool:
        """Gabung item terpilih dengan item sebelumnya."""
        if self._current <= 0 or self._current >= len(self._items):
            return False
        prev = self._items[self._current - 1]
        cur = self._items[self._current]
        start = min(int(prev.get("page_start") or 1), int(cur.get("page_start") or 1))
        end = max(int(prev.get("page_end") or 1), int(cur.get("page_end") or 1))
        prev["page_start"] = start
        prev["page_end"] = end
        prev["jumlah"] = end - start + 1
        del self._items[self._current]
        self._current -= 1
        self._manual_uraian = False
        self._rebuild_item_list()
        self.select_item(self._current)
        return True

    def split_item(self) -> bool:
        """Pisah item terpilih menjadi dua berdasarkan rentang halaman."""
        if not self._items:
            return False
        item = self._items[self._current]
        start = int(item.get("page_start") or 1)
        end = int(item.get("page_end") or start)
        if end <= start:
            return False
        mid = (start + end) // 2
        first = copy.deepcopy(item)
        second = copy.deepcopy(item)
        first["page_start"] = start
        first["page_end"] = mid
        first["jumlah"] = mid - start + 1
        second["page_start"] = mid + 1
        second["page_end"] = end
        second["jumlah"] = end - mid
        self._items[self._current + 1 : self._current + 1] = [second]
        item.update(first)
        self._manual_uraian = False
        self._rebuild_item_list()
        self.select_item(self._current)
        return True

    def preview_tsv(self) -> str:
        """Bangun pratinjau TSV baris DIB dari payload form saat ini."""
        payload = self._collect_payload()
        try:
            _rows, tsv, _entry = build_rows(payload)
        except Exception as exc:  # noqa: BLE001
            self.preview_box.setPlainText(f"Gagal membangun pratinjau: {exc}")
            return ""
        self.preview_box.setPlainText(tsv)
        return tsv

    def save(self) -> None:
        """Simpan hasil review ke DIB; tampilkan TSV hasil setelahnya."""
        if self._preview or not self._items:
            return
        payload = self._collect_payload()
        try:
            tu_service.save_job(self._job_id, payload)
        except Exception as exc:  # noqa: BLE001
            self.preview_box.setPlainText(f"Gagal menyimpan: {exc}")
            return
        _rows, tsv, _entry = build_rows(payload)
        self.post_save_tsv_edit.setPlainText(tsv)
        self.saved.emit(self._job_id)

    def save_button(self) -> QPushButton:
        return self.save_btn

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _refresh_master_widgets(self, default_unit: str) -> None:
        try:
            master = tu_service.get_master_data()
        except Exception:  # noqa: BLE001
            master = {"classifications": [], "indexes2": [], "units": []}

        kode_values = [
            str(entry.get("code") or "").strip()
            for entry in master.get("classifications") or []
            if str(entry.get("code") or "").strip()
        ]
        indeks2_values = [
            str(entry.get("index2") or "").strip()
            for entry in master.get("indexes2") or []
            if str(entry.get("index2") or "").strip()
        ]
        unit_model = [str(u) for u in (master.get("units") or []) if str(u)]

        current_unit = str(self.unit_combo.currentText() or "")
        self.unit_combo.clear()
        self.unit_combo.addItems(sorted(set(unit_model)) or [default_unit])
        if current_unit and self.unit_combo.findText(current_unit) >= 0:
            self.unit_combo.setCurrentText(current_unit)
        else:
            self.unit_combo.setCurrentText(default_unit)

        self._kode_completer = QCompleter(kode_values, self)
        self._kode_completer.setCompletionMode(
            QCompleter.CompletionMode.UnfilteredPopupCompletion
        )
        self.kode_edit.setCompleter(self._kode_completer)
        self._indeks2_completer = QCompleter(indeks2_values, self)
        self._indeks2_completer.setCompletionMode(
            QCompleter.CompletionMode.UnfilteredPopupCompletion
        )
        self.indeks2_edit.setCompleter(self._indeks2_completer)

        self._updating = True
        try:
            self.jenis_combo.clear()
            self.jenis_combo.addItems(
                ["DISPOSISI", "NOTA_DINAS", "SURAT_TUGAS", "LAMPIRAN", "SURAT", "NOTA"]
            )
        finally:
            self._updating = False

    def _collect_payload(self) -> Dict[str, Any]:
        settings: Dict[str, Any] = {}
        try:
            settings = load_settings() or {}
        except Exception:  # noqa: BLE001
            settings = {}
        return {
            "no_berkas": self.no_berkas_edit.text().strip(),
            "kode_klasifikasi": self.kode_edit.text().strip(),
            "indeks_2": self.indeks2_edit.text().strip(),
            "suggested_indeks_1": self.indeks1_edit.text().strip(),
            "save_new_index2": bool(self.save_index2_check.isChecked()),
            "tingkat_perkembangan": self.dev_combo.currentText().strip() or "Copy",
            "unit_pengolah": self.unit_combo.currentText().strip()
            or settings.get("default_unit", "Kasubbag TU"),
            "lokasi_simpan": self.location_edit.text().strip()
            or settings.get("default_location", "Ruang Subbag TU"),
            "no_rak": self.rack_edit.text().strip() or str(settings.get("default_rack", "1")),
            "no_box": self.no_box_edit.text().strip(),
            "no_folder": self.no_folder_edit.text().strip(),
            "drive_url": self._job.get("drive_url", ""),
            "row_override": None,
            "items": self._items,
        }

    def _populate_item_widgets(self) -> None:
        if not self._items:
            return
        item = self._items[self._current]
        self._updating = True
        try:
            self.jenis_combo.setCurrentText(str(item.get("jenis_dokumen") or ""))
            self.nama_jenis_edit.setText(str(item.get("nama_jenis_surat") or ""))
            self.nomor_edit.setText(str(item.get("nomor_dokumen") or ""))
            self.tanggal_edit.setText(str(item.get("tanggal_iso") or ""))
            self.page_start_spin.setValue(int(item.get("page_start") or 1))
            self.page_end_spin.setValue(int(item.get("page_end") or 1))
            self.jumlah_spin.setValue(max(1, int(item.get("jumlah") or 1)))
            self.dari_edit.setText(str(item.get("dari") or ""))
            self.kepada_edit.setText(str(item.get("kepada") or ""))
            self.perihal_edit.setText(str(item.get("perihal") or ""))
            self.uraian_edit.setPlainText(str(item.get("uraian_informasi") or ""))
        finally:
            self._updating = False

    def _sync_widgets_to_model(self) -> None:
        if not self._items:
            return
        item = self._items[self._current]
        item["jenis_dokumen"] = self.jenis_combo.currentText().strip()
        item["nama_jenis_surat"] = self.nama_jenis_edit.text().strip()
        item["nomor_dokumen"] = self.nomor_edit.text().strip()
        item["tanggal_iso"] = self.tanggal_edit.text().strip()
        item["page_start"] = self.page_start_spin.value()
        item["page_end"] = self.page_end_spin.value()
        item["jumlah"] = self.jumlah_spin.value()
        item["dari"] = self.dari_edit.text().strip()
        item["kepada"] = self.kepada_edit.text().strip()
        item["perihal"] = self.perihal_edit.text().strip()
        item["uraian_informasi"] = self.uraian_edit.toPlainText().strip()

    def _rebuild_current_uraian(self) -> None:
        if not self._items:
            return
        item = self._items[self._current]
        parent = self._items[self._current - 1] if self._current > 0 else None
        settings: Dict[str, Any] = {}
        try:
            settings = load_settings() or {}
        except Exception:  # noqa: BLE001
            settings = {}
        item["uraian_informasi"] = build_uraian_informasi(item, parent, settings)

    def _on_detail_changed(self, _text: str = "") -> None:
        if self._updating or not self._items:
            return
        self._sync_widgets_to_model()
        if not self._manual_uraian:
            self._rebuild_current_uraian()
        self._populate_item_widgets()
        self._refresh_preview()

    def _on_uraian_changed(self, _text: str = "") -> None:
        if self._updating or not self._items:
            return
        self._manual_uraian = True
        self._sync_widgets_to_model()
        self._refresh_preview()

    def _rebuild_item_list(self) -> None:
        self.item_list.clear()
        for index, item in enumerate(self._items):
            start = str(item.get("page_start") or "-")
            end = str(item.get("page_end") or start)
            jenis = str(item.get("jenis_dokumen") or "").title()
            self.item_list.addItem(f"Item {index + 1}: {jenis} (hal {start}-{end})")
        if self.item_list.count():
            self.item_list.setCurrentRow(min(self._current, self.item_list.count() - 1))

    def _refresh_preview(self) -> None:
        if not self._items:
            self.preview_box.clear()
            return
        payload = self._collect_payload()
        try:
            _rows, tsv, _entry = build_rows(payload)
        except Exception as exc:  # noqa: BLE001
            self.preview_box.setPlainText(f"Gagal membangun pratinjau: {exc}")
            return
        self.preview_box.setPlainText(tsv)

    def _on_preview_clicked(self) -> None:
        self.preview_tsv()

    def _prev_item(self) -> None:
        if self._current > 0:
            self.select_item(self._current - 1)

    def _next_item(self) -> None:
        if self._current < len(self._items) - 1:
            self.select_item(self._current + 1)

    def _redownload_pdf(self) -> None:
        from src.drive_fetcher import download_pdf_from_drive

        try:
            download_pdf_from_drive(str(self._job.get("drive_url") or ""))
        except Exception:  # noqa: BLE001
            return
        self.load_job(self._job_id, preview=self._preview)
