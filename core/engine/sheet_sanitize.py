"""Sanitasi teks untuk Google Sheets/TSV/XLSX dari sumber PDF/AI.

Teks hasil OCR/AI tidak boleh dieksekusi sebagai rumus oleh spreadsheet.
``sanitize_sheet_value`` memberi awalan apostrof pada teks yang diawali
karakter pemicu rumus dan membuang karakter kontrol ilegal; placeholder
tunggal ``"-"`` dibiarkan apa adanya. Aturan ini sama dengan
``core/engine/normalization.py`` agar semua jalur ekspor konsisten.
"""

from __future__ import annotations

from typing import Any

from .normalization import sanitize_spreadsheet_cell


def sanitize_sheet_value(value: Any) -> Any:
    """Sanitasi satu nilai untuk ditulis ke Google Sheets/TSV/XLSX.

    Angka dan tanggal asli diteruskan; teks dibersihkan dari karakter kontrol
    dan diberi awalan apostrof bila berpotensi dianggap rumus (``= + - @``).
    """
    return sanitize_spreadsheet_cell(value)


def sanitize_sheet_rows(rows: list[list]) -> list[list]:
    """Sanitasi seluruh sel dari matriks baris sebelum dikirim ke Sheets API."""
    cleaned: list[list] = []
    for row in rows:
        if not isinstance(row, (list, tuple)):
            cleaned.append([sanitize_sheet_value(row)])
            continue
        cleaned.append([sanitize_sheet_value(cell) for cell in row])
    return cleaned


__all__ = ["sanitize_sheet_rows", "sanitize_sheet_value"]
