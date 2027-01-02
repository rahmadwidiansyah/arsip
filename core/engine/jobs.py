"""Model dan repository job berbasis database."""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import Float, ForeignKey, Integer, String, Text, delete, func, select
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.sekre_models import SekreBundle

from .config import CACHE_DIR
from core.db import Base, SessionLocal
from .dib_sort import sort_dib_rows

STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_REVIEW = "review"
STATUS_COMPLETED = "completed"
STATUS_FAILED = "failed"
STATUS_CANCELLED = "cancelled"

MODULE_TU = "tu"
MODULE_SEKRE = "sekre"
JOB_MODULES = (MODULE_TU, MODULE_SEKRE)


def normalize_module(module: Any) -> str:
    """Normalisasi nama modul job; data lama tanpa modul dianggap TU."""
    value = str(module or "").strip().lower()
    return value or MODULE_TU


ACTIVE_STATUSES = {STATUS_QUEUED, STATUS_RUNNING}
TERMINAL_STATUSES = {STATUS_COMPLETED, STATUS_FAILED, STATUS_CANCELLED}

STAGE_QUEUED = "queued"
STAGE_DOWNLOADING = "downloading"
STAGE_EXTRACTING = "extracting"
STAGE_ANALYZING = "analyzing"
STAGE_VALIDATING = "validating"
STAGE_REVIEW = "review"
STAGE_SAVING = "saving"
STAGE_COMPLETED = "completed"


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    module: Mapped[str] = mapped_column(
        String(24),
        default=MODULE_TU,
        server_default=MODULE_TU,
        nullable=False,
        index=True,
    )
    label: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    drive_url: Mapped[str] = mapped_column(Text, default="", nullable=False)
    file_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    document_id: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(
        String(24), default=STATUS_QUEUED, nullable=False, index=True
    )
    stage: Mapped[str] = mapped_column(String(24), default=STAGE_QUEUED, nullable=False)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    stage_detail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    result: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ocr_meta: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    review_payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    routing: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    task_label: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    no_berkas_override: Mapped[str] = mapped_column(
        String(64), default="", nullable=False
    )
    force_redownload: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[float] = mapped_column(Float, nullable=False)
    started_at: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    updated_at: Mapped[float] = mapped_column(Float, nullable=False)
    finished_at: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    events: Mapped[List["JobEvent"]] = relationship(
        "JobEvent", cascade="all, delete-orphan", passive_deletes=True
    )

    def to_dict(self, include_events: bool = False) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "module": self.module or MODULE_TU,
            "task_label": self.task_label or "",
            "label": self.label or "",
            "drive_url": self.drive_url,
            "file_id": self.file_id,
            "document_id": self.document_id,
            "status": self.status,
            "stage": self.stage,
            "progress": self.progress,
            "stage_detail": self.stage_detail or "",
            "error": self.error or "",
            "no_berkas_override": self.no_berkas_override,
            "force_redownload": bool(self.force_redownload),
            "created_at": self.created_at,
            "started_at": self.started_at,
            "updated_at": self.updated_at,
            "finished_at": self.finished_at,
            "has_result": bool(self.result),
            "has_ocr_meta": bool(self.ocr_meta),
        }
        for field in ("result", "ocr_meta", "review_payload", "routing"):
            raw = getattr(self, field)
            data[field] = json.loads(raw) if raw else None
        if include_events:
            ordered = sorted(
                self.events, key=lambda e: (e.created_at or 0.0, e.id or 0)
            )
            data["events"] = [
                {
                    "id": e.id,
                    "stage": e.stage,
                    "status": e.status,
                    "detail": e.detail or "",
                    "created_at": e.created_at,
                }
                for e in ordered
            ]
        return data


