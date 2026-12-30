from __future__ import annotations

from typing import Any, ClassVar

from modules.base import ArchiveModule


class HumasModule(ArchiveModule):
    id: ClassVar[str] = "humas"
    name: ClassVar[str] = "Humas"
    description: ClassVar[str] = (
        "Modul Hubungan Masyarakat. Integrasi dan alur kerja Humas akan "
        "direncanakan pada fase berikutnya."
    )
    status_label: ClassVar[str] = "Kartu persiapan"
    order: ClassVar[int] = 30

    def create_page(self, parent: Any = None) -> Any:
        from ui.pages.humas_page import HumasPage

        return HumasPage(parent=parent)
