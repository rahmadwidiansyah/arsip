"""Tab Data Sekre: bundle tersimpan lokal, ekspor TSV KK/DIB, muat ke Review."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtCore import Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modules.sekre.service import service as sekre_service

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
]


class SekreDataTab(QWidget):
    """Tabel sekre_bundles lokal; status sinkronisasi & ekspor TSV."""

    load_into_review_requested = Signal(dict)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._rows: List[Dict[str, Any]] = []
        self._selected_id: Optional[int] = None
        self._build_ui()

    # ------------------------------------------------------------------
    # Konstruksi UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 4, 12, 4)
        layout.setSpacing(10)

        title = QLabel("Data tersimpan (lokal)")
        title.setProperty("sectionTitle", True)
        layout.addWidget(title)

        self._table = QTableWidget(0, 6)
        self._table.setHorizontalHeaderLabels(
            ["Agenda", "No. berkas", "Tanggal", "Nomor surat", "Hal", "Status"]
        )
        self._table.verticalHeader().setVisible(False)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        hh = self._table.horizontalHeader()
        hh.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        for i in range(4):
            hh.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        self._table.itemClicked.connect(self._on_item_clicked)
        layout.addWidget(self._table, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        refresh_btn = QPushButton("Muat ulang")
        refresh_btn.setProperty("role", "secondary")
        refresh_btn.clicked.connect(self.refresh)
        actions.addWidget(refresh_btn)
        self.load_btn = QPushButton("Muat ke Review")
        self.load_btn.setProperty("role", "secondary")
        self.load_btn.clicked.connect(self.load_selected)
        actions.addWidget(self.load_btn)

        actions.addWidget(QLabel("Pemisah TSV"))
        self.sep_combo = QComboBox()
        self.sep_combo.addItems([";", ","])
        actions.addWidget(self.sep_combo)

        self.copy_kk_btn = QPushButton("Salin TSV KK")
        self.copy_kk_btn.setProperty("role", "secondary")
        self.copy_kk_btn.clicked.connect(lambda: self.copy_tsv("kk"))
        actions.addWidget(self.copy_kk_btn)
        self.copy_dib_btn = QPushButton("Salin TSV DIB")
        self.copy_dib_btn.setProperty("role", "secondary")
        self.copy_dib_btn.clicked.connect(lambda: self.copy_tsv("dib"))
        actions.addWidget(self.copy_dib_btn)
        actions.addStretch(1)
        layout.addLayout(actions)

        self.status_label = QLabel("Belum ada data.")
        self.status_label.setProperty("helper", True)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def refresh(self) -> None:
        """Muat ulang daftar bundle dari DB lokal."""
        try:
            self._rows = sekre_service.list_bundles(limit=100)
        except Exception as exc:  # noqa: BLE001
            self._rows = []
            self.status_label.setText(f"Gagal memuat data: {exc}")
        self._selected_id = None
        self._table.setRowCount(0)
        for row in self._rows:
            r = self._table.rowCount()
            self._table.insertRow(r)
            values = [
                str(row.get("agenda_number", "")),
                str(row.get("no_berkas", "")),
                str(row.get("tanggal_surat", "")),
                str(row.get("nomor_surat", "")),
                str(row.get("hal", "")),
                LOCAL_STATUS,
            ]
            for c, v in enumerate(values):
                self._table.setItem(r, c, QTableWidgetItem(v))
        if self._rows:
            self.status_label.setText(f"{len(self._rows)} bundle lokal. TSV siap disalin.")

    def row_count(self) -> int:
        return len(self._rows)
    def table(self) -> QTableWidget:
        return self._table


    def select_row(self, index: int) -> None:
        if 0 <= index < len(self._rows):
            self._table.selectRow(index)
            self._selected_id = self._rows[index].get("id")

    def selected_bundle(self) -> Dict[str, Any]:
        if self._selected_id is None:
            raise RuntimeError("Pilih satu baris data dulu.")
        return sekre_service.get_bundle(self._selected_id)

    def copy_tsv(self, kind: str, separator: Optional[str] = None) -> str:
        """Salin TSV KK/DIB bundle terpilih; pemisah dari parameter atau combo."""
        if separator is None:
            separator = self.sep_combo.currentText()
        bundle = self.selected_bundle()
        payload = self._bundle_to_payload(bundle)
        export = sekre_service.build_export(payload, separator=separator)
        text = export["kk_tsv"] if kind == "kk" else export["dib_tsv"]
        QGuiApplication.clipboard().setText(text)
        self.status_label.setText(
            f"TSV {kind.upper()} disalin (pemisah {separator}, agenda {bundle.get('agenda_number')})."
        )
        return text

    def load_selected(self) -> None:
        self.load_into_review_requested.emit(self.selected_bundle())

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _on_item_clicked(self, item: QTableWidgetItem) -> None:
        self._selected_id = self._rows[item.row()].get("id")

    @staticmethod
    def _bundle_to_payload(bundle: Dict[str, Any]) -> Dict[str, Any]:
        common = {key: bundle.get(key) for key in COMMON_KEYS}
        common["tingkat_perkembangan"] = (
            bundle.get("tingkat_kk") or bundle.get("tingkat_perkembangan")
        )
        return {"common": common, "items": list(bundle.get("items") or [])}
