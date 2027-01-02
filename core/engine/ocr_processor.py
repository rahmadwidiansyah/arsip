from __future__ import annotations

import base64
import io
import logging
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import pymupdf  # PyMuPDF
from PIL import Image

logger = logging.getLogger("ocr-arsip.ocr")

_OCR_ENGINE = None
_OCR_API = ""
_OCR_INIT_ATTEMPTED = False
_OCR_INIT_ERROR = ""
_OCR_LOCK = threading.Lock()


class OcrEngineError(RuntimeError):
    """Mesin OCR tidak tersedia atau gagal memproses halaman scan."""


def _coerce_int_or(value: Any, default: int) -> int:
    try:
        if value is None or value == "":
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def _reset_ocr_engine_state() -> None:
    """Kosongkan status inisialisasi; dipakai pengujian atau pemulihan manual."""
    global _OCR_ENGINE, _OCR_API, _OCR_INIT_ATTEMPTED, _OCR_INIT_ERROR
    with _OCR_LOCK:
        _OCR_ENGINE = None
        _OCR_API = ""
        _OCR_INIT_ATTEMPTED = False
        _OCR_INIT_ERROR = ""


def _get_ocr_engine() -> tuple[Any, str]:
    global _OCR_ENGINE, _OCR_API, _OCR_INIT_ATTEMPTED, _OCR_INIT_ERROR

    if _OCR_ENGINE is not None:
        return _OCR_ENGINE, _OCR_API or "rapidocr_v2"

    with _OCR_LOCK:
        if _OCR_ENGINE is not None:
            return _OCR_ENGINE, _OCR_API or "rapidocr_v2"
        if _OCR_INIT_ATTEMPTED:
            raise OcrEngineError(
                _OCR_INIT_ERROR
                or "Mesin OCR RapidOCR tidak tersedia untuk memproses halaman scan."
            )

        _OCR_INIT_ATTEMPTED = True
        errors: List[str] = []

        try:
            from rapidocr import RapidOCR as _RapidOCRNew

            _OCR_ENGINE = _RapidOCRNew()
            _OCR_API = "rapidocr_v2"
            _OCR_INIT_ERROR = ""
            return _OCR_ENGINE, _OCR_API
        except Exception as exc:
            errors.append(f"rapidocr: {exc}")

        try:
            from rapidocr_onnxruntime import RapidOCR as _RapidOCROld

            _OCR_ENGINE = _RapidOCROld()
            _OCR_API = "rapidocr_v1"
            _OCR_INIT_ERROR = ""
            return _OCR_ENGINE, _OCR_API
        except Exception as exc:
            errors.append(f"rapidocr_onnxruntime: {exc}")

        _OCR_ENGINE = None
        _OCR_API = ""
        detail = "; ".join(errors)
        _OCR_INIT_ERROR = (
            "Mesin OCR RapidOCR tidak tersedia atau gagal diinisialisasi. "
            "Pastikan paket 'rapidocr' dan 'onnxruntime' terpasang dengan benar, "
            "lalu jalankan ulang aplikasi. Halaman scan tidak dapat diproses "
            f"tanpa mesin OCR. Detail: {detail[:400]}"
        )
        raise OcrEngineError(_OCR_INIT_ERROR)


def _run_rapidocr_on_pixmap(pix: pymupdf.Pixmap, page_num: Optional[int] = None) -> str:
    engine, api = _get_ocr_engine()
    image_bytes = pix.tobytes("png")
    try:
        result = engine(image_bytes)
    except Exception as exc:
        page_label = f"halaman {page_num}" if page_num else "halaman scan"
        raise OcrEngineError(
            f"OCR {page_label} gagal dijalankan oleh mesin RapidOCR: {exc}. "
            "Periksa kualitas scan atau pemasangan mesin OCR."
        ) from exc

    if api == "rapidocr_v2":
        txts = getattr(result, "txts", None)
        if txts is None and isinstance(result, tuple) and result:
            txts = result[0]
        txts = txts or []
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


def _encode_page_jpeg_b64(page: pymupdf.Page, dpi: int = 150) -> str:
    matrix = pymupdf.Matrix(dpi / 72.0, dpi / 72.0)
    pix = page.get_pixmap(matrix=matrix, alpha=False)
    try:
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return base64.b64encode(pix.tobytes("jpeg")).decode("ascii")


