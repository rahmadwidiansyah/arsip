"""Layanan domain modul Tata Usaha (TU), terpisah dari FastAPI dan UI.

Semua logika kerja TU (job, review, penyimpanan DIB, ekspor XLSX/TSV,
pipeline OCR/AI) terkumpul di sini. Endpoint web lama di ``src/app.py``
dan antarmuka desktop Fase 3 memanggil kelas ini, sehingga perilaku
tetap sama tanpa menggandaskan logika pada lapisan HTTP.

Modul berat (OCR, agent AI) diimpor lewat fungsi yang terkait agar
proses UI tidak memuat mesin OCR hanya untuk daftar job.
"""

from __future__ import annotations

import logging

import time
from typing import Any, Dict, List, Optional

from core.engine.config import OUTPUT_XLSX_FILE, load_settings
from core.field_rules import summary_text, validate_tu_payload
from core.engine.dib_export import (
    build_tsv_from_db,
    build_tsv_from_rows,
    export_workbook_from_db,
    get_output_state_from_db,
    reset_output_data,
    save_payload_to_db,
)
from modules import job_service
from core.engine.jobs import (
    STATUS_COMPLETED,
    STATUS_REVIEW,
    append_event,
    cleanup_jobs,
    delete_job,
    get_job,
    list_dib_rows_sorted,
    list_file_index,
    list_jobs,
    recover_orphaned_running_jobs,
    retry_job,
    set_cancelled,
    set_failed,
    set_label,
    set_review,
    update_job,
    claim_next_job,
)
from core.engine.master_loader import load_master_data
from core.engine.xlsx_exporter import FIRST_DATA_ROW


logger = logging.getLogger("ocr-arsip.tu.service")


class TuServiceError(RuntimeError):
    """Kesalahan umum layanan TU."""


class TuNotFoundError(TuServiceError, LookupError):
    """Objek (job, dsb.) tidak ditemukan."""


class TuInvalidStateError(TuServiceError, RuntimeError):
    """Status job tidak mengizinkan aksi yang diminta."""


def _required_guard(payload: Dict[str, Any]) -> None:
    """Validasi field wajib payload review (aturan sama dengan UI)."""
    problems = validate_tu_payload(payload)
    if problems:
        raise TuInvalidStateError("Data belum lengkap: " + summary_text(problems))


