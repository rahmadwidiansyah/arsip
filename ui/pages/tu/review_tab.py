"""Tab Review TU: pratinjau PDF + editor item/berkas, lalu simpan ke DIB."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QCompleter,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from modules.tu import service as tu_service
from core.engine import drive_fetcher
from core.engine.archive_agent import build_uraian_informasi
from core.engine.config import load_settings
from core.engine.dib_export import build_rows
from core.field_rules import describe_problem_count, validate_tu_payload
from ui.document_preview import load_document_into_viewer
from ui.field_validation import FieldErrorManager
from ui.theme import score_band_label, score_tone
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


def _problem_summary(problems: Dict[str, str]) -> str:
    """Gabungan pesan unik masalah field wajib (urutan stabil)."""
    messages: List[str] = []
    for message in problems.values():
        if message not in messages:
            messages.append(message)
    return " ".join(messages)


def describe_item_problem_counts(problems: Dict[str, str]) -> Dict[int, int]:
    """Jumlah masalah per indeks item dari kunci ``item:<index>:<field>``."""
    counts: Dict[int, int] = {}
    for key in problems:
        if not key.startswith("item:"):
            continue
        parts = key.split(":")
        if len(parts) < 2:
            continue
        try:
            index = int(parts[1])
        except ValueError:
            continue
        counts[index] = counts.get(index, 0) + 1
    return counts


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
        self._preview_requested = False
        self._updating = False
        self._item_problems: Dict[int, int] = {}
        self._build_ui()
        self._field_errors = FieldErrorManager(
            {
                "kode_klasifikasi": self.kode_edit,
                "nomor_surat": self.nomor_edit,
                "tanggal_surat": self.tanggal_edit,
                "asal_surat": self.dari_edit,
                "tujuan_surat": self.kepada_edit,
                "perihal": self.perihal_edit,
                "jenis_surat": self.jenis_combo,
                "uraian_informasi": self.uraian_edit,
            },
            self,
        )
        self._item_errors = FieldErrorManager(
            {
                "nomor_surat": self.nomor_edit,
                "tanggal_surat": self.tanggal_edit,
                "asal_surat": self.dari_edit,
                "tujuan_surat": self.kepada_edit,
                "perihal": self.perihal_edit,
                "jenis_surat": self.jenis_combo,
                "uraian_informasi": self.uraian_edit,
            },
            self,
        )

    # ------------------------------------------------------------------
    # Konstruksi UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.job_info_label = QLabel("Pilih tugas berstatus review di tab Tugas")
        self.job_info_label.setProperty("helper", True)
        self.job_info_label.setWordWrap(True)
        layout.addWidget(self.job_info_label)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(6)
        self.viewer = PdfViewerWidget()
        self.viewer.setMinimumWidth(360)
        self.splitter.addWidget(self.viewer)
        form_scroll = self._build_form_scroll()
        form_scroll.setMinimumWidth(380)
        self.splitter.addWidget(form_scroll)
        # Seimbang & nyaman untuk perbandingan PDF vs form di layar 1366x768.
        self.splitter.setStretchFactor(0, 11)
        self.splitter.setStretchFactor(1, 10)
        self.splitter.setSizes([600, 540])
        layout.addWidget(self.splitter, 1)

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
        layout.setContentsMargins(8, 4, 8, 8)
        layout.setSpacing(8)

        verification_card = QFrame()
        verification_card.setProperty("card", True)
        verification_layout = QVBoxLayout(verification_card)
        verification_layout.setContentsMargins(12, 8, 12, 8)
        verification_layout.setSpacing(8)
        verification_header = QHBoxLayout()
        verification_header.setSpacing(8)
        verification_title = QLabel("Verifikasi AI")
        verification_title.setProperty("sectionTitle", True)
        self.confidence_badge = QLabel("Belum tersedia")
        self.confidence_badge.setObjectName("statusPill")
        self.confidence_badge.setProperty("tone", "neutral")
        verification_header.addWidget(verification_title)
        verification_header.addStretch(1)
        verification_header.addWidget(self.confidence_badge)
        verification_layout.addLayout(verification_header)

        score_row = QHBoxLayout()
        score_row.setSpacing(12)
        self.confidence_value_label = QLabel("—")
        self.confidence_value_label.setProperty("scoreValue", True)
        self.confidence_value_label.setProperty("tone", "neutral")
        self.confidence_value_label.setToolTip("Skor keyakinan gabungan AI dan OCR")
        self.confidence_bar = QProgressBar()
        self.confidence_bar.setRange(0, 100)
        self.confidence_bar.setValue(0)
        self.confidence_bar.setTextVisible(False)
        self.confidence_bar.setFixedHeight(8)
        self.confidence_bar.setProperty("scoreBar", True)
        self.confidence_bar.setProperty("tone", "neutral")
        score_row.addWidget(self.confidence_value_label)
        score_row.addWidget(self.confidence_bar, 1)
        verification_layout.addLayout(score_row)

        self.confidence_label = QLabel("Keyakinan belum tersedia")
        self.confidence_label.setProperty("helper", True)
        self.confidence_label.setWordWrap(True)
        verification_layout.addWidget(self.confidence_label)
        self.raw_ocr_toggle = QCheckBox("Lihat teks OCR mentah")
        self.raw_ocr_toggle.setVisible(False)
        self.raw_ocr_edit = QPlainTextEdit()
        self.raw_ocr_edit.setReadOnly(True)
        self.raw_ocr_edit.setMaximumHeight(150)
        self.raw_ocr_edit.setVisible(False)
        self.raw_ocr_toggle.toggled.connect(self.raw_ocr_edit.setVisible)
        verification_layout.addWidget(self.raw_ocr_toggle)
        verification_layout.addWidget(self.raw_ocr_edit)
        layout.addWidget(verification_card)

        berkas_card = QFrame()
        berkas_card.setProperty("card", True)
        berkas_layout = QVBoxLayout(berkas_card)
        berkas_layout.setContentsMargins(12, 8, 12, 8)
        berkas_layout.setSpacing(8)
        berkas_title = QLabel("Identitas Berkas & Lokasi Simpan")
        berkas_title.setProperty("sectionTitle", True)
        berkas_layout.addWidget(berkas_title)

        # --- Berkas ---
        berkas = QGridLayout()
        berkas.setHorizontalSpacing(10)
        berkas.setVerticalSpacing(6)
        berkas.setColumnStretch(0, 1)
        berkas.setColumnStretch(1, 1)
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
        self.drive_url_edit = QLineEdit()
        self.drive_url_edit.setReadOnly(True)
        self.drive_url_edit.setPlaceholderText("Tautan PDF sumber")
        self.save_index2_check = QCheckBox("Simpan indeks 2 baru ke master")

        def add_field(
            row: int, col: int, label_text: str, widget: QWidget, span: int = 1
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
            berkas.addWidget(field, row, col, 1, span)

        add_field(0, 0, "No. berkas", self.no_berkas_edit)
        add_field(0, 1, "Kode klasifikasi", self.kode_edit)
        add_field(1, 0, "Indeks 2", self.indeks2_edit)
        add_field(1, 1, "Indeks 1 (saran)", self.indeks1_edit)
        add_field(2, 0, "Unit pengolah", self.unit_combo)
        add_field(2, 1, "Tingkat perkembangan", self.dev_combo)
        add_field(3, 0, "Lokasi simpan", self.location_edit)
        add_field(3, 1, "No. rak", self.rack_edit)
        add_field(4, 0, "No. box", self.no_box_edit)
        add_field(4, 1, "No. folder", self.no_folder_edit)
        add_field(5, 0, "Tautan Drive PDF", self.drive_url_edit, 2)
        berkas_layout.addLayout(berkas)
        layout.addWidget(berkas_card)

        self.suggested_codes_row = QWidget()
        sc_layout = QHBoxLayout(self.suggested_codes_row)
        sc_layout.setContentsMargins(0, 0, 0, 0)
        sc_layout.setSpacing(8)
        sc_label = QLabel("Saran kode:")
        sc_label.setProperty("fieldLabel", True)
        sc_layout.addWidget(sc_label)
        self._suggested_chips_layout = QHBoxLayout()
        self._suggested_chips_layout.setSpacing(8)
        sc_layout.addLayout(self._suggested_chips_layout)
        sc_layout.addStretch(1)
        self.suggested_codes_row.setVisible(False)
        berkas_layout.addWidget(self.suggested_codes_row)
        self._suggested_chip_buttons: List[QPushButton] = []

        berkas_layout.addWidget(self.save_index2_check)

        item_card = QFrame()
        item_card.setProperty("card", True)
        item_layout = QVBoxLayout(item_card)
        item_layout.setContentsMargins(12, 8, 12, 8)
        item_layout.setSpacing(8)

        # --- Item ---
        # Baris atas: navigasi item kiri, Tambah & Hapus di kanan.
        item_header = QHBoxLayout()
        item_header.setSpacing(8)
        self.prev_item_btn = QPushButton("‹")
        self.prev_item_btn.setProperty("role", "secondary")
        self.prev_item_btn.setFixedSize(30, 28)
        self.prev_item_btn.setToolTip("Item sebelumnya (Alt+Kiri)")
        self.next_item_btn = QPushButton("›")
        self.next_item_btn.setProperty("role", "secondary")
        self.next_item_btn.setFixedSize(30, 28)
        self.next_item_btn.setToolTip("Item berikutnya (Alt+Kanan)")
        self.prev_item_btn.clicked.connect(self._prev_item)
        self.next_item_btn.clicked.connect(self._next_item)
        self.item_selector = QComboBox()
        self.item_selector.setMinimumWidth(140)
        self.item_selector.currentIndexChanged.connect(self._on_item_selector_changed)
        self.add_item_btn = QPushButton("Tambah item")
        self.add_item_btn.setProperty("role", "success")
        self.add_item_btn.clicked.connect(self.add_item)
        self.remove_item_btn = QPushButton("Hapus")
        self.remove_item_btn.setProperty("role", "danger")
        self.remove_item_btn.clicked.connect(self.remove_item)
        item_header.addWidget(self.prev_item_btn)
        item_header.addWidget(self.item_selector, 1)
        item_header.addWidget(self.next_item_btn)
        item_header.addStretch(1)
        item_header.addWidget(self.add_item_btn)
        item_header.addWidget(self.remove_item_btn)
        item_layout.addLayout(item_header)

        self.merge_item_btn = QPushButton("Gabung")
        self.merge_item_btn.setProperty("role", "secondary")
        self.merge_item_btn.setToolTip("Gabung ke item sebelumnya")
        self.split_item_btn = QPushButton("Pisah Halaman")
        self.split_item_btn.setProperty("role", "secondary")
        self.rebuild_uraian_btn = QPushButton("Susun Ulang Uraian")
        self.rebuild_uraian_btn.setProperty("role", "secondary")
        self.rebuild_uraian_btn.clicked.connect(self.rebuild_uraian)
        item_actions = QHBoxLayout()
        item_actions.setSpacing(8)
        item_actions.addWidget(self.merge_item_btn)
        item_actions.addWidget(self.split_item_btn)
        item_actions.addWidget(self.rebuild_uraian_btn)
        item_actions.addStretch(1)
        item_layout.addLayout(item_actions)
        self.merge_item_btn.clicked.connect(self.merge_item)
        self.split_item_btn.clicked.connect(self.split_item)

        form = QGridLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        form.setColumnStretch(0, 1)
        form.setColumnStretch(1, 1)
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
        self.uraian_edit.setPlainText("")
        self.uraian_edit.setFixedHeight(88)

        def form_field(
            row: int, col: int, label_text: str, widget: QWidget, span: int = 1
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
            form.addWidget(field, row, col, 1, span)

        form_field(0, 0, "Jenis dokumen", self.jenis_combo)
        form_field(0, 1, "Nama jenis", self.nama_jenis_edit)
        form_field(1, 0, "Nomor dokumen", self.nomor_edit)
        form_field(1, 1, "Tanggal ISO", self.tanggal_edit)
        form_field(2, 0, "Hal mulai", self.page_start_spin)
        form_field(2, 1, "Hal akhir", self.page_end_spin)
        form_field(3, 0, "Jumlah", self.jumlah_spin)
        form_field(3, 1, "Dari", self.dari_edit)
        form_field(4, 0, "Kepada", self.kepada_edit, 2)
        form_field(5, 0, "Perihal", self.perihal_edit, 2)
        form_field(6, 0, "Uraian", self.uraian_edit, 2)
        form.setColumnStretch(2, 1)
        item_layout.addLayout(form)
        layout.addWidget(item_card)

        for edit in (
            self.nomor_edit,
            self.tanggal_edit,
            self.dari_edit,
            self.kepada_edit,
            self.perihal_edit,
            self.nama_jenis_edit,
        ):
            edit.textChanged.connect(self._on_detail_changed)
        self.uraian_edit.textChanged.connect(self._on_uraian_changed)
        self.jenis_combo.editTextChanged.connect(self._on_detail_changed)

        self.preview_box = QPlainTextEdit()
        self.preview_box.setReadOnly(True)
        self.preview_box.setProperty("mono", True)
        self.preview_box.setPlaceholderText("Pratinjau baris DIB tampil di sini")
        self.preview_box.setFixedHeight(104)
        self.preview_box.setVisible(False)
        layout.addWidget(self.preview_box)

        self.post_save_tsv_edit = QPlainTextEdit()
        self.post_save_tsv_edit.setReadOnly(True)
        self.post_save_tsv_edit.setProperty("mono", True)
        self.post_save_tsv_edit.setPlaceholderText("TSV hasil simpan tampil di sini")
        self.post_save_tsv_edit.setFixedHeight(104)
        self.post_save_tsv_edit.setVisible(False)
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

    @staticmethod
    def _make_field_label(text: str) -> QLabel:
        label = QLabel(text)
        label.setProperty("fieldLabel", True)
        return label

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        style = widget.style()
        if style is not None:
            style.unpolish(widget)
            style.polish(widget)
        widget.update()

    def _set_confidence_display(
        self,
        confidence: Any,
        ocr_quality: Any,
        flags: List[Any],
        threshold: float = 0.85,
    ) -> None:
        tone = score_tone(confidence, threshold)
        value_text = "—"
        detail_parts: List[str] = []
        if confidence is not None:
            try:
                score = max(0.0, min(1.0, float(confidence)))
                value_text = f"{score:.0%}"
                detail_parts.append(f"Keyakinan AI {score:.0%}")
                self.confidence_bar.setValue(int(round(score * 100)))
            except (TypeError, ValueError):
                self.confidence_bar.setValue(0)
        else:
            detail_parts.append("Keyakinan AI belum tersedia")
            self.confidence_bar.setValue(0)
        if ocr_quality is not None:
            try:
                detail_parts.append(f"Kualitas OCR {float(ocr_quality):.0%}")
            except (TypeError, ValueError):
                pass

        self.confidence_value_label.setText(value_text)
        self.confidence_value_label.setProperty("tone", tone)
        self._repolish(self.confidence_value_label)

        self.confidence_badge.setText(score_band_label(confidence, threshold))
        self.confidence_badge.setProperty("tone", tone)
        self._repolish(self.confidence_badge)

        self.confidence_bar.setProperty("tone", tone)
        self._repolish(self.confidence_bar)

        text = "  •  ".join(detail_parts)
        if flags:
            text += f"\nPerlu cek: {', '.join(map(str, flags))}"
        self.confidence_label.setText(text)

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def load_job(self, job_id: str, preview: bool = False) -> None:
        """Muat job ke form review; ``preview`` mengunci input (read-only)."""
        job = tu_service.get_job(job_id)
        self._job = dict(job)
        self._job_id = str(job.get("id") or job_id)

        result = self._job.get("result") or {}
        ocr_meta = self._job.get("ocr_meta") or {}
        review_payload = self._job.get("review_payload") or {}
        source = (
            review_payload
            if isinstance(review_payload, dict) and review_payload.get("items")
            else result
        )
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
            str(
                source.get("lokasi_simpan")
                or settings.get("default_location", "Ruang Subbag TU")
            )
        )
        self.rack_edit.setText(
            str(source.get("no_rak") or settings.get("default_rack", "1"))
        )
        dev = str(
            source.get("tingkat_perkembangan")
            or settings.get("default_development", "Copy")
        )
        idx = self.dev_combo.findText(dev)
        self.dev_combo.setCurrentIndex(idx if idx >= 0 else 0)

        self._refresh_master_widgets(settings.get("default_unit", "Kasubbag TU"))
        suggested = source.get("suggested_codes")
        if not suggested and isinstance(result, dict):
            suggested = result.get("suggested_codes")
        self._populate_suggested_codes(list(suggested or []))

        self._rebuild_item_selector()
        self._populate_item_widgets()

        file_id = str(self._job.get("file_id") or "")
        self.drive_url_edit.setText(str(self._job.get("drive_url") or ""))
        document_id = self._job.get("document_id")
        if document_id:
            load_document_into_viewer(
                self.viewer,
                document_id,
                on_relink=self._relink_pdf,
                on_redownload=self._redownload_pdf,
            )
        else:
            on_redownload = (
                self._redownload_pdf
                if self._job.get("drive_url", "").startswith("http") and file_id
                else None
            )
            pdf_path = drive_fetcher.CACHE_DIR / f"{file_id}.pdf" if file_id else None
            self.viewer.load_pdf(
                pdf_path,
                missing_hint="PDF cache tidak ditemukan.",
                on_redownload=on_redownload,
            )

        name = self._job.get("label") or self._job.get("name") or self._job_id
        task_label = str(self._job.get("task_label") or "")
        if task_label and task_label != name:
            # Nama tugas tetap; nama berkas asli ditampilkan terpisah.
            name = f"{name} • berkas: {task_label}"
        flags = (result.get("review_flags") or []) if isinstance(result, dict) else []
        confidence = (
            result.get("confidence_score") if isinstance(result, dict) else None
        )
        ocr_quality = (
            ocr_meta.get("ocr_quality_score") if isinstance(ocr_meta, dict) else None
        )
        threshold = float(settings.get("confidence_threshold", 0.85) or 0.85)
        self._set_confidence_display(confidence, ocr_quality, flags, threshold)
        raw_text = (
            str(ocr_meta.get("full_text") or "") if isinstance(ocr_meta, dict) else ""
        )
        self.raw_ocr_edit.setPlainText(raw_text)
        self.raw_ocr_toggle.setChecked(False)
        self.raw_ocr_toggle.setVisible(bool(raw_text))
        flag_text = f" | Flag: {', '.join(map(str, flags))}" if flags else ""
        self.job_info_label.setText(f"{name} • {len(self._items)} item{flag_text}")

        self.set_preview_mode(self._preview)
        self.post_save_tsv_edit.clear()
        self.post_save_tsv_edit.setVisible(False)
        self.preview_box.clear()
        self.preview_box.setVisible(False)
        self._preview_requested = False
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
        for chip in self._suggested_chip_buttons:
            chip.setEnabled(enabled)
        self.save_btn.setEnabled(enabled and bool(self._items))

    def _populate_suggested_codes(self, codes: List[Any]) -> None:
        while self._suggested_chips_layout.count():
            item = self._suggested_chips_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._suggested_chip_buttons = []

        parsed: List[tuple[str, str]] = []
        for entry in codes[:5]:
            if isinstance(entry, dict):
                code = str(entry.get("code") or "").strip()
                tip = str(entry.get("uraian") or entry.get("fungsi") or "").strip()
            else:
                code = str(entry or "").strip()
                tip = ""
            if code:
                parsed.append((code, tip))

        for code, tip in parsed:
            btn = QPushButton(code)
            btn.setProperty("role", "secondary")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if tip:
                btn.setToolTip(tip)
            btn.setEnabled(not self._preview)
            btn.clicked.connect(
                lambda _checked=False, c=code: self._apply_suggested_code(c)
            )
            self._suggested_chips_layout.addWidget(btn)
            self._suggested_chip_buttons.append(btn)
        self.suggested_codes_row.setVisible(bool(parsed))

    def _apply_suggested_code(self, code: str) -> None:
        if self._preview:
            return
        self.kode_edit.setText(code)
        self._refresh_preview()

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
        self.item_selector.blockSignals(True)
        try:
            self.item_selector.setCurrentIndex(index)
        finally:
            self.item_selector.blockSignals(False)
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
        self._update_item_selector_label()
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
        self._rebuild_item_selector()
        self.select_item(len(self._items) - 1)

    def remove_item(self) -> None:
        if len(self._items) <= 1:
            return
        del self._items[self._current]
        self._current = max(0, min(self._current, len(self._items) - 1))
        self._manual_uraian = False
        self._rebuild_item_selector()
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
        self._rebuild_item_selector()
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
        self._rebuild_item_selector()
        self.select_item(self._current)
        return True

    def preview_tsv(self) -> str:
        """Bangun pratinjau TSV baris DIB dari payload form saat ini."""
        self._preview_requested = True
        self.preview_box.setVisible(True)
        payload = self._collect_payload()
        problems = validate_tu_payload(payload)
        if problems:
            self._show_validation_problems(problems)
            return ""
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
        problems = validate_tu_payload(self._collect_payload())
        if problems:
            self._show_validation_problems(problems)
            return
        self._clear_validation()
        payload = self._collect_payload()
        try:
            tu_service.save_job(self._job_id, payload)
        except Exception as exc:  # noqa: BLE001
            self.preview_box.setVisible(True)
            self.preview_box.setPlainText(f"Gagal menyimpan: {exc}")
            return
        _rows, tsv, _entry = build_rows(payload)
        self.post_save_tsv_edit.setPlainText(tsv)
        self.post_save_tsv_edit.setVisible(True)
        self.saved.emit(self._job_id)

    # ------------------------------------------------------------------
    # Validasi field wajib
    # ------------------------------------------------------------------
    def validation_problems(self) -> Dict[str, str]:
        """Peta field wajib yang belum diisi (header + item aktif)."""
        return validate_tu_payload(self._collect_payload())

    def _show_validation_problems(self, problems: Dict[str, str]) -> None:
        """Tandai field bermasalah, lompat ke item pertama bermasalah."""
        self._item_problems = describe_item_problem_counts(problems)
        item_keys = [key for key in problems if key.startswith("item:")]
        header_problems = {
            key: message for key, message in problems.items() if ":" not in key
        }
        if item_keys:
            try:
                index = int(item_keys[0].split(":")[1])
            except (ValueError, IndexError):
                index = 0
            if 0 <= index < len(self._items):
                self.select_item(index)
        self._field_errors.show_problems(header_problems)
        item_errors: Dict[str, str] = {}
        for key, message in problems.items():
            if not key.startswith(f"item:{self._current}:"):
                continue
            item_errors[key.split(":", 2)[2]] = message
        self._item_errors.show_problems(item_errors)
        summary = describe_problem_count(problems)
        self.preview_box.setVisible(True)
        self.preview_box.setPlainText(
            "Perlu diperbaiki: " + summary + ". " + _problem_summary(problems)
            if summary
            else ""
        )
        self._update_item_selector_label()

    def _clear_validation(self) -> None:
        self._item_problems = {}
        self._rebuild_item_selector()
        self._field_errors.clear()
        self._item_errors.clear()

    def _confirm_incomplete_copy(self, problems: Dict[str, str]) -> bool:
        """Konfirmasi sebelum menyalin TSV saat data belum lengkap."""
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
            "no_rak": self.rack_edit.text().strip()
            or str(settings.get("default_rack", "1")),
            "no_box": self.no_box_edit.text().strip(),
            "no_folder": self.no_folder_edit.text().strip(),
            "drive_url": self._job.get("drive_url", ""),
            "document_id": self._job.get("document_id"),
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
        self._update_item_selector_label()
        self._populate_item_widgets()
        self._refresh_preview()

    def _on_uraian_changed(self, _text: str = "") -> None:
        if self._updating or not self._items:
            return
        self._manual_uraian = True
        self._sync_widgets_to_model()
        self._refresh_preview()

    def _on_item_selector_changed(self, row: int) -> None:
        if self._updating or row < 0 or row == self._current:
            return
        self.select_item(row)

    def _rebuild_item_selector(self) -> None:
        self.item_selector.blockSignals(True)
        try:
            self.item_selector.clear()
            for index, item in enumerate(self._items):
                label = self._format_item_selector_label(index, item)
                self.item_selector.addItem(label)
                self.item_selector.setItemData(
                    index, label, Qt.ItemDataRole.ToolTipRole
                )
            count = len(self._items)
            if count:
                self.item_selector.setCurrentIndex(min(self._current, count - 1))
        finally:
            self.item_selector.blockSignals(False)
        self.prev_item_btn.setEnabled(self._current > 0)
        self.next_item_btn.setEnabled(self._current < len(self._items) - 1)
        self.remove_item_btn.setEnabled(len(self._items) > 1)

    def _format_item_selector_label(self, index: int, item: Dict[str, Any]) -> str:
        name = " ".join(
            str(item.get("perihal") or item.get("nama_jenis_surat") or "").split()
        )
        if not name:
            name = str(item.get("jenis_dokumen") or "Dokumen").replace("_", " ").title()
        count = getattr(self, "_item_problems", {}).get(index, 0)
        badge = f"  ⚠ {count}" if count else ""
        return f"{index + 1}. {name}{badge}"

    def _update_item_selector_label(self) -> None:
        if 0 <= self._current < len(self._items):
            label = self._format_item_selector_label(
                self._current, self._items[self._current]
            )
            self.item_selector.setItemText(self._current, label)
            self.item_selector.setItemData(
                self._current, label, Qt.ItemDataRole.ToolTipRole
            )

    def _refresh_preview(self) -> None:
        if not self._preview_requested:
            return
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
        document_id = self._job.get("document_id")
        if document_id:
            from core.documents import redownload_document

            try:
                redownload_document(
                    int(document_id), drive_url=str(self._job.get("drive_url") or "")
                )
            except Exception as exc:  # noqa: BLE001
                QMessageBox.warning(self, "Gagal mengunduh ulang", str(exc))
                return
            self.load_job(self._job_id, preview=self._preview)
            return
        from core.engine.drive_fetcher import download_pdf_from_drive

        try:
            download_pdf_from_drive(str(self._job.get("drive_url") or ""))
        except Exception:  # noqa: BLE001
            return
        self.load_job(self._job_id, preview=self._preview)

    def _relink_pdf(self, file_path: Optional[str] = None) -> None:
        document_id = self._job.get("document_id")
        if not document_id:
            return
        if not file_path:
            file_path, _ = QFileDialog.getOpenFileName(
                self, "Tautkan ulang file PDF", str(Path.home()), "PDF (*.pdf)"
            )
        if not file_path:
            return
        from core.documents import relink_document

        try:
            relink_document(int(document_id), file_path)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal menautkan ulang file", str(exc))
            return
        self.load_job(self._job_id, preview=self._preview)
