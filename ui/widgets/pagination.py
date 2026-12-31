"""Kontrol paginasi tabel: label halaman, tombol sebelumnya/berikutnya.

Dipakai tabel daftar (Tugas TU, Tugas Sekre, Baris Tersimpan DIB) agar jumlah
baris per halaman tetap dan tabel tidak menggulir tanpa batas.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

DEFAULT_PAGE_SIZE = 50


class Paginator(QWidget):
    """Baris kontrol paginasi; menyimpan nomor halaman dan total halaman."""

    page_changed = Signal(int)

    def __init__(
        self,
        page_size: int = DEFAULT_PAGE_SIZE,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._page = 1
        self._total_pages = 1
        self._total_items = 0
        self.page_size = max(1, int(page_size))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.prev_button = QPushButton("Sebelumnya")
        self.prev_button.setProperty("role", "secondary")
        self.prev_button.clicked.connect(self.prev_page)
        self.page_label = QLabel("Halaman 1 / 1")
        self.page_label.setProperty("helper", True)
        self.next_button = QPushButton("Berikutnya")
        self.next_button.setProperty("role", "secondary")
        self.next_button.clicked.connect(self.next_page)
        self.total_label = QLabel("0 baris")
        self.total_label.setProperty("helper", True)
        layout.addWidget(self.prev_button)
        layout.addWidget(self.page_label)
        layout.addWidget(self.next_button)
        layout.addStretch(1)
        layout.addWidget(self.total_label)
        self._sync()

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------
    def page(self) -> int:
        return self._page

    def total_pages(self) -> int:
        return self._total_pages

    def total_items(self) -> int:
        return self._total_items

    def set_total(self, total_items: int, page_size: Optional[int] = None) -> None:
        """Perbarui total item; halaman aktif dijepit ke rentang yang sah."""
        if page_size is not None:
            self.page_size = max(1, int(page_size))
        self._total_items = max(0, int(total_items))
        self._total_pages = max(1, -(-self._total_items // self.page_size))
        self._page = max(1, min(self._page, self._total_pages))
        self._sync()

    def set_page(self, page: int, emit: bool = False) -> None:
        target = max(1, min(int(page), self._total_pages))
        if target == self._page:
            self._sync()
            return
        self._page = target
        self._sync()
        if emit:
            self.page_changed.emit(self._page)

    def reset(self) -> None:
        self._page = 1
        self._sync()

    def slice(self, items: list) -> list:
        """Kembalikan potongan item untuk halaman aktif."""
        start = (self._page - 1) * self.page_size
        return items[start : start + self.page_size]

    # ------------------------------------------------------------------
    # Aksi
    # ------------------------------------------------------------------
    def prev_page(self) -> None:
        self.set_page(self._page - 1, emit=True)

    def next_page(self) -> None:
        self.set_page(self._page + 1, emit=True)

    def _sync(self) -> None:
        self.page_label.setText(f"Halaman {self._page} / {self._total_pages}")
        self.total_label.setText(f"{self._total_items} baris")
        self.prev_button.setEnabled(self._page > 1)
        self.next_button.setEnabled(self._page < self._total_pages)


__all__ = ["DEFAULT_PAGE_SIZE", "Paginator"]
