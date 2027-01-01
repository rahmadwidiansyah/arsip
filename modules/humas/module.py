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
        # Halaman UI didaftarkan di lapisan UI (ui.module_pages), bukan di sini,
        # agar paket modul bebas dari PySide6.
        from ui.module_pages import create_page_for

        return create_page_for(self.id, parent=parent)
