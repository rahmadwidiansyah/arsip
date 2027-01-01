from __future__ import annotations

from typing import Any, ClassVar

from modules.base import ArchiveModule


class SekreModule(ArchiveModule):
    id: ClassVar[str] = "sekre"
    name: ClassVar[str] = "Sekretariat"
    description: ClassVar[str] = (
        "Pengelolaan arsip Sekretariat: nomor agenda, DIB, dan ekspor TSV KK/DIB "
        "yang kompatibel dengan alur spreadsheet."
    )
    status_label: ClassVar[str] = "Siap dipakai (lokal)"
    order: ClassVar[int] = 20

    def create_page(self, parent: Any = None) -> Any:
        # Halaman UI didaftarkan di lapisan UI (ui.module_pages), bukan di sini,
        # agar paket modul bebas dari PySide6.
        from ui.module_pages import create_page_for

        return create_page_for(self.id, parent=parent)
