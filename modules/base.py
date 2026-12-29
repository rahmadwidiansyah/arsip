"""Antarmuka modul aplikasi desktop."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, ClassVar


@dataclass(frozen=True)
class ModuleInfo:
    id: str
    name: str
    description: str
    status_label: str
    order: int


class ArchiveModule(ABC):
    """Kontrak minimum setiap modul (TU, Sekre, Humas).

    Modul tidak bergantung pada implementasi UI tertentu; ``create_page``
    mengembalikan widget PySide6 yang ditempatkan pada shell utama.
    """

    id: ClassVar[str] = ""
    name: ClassVar[str] = ""
    description: ClassVar[str] = ""
    status_label: ClassVar[str] = ""
    order: ClassVar[int] = 100

    @property
    def info(self) -> ModuleInfo:
        return ModuleInfo(
            id=self.id,
            name=self.name,
            description=self.description,
            status_label=self.status_label,
            order=self.order,
        )

    @abstractmethod
    def create_page(self, parent: Any = None) -> Any:
        """Buat halaman modul untuk shell aplikasi."""
        raise NotImplementedError
