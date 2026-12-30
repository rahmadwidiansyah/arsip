"""Kartu modul Humas (persiapan, tanpa integrasi eksternal)."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class HumasPage(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        root.addWidget(scroll)

        host = QWidget()
        scroll.setWidget(host)
        outer = QVBoxLayout(host)
        outer.setContentsMargins(0, 0, 0, 16)
        outer.setSpacing(16)

        card = QFrame()
        card.setProperty("card", True)
        card.setMinimumWidth(480)
        card.setMaximumWidth(760)
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        top = QHBoxLayout()
        top.setSpacing(12)
        badge = QLabel("HM")
        badge.setObjectName("codeBadge")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFixedSize(44, 44)
        top.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)

        title_box = QVBoxLayout()
        title_box.setSpacing(4)
        title = QLabel("Modul Humas")
        title.setProperty("cardTitle", True)
        status = QLabel("Status: kartu persiapan (tanpa integrasi)")
        status.setProperty("helper", True)
        title_box.addWidget(title)
        title_box.addWidget(status)
        top.addLayout(title_box, 1)
        layout.addLayout(top)

        desc = QLabel(
            "Modul Humas disiapkan sebagai penerima data arsip dari formulir atau web Humas "
            "pada fase berikutnya. Saat ini belum ada koneksi ke layanan eksternal, "
            "belum ada pengiriman otomatis, dan belum ada perubahan ke spreadsheet produksi."
        )
        desc.setProperty("cardDesc", True)
        desc.setWordWrap(True)
        layout.addWidget(desc)

        items_title = QLabel("Cakupan yang direncanakan")
        items_title.setProperty("sectionTitle", True)
        layout.addWidget(items_title)

        items_box = QVBoxLayout()
        items_box.setSpacing(8)
        for line in [
            "Data masuk: payload JSON dari web form Humas melalui endpoint API terpisah",
            "Penyimpanan awal: lokal (SQLite) dengan status antrean, sukses, dan gagal",
            "Keamanan: token rahasia, requestId anti-dobel, validasi payload, dan audit log",
            "Integrasi Google Sheets/Apps Script hanya diaktifkan setelah diuji di salinan spreadsheet",
        ]:
            row = QLabel(f"-  {line}")
            row.setProperty("bodyText", True)
            row.setWordWrap(True)
            items_box.addWidget(row)
        layout.addLayout(items_box)

        note = QLabel(
            "Integrasi sengaja dinonaktifkan agar alur TU dan Sekretariat tetap stabil"
        )
        note.setProperty("flagBanner", True)
        note.setWordWrap(True)
        layout.addWidget(note)

        outer.addWidget(card)
        outer.addStretch(1)
