"""Worker job OCR Arsip dan pengendali proses multiprocessing untuk aplikasi desktop."""

from __future__ import annotations

import logging
import multiprocessing
import signal
import threading
import time
import traceback
from typing import Any, Optional

from src.jobs import (
    STATUS_CANCELLED,
    append_event,
    claim_next_job,
    get_job,
    recover_orphaned_running_jobs,
    set_failed,
    set_review,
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


def process_job(job: dict[str, Any]) -> None:
    job_id = job["id"]

    def progress(stage: str, pct: int, detail: str) -> None:
        _ensure_not_cancelled(job_id)
        update_progress(job_id, stage, pct, detail)
        append_event(job_id, stage, "running", detail)
        logger.info("job=%s stage=%s progress=%d detail=%s", job_id, stage, pct, detail)

    try:
        from src.notifications import notify_failed, notify_finished
        from src.pipeline import run_pipeline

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
        from src.notifications import notify_failed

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