class TuService:
    """API domain modul Tata Usaha untuk UI dan endpoint lama."""

    def __init__(self, settings_path: Optional[Any] = None) -> None:
        # Dipertahankan agar layanan bisa diarahkan ke berkas setting test.
        self._settings_path = settings_path

    # ------------------------------------------------------------------
    # Data awal (init)
    # ------------------------------------------------------------------
    def get_init_data(self) -> Dict[str, Any]:
        """Setara GET /api/init: pengaturan, master, status output, Telegram."""
        from core.engine import notifications as telegram_notifier

        settings = load_settings(path=self._settings_path)
        master = load_master_data()
        state = get_output_state_from_db()
        return {
            "settings": dict(settings),
            "classifications": master["classifications"],
            "units": master["units"],
            "indexes2": master["indexes2"],
            "telegram": telegram_notifier.get_public_settings(),
            "master_warning": (master.get("warnings") or [""])[0],
            "state": state,
        }

    def get_master_data(self) -> Dict[str, Any]:
        return load_master_data()

    def get_state(self) -> Dict[str, Any]:
        return get_output_state_from_db()

    # ------------------------------------------------------------------
    # Job
    # ------------------------------------------------------------------
    def create_job(
        self,
        source: str = "",
        name: str = "",
        no_berkas_override: str = "",
        force_redownload: bool = False,
        drive_url: str = "",
    ) -> Dict[str, Any]:
        raw = str(source or drive_url or "").strip()
        if not raw:
            raise TuServiceError(
                "Sumber PDF kosong. Isi tautan Google Drive atau pilih file PDF lokal."
            )
        try:
            return job_service.create_job_for_source(
                job_service.MODULE_TU,
                source=raw,
                name=name,
                no_berkas_override=no_berkas_override,
                force_redownload=force_redownload,
            )
        except job_service.BatchValidationError as exc:
            raise ValueError(str(exc)) from exc

    def create_jobs_batch(self, entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Buat job untuk entri valid; baris gagal tidak membatalkan baris lain.

        Bila seluruh entri gagal, error pertama dilempar agar pemanggilan satu
        entri tidak valid tetap memberi umpan balik jelas (kompatibel lama).
        """
        result = job_service.create_jobs_batch_detailed(
            entries or [], module=job_service.MODULE_TU
        )
        self.last_batch_errors = result["failed"]
        self.last_batch_results = result["results"]
        if not result["jobs"] and result["failed"]:
            failure = result["failed"][0]
            exc = failure.get("exception")
            if isinstance(exc, TuServiceError):
                raise exc
            if failure.get("error") == "Format entri batch tidak valid.":
                raise TuServiceError("Format entri batch tidak valid.")
            if isinstance(exc, Exception):
                raise ValueError(str(exc)) from exc
            raise ValueError(str(failure.get("error") or "Gagal membuat tugas."))
        return result["jobs"]

    def list_jobs(
        self,
        limit: int = 50,
        include_events: bool = False,
        module: Optional[str] = job_service.MODULE_TU,
    ) -> List[Dict[str, Any]]:
        return list_jobs(limit=limit, include_events=include_events, module=module)

    def get_job(self, job_id: str) -> Dict[str, Any]:
        job = get_job(job_id)
        if job is None:
            raise TuNotFoundError("Job tidak ditemukan.")
        return job

    def file_index(
        self, module: Optional[str] = job_service.MODULE_TU
    ) -> Dict[str, Dict[str, Any]]:
        return list_file_index(module=module)

    def update_label(self, job_id: str, label: str) -> Dict[str, Any]:
        job = set_label(job_id, label.strip())
        if job is None:
            raise TuNotFoundError("Job tidak ditemukan.")
        return job

    def cancel_job(self, job_id: str) -> Dict[str, Any]:
        if not set_cancelled(job_id):
            raise TuInvalidStateError("Job tidak bisa dibatalkan pada status saat ini.")
        job = get_job(job_id)
        if job is None:
            raise TuNotFoundError("Job tidak ditemukan.")
        return job

    def retry_job(self, job_id: str) -> Dict[str, Any]:
        if not retry_job(job_id):
            raise TuInvalidStateError("Job tidak bisa diulang pada status saat ini.")
        job = get_job(job_id)
        if job is None:
            raise TuNotFoundError("Job tidak ditemukan.")
        return job

    def delete_job(self, job_id: str) -> None:
        if not delete_job(job_id):
            raise TuNotFoundError("Job tidak ditemukan.")

    def cleanup_jobs(
        self, statuses: Optional[List[str]] = None, remove_cache: bool = True
    ) -> Dict[str, Any]:
        return cleanup_jobs(
            statuses or ["completed"],
            remove_cache=remove_cache,
            module=job_service.MODULE_TU,
        )

    def claim_next_job(self) -> Optional[Dict[str, Any]]:
        """Worker mengambil job antrean berikutnya secara atomik."""
        return claim_next_job()

    def recover_orphaned_jobs(self) -> int:
        """Job ``running`` yatim dikembalikan ke antrean saat aplikasi dibuka."""
        return recover_orphaned_running_jobs()

    def set_review(
        self, job_id: str, result: Dict[str, Any], ocr_meta: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        return set_review(job_id, result, ocr_meta)

    def set_failed(self, job_id: str, message: str) -> Optional[Dict[str, Any]]:
        return set_failed(job_id, message)

    # ------------------------------------------------------------------
    # Simpan hasil review (DIB)
    # ------------------------------------------------------------------
    def _persist_job_payload(
        self, job_id: str, payload: Dict[str, Any], enforce_required: bool = True
    ) -> Dict[str, Any]:
        payload = dict(payload)
        if enforce_required:
            _required_guard(payload)
        job_before = get_job(job_id)
        if (
            not payload.get("document_id")
            and job_before
            and job_before.get("document_id")
        ):
            payload["document_id"] = job_before.get("document_id")
        result = save_payload_to_db(job_id, payload)
        update_job(
            job_id,
            status=STATUS_COMPLETED,
            stage=STATUS_COMPLETED,
            progress=100,
            stage_detail="Tersimpan di database",
            review_payload=payload,
            finished_at=time.time(),
        )
        append_event(
            job_id, STATUS_COMPLETED, STATUS_COMPLETED, "Berkas tersimpan di database"
        )
        job = get_job(job_id)
        if job is not None:
            result["job"] = job
        return result

    def save_job(self, job_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Simpan hasil review job berstatus ``review`` ke DIB."""
        job = get_job(job_id)
        if job is None:
            raise TuNotFoundError("Job tidak ditemukan.")
        if job["status"] != STATUS_REVIEW:
            raise TuInvalidStateError("Job belum siap disimpan.")
        payload = dict(payload)
        if not payload.get("drive_url"):
            payload["drive_url"] = job.get("drive_url", "")
        if not payload.get("document_id") and job.get("document_id"):
            payload["document_id"] = job.get("document_id")
        return self._persist_job_payload(job_id, payload)

    def build_result_payload(self, job: Dict[str, Any]) -> Dict[str, Any]:
        """Rakit payload DIB dari hasil ekstraksi job + pengaturan bawaan."""
        settings = load_settings(path=self._settings_path)
        result = job.get("result") or {}
        items = result.get("items") or []
        if not items:
            raise TuInvalidStateError("Hasil ekstraksi tidak memuat item dokumen.")
        for index, item in enumerate(items, start=1):
            if not str(item.get("tanggal_iso") or "").strip():
                raise TuInvalidStateError(f"Item ke-{index} belum memiliki tanggal.")
            if not str(item.get("uraian_informasi") or "").strip():
                raise TuInvalidStateError(
                    f"Item ke-{index} belum memiliki uraian informasi."
                )
        return {
            "no_berkas": str(result.get("no_berkas") or "").strip(),
            "kode_klasifikasi": str(result.get("kode_klasifikasi") or "").strip(),
            "indeks_2": str(result.get("indeks_2") or "").strip(),
            "suggested_indeks_1": str(result.get("suggested_indeks_1") or "").strip(),
            "save_new_index2": bool(result.get("is_new_index2")),
            "tingkat_perkembangan": settings.get("default_development", "Copy"),
            "unit_pengolah": settings.get("default_unit", "Kasubbag TU"),
            "lokasi_simpan": settings.get("default_location", "Ruang Subbag TU"),
            "no_rak": settings.get("default_rack", "1"),
            "no_box": "",
            "no_folder": "",
            "drive_url": job.get("drive_url", ""),
            "document_id": job.get("document_id"),
            "row_override": None,
            "items": items,
        }

    def save_job_result(self, job_id: str) -> Dict[str, Any]:
        """Simpan hasil ekstraksi job apa adanya (tanpa koreksi user)."""
        job = get_job(job_id)
        if job is None:
            raise TuNotFoundError("Job tidak ditemukan.")
        if job["status"] != STATUS_REVIEW:
            raise TuInvalidStateError("Job belum siap disimpan.")
        payload = self.build_result_payload(job)
        return self._persist_job_payload(job_id, payload)

    def save_record(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Simpan payload DIB tanpa job (alur lama /api/save-record)."""
        return save_payload_to_db("", dict(payload))

    def list_saved_rows(self, page: int = 1, per_page: int = 50) -> Dict[str, Any]:
        all_rows = list_dib_rows_sorted()
        total = len(all_rows)
        per_page = max(1, min(per_page, 200))
        page = max(1, page)
        total_pages = max(1, (total + per_page - 1) // per_page)
        page = min(page, total_pages)
        start = (page - 1) * per_page
        end = start + per_page
        rows = all_rows[start:end]
        numbered = [
            {**row, "row_number": FIRST_DATA_ROW + start + idx}
            for idx, row in enumerate(rows)
        ]
        return {
            "rows": numbered,
            "total": total,
            "page": page,
            "per_page": per_page,
            "total_pages": total_pages,
        }

    def build_tsv(
        self,
        separator: str = "semicolon",
        row_from: Optional[int] = None,
        row_to: Optional[int] = None,
    ) -> Dict[str, Any]:
        tsv = build_tsv_from_db(separator, row_from=row_from, row_to=row_to)
        return {
            "tsv": tsv,
            "row_count": len(tsv.splitlines()) if tsv else 0,
        }

    def build_tsv_for_rows(
        self,
        rows: List[Dict[str, Any]],
        separator: str = "semicolon",
    ) -> Dict[str, Any]:
        """Bangun TSV 20 kolom hanya dari baris-baris yang dipilih."""
        tsv = build_tsv_from_rows(rows, separator)
        return {
            "tsv": tsv,
            "row_count": len(tsv.splitlines()) if tsv else 0,
        }

    def export_workbook(self) -> str:
        """Bangun ulang workbook output dari database; kembalikan jalur file."""
        path = export_workbook_from_db()
        return str(path or OUTPUT_XLSX_FILE)

    def reset_output(self) -> Dict[str, Any]:
        """Kosongkan file output XLSX; baris database tetap tersimpan."""
        return reset_output_data()

    # ------------------------------------------------------------------
    # Pipeline OCR/AI (dipakai proses sinkron dan worker)
    # ------------------------------------------------------------------
    def process_url(
        self,
        drive_url: str,
        no_berkas_override: str = "",
        force_redownload: bool = False,
    ) -> Dict[str, Any]:
        """Jalankan download, OCR, AI, dan validasi secara sinkron."""
        from core.engine.archive_agent import run_extraction_agent
        from core.engine.drive_fetcher import download_pdf_from_drive
        from core.engine.ocr_processor import extract_pdf_pages
        from core.engine.validator import validate_extraction

        settings = load_settings(path=self._settings_path)
        pdf_path, file_id, canonical_url = download_pdf_from_drive(
            drive_url, force_redownload=force_redownload
        )
        document_id = None
        try:
            from core.documents import (
                SOURCE_DRIVE,
                SOURCE_LOCAL,
                store_document_from_file,
            )
            from core.engine.drive_fetcher import resolve_pdf_name

            doc = store_document_from_file(
                pdf_path,
                original_name=resolve_pdf_name(file_id, canonical_url),
                source_type=SOURCE_LOCAL
                if str(drive_url).startswith("local://")
                else SOURCE_DRIVE,
                source_url=canonical_url,
            )
            document_id = int(doc["id"])
        except Exception:  # noqa: BLE001
            logger.exception("Gagal menyimpan dokumen permanen TU: %s", pdf_path)
            document_id = None
        ocr_result = extract_pdf_pages(pdf_path)
        extraction = run_extraction_agent(
            ocr_result=ocr_result,
            drive_url=canonical_url,
            settings=settings,
            no_berkas_override=no_berkas_override,
        )
        validated = validate_extraction(extraction, ocr_result, settings)
        return {
            "file_id": file_id,
            "document_id": document_id,
            "drive_url": canonical_url,
            "ocr_meta": {
                "total_pages": ocr_result["total_pages"],
                "scan_pages": ocr_result["scan_pages"],
                "low_text_pages": ocr_result["low_text_pages"],
                "ocr_quality_score": ocr_result["ocr_quality_score"],
                "full_text": ocr_result["full_text"],
            },
            "result": validated,
        }

    def run_job_pipeline(self, job: Dict[str, Any], progress: Any) -> None:
        """Proses satu job di antrean: download, OCR, AI, validasi, review.

        Dipanggil worker; tidak menyentuh HTTP. Error disimpan ke job.
        """
        from core.engine.pipeline import run_pipeline

        job_id = job["id"]
        try:
            result, ocr_meta = run_pipeline(job, progress)
            set_review(job_id, result, ocr_meta)
        except Exception as exc:  # noqa: BLE001 - simpan pesan ke job
            set_failed(job_id, str(exc))


# Instansi default dipakai endpoint web dan (nanti) UI desktop.
service = TuService()

__all__ = [
    "TuService",
    "TuServiceError",
    "TuNotFoundError",
    "TuInvalidStateError",
    "service",
]
