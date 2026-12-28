from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import Any, Dict, List, Optional

import fitz  # PyMuPDF
from PIL import Image

_OCR_ENGINE = None
_OCR_API = ""

try:
    from rapidocr import RapidOCR as _RapidOCRNew

    _OCR_ENGINE = _RapidOCRNew()
    _OCR_API = "rapidocr_v2"
except Exception:
    try:
        from rapidocr_onnxruntime import RapidOCR as _RapidOCROld

        _OCR_ENGINE = _RapidOCROld()
        _OCR_API = "rapidocr_v1"
    except Exception:
        _OCR_ENGINE = None
        _OCR_API = ""


def _run_rapidocr_on_pixmap(pix: fitz.Pixmap) -> str:
    if _OCR_ENGINE is None:
        return (
            "[PERINGATAN: engine RapidOCR tidak terpasang, "
            "teks halaman scan tidak terbaca secara lokal]"
        )
    img_bytes = pix.tobytes("png")
    result = _OCR_ENGINE(img_bytes)

    if _OCR_API == "rapidocr_v2":
        txts = getattr(result, "txts", None) or []
        return "\n".join(str(t).strip() for t in txts if str(t).strip())

    if isinstance(result, tuple):
        result = result[0]
    if not result:
        return ""
    lines: List[str] = []
    for row in result:
        if len(row) >= 2 and str(row[1]).strip():
            lines.append(str(row[1]).strip())
    return "\n".join(lines)


def _encode_page_jpeg_b64(page: fitz.Page, dpi: int = 150) -> str:
    matrix = fitz.Matrix(dpi / 72.0, dpi / 72.0)
    pix = page.get_pixmap(matrix=matrix, alpha=False)
    try:
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return base64.b64encode(pix.tobytes("jpeg")).decode("ascii")


def extract_pdf_pages(
    pdf_path: Path, on_page: Optional[Any] = None
) -> Dict[str, Any]:
    """
    Mengekstrak teks setiap halaman PDF dengan pembatas halaman eksplisit.
    RapidOCR dijalankan otomatis pada halaman scan murni tanpa text layer.
    """
    doc = fitz.open(pdf_path)
    total_pages = len(doc)
    if total_pages == 0:
        doc.close()
        raise ValueError("File PDF kosong (0 halaman).")

    page_blocks: List[str] = []
    pages_meta: List[Dict[str, Any]] = []
    scan_pages = 0
    low_text_pages = 0

    page1_image_b64 = _encode_page_jpeg_b64(doc[0], dpi=150)

    for idx in range(total_pages):
        page_num = idx + 1
        page = doc[idx]
        raw_text = (page.get_text("text") or "").strip()
        clean_chars = len("".join(raw_text.split()))

        if clean_chars >= 35:
            mode = "digital"
            page_text = raw_text
        else:
            mode = "ocr_scan"
            scan_pages += 1
            matrix = fitz.Matrix(220 / 72.0, 220 / 72.0)
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            page_text = _run_rapidocr_on_pixmap(pix)

        if len("".join(page_text.split())) < 25:
            low_text_pages += 1

        pages_meta.append(
            {
                "page_num": page_num,
                "mode": mode,
                "char_count": len(page_text),
            }
        )
        page_blocks.append(
            f"=== [HALAMAN {page_num} DARI {total_pages}] (mode: {mode}) ===\n{page_text}"
        )
        if on_page is not None:
            on_page(page_num, total_pages, mode)

    doc.close()

    if low_text_pages > 0:
        ocr_quality_score = max(0.65, 0.88 - (low_text_pages / total_pages) * 0.25)
    elif scan_pages > 0:
        ocr_quality_score = 0.88
    else:
        ocr_quality_score = 0.98

    return {
        "total_pages": total_pages,
        "scan_pages": scan_pages,
        "low_text_pages": low_text_pages,
        "ocr_quality_score": round(ocr_quality_score, 2),
        "full_text": "\n\n".join(page_blocks),
        "pages_meta": pages_meta,
        "page1_image_b64": page1_image_b64,
    }
