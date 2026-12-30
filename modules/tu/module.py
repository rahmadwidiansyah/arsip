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
        from ui.pages.tu_page import TuPage

        return TuPage(parent=parent)
