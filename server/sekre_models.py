"""Antrean dan data Sekre di server (Fase 8).

Model server terpisah dari tabel desktop, sehingga data kantor terpusat dan
tidak bergantung pada SQLite satu PC. Kolom ``division_id`` menjadi batas
akses: pengguna hanya melihat datanya sendiri, admin melihat semua.
"""

from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional

from sqlalchemy import Float, ForeignKey, Integer, String, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from .models import ServerBase


class SekreJob(ServerBase):
    """Satu PDF Sekre yang diunggah ke server."""

    __tablename__ = "sekre_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    division_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("divisions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    uploaded_by: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    original_name: Mapped[str] = mapped_column(String(200), nullable=False)
    stored_name: Mapped[str] = mapped_column(String(200), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # queued -> extracted -> reviewed -> synced / failed
    state: Mapped[str] = mapped_column(
        String(24), default="queued", nullable=False, index=True
    )
    error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    agenda_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    bundle_json: Mapped[str] = mapped_column(Text, default="", nullable=False)
    sheets_state: Mapped[str] = mapped_column(
        String(24), default="pending", nullable=False
    )
    sheets_error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[float] = mapped_column(Float, nullable=False)
    updated_at: Mapped[float] = mapped_column(Float, nullable=False)


STATES = ("queued", "extracted", "reviewed", "synced", "failed")

# Field bundle yang boleh diubah lewat form review server.
REVIEW_FIELDS = (
    "agenda_number",
    "nomor_surat",
    "tanggal_surat",
    "hal",
    "kode_klasifikasi",
    "indeks_1",
    "indeks_2",
    "jumlah_halaman",
    "penerima",
    "uraian",
)


def create_job(
    session: Session,
    *,
    division_id: int,
    uploaded_by: Optional[int],
    original_name: str,
    stored_name: str,
    size_bytes: int,
    page_count: int,
    bundle: Optional[Dict[str, Any]] = None,
    now: Optional[float] = None,
) -> SekreJob:
    from .uploads import safe_filename

    timestamp = float(now if now is not None else time.time())
    job = SekreJob(
        division_id=int(division_id),
        uploaded_by=uploaded_by,
        original_name=safe_filename(original_name),
        stored_name=safe_filename(stored_name),
        size_bytes=int(size_bytes),
        page_count=int(page_count),
        state="queued",
        bundle_json=json.dumps(bundle or {}, ensure_ascii=False),
        created_at=timestamp,
        updated_at=timestamp,
    )
    session.add(job)
    session.flush()
    return job


def get_job(session: Session, job_id: int) -> Optional[SekreJob]:
    return session.get(SekreJob, int(job_id))


def list_jobs(session: Session, *, division_id: Optional[int] = None) -> List[SekreJob]:
    """Daftar job; ``division_id=None`` berarti semua (khusus admin)."""
    query = select(SekreJob).order_by(SekreJob.created_at.desc())
    if division_id is not None:
        query = query.where(SekreJob.division_id == int(division_id))
    return list(session.scalars(query).all())


def bundle_of(job: SekreJob) -> Dict[str, Any]:
    if not job.bundle_json:
        return {}
    try:
        data = json.loads(job.bundle_json)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def save_bundle(
    session: Session,
    job: SekreJob,
    bundle: Dict[str, Any],
    *,
    state: Optional[str] = None,
    now: Optional[float] = None,
) -> SekreJob:
    job.bundle_json = json.dumps(bundle or {}, ensure_ascii=False)
    job.updated_at = float(now if now is not None else time.time())
    if state is not None:
        if state not in STATES:
            raise ValueError(f"state tidak dikenal: {state}")
        job.state = state
    agenda = (bundle or {}).get("agenda_number")
    try:
        job.agenda_number = int(agenda) if agenda not in (None, "") else None
    except (TypeError, ValueError):
        job.agenda_number = None
    session.flush()
    return job


def apply_review(
    session: Session,
    job: SekreJob,
    form: Dict[str, Any],
    *,
    now: Optional[float] = None,
) -> SekreJob:
    """Terapkan field review yang diizinkan; field lain tidak bisa diubah."""
    bundle = bundle_of(job)
    for field in REVIEW_FIELDS:
        if field in form:
            bundle[field] = str(form.get(field) or "").strip()
    if "agenda_number" in bundle:
        try:
            bundle["agenda_number"] = int(str(bundle["agenda_number"]).strip())
        except (TypeError, ValueError):
            bundle["agenda_number"] = ""
    marked = dict(bundle)
    marked["reviewed"] = True
    marked["reviewed_at"] = float(now if now is not None else time.time())
    return save_bundle(session, job, marked, state="reviewed", now=now)


def mark_synced(
    session: Session,
    job: SekreJob,
    *,
    error: str = "",
    now: Optional[float] = None,
) -> SekreJob:
    job.sheets_state = "failed" if error else "synced"
    job.sheets_error = str(error or "")
    job.state = "failed" if error else "synced"
    job.updated_at = float(now if now is not None else time.time())
    session.flush()
    return job


__all__ = [
    "REVIEW_FIELDS",
    "STATES",
    "SekreJob",
    "apply_review",
    "bundle_of",
    "create_job",
    "get_job",
    "list_jobs",
    "mark_synced",
    "save_bundle",
]