class DibRow(Base):
    __tablename__ = "dib_rows"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    document_id: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True, index=True
    )
    no_berkas: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    kode: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    mid_code: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    indeks_1: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    indeks_2: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    no_item: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    uraian: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tanggal: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    development: Mapped[str] = mapped_column(String(64), default="Copy", nullable=False)
    jumlah: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    unit: Mapped[str] = mapped_column(Text, default="", nullable=False)
    location: Mapped[str] = mapped_column(Text, default="", nullable=False)
    retensi_aktif: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    retensi_inaktif: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    status_akhir: Mapped[str] = mapped_column(Text, default="", nullable=False)
    skkaad: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    rack: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    box: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    folder: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    drive_url: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[float] = mapped_column(Float, nullable=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "job_id": self.job_id,
            "row_index": self.row_index,
            "document_id": self.document_id,
            "no_berkas": self.no_berkas,
            "kode": self.kode,
            "mid_code": self.mid_code,
            "indeks_1": self.indeks_1,
            "indeks_2": self.indeks_2,
            "no_item": self.no_item,
            "uraian": self.uraian,
            "tanggal": self.tanggal,
            "development": self.development,
            "jumlah": self.jumlah,
            "unit": self.unit,
            "location": self.location,
            "retensi_aktif": self.retensi_aktif,
            "retensi_inaktif": self.retensi_inaktif,
            "status_akhir": self.status_akhir,
            "skkaad": self.skkaad,
            "rack": self.rack,
            "box": self.box,
            "folder": self.folder,
            "drive_url": self.drive_url,
        }


class AiIndex2Entry(Base):
    __tablename__ = "ai_index2_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    index1: Mapped[str] = mapped_column(Text, default="", nullable=False)
    index2: Mapped[str] = mapped_column(String(200), nullable=False)
    jra_code: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    keywords: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[float] = mapped_column(Float, nullable=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "job_id": self.job_id,
            "index1": self.index1,
            "index2": self.index2,
            "jra_code": self.jra_code,
            "keywords": self.keywords,
        }


class JobEvent(Base):
    __tablename__ = "job_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stage: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    detail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[float] = mapped_column(Float, nullable=False)


class ReviewCorrection(Base):
    """Arsip permanen hasil AI dan payload review per job.

    Sengaja tanpa foreign key ke ``jobs`` agar baris tetap ada setelah job
    sementara dihapus oleh ``delete_job`` / ``cleanup_jobs``.
    """

    __tablename__ = "review_corrections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    file_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    document_id: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True, index=True
    )
    ai_result: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    review_payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[float] = mapped_column(Float, nullable=False)
    updated_at: Mapped[float] = mapped_column(Float, nullable=False)


def _dump(value: Any) -> Optional[str]:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False)


def create_job(
    drive_url: str,
    name: str,
    no_berkas_override: str = "",
    force_redownload: bool = False,
    document_id: Optional[int] = None,
    module: str = MODULE_TU,
    task_label: str = "",
) -> Dict[str, Any]:
    now = time.time()
    job = Job(
        id=uuid.uuid4().hex[:16],
        name=name,
        module=normalize_module(module),
        drive_url=drive_url,
        document_id=document_id,
        task_label=task_label or "",
        status=STATUS_QUEUED,
        stage=STAGE_QUEUED,
        progress=0,
        no_berkas_override=no_berkas_override or "",
        force_redownload=1 if force_redownload else 0,
        created_at=now,
        updated_at=now,
    )
    with SessionLocal.begin() as session:
        session.add(job)
    emit_event(
        "job.created", job.id, {"status": "queued", "stage": "queued", "progress": 0}
    )
    return get_job(job.id) or {}


