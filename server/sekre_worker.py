"""Worker antrean Sekre server: ekstraksi PDF menjadi bundle review.

Ekstraksi memakai pipeline inti yang sama dengan desktop
(``modules.sekre.service.SekreService.process_pdf``) sehingga hasilnya identik.
Worker dijalankan berkala (misalnya cron/timer uvicorn) lewat
:func:`process_pending_jobs`; eksekusi tetap sinkron dan sederhana agar mudah
diaudit. Job gagal diberi ``state='failed'`` dengan pesan galat, tidak menelan
kegagalan.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from . import sekre_models as sekre
from .storage import resolve_stored, server_documents_dir

logger = logging.getLogger("ocr-arsip.server.sekre_worker")


def extract_bundle(
    pdf_path: str,
    *,
    source_name: str = "",
) -> tuple[Dict[str, Any], Dict[str, Any]]:
    """Jalankan pipeline inti; kembalikan (result_payload, bundle)."""
    from modules.sekre.service import service

    payload = service.process_pdf(str(pdf_path), source_name=source_name or "")
    bundle = dict(payload.get("bundle") or {})
    return payload, bundle


def process_pending_jobs(
    session: Session,
    *,
    limit: int = 1,
    now: Optional[float] = None,
) -> Dict[str, int]:
    """Ambil job ``queued`` dan ekstraksi satu per satu (paling tua dulu)."""
    from sqlalchemy import select

    stats = {"extracted": 0, "failed": 0, "skipped": 0}
    jobs = list(
        session.scalars(
            select(sekre.SekreJob)
            .where(sekre.SekreJob.state == "queued")
            .order_by(sekre.SekreJob.created_at.asc())
            .limit(int(limit))
        ).all()
    )
    base_dir = server_documents_dir()
    for job in jobs:
        path = resolve_stored(base_dir, job.stored_name)
        if not path.exists():
            job.state = "failed"
            job.error = "Berkas PDF tidak ditemukan di penyimpanan server."
            job.updated_at = float(now if now is not None else time.time())
            stats["failed"] += 1
            continue
        try:
            _payload, bundle = extract_bundle(str(path), source_name=job.original_name)
        except Exception as exc:  # noqa: BLE001 - galat pipeline = job gagal
            logger.exception("Ekstraksi job %s gagal.", job.id)
            job.state = "failed"
            job.error = str(exc)[:500]
            job.updated_at = float(now if now is not None else time.time())
            stats["failed"] += 1
            continue
        sekre.save_bundle(session, job, bundle, state="extracted", now=now)
        stats["extracted"] += 1
    session.flush()
    return stats


__all__ = ["extract_bundle", "process_pending_jobs"]
