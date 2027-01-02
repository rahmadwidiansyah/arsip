"""Worker job OCR Arsip dan pengendali proses multiprocessing untuk aplikasi desktop."""

from __future__ import annotations

import logging
import multiprocessing
import signal
import threading
import time
import traceback
from typing import Any, Optional

from core.engine.jobs import (
    MODULE_SEKRE,
    MODULE_TU,
    STATUS_CANCELLED,
    append_event,
    claim_next_job,
    get_job,
    normalize_module,
    recover_orphaned_running_jobs,
    set_failed,
    set_review,
    update_job,
    update_progress,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("ocr-arsip.worker")

_STOP = False


class CancelledError(RuntimeError):
    pass


def _handle_signal(_signum, _frame):  # type: ignore[no-untyped-def]
    global _STOP
    _STOP = True


def _ensure_not_cancelled(job_id: str) -> None:
    current = get_job(job_id, include_events=False)
    if current and current["status"] == STATUS_CANCELLED:
        raise CancelledError("Job dibatalkan pengguna")


def _run_tu_pipeline(
    job: dict[str, Any], progress: Any
) -> tuple[dict[str, Any], dict[str, Any]]:
    from core.engine.pipeline import run_pipeline

    return run_pipeline(job, progress)


def _run_sekre_pipeline(
    job: dict[str, Any], progress: Any
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Jalankan pipeline Sekre melalui antrean/worker yang sama dengan TU."""
    from modules.sekre.service import service as sekre_service
    from core.engine.drive_fetcher import (
        download_pdf_from_drive,
        resolve_pdf_name,
        resolve_pdf_source,
    )

    job_id = str(job.get("id") or "")
    source = str(job.get("drive_url") or "")
    if source.startswith("local://"):
        progress("download", 10, "Menyiapkan file PDF lokal")
        pdf_path, file_id, canonical_url = resolve_pdf_source(source)
        drive_url = ""
    else:
        progress("download", 10, "Mengunduh PDF dari Google Drive")
        pdf_path, file_id, canonical_url = download_pdf_from_drive(
            source, force_redownload=bool(job.get("force_redownload"))
        )
        drive_url = canonical_url if str(canonical_url).startswith("http") else source

    display_name = resolve_pdf_name(file_id, drive_url or source)
    keep_name = str(job.get("name") or "").strip()
    if not keep_name or keep_name.startswith("Menyiapkan "):
        keep_name = display_name
    update_job(job_id, file_id=file_id, name=keep_name, task_label=display_name)

    def on_progress(stage: str, pct: int, detail: str) -> None:
        progress(stage, pct, detail)

    import inspect

    try:
        params = inspect.signature(sekre_service.process_pdf).parameters
        accepts_kwargs = any(
            param.kind is inspect.Parameter.VAR_KEYWORD for param in params.values()
        )
        accepts_progress = "progress" in params or accepts_kwargs
    except (TypeError, ValueError):
        params = {}
        accepts_kwargs = True
        accepts_progress = True
    accepts_override = "no_berkas_override" in params if not accepts_kwargs else True
    override_kwargs = (
        {"no_berkas_override": str(job.get("no_berkas_override") or "").strip()}
        if accepts_override
        else {}
    )
    if accepts_progress:
        raw_result = sekre_service.process_pdf(
            str(pdf_path),
            source_name=display_name,
            drive_url=drive_url,
            progress=on_progress,
            **override_kwargs,
        )
    else:
        raw_result = sekre_service.process_pdf(
            str(pdf_path),
            source_name=display_name,
            drive_url=drive_url,
            **override_kwargs,
        )
    result_payload = dict(raw_result or {})
    bundle = dict(result_payload.get("bundle") or {})
    document_id = result_payload.get("document_id") or bundle.get("document_id")
    try:
        doc_id = int(document_id) if document_id not in (None, "") else None
    except (TypeError, ValueError):
        doc_id = None
    if doc_id is not None and not bundle.get("document_id"):
        bundle["document_id"] = doc_id

    progress("validate", 90, "Menyimpan hasil Sekre ke data lokal")
    saved = sekre_service.auto_save_bundle(bundle, pdf_path=str(pdf_path))
    bundle_id = (saved or {}).get("bundle_id")
    if bundle_id not in (None, "") and not bundle.get("id"):
        bundle["id"] = bundle_id
    result = dict(result_payload.get("result") or {})
    result["bundle_id"] = bundle_id
    result["agenda_number"] = bundle.get("agenda_number")
    ocr_meta = dict(result_payload.get("ocr_meta") or {})
    ocr_meta.update(
        {
            "pdf_name": display_name,
            "drive_url": drive_url,
            "file_id": file_id,
            "document_id": doc_id,
        }
    )
    update_job(job_id, file_id=file_id, name=keep_name, document_id=doc_id)
    _ensure_not_cancelled(job_id)
    set_review(job_id, result, ocr_meta)
    update_job(job_id, review_payload=bundle)
    return result, ocr_meta


def process_job(job: dict[str, Any]) -> None:
    job_id = job["id"]
    module = normalize_module(job.get("module") or MODULE_TU)

    def progress(stage: str, pct: int, detail: str) -> None:
        _ensure_not_cancelled(job_id)
        update_progress(job_id, stage, pct, detail)
        append_event(job_id, stage, "running", detail)
        logger.info(
            "job=%s module=%s stage=%s progress=%d detail=%s",
            job_id,
            module,
            stage,
            pct,
            detail,
        )

    try:
        from core.engine.notifications import notify_failed, notify_finished

        if module == MODULE_SEKRE:
            result, ocr_meta = _run_sekre_pipeline(job, progress)
            review_detail = "Hasil Sekre siap diperiksa user"
        else:
            result, ocr_meta = _run_tu_pipeline(job, progress)
            review_detail = "Hasil siap diperiksa user"
        _ensure_not_cancelled(job_id)
        # Pipeline TU dan Sekre sudah memanggil set_review/update_job masing-masing;
        # set_review idempoten untuk menjaga kompatibilitas pipeline TU lama.
        if module != MODULE_SEKRE:
            set_review(job_id, result, ocr_meta)
        append_event(job_id, "review", "review", review_detail)
        logger.info("job=%s module=%s berhasil, menunggu review", job_id, module)
        latest_job = get_job(job_id, include_events=False) or job
        notify_finished(latest_job, result, ocr_meta)
    except CancelledError:
        append_event(
            job_id,
            job.get("stage", "queued"),
            STATUS_CANCELLED,
            "Job dibatalkan saat berjalan",
        )
        logger.info("job=%s dibatalkan", job_id)
    except Exception as exc:
        from core.engine.notifications import notify_failed

        message = f"{type(exc).__name__}: {exc}"
        set_failed(job_id, message)
        append_event(job_id, job.get("stage", "queued"), "failed", message[:500])
        logger.error("job=%s gagal: %s\n%s", job_id, message, traceback.format_exc())
        notify_failed(get_job(job_id, include_events=False) or job, message)


def run_worker_forever(
    poll_seconds: float = 1.0,
    stop_event: Any = None,
) -> None:
    global _STOP
    _STOP = False
    from core.db import init_db

    init_db()
    if threading.current_thread() is threading.main_thread():
        for sig_name in ("SIGTERM", "SIGINT"):
            sig = getattr(signal, sig_name, None)
            if sig is None:
                continue
            try:
                signal.signal(sig, _handle_signal)
            except (ValueError, OSError):
                pass
    logger.info("Worker OCR Arsip siap menerima job")

    while not _STOP:
        if stop_event is not None and stop_event.is_set():
            break
        try:
            job: Optional[dict[str, Any]] = claim_next_job()
            if job is None:
                if stop_event is not None:
                    stop_event.wait(poll_seconds)
                else:
                    time.sleep(poll_seconds)
                continue
            process_job(job)
        except Exception:
            logger.exception("Worker loop error, melanjutkan")
            if stop_event is not None:
                stop_event.wait(poll_seconds)
            else:
                time.sleep(poll_seconds)

    logger.info("Worker dihentikan")


def worker_process_main(stop_event: Any, poll_seconds: float = 1.0) -> None:
    run_worker_forever(poll_seconds=poll_seconds, stop_event=stop_event)


class WorkerController:
    """Menjalankan worker di proses terpisah agar UI tetap responsif."""

    def __init__(self, poll_seconds: float = 1.0) -> None:
        self.poll_seconds = poll_seconds
        self._process: Optional[multiprocessing.Process] = None
        self._stop_event: Any = None

    def start(self) -> bool:
        if self.is_running():
            return False
        context = multiprocessing.get_context("spawn")
        self._stop_event = context.Event()
        self._process = context.Process(
            target=worker_process_main,
            args=(self._stop_event, self.poll_seconds),
            name="ocr-arsip-worker",
            daemon=False,
        )
        self._process.start()
        logger.info("Worker dimulai (pid=%s)", self._process.pid)
        return True

    def stop(self, timeout: float = 5.0) -> None:
        process = self._process
        if process is None:
            return
        pid = process.pid
        if self._stop_event is not None:
            self._stop_event.set()
        if process.is_alive():
            process.join(timeout=timeout)
        if process.is_alive():
            process.terminate()
            process.join(timeout=2.0)
        try:
            process.close()
        except ValueError:
            pass
        logger.info("Worker dihentikan (pid=%s)", pid)
        self._process = None
        self._stop_event = None

    def restart(self) -> None:
        self.stop()
        self.start()

    def is_running(self) -> bool:
        return bool(self._process is not None and self._process.is_alive())

    @property
    def pid(self) -> Optional[int]:
        if self._process is None:
            return None
        return self._process.pid


__all__ = [
    "CancelledError",
    "WorkerController",
    "process_job",
    "recover_orphaned_running_jobs",
    "run_worker_forever",
    "worker_process_main",
]


if __name__ == "__main__":
    multiprocessing.freeze_support()
    run_worker_forever()