def recover_orphaned_running_jobs(session_factory: Any = None) -> int:
    """Kembalikan job berstatus running yatim ke antrean saat aplikasi dibuka.

    Dipanggil sebelum worker desktop dimulai. Data permanen (DIB, indeks AI,
    akun AI, dan koreksi pengguna) tidak disentuh.
    """
    factory = session_factory or SessionLocal
    now = time.time()
    detail = (
        "Dikembalikan ke antrean karena aplikasi sebelumnya berhenti saat job berjalan"
    )
    with factory.begin() as session:
        jobs = session.scalars(select(Job).where(Job.status == STATUS_RUNNING)).all()
        recovered_ids: List[str] = []
        for job in jobs:
            job.status = STATUS_QUEUED
            job.stage = STAGE_QUEUED
            job.progress = 0
            job.stage_detail = detail
            job.error = None
            job.started_at = None
            job.finished_at = None
            job.updated_at = now
            session.add(
                JobEvent(
                    job_id=job.id,
                    stage=STAGE_QUEUED,
                    status=STATUS_QUEUED,
                    detail=detail,
                    created_at=now,
                )
            )
            recovered_ids.append(job.id)
    return len(recovered_ids)


def get_job(job_id: str, include_events: bool = True) -> Optional[Dict[str, Any]]:
    with SessionLocal() as session:
        job = session.scalar(select(Job).where(Job.id == job_id))
        if job is None:
            return None
        if include_events:
            _ = job.events
        return job.to_dict(include_events=include_events)


def list_jobs(
    limit: int = 50,
    include_events: bool = False,
    module: Optional[str] = None,
) -> List[Dict[str, Any]]:
    with SessionLocal() as session:
        stmt = select(Job)
        if module:
            stmt = stmt.where(Job.module == normalize_module(module))
        jobs = session.scalars(
            stmt.order_by(Job.created_at.desc()).limit(max(1, min(limit, 200)))
        ).all()
        return [job.to_dict(include_events=include_events) for job in jobs]


