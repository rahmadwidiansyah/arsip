"""Halaman modul Sekretariat (desktop)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt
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
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.settings import load_settings, save_settings
from modules.sekre import service as sekre_service


class SekrePage(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._bundles: List[Dict[str, Any]] = []
        self._build_ui()
        self.refresh_numbers()
        self.refresh_history()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(self._build_source_card(), 2)
        top.addWidget(self._build_number_card(), 1)
        root.addLayout(top)

        root.addWidget(self._build_form_card(), 1)
        root.addWidget(self._build_history_card())

    def _build_source_card(self) -> QWidget:
        card = QFrame()
        card.setProperty("card", True)
        layout = QHBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        self.pdf_path_edit = QLineEdit()
        self.pdf_path_edit.setPlaceholderText("Pilih PDF disposisi/surat untuk diproses (OCR + AI)...")
        browse = QPushButton("Pilih PDF")
        browse.setProperty("role", "secondary")
        browse.clicked.connect(self.pick_pdf)
        process = QPushButton("Proses PDF")
        process.setProperty("role", "primary")
        process.clicked.connect(self.process_pdf)
        layout.addWidget(self.pdf_path_edit, 1)
        layout.addWidget(browse)
        layout.addWidget(process)
        return card

    def _build_number_card(self) -> QWidget:
        card = QFrame()
        card.setProperty("card", True)
        layout = QGridLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setHorizontalSpacing(10)
        layout.setVerticalSpacing(8)
        layout.addWidget(QLabel("No. berkas terakhir"), 0, 0)
        self.last_berkas_spin = QSpinBox()
        self.last_berkas_spin.setRange(0, 999999)
        layout.addWidget(self.last_berkas_spin, 0, 1)
        save = QPushButton("Simpan")
        save.setProperty("role", "secondary")
        save.clicked.connect(self.save_last_berkas)
        layout.addWidget(save, 0, 2)
        self.next_info = QLabel("Agenda berikutnya: - | Berkas berikutnya: -")
        self.next_info.setProperty("helper", True)
        layout.addWidget(self.next_info, 1, 0, 1, 3)
        return card

    def _build_form_card(self) -> QWidget:
        card = QFrame()
        card.setProperty("card", True)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        title = QLabel("Data Sekre (KK + DIB)")
        title.setProperty("sectionTitle", True)
        layout.addWidget(title)

        form = QGridLayout()
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(8)
        self.agenda_edit = QLineEdit()
        self.no_berkas_edit = QLineEdit()
        self.tgl_agenda_edit = QLineEdit(); self.tgl_agenda_edit.setPlaceholderText("YYYY-MM-DD")
        self.tgl_surat_edit = QLineEdit(); self.tgl_surat_edit.setPlaceholderText("YYYY-MM-DD")
        self.asal_edit = QLineEdit()
        self.nomor_surat_edit = QLineEdit()
        self.hal_edit = QLineEdit()
        self.lampiran_edit = QLineEdit("-")
        self.jenis_edit = QLineEdit()
        self.sifat_combo = QComboBox(); self.sifat_combo.addItems(["Biasa", "Segera", "Penting", "Rahasia"])
        self.kategori_combo = QComboBox(); self.kategori_combo.addItems(["Intern", "Ekstern"])
        self.tingkat_combo = QComboBox(); self.tingkat_combo.addItems(["Asli", "Copy", "Asli & Copy"])
        self.kode_edit = QLineEdit()
        self.unit_edit = QLineEdit("Tata Usaha")
        self.lokasi_edit = QLineEdit("Drive Kesekretariatan")
        self.link_edit = QLineEdit()
        self.uraian_disposisi_combo = QComboBox()
        self.uraian_disposisi_combo.addItem("Nomor surat", "nomor_surat")
        self.uraian_disposisi_combo.addItem("Nomor agenda", "nomor_agenda")
        self.uraian_disposisi_combo.currentIndexChanged.connect(self._save_uraian_setting)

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
            ("Uraian disposisi pakai", self.uraian_disposisi_combo),
        ]
        for i, (label, widget) in enumerate(fields):
            r = i // 2
            c = (i % 2) * 2
            lab = QLabel(label)
            lab.setStyleSheet("font-size:12px; color:#33413C; font-weight:600;")
            form.addWidget(lab, r, c)
            form.addWidget(widget, r, c + 1)
        layout.addLayout(form)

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
        add_row = QPushButton("Tambah item")
        add_row.setProperty("role", "secondary")
        add_row.clicked.connect(self.add_item_row)
        save = QPushButton("Simpan ke DB lokal")
        save.setProperty("role", "primary")
        save.clicked.connect(self.save_bundle)
        copy_kk = QPushButton("Salin TSV KK")
        copy_kk.setProperty("role", "secondary")
        copy_kk.clicked.connect(lambda: self.copy_tsv("kk"))
        copy_dib = QPushButton("Salin TSV DIB")
        copy_dib.setProperty("role", "secondary")
        copy_dib.clicked.connect(lambda: self.copy_tsv("dib"))
        for b in (add_row, save, copy_kk, copy_dib):
            actions.addWidget(b)
        actions.addStretch(1)
        layout.addLayout(actions)

        self.status_label = QLabel("")
        self.status_label.setProperty("helper", True)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        return card

    def _build_history_card(self) -> QWidget:
        card = QFrame()
        card.setProperty("card", True)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)
        title = QLabel("Riwayat tersimpan (lokal)")
        title.setProperty("sectionTitle", True)
        layout.addWidget(title)
        self.history_table = QTableWidget(0, 5)
        self.history_table.setHorizontalHeaderLabels(["Agenda", "No. berkas", "Tanggal", "Nomor surat", "Hal"])
        self.history_table.verticalHeader().setVisible(False)
        self.history_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.history_table.setMaximumHeight(180)
        hh = self.history_table.horizontalHeader()
        hh.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        for i in range(4):
            hh.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.history_table)
        return card

    # ---------- helpers ----------
    def refresh_numbers(self) -> None:
        try:
            nums = sekre_service.get_next_numbers()
            self.last_berkas_spin.setValue(int(nums.get("last_no_berkas", 0)))
            self.next_info.setText(
                f"Agenda berikutnya: {nums.get('next_agenda')} | Berkas berikutnya: {nums.get('next_no_berkas')}"
            )
            if not self.no_berkas_edit.text().strip():
                self.no_berkas_edit.setText(str(nums.get("next_no_berkas", "")))
        except Exception as exc:
            self.next_info.setText(f"Gagal memuat nomor: {exc}")

        settings = load_settings()
        mode = settings.get("sekre_uraian_disposisi_nomor", "nomor_surat")
        idx = self.uraian_disposisi_combo.findData(mode)
        if idx >= 0:
            self.uraian_disposisi_combo.blockSignals(True)
            self.uraian_disposisi_combo.setCurrentIndex(idx)
            self.uraian_disposisi_combo.blockSignals(False)

    def refresh_history(self) -> None:
        try:
            self._bundles = sekre_service.list_bundles(limit=50)
        except Exception:
            self._bundles = []
        self.history_table.setRowCount(0)
        for b in self._bundles:
            row = self.history_table.rowCount()
            self.history_table.insertRow(row)
            vals = [str(b.get("agenda_number","")), str(b.get("no_berkas","")), str(b.get("tanggal_surat","")), str(b.get("nomor_surat","")), str(b.get("hal",""))]
            for c, v in enumerate(vals):
                self.history_table.setItem(row, c, QTableWidgetItem(v))

    def pick_pdf(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Pilih PDF", str(Path.home()), "PDF (*.pdf)")
        if path:
            self.pdf_path_edit.setText(path)

    def process_pdf(self) -> None:
        path = self.pdf_path_edit.text().strip()
        if not path:
            QMessageBox.warning(self, "Sekre", "Pilih file PDF dulu.")
            return
        try:
            result = sekre_service.process_pdf(path, source_name=Path(path).name)
            bundle = result.get("bundle") or {}
            self._load_bundle_to_form(bundle)
            self.status_label.setText(
                f"PDF diproses. Halaman: {result['ocr_meta']['total_pages']}, scan: {result['ocr_meta']['scan_pages']}. Periksa lalu simpan."
            )
            self.refresh_numbers()
        except Exception as exc:
            QMessageBox.warning(self, "Gagal proses PDF", str(exc))

    def _load_bundle_to_form(self, bundle: Dict[str, Any]) -> None:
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
        self._set_combo(self.tingkat_combo, str(bundle.get("tingkat_kk") or "Asli"))

        self.items_table.setRowCount(0)
        for item in bundle.get("items", []):
            self.add_item_row(item)

    def _set_combo(self, combo: QComboBox, value: str) -> None:
        idx = combo.findText(value)
        if idx >= 0:
            combo.setCurrentIndex(idx)

    def add_item_row(self, item: Optional[Dict[str, Any]] = None) -> None:
        item = item or {}
        row = self.items_table.rowCount()
        self.items_table.insertRow(row)
        self.items_table.setItem(row, 0, QTableWidgetItem(str(item.get("no_item") or row + 1)))
        self.items_table.setItem(row, 1, QTableWidgetItem(str(item.get("uraian") or "")))
        self.items_table.setItem(row, 2, QTableWidgetItem(str(item.get("tanggal_surat") or self.tgl_surat_edit.text().strip())))
        self.items_table.setItem(row, 3, QTableWidgetItem(str(item.get("jumlah") or 1)))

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
            "source_name": Path(self.pdf_path_edit.text().strip()).name if self.pdf_path_edit.text().strip() else "",
        }
        items = []
        for row in range(self.items_table.rowCount()):
            items.append({
                "no_item": self.items_table.item(row, 0).text().strip() if self.items_table.item(row, 0) else row + 1,
                "uraian": self.items_table.item(row, 1).text().strip() if self.items_table.item(row, 1) else "",
                "tanggal_surat": self.items_table.item(row, 2).text().strip() if self.items_table.item(row, 2) else common["tanggal_surat"],
                "jumlah": self.items_table.item(row, 3).text().strip() if self.items_table.item(row, 3) else 1,
                "tingkat": common["tingkat_perkembangan"],
            })
        if not items:
            items = [{"no_item": 1, "uraian": common["hal"], "tanggal_surat": common["tanggal_surat"], "jumlah": 1, "tingkat": common["tingkat_perkembangan"]}]
        return {"common": common, "items": items}

    def save_bundle(self) -> None:
        try:
            payload = self._collect_payload()
            res = sekre_service.save_bundle(payload)
            self.status_label.setText(
                f"Tersimpan. Agenda {res['agenda_number']}, No. berkas {res['no_berkas']}. TSV KK/DIB siap disalin."
            )
            self.refresh_numbers()
            self.refresh_history()
        except Exception as exc:
            QMessageBox.warning(self, "Gagal menyimpan", str(exc))

    def copy_tsv(self, kind: str) -> None:
        try:
            payload = self._collect_payload()
            export = sekre_service.build_export(payload, separator="semicolon")
            text = export["kk_tsv"] if kind == "kk" else export["dib_tsv"]
            QGuiApplication.clipboard().setText(text)
            self.status_label.setText(f"TSV {kind.upper()} disalin ke clipboard.")
        except Exception as exc:
            QMessageBox.warning(self, "Gagal menyalin TSV", str(exc))

    def save_last_berkas(self) -> None:
        try:
            sekre_service.set_last_no_berkas(int(self.last_berkas_spin.value()))
            self.refresh_numbers()
            self.status_label.setText("Nomor berkas terakhir disimpan.")
        except Exception as exc:
            QMessageBox.warning(self, "Gagal menyimpan nomor", str(exc))

    def _save_uraian_setting(self) -> None:
        mode = str(self.uraian_disposisi_combo.currentData() or "nomor_surat")
        settings = load_settings()
        settings["sekre_uraian_disposisi_nomor"] = mode
        save_settings(settings)
        self.status_label.setText(f"Pengaturan uraian disposisi disimpan: {mode}.")
