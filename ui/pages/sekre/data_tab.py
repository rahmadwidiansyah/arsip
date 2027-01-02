"""Tab Data Sekre: dua sub-tab KK dan DIB — bundle tersimpan lokal, ekspor TSV, kirim Sheets."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.settings import load_public_settings, save_settings
from modules.sekre.kk_formats import (
    MANUAL_FIELD_CHOICES,
    MANUAL_FIELD_LABELS,
    get_kk_format,
)
from modules.sekre.service import service as sekre_service
from ui.async_utils import submit_task
from ui.widgets.flow_layout import FlowLayout
from ui.widgets.row_hover import install_table_row_hover
from ui.theme import ROW_HEIGHT

logger = logging.getLogger("ocr-arsip.ui.sekre.data")

LOCAL_STATUS = "Belum terkirim (lokal)"

# Kunci kolom bersama dari SekreBundle.to_dict() yang masuk payload "common".
COMMON_KEYS = [
    "agenda_number",
    "no_berkas",
    "kode_klasifikasi",
    "tanggal_agenda",
    "tanggal_surat",
    "asal_surat",
    "nomor_surat",
    "hal",
    "lampiran",
    "jenis_surat",
    "sifat",
    "kategori",
    "nomor_surat_tugas",
    "digitalisasi",
    "link_display",
    "link_url",
    "bentuk_surat",
    "unit_pengolah",
    "lokasi_simpan",
    "rak",
    "box",
    "folder",
    "keterangan",
    "source_name",
    "penerima",
    "tipe_dokumen",
    "format_year",
    "year_fields",
    "extra_data",
]


def _json_object(value: Any) -> Dict[str, Any]:
    import json

    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _format_sync_status(row: Dict[str, Any]) -> tuple[str, str]:
    status = str(row.get("sync_status") or "local")
    if status == "sent":
        kk_row = row.get("kk_row")
        tip = f"Terkirim ke KK baris {kk_row or '-'}, DIB baris {row.get('dib_rows') or '-'}"
        return f"Terkirim (KK r{kk_row or '-'})", tip
    if status == "failed":
        err = str(row.get("sync_error") or "Gagal mengirim")
        return "Gagal kirim", err
    return LOCAL_STATUS, "Belum dikirim ke Google Sheets"


class ManualFieldsDialog(QDialog):
    """Editor field manual opsional KK (Tujuan/Status/Metode dan field bersama).

    Field ini tidak pernah diisi AI; pengguna mengisinya belakangan dari tab Data.
    """

    def __init__(
        self, bundle: Dict[str, Any], parent: Optional[QWidget] = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(
            f"Field manual KK {get_kk_format(bundle.get('format_year')).year} "
            f"— agenda {bundle.get('agenda_number')}"
        )
        self._year = get_kk_format(bundle.get("format_year")).year
        fields = _json_object(bundle.get("year_fields"))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(8)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)

        def add_combo(row: int, col: int, key: str) -> QComboBox:
            label = QLabel(MANUAL_FIELD_LABELS.get(key, key.title()))
            label.setProperty("fieldLabel", True)
            combo = QComboBox()
            combo.addItems([""] + list(MANUAL_FIELD_CHOICES.get(key, ())))
            combo.setCurrentText(str(fields.get(key) or ""))
            layout_box = QVBoxLayout()
            layout_box.setSpacing(4)
            layout_box.addWidget(label)
            layout_box.addWidget(combo)
            grid.addLayout(layout_box, row, col * 2, 1, 2)
            self._widgets[key] = combo
            return combo

        def add_line(row: int, col: int, key: str) -> QLineEdit:
            label = QLabel(MANUAL_FIELD_LABELS.get(key, key.title()))
            label.setProperty("fieldLabel", True)
            edit = QLineEdit(str(fields.get(key) or ""))
            layout_box = QVBoxLayout()
            layout_box.setSpacing(4)
            layout_box.addWidget(label)
            layout_box.addWidget(edit)
            grid.addLayout(layout_box, row, col * 2, 1, 2)
            self._widgets[key] = edit
            return edit

        self._widgets: Dict[str, Any] = {}
        if self._year == 2027:
            add_combo(0, 0, "tujuan")
            add_combo(0, 1, "status")
            add_combo(1, 0, "metode")
            add_line(1, 1, "tamu")
        else:
            add_line(0, 0, "tamu")
        add_line(2, 0, "tanggal_pelaksanaan")
        add_line(2, 1, "waktu")
        add_line(3, 0, "tempat")
        if self._year == 2026:
            add_line(3, 1, "link_arsip")
        layout.addLayout(grid)

        hint = QLabel(
            "Field manual tidak diisi otomatis oleh AI. Kosongkan bila belum ada; "
            "nilai disimpan ke kolom sesuai format KK."
        )
        hint.setProperty("helper", True)
        hint.setWordWrap(True)
        layout.addWidget(hint)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Batal")
        cancel.setProperty("role", "secondary")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Simpan")
        save.setProperty("role", "primary")
        save.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        layout.addLayout(buttons)

    def year_fields(self) -> Dict[str, Any]:
        values: Dict[str, Any] = {}
        for key, widget in self._widgets.items():
            if isinstance(widget, QComboBox):
                values[key] = widget.currentText().strip()
            else:
                values[key] = widget.text().strip()
        return values


# ---------------------------------------------------------------------------
# Sub-view KK: daftar ringkas agenda / surat masuk
# ---------------------------------------------------------------------------


class _KkSubView(QWidget):
    """Tabel KK — satu baris per bundle."""

    load_requested = Signal(dict)  # emit bundle dict
    delete_requested = Signal(int)  # emit bundle id
    copy_tsv_requested = Signal(int, str)  # emit (bundle_id, separator)
    edit_manual_requested = Signal(int)  # emit bundle id untuk field manual

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._rows: List[Dict[str, Any]] = []
        self._selected_id: Optional[int] = None
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self._table = QTableWidget(0, 8)
        self._table.setHorizontalHeaderLabels(
            [
                "Agenda",
                "Format",
                "No. berkas",
                "Tanggal surat",
                "Nomor surat",
                "Asal surat",
                "Hal / Perihal",
                "Status",
            ]
        )
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setAlternatingRowColors(True)
        install_table_row_hover(self._table)
        self._table.setShowGrid(False)
        self._table.setWordWrap(False)
        self._table.setTextElideMode(Qt.TextElideMode.ElideRight)
        hh = self._table.horizontalHeader()
        hh.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        for i in (0, 1, 2, 3, 4, 5, 7):
            hh.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        self._table.itemSelectionChanged.connect(self._on_selection_changed)
        layout.addWidget(self._table, 1)

        actions = FlowLayout(margin=0, hspacing=8, vspacing=8)

        self.load_btn = QPushButton("Buka di Review")
        self.load_btn.setProperty("role", "primary")
        self.load_btn.setEnabled(False)
        self.load_btn.clicked.connect(self._emit_load)
        actions.addWidget(self.load_btn)

        self.copy_btn = QPushButton("Salin TSV KK")
        self.copy_btn.setProperty("role", "secondary")
        self.copy_btn.setEnabled(False)
        self.copy_btn.clicked.connect(lambda: self._emit_copy_tsv("kk"))
        actions.addWidget(self.copy_btn)

        self.edit_manual_btn = QPushButton("Field manual…")
        self.edit_manual_btn.setProperty("role", "secondary")
        self.edit_manual_btn.setEnabled(False)
        self.edit_manual_btn.setToolTip(
            "Isi field opsional (Tujuan/Status/Metode/Tamu/Waktu/Tempat) belakangan."
        )
        self.edit_manual_btn.clicked.connect(self._emit_edit_manual)
        actions.addWidget(self.edit_manual_btn)

        self.delete_btn = QPushButton("Hapus")
        self.delete_btn.setProperty("role", "danger")
        self.delete_btn.setEnabled(False)
        self.delete_btn.clicked.connect(self._emit_delete)
        actions.addWidget(self.delete_btn)

        actions_host = QWidget()
        actions_host.setLayout(actions)
        layout.addWidget(actions_host)

        self.status_label = QLabel("Belum ada data")
        self.status_label.setProperty("helper", True)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

    # ------------------------------------------------------------------
    def populate(self, rows: List[Dict[str, Any]]) -> None:
        self._rows = rows
        self._selected_id = None
        self._table.setRowCount(0)
        for row in rows:
            r = self._table.rowCount()
            self._table.insertRow(r)
            status_text, status_tip = _format_sync_status(row)
            format_year = str(get_kk_format(row.get("format_year")).year)
            vals = [
                str(row.get("agenda_number", "")),
                format_year,
                str(row.get("no_berkas", "")),
                str(row.get("tanggal_surat", "")),
                str(row.get("nomor_surat", "")),
                str(row.get("asal_surat", "")),
                str(row.get("hal", "")),
                status_text,
            ]
            for c, v in enumerate(vals):
                item = QTableWidgetItem(v)
                if c == 7:
                    item.setToolTip(status_tip)
                self._table.setItem(r, c, item)
        n = len(rows)
        self.status_label.setText(
            f"{n} data KK tersimpan lokal." if n else "Belum ada data KK tersimpan."
        )
        self._update_buttons()

    def selected_id(self) -> Optional[int]:
        model = self._table.selectionModel()
        rows = model.selectedRows() if model else []
        if rows:
            idx = rows[0].row()
            if 0 <= idx < len(self._rows):
                return self._rows[idx].get("id")
        return None

    # ------------------------------------------------------------------
    def _on_selection_changed(self) -> None:
        self._selected_id = self.selected_id()
        self._update_buttons()
        self._update_copy_label()

    def _update_copy_label(self) -> None:
        """Label tombol salin menyebut format tahun record terpilih."""
        row = next(
            (item for item in self._rows if item.get("id") == self._selected_id), None
        )
        if row is None:
            self.copy_btn.setText("Salin TSV KK")
            return
        year = get_kk_format(row.get("format_year")).year
        self.copy_btn.setText(f"Salin TSV KK ({year})")

    def _update_buttons(self) -> None:
        has = self._selected_id is not None
        self.load_btn.setEnabled(has)
        self.copy_btn.setEnabled(has)
        self.edit_manual_btn.setEnabled(has)
        self.delete_btn.setEnabled(has)

    def _emit_load(self) -> None:
        bid = self.selected_id()
        if bid is not None:
            self.load_requested.emit({"id": bid})

    def _emit_copy_tsv(self, kind: str) -> None:
        bid = self.selected_id()
        if bid is not None:
            self.copy_tsv_requested.emit(bid, kind)

    def _emit_edit_manual(self) -> None:
        bid = self.selected_id()
        if bid is not None:
            self.edit_manual_requested.emit(bid)

    def _emit_delete(self) -> None:
        bid = self.selected_id()
        if bid is not None:
            self.delete_requested.emit(bid)


# ---------------------------------------------------------------------------
# Sub-view DIB: satu baris per *item* dokumen, navigasi prev/next
# ---------------------------------------------------------------------------


class _DibSubView(QWidget):
    """Tabel DIB — satu baris per SekreItem (sub-dokumen), dengan navigasi <> per bundle."""

    load_bundle_requested = Signal(dict)
    copy_tsv_requested = Signal(int, str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._bundles: List[Dict[str, Any]] = []
        self._current_idx: int = 0
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # Navigasi bundle
        nav = QHBoxLayout()
        nav.setSpacing(8)
        self.prev_btn = QPushButton("‹")
        self.prev_btn.setProperty("role", "secondary")
        self.prev_btn.setFixedWidth(36)
        self.prev_btn.setToolTip("Bundle sebelumnya")
        self.prev_btn.clicked.connect(self._go_prev)
        self.next_btn = QPushButton("›")
        self.next_btn.setProperty("role", "secondary")
        self.next_btn.setFixedWidth(36)
        self.next_btn.setToolTip("Bundle berikutnya")
        self.next_btn.clicked.connect(self._go_next)
        self.nav_label = QLabel("—")
        self.nav_label.setProperty("fieldLabel", True)
        nav.addWidget(self.prev_btn)
        nav.addWidget(self.nav_label)
        nav.addWidget(self.next_btn)
        nav.addStretch(1)
        layout.addLayout(nav)

        # Info bundle yang sedang ditampilkan
        self.bundle_info = QLabel("")
        self.bundle_info.setProperty("helper", True)
        self.bundle_info.setWordWrap(True)
        layout.addWidget(self.bundle_info)

        # Tabel item
        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(
            ["No. item", "Uraian informasi", "Tanggal", "Jml", "Tingkat"]
        )
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setAlternatingRowColors(True)
        install_table_row_hover(self._table)
        self._table.setShowGrid(False)
        self._table.setWordWrap(True)
        hh = self._table.horizontalHeader()
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for i in (0, 2, 3, 4):
            hh.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self._table, 1)

        actions = FlowLayout(margin=0, hspacing=8, vspacing=8)

        self.open_btn = QPushButton("Buka di Review")
        self.open_btn.setProperty("role", "primary")
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(self._emit_load)
        actions.addWidget(self.open_btn)

        self.copy_btn = QPushButton("Salin TSV DIB")
        self.copy_btn.setProperty("role", "secondary")
        self.copy_btn.setEnabled(False)
        self.copy_btn.clicked.connect(lambda: self._emit_copy_tsv("dib"))
        actions.addWidget(self.copy_btn)

        actions_host = QWidget()
        actions_host.setLayout(actions)
        layout.addWidget(actions_host)

        self.status_label = QLabel("Belum ada data")
        self.status_label.setProperty("helper", True)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

    # ------------------------------------------------------------------
    def populate(self, bundles: List[Dict[str, Any]]) -> None:
        self._bundles = bundles
        self._current_idx = 0
        self._show_current()

    def _show_current(self) -> None:
        n = len(self._bundles)
        if n == 0:
            self.nav_label.setText("Tidak ada data")
            self.bundle_info.setText("")
            self.prev_btn.setEnabled(False)
            self.next_btn.setEnabled(False)
            self.open_btn.setEnabled(False)
            self.copy_btn.setEnabled(False)
            self._table.setRowCount(0)
            self.status_label.setText("Belum ada data DIB tersimpan.")
            return

        self._current_idx = max(0, min(self._current_idx, n - 1))
        bundle = self._bundles[self._current_idx]
        self.nav_label.setText(f"Bundle {self._current_idx + 1} dari {n}")
        self.prev_btn.setEnabled(self._current_idx > 0)
        self.next_btn.setEnabled(self._current_idx < n - 1)
        self.open_btn.setEnabled(True)
        self.copy_btn.setEnabled(True)

        agenda = bundle.get("agenda_number", "-")
        no_berkas = bundle.get("no_berkas", "-")
        hal = bundle.get("hal", "-")
        tgl = bundle.get("tanggal_surat", "-")
        tipe = bundle.get("tipe_dokumen", "Disposisi")
        status_text, _ = _format_sync_status(bundle)
        self.bundle_info.setText(
            f"Agenda {agenda}  •  No. berkas {no_berkas}  •  {tipe}  •  "
            f"Tgl {tgl}  •  {hal}  •  {status_text}"
        )

        items = bundle.get("items") or []
        self._table.setRowCount(0)
        for item in items:
            r = self._table.rowCount()
            self._table.insertRow(r)
            vals = [
                str(item.get("no_item", r + 1)),
                str(item.get("uraian", "")),
                str(item.get("tanggal_surat", "")),
                str(item.get("jumlah", 1)),
                str(item.get("tingkat", "")),
            ]
            for c, v in enumerate(vals):
                self._table.setItem(r, c, QTableWidgetItem(v))
            self._table.resizeRowToContents(r)

        total_items = len(items)
        self.status_label.setText(
            f"{total_items} item dokumen. Gunakan ‹ › untuk berpindah antar bundle."
        )

    def _go_prev(self) -> None:
        self._current_idx -= 1
        self._show_current()

    def _go_next(self) -> None:
        self._current_idx += 1
        self._show_current()

    def current_bundle(self) -> Optional[Dict[str, Any]]:
        if not self._bundles:
            return None
        return self._bundles[self._current_idx]

    def _emit_load(self) -> None:
        b = self.current_bundle()
        if b:
            self.load_bundle_requested.emit(b)

    def _emit_copy_tsv(self, kind: str) -> None:
        b = self.current_bundle()
        if b and b.get("id"):
            self.copy_tsv_requested.emit(int(b["id"]), kind)


# ---------------------------------------------------------------------------
# Widget utama: gabungkan KK + DIB dalam QTabWidget
# ---------------------------------------------------------------------------


class SekreDataTab(QWidget):
    """Dua sub-tab KK dan DIB — bundle tersimpan lokal, TSV, kirim Sheets, hapus."""

    load_into_review_requested = Signal(dict)
    bundle_changed = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._rows: List[Dict[str, Any]] = []
        self._selected_id: Optional[int] = None
        self._syncing = False
        self._build_ui()

    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # Header + tombol refresh + pemisah TSV
        header = QHBoxLayout()
        header.setSpacing(8)

        self.sep_label = QLabel("Pemisah TSV")
        self.sep_label.setProperty("fieldLabel", True)
        self.sep_combo = QComboBox()
        self.sep_combo.addItems([";", ","])
        self.sep_combo.setFixedWidth(76)
        self._load_separator_preference()
        self.sep_combo.currentTextChanged.connect(self._save_separator_preference)

        self.send_btn = QPushButton("Kirim ke Spreadsheet")
        self.send_btn.setProperty("role", "accentSoft")
        self.send_btn.setToolTip("Kirim bundle yang dipilih ke Google Sheets")
        self.send_btn.clicked.connect(self.sync_selected)

        refresh_btn = QPushButton("Muat ulang")
        refresh_btn.setProperty("role", "secondary")
        refresh_btn.clicked.connect(self.refresh)

        header.addWidget(self.sep_label)
        header.addWidget(self.sep_combo)
        header.addStretch(1)
        header.addWidget(self.send_btn)
        header.addWidget(refresh_btn)
        layout.addLayout(header)

        # Sub-tab KK / DIB
        self._tabs = QTabWidget()
        self._kk_view = _KkSubView()
        self._dib_view = _DibSubView()
        self._tabs.addTab(self._kk_view, "KK Sekre")
        self._tabs.addTab(self._dib_view, "DIB Sekre")
        layout.addWidget(self._tabs, 1)

        self.status_label = QLabel("")
        self.status_label.setProperty("helper", True)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        # Koneksikan sinyal sub-view
        self._kk_view.load_requested.connect(self._on_kk_load)
        self._kk_view.delete_requested.connect(self._on_delete)
        self._kk_view.copy_tsv_requested.connect(self._on_copy_tsv)
        self._kk_view.edit_manual_requested.connect(self._on_edit_manual)
        self._kk_view._table.itemSelectionChanged.connect(self._sync_kk_selection)
        self._dib_view.load_bundle_requested.connect(
            self.load_into_review_requested.emit
        )
        self._dib_view.copy_tsv_requested.connect(self._on_copy_tsv)

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def refresh(self) -> None:
        try:
            self._rows = sekre_service.list_bundles(limit=200) or []
        except Exception as exc:  # noqa: BLE001
            self._rows = []
            self.status_label.setText(f"Gagal memuat data: {exc}")
            return

        # Ambil bundle lengkap (dengan items) untuk DIB
        bundles_full: List[Dict[str, Any]] = []
        for row in self._rows:
            bid = row.get("id")
            if bid:
                try:
                    bundles_full.append(sekre_service.get_bundle(int(bid)))
                except Exception:  # noqa: BLE001
                    bundles_full.append(row)

        self._selected_id = None
        self._kk_view.populate(self._rows)
        self._dib_view.populate(bundles_full)
        self.status_label.setText(
            f"{len(self._rows)} bundle lokal." if self._rows else ""
        )

    def row_count(self) -> int:
        return len(self._rows)

    def table(self) -> QTableWidget:
        """Tabel KK utama (kompatibilitas API lama)."""
        return self._kk_view._table

    def select_row(self, index: int) -> None:
        """Pilih baris KK secara terprogram dan sinkronkan ID terpilih."""
        if 0 <= index < len(self._rows):
            self._kk_view._table.selectRow(index)
            self._selected_id = self._rows[index].get("id")
            self._kk_view._selected_id = self._selected_id

    def selected_bundle(self) -> Dict[str, Any]:
        """Ambil bundle lengkap untuk baris terpilih."""
        bid = self._selected_id
        if bid is None:
            bid = self._kk_view.selected_id()
        if bid is None:
            raise RuntimeError("Pilih satu baris data dulu.")
        bundle = sekre_service.get_bundle(int(bid))
        if not bundle:
            raise RuntimeError("Bundle tidak ditemukan.")
        return bundle

    def _sync_kk_selection(self) -> None:
        self._selected_id = self._kk_view.selected_id()

    def copy_tsv(self, kind: str, separator: Optional[str] = None) -> str:
        """Salin TSV KK/DIB bundle aktif. Dipanggil dari luar (misal review_tab)."""
        sep = separator or self.sep_combo.currentText() or ";"
        bundle: Optional[Dict[str, Any]] = None
        if self._selected_id is not None:
            try:
                bundle = sekre_service.get_bundle(int(self._selected_id))
            except Exception:  # noqa: BLE001
                bundle = None
        if bundle is None and self._tabs.currentIndex() == 1:
            bundle = self._dib_view.current_bundle()
        if bundle is None:
            bid = self._kk_view.selected_id()
            if bid is not None:
                try:
                    bundle = sekre_service.get_bundle(int(bid))
                except Exception:  # noqa: BLE001
                    bundle = None
        if not bundle:
            self.status_label.setText("Pilih satu baris bundle terlebih dahulu.")
            return ""
        return self._do_copy_tsv(bundle, kind, sep)

    def sync_selected(self) -> None:
        """Kirim bundle yang dipilih di tab yang aktif."""
        if self._syncing:
            return
        if self._tabs.currentIndex() == 1:
            bundle = self._dib_view.current_bundle()
        else:
            bid = self._kk_view.selected_id()
            bundle = None
            if bid:
                try:
                    bundle = sekre_service.get_bundle(int(bid))
                except Exception as exc:  # noqa: BLE001
                    self.status_label.setText(str(exc))
                    return
        if not bundle:
            self.status_label.setText("Pilih bundle terlebih dahulu.")
            return
        bundle_id = bundle.get("id")
        if not bundle_id:
            self.status_label.setText("Bundle tidak memiliki ID valid.")
            return

        self._syncing = True
        self.send_btn.setEnabled(False)
        self.status_label.setText(
            f"Mengirim agenda {bundle.get('agenda_number')} ke Google Sheets…"
        )
        submit_task(
            lambda: sekre_service.sync_bundle_to_sheets(int(bundle_id)),
            on_success=self._on_sync_success,
            on_error=self._on_sync_error,
            on_finished=self._on_sync_finished,
        )

    # ------------------------------------------------------------------
    # Internal — slot sub-view
    # ------------------------------------------------------------------
    def _on_kk_load(self, payload: Dict[str, Any]) -> None:
        bid = payload.get("id")
        if not bid:
            return
        try:
            bundle = sekre_service.get_bundle(int(bid))
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal memuat bundle: {exc}")
            return
        self.load_into_review_requested.emit(bundle)

    def _on_delete(self, bundle_id: int) -> None:
        # Cari nama untuk konfirmasi
        bundle = next((r for r in self._rows if r.get("id") == bundle_id), {})
        ans = QMessageBox.question(
            self,
            "Hapus data Sekre",
            f"Hapus bundle lokal Agenda {bundle.get('agenda_number')} "
            f"(No. berkas {bundle.get('no_berkas')})?",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        try:
            sekre_service.delete_bundle(bundle_id)
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal menghapus: {exc}")
            return
        self.refresh()
        self.bundle_changed.emit()
        self.status_label.setText("Data lokal dihapus.")

    def _on_copy_tsv(self, bundle_id: int, kind: str) -> None:
        sep = self.sep_combo.currentText()
        try:
            bundle = sekre_service.get_bundle(bundle_id)
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(str(exc))
            return
        self._do_copy_tsv(bundle, kind, sep)

    def _on_edit_manual(self, bundle_id: int) -> None:
        """Edit field manual opsional lalu simpan langsung ke DB lokal."""
        try:
            bundle = sekre_service.get_bundle(int(bundle_id))
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal memuat bundle: {exc}")
            return
        dialog = ManualFieldsDialog(bundle, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        payload = self._bundle_to_payload(bundle)
        year_fields = dict(payload["common"].get("year_fields") or {})
        year_fields.update(dialog.year_fields())
        payload["common"]["year_fields"] = year_fields
        try:
            res = sekre_service.save_bundle(payload, bundle_id=int(bundle_id))
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal menyimpan field manual: {exc}")
            return
        self.refresh()
        self.bundle_changed.emit()
        self.status_label.setText(
            f"Field manual disimpan (agenda {res.get('agenda_number')}, "
            f"format KK {res.get('format_year')})."
        )

    def _do_copy_tsv(self, bundle: Dict[str, Any], kind: str, sep: str) -> str:
        payload = self._bundle_to_payload(bundle)
        try:
            export = sekre_service.build_export(payload, separator=sep)
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal membangun TSV: {exc}")
            return ""
        text = export["kk_tsv"] if kind == "kk" else export["dib_tsv"]
        QGuiApplication.clipboard().setText(text)
        self.status_label.setText(
            f"TSV {kind.upper()} disalin (pemisah {sep}, agenda {bundle.get('agenda_number')})."
        )
        return text

    def _on_sync_success(self, res: Dict[str, Any]) -> None:
        self.refresh()
        self.bundle_changed.emit()
        kk_row = res.get("kkRow") or "-"
        dib_rows = res.get("dibRows") or []
        dib_text = ", ".join(str(x) for x in dib_rows) if dib_rows else "-"
        self.status_label.setText(
            f"Terkirim ke Google Sheets. KK baris {kk_row}, DIB baris {dib_text}."
        )

    def _on_sync_error(self, message: str) -> None:
        self.refresh()
        self.status_label.setText(f"Gagal kirim ke Spreadsheet: {message}")

    def _on_sync_finished(self) -> None:
        self._syncing = False
        self.send_btn.setEnabled(True)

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

    @staticmethod
    def _bundle_to_payload(bundle: Dict[str, Any]) -> Dict[str, Any]:
        common = {key: bundle.get(key) for key in COMMON_KEYS}
        common["tingkat_perkembangan"] = bundle.get("tingkat_kk") or bundle.get(
            "tingkat_perkembangan"
        )
        common["year_fields"] = _json_object(bundle.get("year_fields"))
        common["extra_data"] = _json_object(bundle.get("extra_data"))
        return {"common": common, "items": list(bundle.get("items") or [])}
