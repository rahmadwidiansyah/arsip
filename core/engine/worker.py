"""Kompatibilitas entry point worker lama.

Implementasi worker desktop berada di :mod:`core.worker`. Modul ini tetap
tersedia agar perintah lama ``python -m core.engine.worker`` masih dapat digunakan
sampai migrasi web selesai.
"""

from __future__ import annotations

import multiprocessing

from core.worker import (  # noqa: F401
    CancelledError,
    WorkerController,
    process_job,
    run_worker_forever,
    worker_process_main,
)

__all__ = [
    "CancelledError",
    "WorkerController",
    "process_job",
    "run_worker_forever",
    "worker_process_main",
]

if __name__ == "__main__":
    multiprocessing.freeze_support()
    run_worker_forever()
