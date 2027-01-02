"""Pipeline ekstraksi bertahap yang dipanggil worker."""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, Tuple

from .archive_agent import run_extraction_agent
from .config import load_settings
from .drive_fetcher import download_pdf_from_drive, resolve_pdf_name, resolve_pdf_source
from .jobs import (
    STAGE_ANALYZING,
    STAGE_DOWNLOADING,
    STAGE_EXTRACTING,
    STAGE_VALIDATING,
    update_job,
)
from .llm_adapter import get_last_routing
from .ocr_processor import classify_low_text_pages, extract_pdf_pages
from .validator import validate_extraction

ProgressCallback = Callable[[str, int, str], None]

logger = logging.getLogger("ocr-arsip.pipeline")


def run_pipeline(
    job: Dict[str, Any], progress: ProgressCallback
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Jalankan download, OCR, AI, dan validasi. Mengembalikan (result, ocr_meta)."""
    job_id = job["id"]
    settings = load_settings()

    source = str(job.get("drive_url") or "")
    if source.startswith("local://"):
        progress(STAGE_DOWNLOADING, 10, "Menyiapkan file PDF lokal")
        pdf_path, file_id, canonical_url = resolve_pdf_source(source)
    else:
        progress(STAGE_DOWNLOADING, 10, "Mengunduh PDF dari Google Drive")
        pdf_path, file_id, canonical_url = download_pdf_from_drive(
            source, force_redownload=bool(job.get("force_redownload"))
        )
    pdf_name = resolve_pdf_name(file_id, source)
    document_id = job.get("document_id")
    try:
        from core.documents import SOURCE_DRIVE, SOURCE_LOCAL, store_document_from_file

        doc = store_document_from_file(
            pdf_path,
            original_name=pdf_name,
            source_type=SOURCE_LOCAL if source.startswith("local://") else SOURCE_DRIVE,
            source_url=canonical_url,
        )
        document_id = int(doc["id"])
    except Exception:  # noqa: BLE001 - job lama tanpa tabel documents tetap bisa lanjut
        # Jangan silent: pratinjau permanen bergantung pada salinan ini.
        logger.exception("Gagal menyimpan dokumen permanen untuk job %s", job_id)
        document_id = int(document_id) if document_id else None
    # Nama tugas yang diisi pengguna tidak boleh tertimpa nama berkas; nama
    # berkas asli disimpan di ocr_meta untuk kolom "berkas" pada review.
    keep_name = str(job.get("name") or "").strip()
    if not keep_name or keep_name.startswith("Menyiapkan "):
        keep_name = pdf_name
    update_job(
        job_id,
        file_id=file_id,
        name=keep_name,
        document_id=document_id,
        task_label=pdf_name,
    )

    progress(STAGE_EXTRACTING, 15, "Memulai ekstraksi teks per halaman")

    def on_page(page_num: int, total: int, mode: str) -> None:
        pct = 15 + int(40 * page_num / max(1, total))
        mode_label = "OCR scan" if mode == "ocr_scan" else "teks digital"
        progress(
            STAGE_EXTRACTING, pct, f"Halaman {page_num} dari {total} ({mode_label})"
        )

    ocr_result = extract_pdf_pages(pdf_path, on_page=on_page)
    if document_id:
        try:
            from core.documents import update_document_pages

            update_document_pages(document_id, int(ocr_result.get("total_pages") or 0))
        except Exception:  # noqa: BLE001
            logger.warning(
                "Gagal memperbarui jumlah halaman dokumen %s",
                document_id,
                exc_info=True,
            )

    # Golokkan halaman minim teks via vision bila tersedia; hanya 'scan_buram'
    # yang menurunkan skor OCR. Offline/non-vision fallback aman (flag review).
    if ocr_result.get("low_text_pages"):
        progress(STAGE_EXTRACTING, 45, "Menggolongkan halaman minim teks (vision)")
        classify_low_text_pages(pdf_path, ocr_result, settings)

    progress(STAGE_ANALYZING, 60, "Mengirim dokumen ke AI Agent")
    extraction = run_extraction_agent(
        ocr_result=ocr_result,
        drive_url=canonical_url,
        settings=settings,
        no_berkas_override=job.get("no_berkas_override") or "",
    )

    routing = get_last_routing() or {}
    if routing.get("status") == "success":
        ai_detail = (
            f"AI: {routing.get('selected_account')} / {routing.get('selected_model')}"
        )
        if routing.get("fallback_from"):
            ai_detail += f" (fallback dari {routing['fallback_from']})"
        progress(STAGE_ANALYZING, 85, ai_detail)
        update_job(job_id, routing=routing)
    else:
        update_job(job_id, routing=routing)

    progress(STAGE_VALIDATING, 90, "Memeriksa flag, confidence, dan jumlah halaman")
    validated = validate_extraction(extraction, ocr_result, settings)

    ocr_meta: Dict[str, Any] = {
        "total_pages": ocr_result["total_pages"],
        "scan_pages": ocr_result["scan_pages"],
        "low_text_pages": ocr_result["low_text_pages"],
        "ocr_quality_score": ocr_result["ocr_quality_score"],
        "full_text": ocr_result["full_text"],
        "pages_meta": ocr_result.get("pages_meta", []),
        "pdf_name": pdf_name,
        "drive_url": canonical_url,
        "file_id": file_id,
        "document_id": document_id,
    }
    return validated, ocr_meta