def extract_pdf_pages(pdf_path: Path, on_page: Optional[Any] = None) -> Dict[str, Any]:
    """
    Mengekstrak teks setiap halaman PDF dengan pembatas halaman eksplisit.
    Teks digital dipakai lebih dulu; RapidOCR hanya dijalankan pada halaman
    scan murni tanpa text layer yang memadai.
    """
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"Berkas PDF tidak ditemukan: {path}")
    try:
        doc = pymupdf.open(path)
    except Exception as exc:
        raise ValueError(f"Berkas PDF tidak dapat dibuka: {path} ({exc})") from exc

    try:
        total_pages = len(doc)
        if total_pages == 0:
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
                matrix = pymupdf.Matrix(220 / 72.0, 220 / 72.0)
                pix = page.get_pixmap(matrix=matrix, alpha=False)
                page_text = _run_rapidocr_on_pixmap(pix, page_num=page_num)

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
    finally:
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


LOW_TEXT_CLASSES = ("foto", "lampiran", "kosong", "scan_buram")
_LOW_TEXT_CHAR_THRESHOLD = 25


def _page_image_b64(pdf_path: Path, page_num: int, ocr_result: Dict[str, Any]) -> str:
    """Gambar halaman tertentu (b64). Halaman 1 memakai hasil extract bila ada."""
    if page_num == 1 and ocr_result.get("page1_image_b64"):
        return ocr_result["page1_image_b64"]
    doc = pymupdf.open(str(pdf_path))
    try:
        page = doc[page_num - 1]
        return _encode_page_jpeg_b64(page, dpi=150)
    finally:
        doc.close()


def _default_vision_classifier(
    settings: Dict[str, Any],
) -> Callable[[str, Dict[str, Any]], str]:
    """Klasifikasi halaman minim teks memakai model vision (jika tersedia)."""

    def classify(image_b64: str, s: Dict[str, Any]) -> str:
        from .llm_adapter import call_llm_json

        prompt = (
            "Klasifikasikan satu halaman dokumen arsip ini ke tepat SATU kelas di antara: "
            "foto (halaman berisi foto/gambar), lampiran (halaman lampiran/dokumen pelengkap), "
            "kosong (halaman kosong), scan_buram (scan teks yang buram/patah dan sulit dibaca). "
            'Jawab hanya JSON: {"kelas": "foto|lampiran|kosong|scan_buram"}.'
        )
        data = call_llm_json(
            system_prompt="Kamu pengklasifikasi halaman dokumen arsip. Jawab JSON valid saja.",
            user_prompt=prompt,
            settings=s,
            image_b64=image_b64,
        )
        data = data if isinstance(data, dict) else {}
        return str(data.get("kelas") or data.get("class") or "").strip().lower()

    return classify


def classify_low_text_pages(
    pdf_path: Path,
    ocr_result: Dict[str, Any],
    settings: Dict[str, Any],
    classifier_fn: Optional[Callable[[str, Dict[str, Any]], str]] = None,
) -> Dict[str, Any]:
    """Golokkan halaman minim teks via vision menjadi foto|lampiran|kosong|scan_buram.

    Hanya kelas ``scan_buram`` menurunkan ``ocr_quality_score``; halaman yang
    benar-benar foto/lampiran/kosong tidak dikenai penalti. Bila model vision
    tidak tersedia/offline, skor konservatif dipertahankan dan halaman tetap
    ditandai lewat validator (fallback aman).
    """
    total_pages = _coerce_int_or(ocr_result.get("total_pages"), 1)
    pages_meta = ocr_result.get("pages_meta") or []
    low_pages = [
        m
        for m in pages_meta
        if _coerce_int_or(m.get("char_count"), 0) < _LOW_TEXT_CHAR_THRESHOLD
    ]

    if classifier_fn is None:
        classifier_fn = _default_vision_classifier(settings)

    page_classes: Dict[int, str] = {}
    scan_buram = 0
    try:
        for m in low_pages:
            page_num = _coerce_int_or(m.get("page_num"), 0)
            img = _page_image_b64(pdf_path, page_num, ocr_result)
            cls = str(classifier_fn(img, settings) or "").strip().lower()
            if cls not in LOW_TEXT_CLASSES:
                cls = "scan_buram"  # tidak dikenal -> perlakukan konservatif
            page_classes[page_num] = cls
            if cls == "scan_buram":
                scan_buram += 1
    except Exception:
        # Vision tidak tersedia/gagal: pertahankan skor konservatif, tandai belum terklasifikasi.
        logger.debug(
            "Klasifikasi halaman via vision gagal, pakai skor konservatif",
            exc_info=True,
        )
        ocr_result["page_classes"] = {}
        ocr_result["scan_buram_pages"] = 0
        ocr_result["classified"] = False
        return ocr_result

    if scan_buram == 0:
        ocr_result["ocr_quality_score"] = 0.98
    else:
        ocr_result["ocr_quality_score"] = round(
            max(0.65, 0.88 - (scan_buram / total_pages) * 0.25), 2
        )
    ocr_result["page_classes"] = page_classes
    ocr_result["scan_buram_pages"] = scan_buram
    ocr_result["classified"] = True
    return ocr_result
