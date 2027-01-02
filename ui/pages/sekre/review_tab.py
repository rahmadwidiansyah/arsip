"""Tab Review Sekre: PDF kiri, form KK/DIB + item kanan, simpan, salin TSV & kirim Sheets."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.field_rules import describe_problem_count, validate_sekre_payload
from core.settings import load_public_settings, save_settings
from modules.sekre.checkboxes import (
    PENERIMA_OPTIONS,
    format_penerima_list,
    parse_penerima_list,
)
from modules.sekre.kk_formats import (
    KK_2026_JENIS_SURAT_CHOICES,
    KK_2027_JENIS_SURAT_CHOICES,
    KK_2027_METODE_CHOICES,
    KK_2027_STATUS_CHOICES,
    KK_2027_TUJUAN_CHOICES,
    LATEST_KK_YEAR,
    resolve_format_year,
    tsv_copy_label,
    tujuan_suggestions,
)
from modules.sekre.service import build_sekre_disposisi_uraian, service as sekre_service
from ui.async_utils import submit_task
from ui.document_preview import load_document_into_viewer
from ui.field_validation import FieldErrorManager
from ui.widgets.flow_layout import FlowLayout
from ui.widgets.pdf_viewer import PdfViewerWidget

logger = logging.getLogger("ocr-arsip.ui.sekre.review")

SIFAT_CHOICES = ["Biasa", "Segera", "Penting", "Rahasia"]
KATEGORI_CHOICES = ["Intern", "Ekstern"]
TINGKAT_CHOICES = ["Asli", "Copy", "Asli & Copy"]
BENTUK_CHOICES = ["Pdf", "Fisik", "Pdf & Fisik"]
TIPE_DOKUMEN_CHOICES = ["Disposisi", "Nota Dinas", "Surat Masuk", "Lainnya"]
AUTO_FORMAT_PREFIX = "Otomatis"


def _problem_summary(problems: Dict[str, str]) -> str:
    """Gabungan pesan unik masalah field wajib (urutan stabil)."""
    messages: List[str] = []
    for message in problems.values():
        if message not in messages:
            messages.append(message)
    return " ".join(messages)


class SekreReviewTab(QWidget):
    """Form KK/DIB + pratinjau PDF; simpan/update ke DB lokal, salin TSV, & kirim Sheets."""

    bundle_saved = Signal(dict)
    back_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._source_name = ""
        self._bundle_id: Optional[int] = None
        self._document_id: Optional[int] = None
        self._syncing = False
        self._extra_penerima: List[str] = []
        self._penerima_checks: Dict[str, QCheckBox] = {}
        self._updating_penerima = False
        self._items: List[Dict[str, Any]] = []
        self._current_item = -1
        self._loading_item = False
        self._loading_form = False
        self._format_year_overridden = False
        self._format_year_explicit: Optional[int] = None
        self._extra_data: Dict[str, Any] = {}
        self._year_fields: Dict[str, Any] = {}
        self._ui_ready = False
        self._build_ui()
        self._ui_ready = True
        self._field_errors = FieldErrorManager(
            {
                "tanggal_agenda": self.tgl_agenda_edit,
                "tanggal_surat": self.tgl_surat_edit,
                "asal_surat": self.asal_edit,
                "nomor_surat": self.nomor_surat_edit,
                "perihal": self.hal_edit,
                "jenis_surat": self.jenis_edit,
                "sifat": self.sifat_combo,
                "kategori": self.kategori_combo,
                "kode_klasifikasi": self.kode_edit,
            },
            self,
        )
        self._refresh_format_dependent_widgets()

    # ------------------------------------------------------------------
    # Konstruksi UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.flags_label = QLabel("")
        self.flags_label.setProperty("flagBanner", True)
        self.flags_label.setWordWrap(True)
        self.flags_label.setVisible(False)
        layout.addWidget(self.flags_label)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(6)
        self.viewer = PdfViewerWidget()
        self.viewer.setMinimumWidth(360)
        self.splitter.addWidget(self.viewer)
        form_scroll = self._build_form_scroll()
        form_scroll.setMinimumWidth(380)
        self.splitter.addWidget(form_scroll)
        # Seimbang untuk perbandingan PDF vs form pada layar 1366x768.
        self.splitter.setStretchFactor(0, 11)
        self.splitter.setStretchFactor(1, 10)
        self.splitter.setSizes([580, 520])
        layout.addWidget(self.splitter, 1)

        footer = QVBoxLayout()
        footer.setSpacing(8)

        self.status_label = QLabel("")
        self.status_label.setProperty("helper", True)
        self.status_label.setWordWrap(True)
        self.status_label.setVisible(False)
        footer.addWidget(self.status_label)

        self.validation_label = QLabel("")
        self.validation_label.setProperty("errorText", True)
        self.validation_label.setWordWrap(True)
        self.validation_label.setVisible(False)
        footer.addWidget(self.validation_label)

        bar = FlowLayout(margin=0, hspacing=6, vspacing=6)
        self.save_btn = QPushButton("Simpan ke DB lokal")
        self.save_btn.setProperty("role", "primary")
        self.save_btn.clicked.connect(self.save)
        bar.addWidget(self.save_btn)

        self.send_sheets_btn = QPushButton("Kirim ke Spreadsheet")
        self.send_sheets_btn.setProperty("role", "success")
        self.send_sheets_btn.setToolTip(
            "Simpan lokal lalu kirim ke Google Sheets via Apps Script"
        )
        self.send_sheets_btn.clicked.connect(self.save_and_sync)
        bar.addWidget(self.send_sheets_btn)

        sep_lbl = QLabel("TSV:")
        sep_lbl.setProperty("fieldLabel", True)
        bar.addWidget(sep_lbl)
        self.sep_combo = QComboBox()
        self.sep_combo.addItems([";", ","])
        self.sep_combo.setFixedWidth(76)
        self.sep_combo.setToolTip(
            "Pemisah argumen rumus TSV (; untuk lokal Indonesia, , untuk US)"
        )
        self._load_separator_preference()
        self.sep_combo.currentTextChanged.connect(self._save_separator_preference)
        bar.addWidget(self.sep_combo)

        self.copy_kk_btn = QPushButton("Salin TSV KK")
        self.copy_kk_btn.setProperty("role", "secondary")
        self.copy_kk_btn.clicked.connect(lambda: self.copy_tsv("kk"))
        bar.addWidget(self.copy_kk_btn)

        self.copy_dib_btn = QPushButton("Salin TSV DIB")
        self.copy_dib_btn.setProperty("role", "secondary")
        self.copy_dib_btn.clicked.connect(lambda: self.copy_tsv("dib"))
        bar.addWidget(self.copy_dib_btn)

        self.back_btn = QPushButton("Kembali")
        self.back_btn.setProperty("role", "ghost")
        self.back_btn.clicked.connect(self.back_requested.emit)
        bar.addWidget(self.back_btn)

        bar_host = QWidget()
        bar_host.setLayout(bar)
        footer.addWidget(bar_host)
        layout.addLayout(footer)

        save_shortcut = QShortcut(QKeySequence("Ctrl+S"), self)
        save_shortcut.activated.connect(self.save)

    def _build_form_scroll(self) -> QTabWidget:
        tabs = QTabWidget()
        tabs.setObjectName("sekreReviewDataTabs")
        tabs.setDocumentMode(True)

        kk_host = QWidget()
        kk_layout = QVBoxLayout(kk_host)
        kk_layout.setContentsMargins(8, 4, 8, 8)
        kk_layout.setSpacing(8)
        dib_host = QWidget()
        dib_layout = QVBoxLayout(dib_host)
        dib_layout.setContentsMargins(8, 4, 8, 8)
        dib_layout.setSpacing(8)

        def make_card(target_layout: QVBoxLayout, title_text: str):
            card = QFrame()
            card.setProperty("card", True)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(12, 8, 12, 8)
            card_layout.setSpacing(8)
            title = QLabel(title_text)
            title.setProperty("sectionTitle", True)
            card_layout.addWidget(title)
            grid = QGridLayout()
            grid.setHorizontalSpacing(10)
            grid.setVerticalSpacing(6)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 1)
            card_layout.addLayout(grid)
            target_layout.addWidget(card)
            return grid, card_layout

        def add_field(
            grid: QGridLayout,
            row: int,
            column: int,
            label_text: str,
            widget: QWidget,
            span: int = 1,
        ) -> None:
            field = QWidget()
            field_layout = QVBoxLayout(field)
            field_layout.setContentsMargins(0, 0, 0, 0)
            field_layout.setSpacing(4)
            label = QLabel(label_text)
            label.setProperty("fieldLabel", True)
            widget.setMinimumWidth(0)
            field_layout.addWidget(label)
            field_layout.addWidget(widget)
            grid.addWidget(field, row, column, 1, span)

        identity, _identity_layout = make_card(
            kk_layout, "Identitas Surat & Agenda (KK)"
        )
        self.agenda_edit = QLineEdit()
        self.tgl_agenda_edit = QLineEdit()
        self.tgl_agenda_edit.setPlaceholderText("YYYY-MM-DD")
        self.tgl_surat_edit = QLineEdit()
        self.tgl_surat_edit.setPlaceholderText("YYYY-MM-DD")
        self.asal_edit = QLineEdit()
        self.nomor_surat_edit = QLineEdit()
        self.hal_edit = QLineEdit()
        self.lampiran_edit = QLineEdit("-")
        self.jenis_edit = QComboBox()
        self.jenis_edit.setEditable(True)
        self.jenis_edit.addItems(KK_2027_JENIS_SURAT_CHOICES)
        self.jenis_edit.setToolTip(
            "Jenis Surat KK (2027: 7 pilihan, 2026: bebas): "
            + ", ".join(KK_2027_JENIS_SURAT_CHOICES)
        )
        self.penerima_edit = QLineEdit()
        self.penerima_edit.setVisible(False)
        self.sifat_combo = QComboBox()
        self.sifat_combo.addItems(SIFAT_CHOICES)
        self.kategori_combo = QComboBox()
        self.kategori_combo.addItems(KATEGORI_CHOICES)
        self.tingkat_combo = QComboBox()
        self.tingkat_combo.addItems(TINGKAT_CHOICES)
        self.tipe_dokumen_combo = QComboBox()
        self.tipe_dokumen_combo.addItems(TIPE_DOKUMEN_CHOICES)
        self.tipe_dokumen_combo.currentTextChanged.connect(
            self._on_tipe_dokumen_changed
        )
        self.tipe_dokumen_lainnya_edit = QLineEdit()
        self.tipe_dokumen_lainnya_edit.setPlaceholderText("Nama tipe dokumen")
        self.tipe_dokumen_lainnya_edit.setVisible(False)

        add_field(identity, 0, 0, "Tanggal agenda", self.tgl_agenda_edit)
        add_field(identity, 0, 1, "Nomor agenda", self.agenda_edit)
        add_field(identity, 1, 0, "Dari / asal surat", self.asal_edit)
        add_field(identity, 1, 1, "Nomor surat", self.nomor_surat_edit)
        add_field(identity, 2, 0, "Hal / perihal", self.hal_edit)
        add_field(identity, 2, 1, "Lampiran", self.lampiran_edit)
        add_field(identity, 3, 0, "Jenis surat", self.jenis_edit)
        add_field(identity, 3, 1, "Sifat", self.sifat_combo)
        add_field(identity, 4, 0, "Tingkat perkembangan (KK & DIB)", self.tingkat_combo)
        add_field(identity, 4, 1, "Kategori", self.kategori_combo)

        penerima_box = QWidget()
        p_grid = QGridLayout(penerima_box)
        p_grid.setContentsMargins(0, 4, 0, 0)
        p_grid.setHorizontalSpacing(12)
        p_grid.setVerticalSpacing(4)
        p_grid.setColumnStretch(0, 1)
        p_grid.setColumnStretch(1, 1)
        for idx, name in enumerate(PENERIMA_OPTIONS):
            cb = QCheckBox(name)
            cb.toggled.connect(self._on_penerima_toggled)
            self._penerima_checks[name] = cb
            p_grid.addWidget(cb, idx // 2, idx % 2)
        add_field(identity, 5, 0, "Kepada / Penerima disposisi", penerima_box, 2)
        identity.addWidget(self.penerima_edit, 6, 0, 1, 2)

        kk_details, _kk_details_layout = make_card(
            kk_layout, "Detail Disposisi & Digitalisasi (KK)"
        )
        self.nomor_surat_tugas_edit = QLineEdit()
        self.bentuk_combo = QComboBox()
        self.bentuk_combo.addItems(BENTUK_CHOICES)
        self.digitalisasi_check = QCheckBox("Dokumen sudah didigitalisasi")
        self.link_edit = QLineEdit()
        self.link_edit.setPlaceholderText("https://drive.google.com/...")
        add_field(kk_details, 0, 0, "Nomor surat tugas", self.nomor_surat_tugas_edit)
        add_field(kk_details, 0, 1, "Status digitalisasi", self.digitalisasi_check)
        add_field(kk_details, 1, 0, "Tautan digitalisasi / arsip", self.link_edit)
        self.tgl_surat_edit.setPlaceholderText("YYYY-MM-DD")
        add_field(kk_details, 1, 1, "Tanggal surat (DIB)", self.tgl_surat_edit)
        add_field(kk_details, 2, 0, "Tipe dokumen", self.tipe_dokumen_combo)
        add_field(kk_details, 2, 1, "Bentuk surat", self.bentuk_combo)
        self.format_year_combo = QComboBox()
        self.format_year_combo.addItems(
            [
                f"{AUTO_FORMAT_PREFIX} ({LATEST_KK_YEAR})",
                "2026",
                "2027",
            ]
        )
        self.format_year_combo.currentTextChanged.connect(self._on_format_year_changed)
        add_field(kk_details, 3, 0, "Format KK", self.format_year_combo)
        add_field(
            kk_details,
            3,
            1,
            "Nama tipe dokumen lainnya",
            self.tipe_dokumen_lainnya_edit,
        )
        self.format_hint = QLabel("")
        self.format_hint.setProperty("helper", True)
        self.format_hint.setWordWrap(True)
        self.format_hint.setVisible(False)
        kk_details.addWidget(self.format_hint, 9, 0, 1, 2)

        self.tanggal_disposisi_edit = QLineEdit()
        self.tujuan_edit = QComboBox()
        self.tujuan_edit.addItems([""] + list(KK_2027_TUJUAN_CHOICES))
        self.arsip_check = QCheckBox("Sudah diarsipkan")
        self.link_arsip_edit = QLineEdit()
        self.tamu_edit = QLineEdit()
        self.tanggal_pelaksanaan_edit = QLineEdit()
        self.waktu_edit = QLineEdit()
        self.tempat_edit = QLineEdit()
        self.status_edit = QComboBox()
        self.status_edit.addItems([""] + list(KK_2027_STATUS_CHOICES))
        self.metode_edit = QComboBox()
        self.metode_edit.addItems([""] + list(KK_2027_METODE_CHOICES))
        self.tgl_agenda_edit.textChanged.connect(self._on_agenda_date_changed)

        self.tujuan_chips_host = QWidget()
        self.tujuan_chips = FlowLayout(
            self.tujuan_chips_host, margin=0, hspacing=6, vspacing=4
        )
        self.tujuan_chips_host.setVisible(False)

        year_field_widgets = {
            "tanggal_disposisi": self.tanggal_disposisi_edit,
            "tujuan": self.tujuan_edit,
            "arsip": self.arsip_check,
            "link_arsip": self.link_arsip_edit,
            "tamu": self.tamu_edit,
            "tanggal_pelaksanaan": self.tanggal_pelaksanaan_edit,
            "waktu": self.waktu_edit,
            "tempat": self.tempat_edit,
            "status": self.status_edit,
            "metode": self.metode_edit,
        }
        self._year_field_widgets = year_field_widgets
        self._year_field_labels: Dict[str, QWidget] = {}
        self._manual_field_keys = {
            "tanggal_disposisi",
            "tujuan",
            "arsip",
            "link_arsip",
            "tamu",
            "tanggal_pelaksanaan",
            "waktu",
            "tempat",
            "status",
            "metode",
        }
        add_field(kk_details, 4, 0, "Tanggal disposisi", self.tanggal_disposisi_edit)
        add_field(kk_details, 4, 1, "Tujuan (KK 2027)", self.tujuan_edit)
        kk_details.addWidget(self.tujuan_chips_host, 10, 0, 1, 2)
        add_field(kk_details, 5, 0, "Arsip (KK 2026)", self.arsip_check)
        add_field(kk_details, 5, 1, "Link arsip", self.link_arsip_edit)
        add_field(kk_details, 6, 0, "Tamu", self.tamu_edit)
        add_field(
            kk_details, 6, 1, "Tanggal pelaksanaan", self.tanggal_pelaksanaan_edit
        )
        add_field(kk_details, 7, 0, "Waktu", self.waktu_edit)
        add_field(kk_details, 7, 1, "Tempat", self.tempat_edit)
        add_field(kk_details, 8, 0, "Status (KK 2027)", self.status_edit)
        add_field(kk_details, 8, 1, "Metode (KK 2027)", self.metode_edit)

        archive, _archive_layout = make_card(dib_layout, "Klasifikasi & Indeks (DIB)")
        self.no_berkas_edit = QLineEdit()
        self.no_berkas_edit.setPlaceholderText("Auto jika kosong")
        self.kode_edit = QLineEdit()
        self.dib_index_edit = QLineEdit()
        self.dib_index_edit.textChanged.connect(self._sync_hal_from_dib_index)
        self.hal_edit.textChanged.connect(self._sync_dib_index_from_hal)
        self.dib_tingkat_combo = QComboBox()
        self.dib_tingkat_combo.addItems(TINGKAT_CHOICES)
        self.tingkat_combo.currentTextChanged.connect(self._sync_tingkat_combos)
        self.dib_tingkat_combo.currentTextChanged.connect(self._sync_tingkat_combos)
        add_field(archive, 0, 0, "No. berkas", self.no_berkas_edit)
        add_field(archive, 0, 1, "Kode klasifikasi", self.kode_edit)
        add_field(archive, 1, 0, "Indeks 2 / hal", self.dib_index_edit)
        add_field(
            archive, 1, 1, "Tingkat perkembangan (KK & DIB)", self.dib_tingkat_combo
        )

        items_grid, items_layout = make_card(dib_layout, "Item Arsip (DIB)")
        nav_header = QHBoxLayout()
        nav_header.setSpacing(8)
        self.prev_item_btn = QPushButton("‹")
        self.prev_item_btn.setProperty("role", "secondary")
        self.prev_item_btn.setFixedSize(32, 28)
        self.prev_item_btn.clicked.connect(self._navigate_prev_item)
        self.next_item_btn = QPushButton("›")
        self.next_item_btn.setProperty("role", "secondary")
        self.next_item_btn.setFixedSize(32, 28)
        self.next_item_btn.clicked.connect(self._navigate_next_item)
        self.item_selector = QComboBox()
        self.item_selector.setMinimumWidth(140)
        self.item_selector.currentIndexChanged.connect(self._select_item)
        self.add_item_btn = QPushButton("Tambah")
        self.add_item_btn.setProperty("role", "success")
        self.add_item_btn.clicked.connect(lambda: self.add_item_row())
        self.remove_item_btn = QPushButton("Hapus")
        self.remove_item_btn.setProperty("role", "danger")
        self.remove_item_btn.clicked.connect(self.remove_item_row)
        nav_header.addWidget(self.prev_item_btn)
        nav_header.addWidget(self.item_selector, 1)
        nav_header.addWidget(self.next_item_btn)
        nav_header.addStretch(1)
        nav_header.addWidget(self.add_item_btn)
        nav_header.addWidget(self.remove_item_btn)
        items_layout.insertLayout(1, nav_header)

        self.item_no_edit = QLineEdit()
        self.item_uraian_edit = QPlainTextEdit()
        self.item_uraian_edit.setFixedHeight(88)
        self.item_tanggal_edit = QLineEdit()
        self.item_jumlah_edit = QLineEdit()
        # Baris 1: tiga kolom selaras (No. item | Tanggal | Jumlah);
        # baris 2: Uraian selebar kartu.
        add_field(items_grid, 0, 0, "No. item", self.item_no_edit)
        add_field(items_grid, 0, 1, "Tanggal", self.item_tanggal_edit)
        add_field(items_grid, 0, 2, "Jumlah", self.item_jumlah_edit)
        add_field(items_grid, 1, 0, "Uraian informasi", self.item_uraian_edit, 3)
        items_grid.setColumnStretch(2, 1)
        self.item_no_edit.textChanged.connect(
            lambda value: self._update_current_item("no_item", value)
        )
        self.item_uraian_edit.textChanged.connect(
            lambda: self._update_current_item(
                "uraian", self.item_uraian_edit.toPlainText()
            )
        )
        self.item_tanggal_edit.textChanged.connect(
            lambda value: self._update_current_item("tanggal_surat", value)
        )
        self.item_jumlah_edit.textChanged.connect(
            lambda value: self._update_current_item("jumlah", value)
        )

        archive_details, _archive_details_layout = make_card(
            dib_layout, "Unit & Lokasi Simpan (DIB)"
        )
        self.unit_edit = QLineEdit("Tata Usaha")
        self.lokasi_edit = QLineEdit("Drive Kesekretariatan")
        self.rak_edit = QLineEdit()
        self.box_edit = QLineEdit()
        self.folder_edit = QLineEdit()
        self.keterangan_edit = QPlainTextEdit()
        self.keterangan_edit.setFixedHeight(52)
        add_field(archive_details, 0, 0, "Unit pengolah arsip", self.unit_edit)
        add_field(archive_details, 0, 1, "Lokasi simpan", self.lokasi_edit)
        add_field(archive_details, 1, 0, "No. rak", self.rak_edit)
        add_field(archive_details, 1, 1, "No. box", self.box_edit)
        add_field(archive_details, 2, 0, "No. folder", self.folder_edit)
        add_field(archive_details, 2, 1, "Keterangan", self.keterangan_edit)

        kk_scroll = QScrollArea()
        kk_scroll.setWidgetResizable(True)
        kk_scroll.setWidget(kk_host)
        dib_scroll = QScrollArea()
        dib_scroll.setWidgetResizable(True)
        dib_scroll.setWidget(dib_host)
        tabs.addTab(kk_scroll, "KK")
        tabs.addTab(dib_scroll, "DIB")
        self.form_tabs = tabs
        return tabs

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def load_bundle(
        self,
        bundle: Dict[str, Any],
        pdf_path: str = "",
        flags: Optional[List[str]] = None,
    ) -> None:
        """Isi form dari bundle; muat PDF ke viewer bila ada."""
        bundle = bundle or {}
        self._source_name = str(bundle.get("source_name") or "")
        raw_id = bundle.get("id")
        self._bundle_id = (
            int(raw_id) if isinstance(raw_id, int) and raw_id > 0 else None
        )
        raw_doc = bundle.get("document_id")
        try:
            self._document_id = int(raw_doc) if raw_doc not in (None, "") else None
        except (TypeError, ValueError):
            self._document_id = None
        self._loading_form = True
        self._format_year_overridden = False
        try:
            self._set_form(bundle)
        finally:
            self._loading_form = False
        self._format_year_overridden = bool(
            bundle.get("format_year") or bundle.get("tahun_format")
        )
        self._update_save_button_label()
        self._set_status("", "")

        self.flags_label.setVisible(bool(flags))
        self.flags_label.setText(
            "Periksa field ambigu: " + ", ".join(str(f) for f in (flags or []))
            if flags
            else ""
        )

        if self._document_id:
            load_document_into_viewer(
                self.viewer,
                self._document_id,
                on_relink=self._relink_pdf,
                on_redownload=self._redownload_pdf,
            )
        elif pdf_path:
            self.viewer.load_pdf(
                Path(pdf_path),
                missing_hint="PDF tidak ditemukan.",
                on_redownload=None,
            )
        else:
            self.viewer.clear()

    def flags_text(self) -> str:
        return self.flags_label.text()

    # ------------------------------------------------------------------
    # Validasi field wajib
    # ------------------------------------------------------------------
    def validation_problems(self) -> Dict[str, str]:
        """Peta field wajib yang belum diisi (header + item)."""
        return validate_sekre_payload(self._collect_payload())

    def _show_validation_problems(self, problems: Dict[str, str]) -> None:
        """Tandai field bermasalah, pindah ke tab/item pertama, tampilkan ringkasan."""
        header_problems = {
            key: message for key, message in problems.items() if ":" not in key
        }
        self._field_errors.show_problems(header_problems)
        first_item = next((key for key in problems if key.startswith("item:")), "")
        target_tab = 1 if first_item else 0
        if self.form_tabs.currentIndex() != target_tab:
            self.form_tabs.setCurrentIndex(target_tab)
        if first_item:
            try:
                index = int(first_item.split(":")[1])
            except (ValueError, IndexError):
                index = 0
            if 0 <= index < len(self._items):
                self._select_item(index)
        summary = describe_problem_count(problems)
        self.validation_label.setText(
            "Perlu diperbaiki: " + summary + ". " + _problem_summary(problems)
            if summary
            else ""
        )
        self.validation_label.setVisible(bool(problems))

    def _clear_validation(self) -> None:
        self._field_errors.clear()
        self.validation_label.setVisible(False)

    def _update_tab_badges(self, problems: Dict[str, str]) -> None:
        """Label tab KK/DIB + pilihan item menampilkan hitungan masalah."""
        kk = sum(1 for key in problems if ":" not in key)
        dib = sum(1 for key in problems if key.startswith("item:"))
        self.form_tabs.setTabText(0, f"KK ({kk})" if kk else "KK")
        self.form_tabs.setTabText(1, f"DIB ({dib})" if dib else "DIB")
        if not problems:
            self._refresh_item_selector()
            return
        for index in range(self.item_selector.count()):
            label = self._item_label(index)
            item_problems = sum(
                1 for key in problems if key.startswith(f"item:{index}:")
            )
            if item_problems:
                label = f"{label}  ⚠ {item_problems}"
            self.item_selector.setItemText(index, label)

    def save(self) -> Optional[Dict[str, Any]]:
        """Simpan atau perbarui payload form ke DB lokal (sekre_bundles)."""
        self._commit_item_edits()
        problems = self.validation_problems()
        if problems:
            self._show_validation_problems(problems)
            self._update_tab_badges(problems)
            self._set_status(
                describe_problem_count(problems) + ". Periksa field bertanda merah.",
                "danger",
            )
            return None
        self._clear_validation()
        try:
            payload = self._collect_payload()
            res = sekre_service.save_bundle(payload, bundle_id=self._bundle_id)
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"Gagal menyimpan: {exc}", "danger")
            return None
        return self._after_save(res)

    def save_bundle_and_sync(self, bundle: Dict[str, Any]) -> None:
        """Simpan bundle (bisa dari tab Tugas) lalu sinkron ke Sheets."""
        bundle = bundle or {}
        if bundle.get("id"):
            self.load_bundle(bundle)
        saved = self.save()
        if not saved:
            return
        self.save_and_sync(bundle_id=saved.get("bundle_id"))

    def _after_save(self, res: Dict[str, Any]) -> Dict[str, Any]:
        saved_id = res.get("bundle_id")
        if isinstance(saved_id, int) and saved_id > 0:
            self._bundle_id = saved_id
        if res.get("no_berkas"):
            self.no_berkas_edit.setText(str(res.get("no_berkas")))
        self._update_save_button_label()

        verb = "Diperbarui" if res.get("updated") else "Tersimpan"
        self._set_status(
            f"{verb} (ID #{saved_id}). Agenda {res.get('agenda_number')}, "
            f"No. berkas {res.get('no_berkas')}. Format KK {res.get('format_year')}, "
            "TSV fleksibel siap disalin.",
            "success",
        )
        warning = res.get("format_warning")
        if warning:
            QMessageBox.warning(self, "Peringatan format KK", str(warning))
        self.bundle_saved.emit(res)
        return res

    def save_and_sync(self, bundle_id: Optional[int] = None) -> None:
        """Simpan ke DB lokal, lalu kirim langsung ke Google Sheets via Apps Script."""
        if self._syncing:
            return
        if bundle_id is not None:
            self._bundle_id = int(bundle_id)
        saved = self.save()
        if not saved:
            return
        target_id = saved.get("bundle_id")
        if not target_id:
            self._set_status("ID bundle tidak tersedia untuk dikirim.", "danger")
            return

        self._syncing = True
        self.send_sheets_btn.setEnabled(False)
        self.save_btn.setEnabled(False)
        self._set_status("Mengirim ke Google Sheets via Apps Script…", "accent")

        def run() -> Dict[str, Any]:
            return sekre_service.sync_bundle_to_sheets(int(target_id))

        submit_task(
            run,
            on_success=self._on_sync_success,
            on_error=self._on_sync_error,
            on_finished=self._on_sync_finished,
        )

    def copy_tsv(self, kind: str, separator: Optional[str] = None) -> str:
        """Bangun TSV (KK atau DIB) rumus fleksibel dan salin ke clipboard."""
        self._commit_item_edits()
        problems = self.validation_problems()
        if problems:
            res = self._confirm_incomplete_copy(problems)
            if not res:
                return ""
        self._clear_validation()
        sep = separator or self.sep_combo.currentText() or ";"
        try:
            export = sekre_service.build_export(self._collect_payload(), separator=sep)
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"Gagal menyalin TSV {kind.upper()}: {exc}", "danger")
            return ""
        text = export["kk_tsv"] if kind == "kk" else export["dib_tsv"]
        QGuiApplication.clipboard().setText(text)
        self._set_status(
            f"TSV {kind.upper()} disalin (rumus baris fleksibel, pemisah {sep}).",
            "success",
        )
        return text

    def _confirm_incomplete_copy(self, problems: Dict[str, str]) -> bool:
        """Konfirmasi salin saat data belum lengkap; tampilkan penanda juga."""
        self._show_validation_problems(problems)
        self._update_tab_badges(problems)
        answer = QMessageBox.question(
            self,
            "Data belum lengkap",
            describe_problem_count(problems)
            + ".\n\n"
            + _problem_summary(problems)
            + "\n\nTetap salin TSV?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def add_item_row(self, item: Optional[Dict[str, Any]] = None) -> None:
        self._commit_item_edits()
        item = item or {}
        row = len(self._items)
        self._items.append(
            {
                "no_item": str(item.get("no_item") or row + 1),
                "uraian": str(item.get("uraian") or ""),
                "tanggal_surat": str(
                    item.get("tanggal_surat") or self.tgl_surat_edit.text().strip()
                ),
                "jumlah": str(item.get("jumlah") or 1),
            }
        )
        self._current_item = row
        self._refresh_item_selector()
        self._load_current_item()
        self._update_item_nav()

    def remove_item_row(self) -> None:
        self._commit_item_edits()
        if self._current_item < 0:
            return
        del self._items[self._current_item]
        self._current_item = min(self._current_item, len(self._items) - 1)
        self._refresh_item_selector()
        self._load_current_item()
        self._update_item_nav()

    def _navigate_prev_item(self) -> None:
        """Navigasi ke item sebelumnya."""
        if not self._items:
            return
        self.item_selector.setCurrentIndex((self._current_item - 1) % len(self._items))

    def _navigate_next_item(self) -> None:
        """Navigasi ke item berikutnya."""
        if not self._items:
            return
        self.item_selector.setCurrentIndex((self._current_item + 1) % len(self._items))

    def _update_item_nav(self) -> None:
        count = len(self._items)
        self.prev_item_btn.setEnabled(count > 1)
        self.next_item_btn.setEnabled(count > 1)
        self.remove_item_btn.setEnabled(count > 0)
        self.item_selector.setEnabled(count > 0)

    def _select_item(self, index: int) -> None:
        if self._loading_item or index < 0 or index >= len(self._items):
            return
        if index == self._current_item:
            return
        self._commit_item_edits()
        self._current_item = index
        self._load_current_item()
        self._update_item_nav()

    def _load_current_item(self) -> None:
        item = self._items[self._current_item] if self._current_item >= 0 else {}
        self._loading_item = True
        try:
            self.item_no_edit.setText(str(item.get("no_item") or ""))
            self.item_uraian_edit.setPlainText(str(item.get("uraian") or ""))
            self.item_tanggal_edit.setText(str(item.get("tanggal_surat") or ""))
            self.item_jumlah_edit.setText(str(item.get("jumlah") or ""))
        finally:
            self._loading_item = False

    def _commit_item_edits(self) -> None:
        if self._current_item < 0 or self._current_item >= len(self._items):
            return
        self._items[self._current_item].update(
            {
                "no_item": self.item_no_edit.text().strip(),
                "uraian": self.item_uraian_edit.toPlainText().strip(),
                "tanggal_surat": self.item_tanggal_edit.text().strip(),
                "jumlah": self.item_jumlah_edit.text().strip() or "1",
            }
        )
        self._update_item_selector_label(self._current_item)

    def _update_current_item(self, field: str, value: str) -> None:
        if self._loading_item or self._current_item < 0:
            return
        self._items[self._current_item][field] = value
        if field in {"no_item", "uraian"}:
            self._update_item_selector_label(self._current_item)

    def _item_label(self, index: int) -> str:
        uraian = " ".join(str(self._items[index].get("uraian") or "").split())
        if not uraian:
            uraian = f"Item {index + 1}"
        return f"{index + 1}. {uraian}"

    def _update_item_selector_label(self, index: int) -> None:
        if 0 <= index < self.item_selector.count():
            label = self._item_label(index)
            self.item_selector.setItemText(index, label)
            self.item_selector.setItemData(
                index,
                str(self._items[index].get("uraian") or label),
                Qt.ItemDataRole.ToolTipRole,
            )

    def _refresh_item_selector(self) -> None:
        self.item_selector.blockSignals(True)
        try:
            self.item_selector.clear()
            for index, item in enumerate(self._items):
                label = self._item_label(index)
                self.item_selector.addItem(label)
                self.item_selector.setItemData(
                    index,
                    str(item.get("uraian") or label),
                    Qt.ItemDataRole.ToolTipRole,
                )
            self.item_selector.setCurrentIndex(self._current_item)
        finally:
            self.item_selector.blockSignals(False)

    def _on_tipe_dokumen_changed(self, _tipe: str) -> None:
        """Handler perubahan tipe dokumen, perbarui uraian item pertama."""
        self.tipe_dokumen_lainnya_edit.setVisible(_tipe == "Lainnya")
        if self._items:
            self._sync_first_item_uraian()

    def _auto_format_item(self) -> str:
        return f"{AUTO_FORMAT_PREFIX} ({self._auto_format_year()})"

    def _auto_format_year(self) -> int:
        return resolve_format_year(
            agenda_date=self.tgl_agenda_edit.text().strip(),
            tanggal_surat=self.tgl_surat_edit.text().strip(),
        ).year

    def _selected_format_year(self) -> Optional[int]:
        """Tahun format eksplisit terpilih; None bila Otomatis."""
        if self.format_year_combo.currentIndex() == 0:
            return None
        try:
            return int(self.format_year_combo.currentText())
        except ValueError:
            return None

    def _sync_auto_format_item(self) -> None:
        self.format_year_combo.blockSignals(True)
        try:
            self.format_year_combo.setItemText(0, self._auto_format_item())
        finally:
            self.format_year_combo.blockSignals(False)

    def _on_format_year_changed(self, _value: str) -> None:
        if self._loading_form:
            return
        self._format_year_overridden = self.format_year_combo.currentIndex() != 0
        self._format_year_explicit = self._selected_format_year()
        self._refresh_format_dependent_widgets()

    def _on_agenda_date_changed(self, _value: str) -> None:
        """Format otomatis mengikuti tahun tanggal agenda (kolom A), bukan surat."""
        if self._loading_form:
            return
        self._sync_auto_format_item()
        if self._format_year_overridden:
            return
        self._refresh_format_dependent_widgets()

    def _current_format_year(self) -> int:
        resolution = resolve_format_year(
            agenda_date=self.tgl_agenda_edit.text().strip(),
            tanggal_surat=self.tgl_surat_edit.text().strip(),
            explicit=self._selected_format_year(),
        )
        return resolution.year

    def _refresh_format_dependent_widgets(self) -> None:
        """Sesuaikan pilihan/visibilitas widget mengikuti format KK terpilih."""
        if not getattr(self, "_ui_ready", False):
            return
        year = self._current_format_year()
        is_2027 = year == 2027
        # Tujuan/Status/Metode: pilihan tetap, tidak bisa mengetik nilai lain.
        if is_2027:
            for combo in (self.tujuan_edit, self.status_edit, self.metode_edit):
                combo.setEditable(False)
                combo.setEnabled(True)
        self.tujuan_edit.setVisible(is_2027)
        self.status_edit.setVisible(is_2027)
        self.metode_edit.setVisible(is_2027)
        self.tujuan_chips_host.setVisible(is_2027)
        self.arsip_check.setVisible(not is_2027)
        self._refresh_jenis_surat_choices(year)
        self._refresh_tujuan_suggestions()
        self._refresh_format_hint()
        self._update_copy_labels()

    def _refresh_format_hint(self) -> None:
        """Tampilkan info format terpilih dan peringatan tahun di atas 2027."""
        agenda_date = self.tgl_agenda_edit.text().strip()
        resolution = resolve_format_year(
            agenda_date=agenda_date,
            tanggal_surat=self.tgl_surat_edit.text().strip(),
            explicit=self._selected_format_year(),
        )
        auto_year = self._auto_format_year()
        parts: List[str] = []
        if resolution.year != auto_year and not self._format_year_overridden:
            parts.append(
                f"Format KK {resolution.year} dipakai (agenda {agenda_date or '-'})."
            )
        if resolution.warning:
            parts.append(resolution.warning)
        text = " ".join(parts)
        self.format_hint.setText(text)
        self.format_hint.setVisible(bool(text))

    def _refresh_jenis_surat_choices(self, year: int) -> None:
        current = self.jenis_edit.currentText()
        self.jenis_edit.blockSignals(True)
        try:
            self.jenis_edit.clear()
            if year == 2027:
                self.jenis_edit.setEditable(False)
                self.jenis_edit.addItems([""] + list(KK_2027_JENIS_SURAT_CHOICES))
                self.jenis_edit.setToolTip(
                    "Jenis Surat KK 2027 wajib salah satu dari: "
                    + ", ".join(KK_2027_JENIS_SURAT_CHOICES)
                )
            else:
                self.jenis_edit.setEditable(True)
                self.jenis_edit.addItems(list(KK_2026_JENIS_SURAT_CHOICES))
                self.jenis_edit.setToolTip(
                    "Jenis Surat KK 2026 bebas; pilihan umum tersedia di dropdown."
                )
            self.jenis_edit.setCurrentText(current)
        finally:
            self.jenis_edit.blockSignals(False)

    def _refresh_tujuan_suggestions(self) -> None:
        """Saran Tujuan dari penerima tercentang; klik untuk mengisi, tidak otomatis."""
        year = self._current_format_year()
        suggestions = (
            tujuan_suggestions(self._selected_penerima_list()) if year == 2027 else []
        )
        while self.tujuan_chips.count():
            item = self.tujuan_chips.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        if not suggestions:
            self.tujuan_chips_host.setVisible(False)
            return
        for name in suggestions:
            chip = QPushButton(f"+ {name}")
            chip.setProperty("role", "secondary")
            chip.setFlat(True)

            def _make_slot(value: str):
                def _apply() -> None:
                    self.tujuan_edit.setCurrentText(value)

                return _apply

            chip.clicked.connect(_make_slot(name))
            self.tujuan_chips.addWidget(chip)
        self.tujuan_chips_host.setVisible(True)

    def _update_copy_labels(self) -> None:
        year = self._current_format_year()
        self.copy_kk_btn.setText(tsv_copy_label(year))
        self.copy_kk_btn.setToolTip(
            f"TSV {self._kk_columns_for(year)} kolom sesuai format KK {year}"
        )

    @staticmethod
    def _kk_columns_for(year: int) -> int:
        from modules.sekre.kk_formats import get_kk_format

        return len(get_kk_format(year).columns)

    def _sync_dib_index_from_hal(self, text: str) -> None:
        if self.dib_index_edit.text() != text:
            self.dib_index_edit.setText(text)

    def _sync_hal_from_dib_index(self, text: str) -> None:
        if self.hal_edit.text() != text:
            self.hal_edit.setText(text)

    def _sync_tingkat_combos(self, value: str) -> None:
        for combo in (self.tingkat_combo, self.dib_tingkat_combo):
            if combo.currentText() != value:
                combo.setCurrentText(value)

    def _build_current_uraian(self, penerima_text: str) -> str:
        """Bangun uraian berdasarkan tipe dokumen aktif dan field form saat ini."""
        try:
            settings = load_public_settings()
        except Exception:  # noqa: BLE001
            settings = {}

        tipe = self.tipe_dokumen_combo.currentText()
        if tipe == "Disposisi":
            return build_sekre_disposisi_uraian(
                nomor_surat=self.nomor_surat_edit.text().strip(),
                agenda_number=self.agenda_edit.text().strip(),
                tanggal_iso=self.tgl_agenda_edit.text().strip()
                or self.tgl_surat_edit.text().strip(),
                dari=self.asal_edit.text().strip(),
                kepada=penerima_text,
                perihal=self.hal_edit.text().strip(),
                settings=settings,
            )
        if tipe == "Nota Dinas":
            from modules.sekre.service import build_sekre_nota_dinas_uraian

            return build_sekre_nota_dinas_uraian(
                nomor_surat=self.nomor_surat_edit.text().strip(),
                tanggal_iso=self.tgl_surat_edit.text().strip(),
                dari=self.asal_edit.text().strip(),
                kepada=penerima_text,
                perihal=self.hal_edit.text().strip(),
            )
        return self.hal_edit.text().strip()

    def _sync_first_item_uraian(self) -> None:
        """Perbarui uraian item pertama berdasarkan tipe dokumen yang dipilih."""
        if not self._items:
            return
        uraian = self._build_current_uraian(self.penerima_edit.text().strip())
        if uraian:
            self._items[0]["uraian"] = uraian
            self._update_item_selector_label(0)
            if self._current_item == 0:
                self._loading_item = True
                try:
                    self.item_uraian_edit.setPlainText(uraian)
                finally:
                    self._loading_item = False

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _update_save_button_label(self) -> None:
        if self._bundle_id:
            self.save_btn.setText("Simpan Perubahan")
        else:
            self.save_btn.setText("Simpan ke DB lokal")

    def _set_status(self, text: str, tone: str) -> None:
        self.status_label.setText(text)
        self.status_label.setProperty("tone", tone)
        self.status_label.setVisible(bool(text))
        style = self.status_label.style()
        if style is not None:
            style.unpolish(self.status_label)
            style.polish(self.status_label)

    def _load_separator_preference(self) -> None:
        try:
            sep = str(load_public_settings().get("sekre_tsv_separator") or ";")
        except Exception:  # noqa: BLE001
            sep = ";"
        self.sep_combo.blockSignals(True)
        self.sep_combo.setCurrentText("," if sep == "," else ";")
        self.sep_combo.blockSignals(False)

    def _save_separator_preference(self, sep: str) -> None:
        try:
            save_settings({"sekre_tsv_separator": "," if sep == "," else ";"})
        except Exception:  # noqa: BLE001
            logger.warning("Gagal menyimpan preferensi separator TSV", exc_info=True)

    def _on_sync_success(self, res: Dict[str, Any]) -> None:
        kk_row = res.get("kkRow") or "-"
        dib_rows = res.get("dibRows") or []
        dib_text = ", ".join(str(x) for x in dib_rows) if dib_rows else "-"
        if res.get("already_sent"):
            msg = f"Bundle ini sudah pernah terkirim (KK baris {kk_row}, DIB baris {dib_text})."
        elif res.get("deduplicated"):
            msg = f"Sudah tertulis sebelumnya (idempotent): KK baris {kk_row}, DIB baris {dib_text}."
        else:
            msg = f"Berhasil ditulis ke Google Sheets. KK baris {kk_row}, DIB baris {dib_text}."
        self._set_status(msg, "success")
        self.bundle_saved.emit(res)

    def _on_sync_error(self, message: str) -> None:
        self._set_status(
            f"Data aman tersimpan lokal, tapi gagal kirim ke Spreadsheet: {message}",
            "danger",
        )

    def _on_sync_finished(self) -> None:
        self._syncing = False
        self.send_sheets_btn.setEnabled(True)
        self.save_btn.setEnabled(True)

    def _set_combo(self, combo: QComboBox, value: str) -> None:
        index = combo.findText(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _selected_penerima_list(self) -> List[str]:
        selected = [
            name for name in PENERIMA_OPTIONS if self._penerima_checks[name].isChecked()
        ]
        for extra in self._extra_penerima:
            if extra.lower() not in {x.lower() for x in selected}:
                selected.append(extra)
        return selected

    def _set_penerima_checks(self, raw_penerima: Any) -> None:
        parsed = parse_penerima_list(raw_penerima)
        known_lower = {name.lower() for name in PENERIMA_OPTIONS}
        selected_lower = {name.lower() for name in parsed}
        self._extra_penerima = [
            name for name in parsed if name.lower() not in known_lower
        ]

        self._updating_penerima = True
        try:
            for name, cb in self._penerima_checks.items():
                cb.setChecked(name.lower() in selected_lower)
            self.penerima_edit.setText(
                format_penerima_list(self._selected_penerima_list())
            )
        finally:
            self._updating_penerima = False

    def _on_penerima_toggled(self, _checked: bool = False) -> None:
        if self._updating_penerima:
            return
        text = format_penerima_list(self._selected_penerima_list())
        self.penerima_edit.setText(text)
        self._refresh_tujuan_suggestions()
        self._sync_disposisi_uraian_row(text)

    def _sync_disposisi_uraian_row(self, penerima_text: str) -> None:
        """Perbarui uraian seluruh baris Disposisi/Nota Dinas agar sinkron dengan penerima."""
        if not self._items:
            return
        tipe = self.tipe_dokumen_combo.currentText()
        uraian = self._build_current_uraian(penerima_text)
        if not uraian:
            return
        prefix = (
            "disposisi"
            if tipe == "Disposisi"
            else ("nota dinas" if tipe == "Nota Dinas" else "")
        )
        updated_indices = []
        for index, item in enumerate(self._items):
            current = str(item.get("uraian") or "").strip()
            if prefix and current.lower().startswith(prefix):
                item["uraian"] = uraian
                updated_indices.append(index)
                self._update_item_selector_label(index)
        if self._current_item in updated_indices:
            self._loading_item = True
            try:
                self.item_uraian_edit.setPlainText(uraian)
            finally:
                self._loading_item = False
        if not updated_indices:
            self._sync_first_item_uraian()

    def _set_form(self, bundle: Dict[str, Any]) -> None:
        self._items.clear()
        self._extra_data = dict(bundle.get("extra_data") or {})
        self._year_fields = dict(bundle.get("year_fields") or {})
        self._current_item = -1
        self._refresh_item_selector()
        self._load_current_item()
        self.agenda_edit.setText(str(bundle.get("agenda_number") or ""))
        self.no_berkas_edit.setText(str(bundle.get("no_berkas") or ""))
        self.tgl_agenda_edit.setText(str(bundle.get("tanggal_agenda") or ""))
        self.tgl_surat_edit.setText(str(bundle.get("tanggal_surat") or ""))
        self.asal_edit.setText(str(bundle.get("asal_surat") or ""))
        self.nomor_surat_edit.setText(str(bundle.get("nomor_surat") or ""))
        self.hal_edit.setText(str(bundle.get("hal") or ""))
        self.lampiran_edit.setText(str(bundle.get("lampiran") or "-"))
        self.jenis_edit.setCurrentText(str(bundle.get("jenis_surat") or ""))
        self.kode_edit.setText(str(bundle.get("kode_klasifikasi") or ""))
        self.unit_edit.setText(str(bundle.get("unit_pengolah") or "Tata Usaha"))
        self.lokasi_edit.setText(
            str(bundle.get("lokasi_simpan") or "Drive Kesekretariatan")
        )
        self.link_edit.setText(str(bundle.get("link_url") or ""))
        self._set_penerima_checks(bundle.get("penerima") or "")
        self.nomor_surat_tugas_edit.setText(str(bundle.get("nomor_surat_tugas") or ""))
        self.rak_edit.setText(str(bundle.get("rak") or ""))
        self.box_edit.setText(str(bundle.get("box") or ""))
        self.folder_edit.setText(str(bundle.get("folder") or ""))
        self.keterangan_edit.setPlainText(str(bundle.get("keterangan") or ""))
        self.digitalisasi_check.setChecked(bool(bundle.get("digitalisasi")))
        self._set_combo(self.sifat_combo, str(bundle.get("sifat") or "Biasa"))
        self._set_combo(self.kategori_combo, str(bundle.get("kategori") or "Intern"))
        self._set_combo(self.bentuk_combo, str(bundle.get("bentuk_surat") or "Pdf"))
        self._set_combo(
            self.tingkat_combo,
            str(
                bundle.get("tingkat_kk") or bundle.get("tingkat_perkembangan") or "Asli"
            ),
        )
        self._set_combo(
            self.tipe_dokumen_combo, str(bundle.get("tipe_dokumen") or "Disposisi")
        )
        self.tipe_dokumen_lainnya_edit.setText(
            str(
                bundle.get("tipe_dokumen_lainnya")
                or self._extra_data.get("tipe_dokumen_lainnya")
                or ""
            )
        )
        self.tipe_dokumen_lainnya_edit.setVisible(
            self.tipe_dokumen_combo.currentText() == "Lainnya"
        )
        saved_year = bundle.get("format_year") or bundle.get("tahun_format")
        auto_resolution = resolve_format_year(
            agenda_date=self.tgl_agenda_edit.text().strip(),
            tanggal_surat=self.tgl_surat_edit.text().strip(),
        )
        if saved_year in (None, ""):
            # Rekaman baru: ikuti Otomatis (tahun tanggal agenda).
            self._format_year_explicit = None
            self._sync_auto_format_item()
            self.format_year_combo.setCurrentIndex(0)
            format_year = auto_resolution.year
        else:
            format_year = str(saved_year)
            if format_year not in {"2026", "2027"}:
                format_year = "2026"
            # Tampilkan "Otomatis" bila format tersimpan sama dengan hasil
            # otomatis; selain itu pertahankan pilihan eksplisit (data lama).
            if int(format_year) == auto_resolution.year:
                self._format_year_explicit = None
                self._sync_auto_format_item()
                self.format_year_combo.setCurrentIndex(0)
            else:
                self._format_year_explicit = int(format_year)
                self.format_year_combo.setCurrentText(format_year)
        # Pilihan Jenis Surat/visibilitas field mengikuti format tersimpan.
        self._refresh_format_dependent_widgets()
        jenis_value = str(bundle.get("jenis_surat") or "")
        if int(format_year) == 2027 and jenis_value.strip().lower() == "disposisi":
            jenis_value = ""
        self.jenis_edit.setCurrentText(jenis_value)
        if len(self._selected_penerima_list()) and not self.tujuan_edit.currentText():
            self._refresh_tujuan_suggestions()
        for key, widget in self._year_field_widgets.items():
            value = self._year_fields.get(key, "")
            if isinstance(widget, QCheckBox):
                widget.setChecked(bool(value))
            elif isinstance(widget, QComboBox):
                widget.setCurrentText(str(value or ""))
            else:
                widget.setText(str(value or ""))
        self._refresh_tujuan_suggestions()

        for item in bundle.get("items") or []:
            self.add_item_row(item)
        self._update_item_nav()
        self._refresh_format_hint()

    def _refresh_document_preview(self) -> None:
        if not self._document_id:
            return
        load_document_into_viewer(
            self.viewer,
            self._document_id,
            on_relink=self._relink_pdf,
            on_redownload=self._redownload_pdf,
        )

    def _redownload_pdf(self) -> None:
        if not self._document_id:
            return
        from core.documents import redownload_document

        try:
            redownload_document(
                int(self._document_id),
                drive_url=self.link_edit.text().strip(),
            )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal mengunduh ulang", str(exc))
            return
        self._refresh_document_preview()

    def _relink_pdf(self, file_path: Optional[str] = None) -> None:
        if not self._document_id:
            return
        if not file_path:
            file_path, _ = QFileDialog.getOpenFileName(
                self, "Tautkan ulang file PDF", str(Path.home()), "PDF (*.pdf)"
            )
        if not file_path:
            return
        from core.documents import relink_document

        try:
            relink_document(int(self._document_id), file_path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal menautkan ulang file", str(exc))
            return
        self._refresh_document_preview()

    def _collect_payload(self) -> Dict[str, Any]:
        self._commit_item_edits()
        resolution = resolve_format_year(
            agenda_date=self.tgl_agenda_edit.text().strip(),
            tanggal_surat=self.tgl_surat_edit.text().strip(),
            explicit=self._selected_format_year(),
        )
        format_year = resolution.year
        year_fields = dict(self._year_fields)
        for key, widget in self._year_field_widgets.items():
            if isinstance(widget, QCheckBox):
                year_fields[key] = widget.isChecked()
            elif isinstance(widget, QComboBox):
                year_fields[key] = widget.currentText().strip()
            else:
                year_fields[key] = widget.text().strip()
        year_fields.update(
            {
                "nomor_surat_tugas": self.nomor_surat_tugas_edit.text().strip(),
                "digitalisasi": self.digitalisasi_check.isChecked(),
                "bentuk_surat": self.bentuk_combo.currentText(),
            }
        )
        if format_year == 2026:
            year_fields["link_digitalisasi"] = self.link_edit.text().strip()
        else:
            year_fields["link_arsip"] = self.link_edit.text().strip()
        common = {
            "agenda_number": self.agenda_edit.text().strip(),
            "no_berkas": self.no_berkas_edit.text().strip(),
            "tanggal_agenda": self.tgl_agenda_edit.text().strip(),
            "tanggal_surat": self.tgl_surat_edit.text().strip(),
            "asal_surat": self.asal_edit.text().strip(),
            "nomor_surat": self.nomor_surat_edit.text().strip(),
            "hal": self.hal_edit.text().strip(),
            "lampiran": self.lampiran_edit.text().strip() or "-",
            "jenis_surat": self.jenis_edit.currentText().strip(),
            "sifat": self.sifat_combo.currentText(),
            "kategori": self.kategori_combo.currentText(),
            "tingkat_perkembangan": self.tingkat_combo.currentText(),
            "kode_klasifikasi": self.kode_edit.text().strip(),
            "unit_pengolah": self.unit_edit.text().strip(),
            "lokasi_simpan": self.lokasi_edit.text().strip(),
            "link_url": self.link_edit.text().strip(),
            "digitalisasi": self.digitalisasi_check.isChecked(),
            "link_display": self.agenda_edit.text().strip(),
            "penerima": self.penerima_edit.text().strip(),
            "nomor_surat_tugas": self.nomor_surat_tugas_edit.text().strip(),
            "bentuk_surat": self.bentuk_combo.currentText(),
            "rak": self.rak_edit.text().strip(),
            "box": self.box_edit.text().strip(),
            "folder": self.folder_edit.text().strip(),
            "keterangan": self.keterangan_edit.toPlainText().strip(),
            "source_name": self._source_name,
            "document_id": self._document_id,
            "tipe_dokumen": self.tipe_dokumen_combo.currentText(),
            "tipe_dokumen_lainnya": self.tipe_dokumen_lainnya_edit.text().strip(),
            "format_year": format_year,
            "year_fields": year_fields,
            "extra_data": dict(self._extra_data),
        }
        if self._bundle_id:
            common["id"] = self._bundle_id
        items = [
            {
                "no_item": item.get("no_item") or index + 1,
                "uraian": str(item.get("uraian") or "").strip(),
                "tanggal_surat": str(
                    item.get("tanggal_surat") or common["tanggal_surat"]
                ).strip(),
                "jumlah": item.get("jumlah") or 1,
                "tingkat": common["tingkat_perkembangan"],
                "extra_data": dict(item.get("extra_data") or {}),
            }
            for index, item in enumerate(self._items)
        ]
        if not items:
            items = [
                {
                    "no_item": 1,
                    "uraian": common["hal"],
                    "tanggal_surat": common["tanggal_surat"],
                    "jumlah": 1,
                    "tingkat": common["tingkat_perkembangan"],
                }
            ]
        return {"common": common, "items": items}