def list_file_index(module: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    """Peta file_id Drive ke job terbaru yang memakai file tersebut."""
    with SessionLocal() as session:
        stmt = select(Job).where(Job.file_id.is_not(None), Job.file_id != "")
        if module:
            stmt = stmt.where(Job.module == normalize_module(module))
        rows = session.scalars(stmt).all()
        result: Dict[str, Dict[str, Any]] = {}
        for job in rows:
            file_id = str(job.file_id or "").strip()
            if not file_id:
                continue
            existing = result.get(file_id)
            if existing is None or job.created_at > existing["created_at"]:
                result[file_id] = {
                    "job_id": job.id,
                    "name": job.name,
                    "status": job.status,
                    "created_at": job.created_at,
                }
        return result


def append_event(job_id: str, stage: str, status: str, detail: str = "") -> None:
    with SessionLocal.begin() as session:
        session.add(
            JobEvent(
                job_id=job_id,
                stage=stage,
                status=status,
                detail=detail or "",
                created_at=time.time(),
            )
        )


def _sync_review_correction(session: Any, job: Job) -> None:
    """Salin result AI dan review_payload job ke tabel permanen."""
    if job.result is None and job.review_payload is None:
        return
    now = time.time()
    correction = session.scalar(
        select(ReviewCorrection).where(ReviewCorrection.job_id == job.id)
    )
    if correction is None:
        correction = ReviewCorrection(
            job_id=job.id,
            name=job.name or "",
            file_id=job.file_id,
            document_id=job.document_id,
            created_at=now,
            updated_at=now,
        )
        session.add(correction)
    if job.name:
        correction.name = job.name
    if job.file_id:
        correction.file_id = job.file_id
    if job.document_id is not None:
        correction.document_id = job.document_id
    if job.result is not None:
        correction.ai_result = job.result
    if job.review_payload is not None:
        correction.review_payload = job.review_payload
    correction.updated_at = now


def update_job(job_id: str, **fields: Any) -> Optional[Dict[str, Any]]:
    allowed = {
        "name",
        "task_label",
        "module",
        "label",
        "file_id",
        "document_id",
        "status",
        "stage",
        "progress",
        "stage_detail",
        "error",
        "result",
        "ocr_meta",
        "review_payload",
        "routing",
        "started_at",
        "finished_at",
    }
    with SessionLocal.begin() as session:
        job = session.scalar(select(Job).where(Job.id == job_id))
        if job is None:
            return None
        for key, value in fields.items():
            if key not in allowed:
                continue
            if key in {"result", "ocr_meta", "review_payload", "routing"}:
                value = _dump(value)
            elif key == "module":
                value = normalize_module(value)
            setattr(job, key, value)
        if "result" in fields or "review_payload" in fields:
            _sync_review_correction(session, job)
        job.updated_at = time.time()
    return get_job(job_id)


def update_progress(
    job_id: str, stage: str, progress: int, detail: str = ""
) -> Optional[Dict[str, Any]]:
    result = update_job(
        job_id,
        status=STATUS_RUNNING,
        stage=stage,
        progress=max(0, min(100, int(progress))),
        stage_detail=detail or "",
    )
    if result is not None:
        emit_event(
            "job.progress",
            job_id,
            {
                "status": result["status"],
                "stage": result["stage"],
                "progress": result["progress"],
                "stage_detail": result.get("stage_detail", ""),
            },
        )
    return result


def claim_next_job() -> Optional[Dict[str, Any]]:
    """Ambil satu job antrean secara atomik untuk diproses worker."""
    now = time.time()
    with SessionLocal.begin() as session:
        candidate = session.scalar(
            select(Job)
            .where(Job.status == STATUS_QUEUED)
            .order_by(Job.created_at)
            .limit(1)
        )
        if candidate is None:
            return None
        result = session.execute(
            Job.__table__.update()
            .where(Job.id == candidate.id, Job.status == STATUS_QUEUED)
            .values(
                status=STATUS_RUNNING,
                stage=STAGE_DOWNLOADING,
                started_at=now,
                updated_at=now,
            )
        )
        if result.rowcount != 1:
            return None
        job_id = candidate.id
    append_event(
        job_id, STAGE_DOWNLOADING, STATUS_RUNNING, "Worker mulai memproses job"
    )
    return get_job(job_id)


def set_review(
    job_id: str, result: Dict[str, Any], ocr_meta: Dict[str, Any]
) -> Optional[Dict[str, Any]]:
    now = time.time()
    updated = update_job(
        job_id,
        status=STATUS_REVIEW,
        stage=STAGE_REVIEW,
        progress=95,
        stage_detail="Menunggu pemeriksaan user",
        result=result,
        ocr_meta=ocr_meta,
        finished_at=now,
    )
    if updated is not None:
        emit_event(
            "job.review",
            job_id,
            {
                "status": STATUS_REVIEW,
                "stage": STAGE_REVIEW,
                "progress": 95,
                "stage_detail": "Menunggu pemeriksaan user",
            },
        )
    return updated


def set_failed(job_id: str, message: str) -> Optional[Dict[str, Any]]:
    updated = update_job(
        job_id,
        status=STATUS_FAILED,
        progress=0,
        stage_detail=message[:500],
        error=message[:2000],
        finished_at=time.time(),
    )
    if updated is not None:
        emit_event(
            "job.failed",
            job_id,
            {
                "status": STATUS_FAILED,
                "stage": updated.get("stage", ""),
                "progress": 0,
                "stage_detail": message[:500],
                "error": message[:2000],
            },
        )
    return updated


def set_cancelled(job_id: str) -> bool:
    with SessionLocal.begin() as session:
        job = session.scalar(select(Job).where(Job.id == job_id))
        if job is None or job.status not in ACTIVE_STATUSES:
            return False
        job.status = STATUS_CANCELLED
        job.stage_detail = "Dibatalkan oleh user"
        job.finished_at = time.time()
        job.updated_at = time.time()
    stage = job.stage if job else STAGE_QUEUED
    append_event(job_id, stage, STATUS_CANCELLED, "Dibatalkan oleh user")
    emit_event(
        "job.cancelled",
        job_id,
        {
            "status": STATUS_CANCELLED,
            "stage": stage,
            "stage_detail": "Dibatalkan oleh user",
        },
    )
    return True


def retry_job(job_id: str) -> bool:
    with SessionLocal.begin() as session:
        job = session.scalar(select(Job).where(Job.id == job_id))
        if job is None or job.status not in {
            STATUS_FAILED,
            STATUS_CANCELLED,
            STATUS_COMPLETED,
        }:
            return False
        job.status = STATUS_QUEUED
        job.stage = STAGE_QUEUED
        job.progress = 0
        job.stage_detail = "Diantrekan ulang"
        job.error = None
        job.result = None
        job.ocr_meta = None
        job.review_payload = None
        job.started_at = None
        job.finished_at = None
        job.updated_at = time.time()
    append_event(job_id, STAGE_QUEUED, STATUS_QUEUED, "Diantrekan ulang oleh user")
    emit_event(
        "job.queued",
        job_id,
        {"status": STATUS_QUEUED, "stage": STAGE_QUEUED, "progress": 0},
    )
    return True


def delete_job(job_id: str) -> bool:
    with SessionLocal.begin() as session:
        job = session.scalar(select(Job).where(Job.id == job_id))
        if job is None:
            return False
        session.delete(job)
    emit_event("job.deleted", job_id, {"status": "deleted"})
    return True


def set_label(job_id: str, label: str) -> Optional[Dict[str, Any]]:
    return update_job(job_id, label=label)


def _file_id_from_link(raw: str) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    if text.startswith("local://"):
        return text[len("local://") :].strip()
    if text.lower().startswith("http"):
        try:
            from core.engine.drive_fetcher import extract_drive_file_id

            return extract_drive_file_id(text)
        except Exception:  # noqa: BLE001
            return ""
    return ""


def _saved_file_ids(session: Any) -> set[str]:
    """File_id yang masih dirujuk data permanen (agar cache tidak ikut terhapus)."""
    from core.documents import Document, referenced_document_ids

    protected: set[str] = set()
    for file_id in session.scalars(
        select(ReviewCorrection.file_id).where(ReviewCorrection.file_id.is_not(None))
    ).all():
        if file_id:
            protected.add(str(file_id))
    for link in session.scalars(
        select(DibRow.drive_url).where(DibRow.drive_url != "")
    ).all():
        fid = _file_id_from_link(link)
        if fid:
            protected.add(fid)
    for link in session.scalars(
        select(SekreBundle.link_url).where(SekreBundle.link_url != "")
    ).all():
        fid = _file_id_from_link(link)
        if fid:
            protected.add(fid)
    referenced = referenced_document_ids(session)
    if referenced:
        for link in session.scalars(
            select(Document.source_url).where(
                Document.id.in_(referenced), Document.source_url != ""
            )
        ).all():
            fid = _file_id_from_link(link)
            if fid:
                protected.add(fid)
    return protected


def cleanup_jobs(
    statuses: List[str],
    remove_cache: bool = True,
    module: Optional[str] = None,
) -> Dict[str, Any]:
    """Hapus tugas sementara berdasarkan status, opsional hapus PDF cache.

    Baris DIB, entri Indeks 2, akun/model AI, koreksi pengguna, dan bundle
    Sekre bersifat permanen dan tidak ikut terhapus. Berkas cache yang masih
    dirujuk data permanen tidak dihapus, dan dokumen permanen hanya dihapus
    bila tidak direferensikan data apa pun.
    """
    wanted = [status for status in statuses if status in TERMINAL_STATUSES]
    if not wanted and not remove_cache:
        return {
            "deleted_jobs": 0,
            "deleted_files": [],
            "deleted_documents": [],
            "statuses": wanted,
        }

    deleted_job_ids: List[str] = []
    file_ids: set[str] = set()
    with SessionLocal.begin() as session:
        stmt = select(Job).where(Job.status.in_(wanted))
        if module:
            stmt = stmt.where(Job.module == normalize_module(module))
        jobs = session.scalars(stmt).all()
        deleted_job_ids = [job.id for job in jobs]
        file_ids = {str(job.file_id) for job in jobs if job.file_id}
        for job in jobs:
            session.delete(job)

    remaining_ids: set[str] = set()
    with SessionLocal() as session:
        for file_id in session.scalars(
            select(Job.file_id).where(Job.file_id.is_not(None))
        ).all():
            if file_id:
                remaining_ids.add(str(file_id))
        protected_ids = _saved_file_ids(session)

    deleted_files: List[str] = []
    deleted_documents: List[str] = []
    if remove_cache:
        keep = remaining_ids | protected_ids
        candidates = {
            f"{file_id}{suffix}"
            for file_id in file_ids - keep
            for suffix in (".pdf", ".name")
        }
        for suffix in (".pdf", ".name"):
            for path in CACHE_DIR.glob(f"*{suffix}"):
                if path.stem not in keep:
                    candidates.add(path.name)
        for filename in sorted(candidates):
            path = CACHE_DIR / filename
            try:
                if path.exists():
                    path.unlink()
                    deleted_files.append(filename)
            except OSError:
                pass
        try:
            from core.documents import cleanup_unreferenced_documents

            deleted_documents = cleanup_unreferenced_documents()
        except Exception:  # noqa: BLE001
            deleted_documents = []

    for deleted_id in deleted_job_ids:
        emit_event("job.deleted", deleted_id, {"status": "deleted"})

    return {
        "deleted_jobs": len(deleted_job_ids),
        "deleted_files": deleted_files,
        "deleted_documents": deleted_documents,
        "statuses": wanted,
    }


def emit_event(event_type: str, job_id: Optional[str], data: Dict[str, Any]) -> None:
    """SSE/stream event dipensiunkan pada Fase 3; dipertahankan sebagai no-op kompatibilitas."""
    return None


def insert_dib_rows(rows: List[Dict[str, Any]]) -> List[int]:
    now = time.time()
    with SessionLocal.begin() as session:
        db_rows = [DibRow(**{**item, "created_at": now}) for item in rows]
        session.add_all(db_rows)
        session.flush()
        inserted_ids = [int(row.id) for row in db_rows]
    return inserted_ids


def clear_dib_rows() -> int:
    with SessionLocal.begin() as session:
        return int(session.execute(delete(DibRow)).rowcount or 0)


def clear_ai_index2_entries() -> int:
    with SessionLocal.begin() as session:
        return int(session.execute(delete(AiIndex2Entry)).rowcount or 0)


def list_dib_rows() -> List[Dict[str, Any]]:
    with SessionLocal() as session:
        rows = session.scalars(
            select(DibRow).order_by(DibRow.created_at, DibRow.id)
        ).all()
        return [row.to_dict() for row in rows]


def list_dib_rows_sorted() -> List[Dict[str, Any]]:
    """Baris DIB terurut berdasarkan nomor berkas, anak tetap bersama induk."""
    return sort_dib_rows(list_dib_rows())


def insert_index2_entries(entries: List[Dict[str, Any]]) -> int:
    now = time.time()
    added = 0
    with SessionLocal.begin() as session:
        for entry in entries:
            index2 = str(entry.get("index2") or "").strip()
            if not index2:
                continue
            exists = session.scalar(
                select(AiIndex2Entry).where(
                    func.lower(AiIndex2Entry.index2) == index2.lower()
                )
            )
            if exists is not None:
                continue
            session.add(
                AiIndex2Entry(
                    job_id=str(entry.get("job_id") or ""),
                    index1=str(entry.get("index1") or ""),
                    index2=index2,
                    jra_code=str(entry.get("jra_code") or "").upper(),
                    keywords=str(entry.get("keywords") or ""),
                    created_at=now,
                )
            )
            added += 1
    return added


def list_index2_entries() -> List[Dict[str, Any]]:
    with SessionLocal() as session:
        rows = session.scalars(select(AiIndex2Entry).order_by(AiIndex2Entry.id)).all()
        return [row.to_dict() for row in rows]
