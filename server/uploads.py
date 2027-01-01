"""Validasi unggahan PDF untuk server: ukuran, tipe, dan jumlah halaman."""

from __future__ import annotations

from typing import NamedTuple

import pymupdf

from . import config

PDF_MAGIC = b"%PDF-"


class UploadError(ValueError):
    """Berkas unggahan tidak valid."""


class PdfInfo(NamedTuple):
    pages: int
    bytes_size: int
    text_chars: int


def validate_pdf(data: bytes) -> PdfInfo:
    """Periksa batas ukuran/tipe/halaman; kembalikan info dasar PDF."""
    size = len(data or b"")
    if size == 0:
        raise UploadError("Berkas kosong.")
    if size > config.MAX_UPLOAD_BYTES:
        raise UploadError(
            f"Berkas terlalu besar ({size / (1024 * 1024):.1f} MB); "
            f"maksimal {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB."
        )
    if not data.startswith(PDF_MAGIC):
        raise UploadError("Berkas bukan PDF valid.")

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:  # noqa: BLE001 - berkas rusak apapun = tolak
        raise UploadError("PDF tidak dapat dibaca.") from exc
    try:
        pages = int(doc.page_count)
        if pages <= 0:
            raise UploadError("PDF tidak memiliki halaman.")
        if pages > config.MAX_PDF_PAGES:
            raise UploadError(
                f"PDF melebihi {config.MAX_PDF_PAGES} halaman ({pages} halaman)."
            )
        text_chars = sum(len(page.get_text("text") or "") for page in doc)
    finally:
        doc.close()

    return PdfInfo(pages=pages, bytes_size=size, text_chars=text_chars)


def safe_filename(name: str) -> str:
    """Nama berkas aman: buang jalur/karakter berbahaya, batasi panjang."""
    text = str(name or "").strip()
    # Ambil nama berkas saja (anti path traversal).
    text = text.replace("\\", "/").rsplit("/", 1)[-1]
    cleaned_chars = []
    for char in text:
        if char.isalnum() or char in {" ", ".", "-", "_"}:
            cleaned_chars.append(char)
        else:
            cleaned_chars.append("_")
    cleaned = "".join(cleaned_chars).strip(" ._")
    if not cleaned:
        cleaned = "dokumen.pdf"
    if not cleaned.lower().endswith(".pdf"):
        cleaned += ".pdf"
    return cleaned[:180]


__all__ = ["PdfInfo", "UploadError", "safe_filename", "validate_pdf"]
