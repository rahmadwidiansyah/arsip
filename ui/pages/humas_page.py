"""Kartu modul Humas (persiapan, tanpa integrasi eksternal)."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget


class HumasPage(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 8, 0, 0)

        card = QFrame()
        card.setProperty("card", True)
        card.setMaximumWidth(820)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(28, 28, 28, 28)
        layout.setSpacing(12)

        badge = QLabel("HM")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFixedSize(46, 46)
        badge.setStyleSheet(
            "background: #1F665C; color: #FFFFFF; border-radius: 12px;"
            "font-size: 15px; font-weight: 700;"
        )
        layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignLeft)

        title = QLabel("Modul Humas")
        title.setStyleSheet("font-size: 19px; font-weight: 700; color: #1F2A27;")
        layout.addWidget(title)

        status = QLabel("Status: kartu persiapan (tanpa integrasi).")
        status.setStyleSheet("font-size: 12px; color: #5E6A63;")
        layout.addWidget(status)

        desc = QLabel(
            "Modul Humas disiapkan sebagai penerima data arsip dari formulir/web Humas "
            "di fase berikutnya. Saat ini belum ada koneksi ke layanan eksternal, "
            "belum ada pengiriman otomatis, dan belum ada perubahan ke spreadsheet produksi."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("font-size: 13px; color: #3F4B46;")
        layout.addWidget(desc)

        for line in [
            "Rencana data masuk: payload JSON dari web form Humas (melalui endpoint API terpisah).",
            "Penyimpanan awal: lokal (DB SQLite) dengan status antrean/sukses/gagal.",
            "Keamanan rencana: token rahasia, requestId anti-dobel, validasi payload, audit log.",
            "Integrasi Google Sheets/Apps Script: hanya setelah rencana API diuji di salinan spreadsheet.",
        ]:
            row = QLabel(f"•  {line}")
            row.setWordWrap(True)
            row.setStyleSheet("font-size: 13px; color: #4A5650;")
            layout.addWidget(row)

        note = QLabel(
            "Catatan: modul ini sengaja belum mengaktifkan integrasi agar alur TU/Sekre tetap stabil."
        )
        note.setWordWrap(True)
        note.setStyleSheet("font-size: 12px; color: #6A4B13;")
        layout.addWidget(note)

        outer.addWidget(card, 0, Qt.AlignmentFlag.AlignLeft)
        outer.addStretch(1)
