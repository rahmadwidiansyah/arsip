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
        from ui.pages.sekre_page import SekrePage

        return SekrePage(parent=parent)
