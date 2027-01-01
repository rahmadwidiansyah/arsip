"""Normalisasi teks arsip dan pengamanan nilai untuk ekspor spreadsheet."""

from __future__ import annotations

import re
from typing import Any

_FORMULA_PREFIXES = ("=", "+", "-", "@")
_WHITESPACE_RE = re.compile(r"\s+")
_XML_ILLEGAL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _text(value: Any) -> str:
    if value is None:
        return ""
    return _WHITESPACE_RE.sub(" ", str(value).replace("\u00a0", " ")).strip()


def normalize_no_berkas(value: Any) -> str:
    """Nomor berkas tanpa spasi, misalnya ``'312 A'`` atau ``'312 a'`` -> ``'312A'``."""
    return re.sub(r"\s+", "", _text(value)).upper()


def normalize_kode_klasifikasi(value: Any) -> str:
    """Kode klasifikasi tanpa spasi di sekitar titik, contoh ``'PB. 01. 01'``."""
    text = _text(value).upper()
    text = re.sub(r"\s*([./-])\s*", r"\1", text)
    return re.sub(r"\s+", "", text)


def normalize_nomor_surat(value: Any) -> str:
    """Rapikan nomor surat berspasi tanpa mengubah isi angka dan hurufnya.

    Contoh: ``'1233/TU.02 .01/II.3 .1/X II/202 6'`` menjadi
    ``'1233/TU.02.01/II.3.1/XII/2026'`` dan ``'312 A'`` menjadi ``'312A'``.
    """
    text = _text(value)
    if not text:
        return ""
    text = re.sub(r"\s*([/.-])\s*", r"\1", text)
    if re.search(r"[/.]", text) or re.search(r"\d", text):
        text = re.sub(r"\s+", "", text)
    return text


def normalize_document_type(value: Any) -> str:
    return _text(value).upper()


def clean_sheet_text(value: Any) -> Any:
    """Buang karakter kontrol ilegal tanpa menambah apostrof pengaman."""
    if value is None or not isinstance(value, str):
        return value
    return _XML_ILLEGAL_RE.sub("", value)


def _needs_formula_guard(cleaned: str) -> bool:
    stripped = cleaned.lstrip(" \t\r\n")
    if not stripped or stripped == "-":
        return False
    return stripped[:1] in _FORMULA_PREFIXES


def sanitize_spreadsheet_cell(value: Any) -> Any:
    """Cegah formula injection pada sel teks spreadsheet.

    Nilai non-teks (angka, tanggal) dibiarkan apa adanya. Teks yang diawali
    karakter pemicu formula diberi awalan apostrof agar dibaca sebagai teks;
    tanda hubung tunggal ``"-"`` (placeholder lazim) dibiarkan apa adanya.
    """
    if value is None or not isinstance(value, str):
        return value
    cleaned = clean_sheet_text(value)
    if _needs_formula_guard(cleaned):
        return "'" + cleaned
    return cleaned


def sanitize_xlsx_text(value: Any) -> Any:
    """Bersihkan karakter kontrol dan formula injection untuk sel XLSX.

    Sama seperti :func:`sanitize_spreadsheet_cell`, placeholder ``"-"`` tetap
    ditulis sebagai ``"-"`` tanpa apostrof.
    """
    if value is None or not isinstance(value, str):
        return value
    cleaned = clean_sheet_text(value)
    if _needs_formula_guard(cleaned):
        return "'" + cleaned
    return cleaned
