"""Worker job OCR Arsip. Mengambil satu job dari antrean lalu menjalankan pipeline."""

from __future__ import annotations

import logging
import signal
import time
import traceback
from typing import Any, Optional

from .db import init_db
from .jobs import (
    STATUS_CANCELLED,
    append_event,
    claim_next_job,
    get_job,
    set_failed,
    set_review,
    update_progress,
)
from .notifications import notify_failed, notify_finished
from .pipeline import run_pipeline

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


def process_job(job: dict[str, Any]) -> None:
    job_id = job["id"]

    def progress(stage: str, pct: int, detail: str) -> None:
        _ensure_not_cancelled(job_id)
        update_progress(job_id, stage, pct, detail)
        append_event(job_id, stage, "running", detail)
        logger.info("job=%s stage=%s progress=%d detail=%s", job_id, stage, pct, detail)

    try:
        result, ocr_meta = run_pipeline(job, progress)
        _ensure_not_cancelled(job_id)
        set_review(job_id, result, ocr_meta)
        append_event(job_id, "review", "review", "Hasil siap diperiksa user")
        logger.info("job=%s berhasil, menunggu review", job_id)
        notify_finished(job, result, ocr_meta)
    except CancelledError:
        append_event(job_id, job.get("stage", "queued"), STATUS_CANCELLED, "Job dibatalkan saat berjalan")
        logger.info("job=%s dibatalkan", job_id)
    except Exception as exc:
        message = f"{type(exc).__name__}: {exc}"
        set_failed(job_id, message)
        append_event(job_id, job.get("stage", "queued"), "failed", message[:500])
        logger.error("job=%s gagal: %s\n%s", job_id, message, traceback.format_exc())
        notify_failed(get_job(job_id, include_events=False) or job, message)


def run_worker_forever(poll_seconds: float = 1.5) -> None:
    init_db()
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)
    logger.info("Worker OCR Arsip siap menerima job")

    while not _STOP:
        try:
            job: Optional[dict[str, Any]] = claim_next_job()
            if job is None:
                time.sleep(poll_seconds)
                continue
            process_job(job)
        except Exception:
            logger.exception("Worker loop error, melanjutkan")
            time.sleep(poll_seconds)

    logger.info("Worker dihentikan")


if __name__ == "__main__":
    run_worker_forever()
