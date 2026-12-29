"""Tab Review Sekre: PDF kiri, form KK/DIB + item kanan, simpan & salin TSV."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modules.sekre.service import service as sekre_service
from ui.widgets.pdf_viewer import PdfViewerWidget

SIFAT_CHOICES = ["Biasa", "Segera", "Penting", "Rahasia"]
KATEGORI_CHOICES = ["Intern", "Ekstern"]
TINGKAT_CHOICES = ["Asli", "Copy", "Asli & Copy"]


class SekreReviewTab(QWidget):
    """Form KK/DIB + pratinjau PDF; simpan ke DB lokal dan salin TSV."""

    bundle_saved = Signal(dict)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._source_name = ""
        self._build_ui()

    # ------------------------------------------------------------------
    # Konstruksi UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 4, 12, 4)
        layout.setSpacing(10)

        self.flags_label = QLabel("")
        self.flags_label.setProperty("flagBanner", True)
        self.flags_label.setWordWrap(True)
        self.flags_label.setVisible(False)
        layout.addWidget(self.flags_label)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.viewer = PdfViewerWidget()
        splitter.addWidget(self.viewer)
        splitter.addWidget(self._build_form_scroll())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.save_btn = QPushButton("Simpan ke DB lokal")
        self.save_btn.setProperty("role", "primary")
        self.save_btn.clicked.connect(self.save)
        self.copy_kk_btn = QPushButton("Salin TSV KK")
        self.copy_kk_btn.setProperty("role", "secondary")
        self.copy_kk_btn.clicked.connect(lambda: self.copy_tsv("kk"))
        self.copy_dib_btn = QPushButton("Salin TSV DIB")
        self.copy_dib_btn.setProperty("role", "secondary")
        self.copy_dib_btn.clicked.connect(lambda: self.copy_tsv("dib"))
        footer.addWidget(self.save_btn)
        footer.addWidget(self.copy_kk_btn)
        footer.addWidget(self.copy_dib_btn)
        footer.addStretch(1)
        self.status_label = QLabel("")
        self.status_label.setProperty("helper", True)
        self.status_label.setWordWrap(True)
        footer.addWidget(self.status_label, 1)
        layout.addLayout(footer)

    def _build_form_scroll(self) -> QWidget:
        host = QWidget()
        layout = QVBoxLayout(host)
        layout.setContentsMargins(12, 4, 12, 4)
        layout.setSpacing(8)

        title = QLabel("Data Sekre (KK + DIB)")
        title.setProperty("sectionTitle", True)
        layout.addWidget(title)

        form = QGridLayout()
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(6)
        self.agenda_edit = QLineEdit()
        self.no_berkas_edit = QLineEdit()
        self.tgl_agenda_edit = QLineEdit()
        self.tgl_agenda_edit.setPlaceholderText("YYYY-MM-DD")
        self.tgl_surat_edit = QLineEdit()
        self.tgl_surat_edit.setPlaceholderText("YYYY-MM-DD")
        self.asal_edit = QLineEdit()
        self.nomor_surat_edit = QLineEdit()
        self.hal_edit = QLineEdit()
        self.lampiran_edit = QLineEdit("-")
        self.jenis_edit = QLineEdit()
        self.sifat_combo = QComboBox()
        self.sifat_combo.addItems(SIFAT_CHOICES)
        self.kategori_combo = QComboBox()
        self.kategori_combo.addItems(KATEGORI_CHOICES)
        self.tingkat_combo = QComboBox()
        self.tingkat_combo.addItems(TINGKAT_CHOICES)
        self.kode_edit = QLineEdit()
        self.unit_edit = QLineEdit("Tata Usaha")
        self.lokasi_edit = QLineEdit("Drive Kesekretariatan")
        self.link_edit = QLineEdit()

        fields = [
            ("Nomor agenda", self.agenda_edit),
            ("No. berkas", self.no_berkas_edit),
            ("Tanggal agenda", self.tgl_agenda_edit),
            ("Tanggal surat", self.tgl_surat_edit),
            ("Dari/asal surat", self.asal_edit),
            ("Nomor surat", self.nomor_surat_edit),
            ("Hal/perihal", self.hal_edit),
            ("Lampiran", self.lampiran_edit),
            ("Jenis surat", self.jenis_edit),
            ("Sifat", self.sifat_combo),
            ("Kategori", self.kategori_combo),
            ("Tingkat perkembangan", self.tingkat_combo),
            ("Kode klasifikasi", self.kode_edit),
            ("Unit pengolah", self.unit_edit),
            ("Lokasi simpan", self.lokasi_edit),
            ("Link digitalisasi", self.link_edit),
        ]
        for i, (label_text, widget) in enumerate(fields):
            r = i // 2
            c = (i % 2) * 2
            lab = QLabel(label_text)
            lab.setStyleSheet("font-size:12px; font-weight:600;")
            form.addWidget(lab, r, c)
            form.addWidget(widget, r, c + 1)
        layout.addLayout(form)

        items_title = QLabel("Item Dokumen")
        items_title.setProperty("sectionTitle", True)
        layout.addWidget(items_title)
        self.items_table = QTableWidget(0, 4)
        self.items_table.setHorizontalHeaderLabels(["No. item", "Uraian informasi", "Tanggal surat", "Jumlah"])
        self.items_table.verticalHeader().setVisible(False)
        self.items_table.setAlternatingRowColors(True)
        hh = self.items_table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.items_table, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        add_row_btn = QPushButton("Tambah item")
        add_row_btn.setProperty("role", "secondary")
        add_row_btn.clicked.connect(lambda: self.add_item_row())
        actions.addWidget(add_row_btn)
        actions.addStretch(1)
        layout.addLayout(actions)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(host)
        return scroll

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
        self._set_form(bundle)

        self.flags_label.setVisible(bool(flags))
        self.flags_label.setText(
            "Periksa field ambigu: " + ", ".join(str(f) for f in (flags or [])) if flags else ""
        )

        if pdf_path:
            self.viewer.load_pdf(
                Path(pdf_path),
                missing_hint="PDF tidak ditemukan.",
                on_redownload=None,
            )
        else:
            self.viewer.clear()

    def flags_text(self) -> str:
        return self.flags_label.text()

    def save(self) -> None:
        """Simpan payload form ke DB lokal (sekre_bundles)."""
        try:
            res = sekre_service.save_bundle(self._collect_payload())
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"Gagal menyimpan: {exc}")
            return
        self.status_label.setText(
            f"Tersimpan. Agenda {res.get('agenda_number')}, No. berkas {res.get('no_berkas')}. TSV siap disalin."
        )
        self.bundle_saved.emit(res)

    def copy_tsv(self, kind: str, separator: str = ";") -> str:
        """Bangun TSV (KK atau DIB) dan salin ke clipboard."""
        export = sekre_service.build_export(self._collect_payload(), separator=separator)
        text = export["kk_tsv"] if kind == "kk" else export["dib_tsv"]
        QGuiApplication.clipboard().setText(text)
        self.status_label.setText(f"TSV {kind.upper()} disalin ke clipboard (pemisah {separator}).")
        return text

    def add_item_row(self, item: Optional[Dict[str, Any]] = None) -> None:
        item = item or {}
        row = self.items_table.rowCount()
        self.items_table.insertRow(row)
        self.items_table.setItem(
            row, 0, QTableWidgetItem(str(item.get("no_item") or row + 1))
        )
        self.items_table.setItem(row, 1, QTableWidgetItem(str(item.get("uraian") or "")))
        self.items_table.setItem(
            row, 2, QTableWidgetItem(str(item.get("tanggal_surat") or self.tgl_surat_edit.text().strip()))
        )
        self.items_table.setItem(row, 3, QTableWidgetItem(str(item.get("jumlah") or 1)))

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _set_combo(self, combo: QComboBox, value: str) -> None:
        index = combo.findText(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _set_form(self, bundle: Dict[str, Any]) -> None:
        self.agenda_edit.setText(str(bundle.get("agenda_number") or ""))
        if bundle.get("no_berkas"):
            self.no_berkas_edit.setText(str(bundle.get("no_berkas")))
        self.tgl_agenda_edit.setText(str(bundle.get("tanggal_agenda") or ""))
        self.tgl_surat_edit.setText(str(bundle.get("tanggal_surat") or ""))
        self.asal_edit.setText(str(bundle.get("asal_surat") or ""))
        self.nomor_surat_edit.setText(str(bundle.get("nomor_surat") or ""))
        self.hal_edit.setText(str(bundle.get("hal") or ""))
        self.lampiran_edit.setText(str(bundle.get("lampiran") or "-"))
        self.jenis_edit.setText(str(bundle.get("jenis_surat") or ""))
        self.kode_edit.setText(str(bundle.get("kode_klasifikasi") or ""))
        self.unit_edit.setText(str(bundle.get("unit_pengolah") or "Tata Usaha"))
        self.lokasi_edit.setText(str(bundle.get("lokasi_simpan") or "Drive Kesekretariatan"))
        self.link_edit.setText(str(bundle.get("link_url") or ""))
        self._set_combo(self.sifat_combo, str(bundle.get("sifat") or "Biasa"))
        self._set_combo(self.kategori_combo, str(bundle.get("kategori") or "Intern"))
        self._set_combo(
            self.tingkat_combo,
            str(bundle.get("tingkat_kk") or bundle.get("tingkat_perkembangan") or "Asli"),
        )

        self.items_table.setRowCount(0)
        for item in bundle.get("items") or []:
            self.add_item_row(item)

    def _collect_payload(self) -> Dict[str, Any]:
        common = {
            "agenda_number": self.agenda_edit.text().strip(),
            "no_berkas": self.no_berkas_edit.text().strip(),
            "tanggal_agenda": self.tgl_agenda_edit.text().strip(),
            "tanggal_surat": self.tgl_surat_edit.text().strip(),
            "asal_surat": self.asal_edit.text().strip(),
            "nomor_surat": self.nomor_surat_edit.text().strip(),
            "hal": self.hal_edit.text().strip(),
            "lampiran": self.lampiran_edit.text().strip() or "-",
            "jenis_surat": self.jenis_edit.text().strip(),
            "sifat": self.sifat_combo.currentText(),
            "kategori": self.kategori_combo.currentText(),
            "tingkat_perkembangan": self.tingkat_combo.currentText(),
            "kode_klasifikasi": self.kode_edit.text().strip(),
            "unit_pengolah": self.unit_edit.text().strip(),
            "lokasi_simpan": self.lokasi_edit.text().strip(),
            "link_url": self.link_edit.text().strip(),
            "digitalisasi": bool(self.link_edit.text().strip()),
            "link_display": self.agenda_edit.text().strip(),
            "source_name": self._source_name,
        }
        items = []
        for row in range(self.items_table.rowCount()):
            items.append(
                {
                    "no_item": self.items_table.item(row, 0).text().strip()
                    if self.items_table.item(row, 0)
                    else row + 1,
                    "uraian": self.items_table.item(row, 1).text().strip()
                    if self.items_table.item(row, 1)
                    else "",
                    "tanggal_surat": self.items_table.item(row, 2).text().strip()
                    if self.items_table.item(row, 2)
                    else common["tanggal_surat"],
                    "jumlah": self.items_table.item(row, 3).text().strip()
                    if self.items_table.item(row, 3)
                    else 1,
                    "tingkat": common["tingkat_perkembangan"],
                }
            )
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
