"""Pemeriksaan berkas referensi master tanpa membuat aplikasi gagal dibuka."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .paths import MASTER_XLSX_FILE

MASTER_GUIDANCE = (
    "Letakkan workbook master di config/master_reference.xlsx. "
    "Workbook ini memuat sheet Master Klas JRA SKKAAD, Master UP, "
    "Master Indeks 2, dan Master DIB. Setelah file tersedia, buka kembali aplikasi."
)


@dataclass(frozen=True)
class MasterReferenceStatus:
    exists: bool
    path: Path
    message: str
    guidance: str


def check_master_reference(path: Optional[Path] = None) -> MasterReferenceStatus:
    target = Path(path or MASTER_XLSX_FILE)
    if target.exists():
        return MasterReferenceStatus(
            exists=True,
            path=target,
            message=f"Master referensi tersedia di {target}.",
            guidance="",
        )
    return MasterReferenceStatus(
        exists=False,
        path=target,
        message="Master referensi belum ditemukan.",
        guidance=MASTER_GUIDANCE,
    )
