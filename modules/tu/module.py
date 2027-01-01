from __future__ import annotations

from typing import Any, ClassVar

from modules.base import ArchiveModule


class TuModule(ArchiveModule):
    id: ClassVar[str] = "tu"
    name: ClassVar[str] = "Tata Usaha"
    description: ClassVar[str] = (
        "Pengelolaan arsip Tata Usaha: PDF Google Drive dan file lokal, OCR, "
        "klasifikasi, review, lalu simpan ke DIB."
    )
    status_label: ClassVar[str] = "Dalam pengembangan"
    order: ClassVar[int] = 10

    def create_page(self, parent: Any = None) -> Any:
        # Halaman UI didaftarkan di lapisan UI (ui.module_pages), bukan di sini,
        # agar paket modul bebas dari PySide6.
        from ui.module_pages import create_page_for

        return create_page_for(self.id, parent=parent)
