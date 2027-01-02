"""Penyimpanan dokumen permanen dan resolusi pratinjau.

Berkas PDF disimpan di ``<runtime>/documents/<sha256>.pdf``, terpisah dari
``cache/``. Database hanya menyimpan path relatif (``documents/<sha256>.pdf``)
sehingga data tetap valid walau folder runtime berpindah.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from sqlalchemy import Float, Integer, String, Text, select
from sqlalchemy.orm import Mapped, mapped_column

from . import db as core_db
from . import paths as core_paths
from .db import Base

_ORIGINAL_DOCUMENTS_DIR = Path(core_paths.DOCUMENTS_DIR)
_ORIGINAL_CORE_SESSION_LOCAL = core_db.SessionLocal
_ORIGINAL_CORE_ENGINE = core_db.engine
_ORIGINAL_CORE_CACHE_DIR = Path(core_paths.CACHE_DIR)

# Bisa di-monkeypatch oleh test/alat; default mengikuti core.paths.DOCUMENTS_DIR.
DOCUMENTS_DIR = _ORIGINAL_DOCUMENTS_DIR

SOURCE_LOCAL = "local"
SOURCE_DRIVE = "drive"
SOURCE_UNKNOWN = "unknown"


class Document(Base):
    """Metadata berkas PDF permanen milik pengguna."""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    original_name: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    relative_path: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    source_type: Mapped[str] = mapped_column(
        String(32), default="local", nullable=False
    )
    source_url: Mapped[str] = mapped_column(Text, default="", nullable=False)
    size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pages: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[float] = mapped_column(Float, nullable=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "sha256": self.sha256 or "",
            "original_name": self.original_name or "",
            "relative_path": self.relative_path or "",
            "source_type": self.source_type or SOURCE_UNKNOWN,
            "source_url": self.source_url or "",
            "size": int(self.size or 0),
            "pages": int(self.pages or 0),
            "created_at": self.created_at,
        }


# ---------------------------------------------------------------------------
# Lokasi & sesi
# ---------------------------------------------------------------------------
def has_explicit_documents_dir_override() -> bool:
    return (
        Path(DOCUMENTS_DIR) != _ORIGINAL_DOCUMENTS_DIR
        or Path(core_paths.DOCUMENTS_DIR) != _ORIGINAL_DOCUMENTS_DIR
    )


def get_documents_dir() -> Path:
    """Folder ``documents`` aktif, menghormati patch test pada modul/paths.

    Bila test hanya mem-patch ``CACHE_DIR`` (tanpa DB nyata), folder dokumen
    ikut diarahkan ke root sementara di dekat cache agar tidak mencemari data
    pengguna/repo.
    """
    patched_module = Path(DOCUMENTS_DIR)
    if patched_module != _ORIGINAL_DOCUMENTS_DIR:
        return patched_module
    if Path(core_paths.DOCUMENTS_DIR) != _ORIGINAL_DOCUMENTS_DIR:
        return Path(core_paths.DOCUMENTS_DIR)
    for module_name in ("core.engine.drive_fetcher", "core.engine.config"):
        module = sys.modules.get(module_name)
        cache = getattr(module, "CACHE_DIR", None) if module is not None else None
        if cache is None:
            continue
        cache_path = Path(cache)
        if cache_path != _ORIGINAL_CORE_CACHE_DIR:
            if cache_path.name.lower() == "cache":
                return cache_path.parent / "documents"
            return cache_path / "documents"
    return Path(core_paths.DOCUMENTS_DIR)


def default_session_factory() -> Callable[..., Any]:
    """Pilih session factory aktif.

    Aplikasi memakai satu SessionLocal. Test lama sering mem-patch
    ``core.engine.jobs.SessionLocal`` atau ``modules.sekre.service.SessionLocal``;
    resolver mengikuti factory yang sedang di-patch agar data tetap satu DB.
    """
    if core_db.SessionLocal is not _ORIGINAL_CORE_SESSION_LOCAL:
        return core_db.SessionLocal
    if core_db.engine is not _ORIGINAL_CORE_ENGINE:
        from sqlalchemy.orm import sessionmaker

        return sessionmaker(
            bind=core_db.engine, autoflush=False, expire_on_commit=False
        )
    base = core_db.SessionLocal
    for module_name in ("core.engine.jobs", "modules.sekre.service"):
        module = sys.modules.get(module_name)
        factory = getattr(module, "SessionLocal", None) if module is not None else None
        if factory is not None and factory is not base:
            return factory
    return base


def _factory(session_factory: Optional[Callable[..., Any]]) -> Callable[..., Any]:
    return session_factory or default_session_factory()


def _resolve_cache_dir(cache_dir: Optional[Path] = None) -> Path:
    if cache_dir is not None:
        return Path(cache_dir)
    try:
        from core.engine import drive_fetcher

        drive_cache = Path(drive_fetcher.CACHE_DIR)
        if drive_cache != _ORIGINAL_CORE_CACHE_DIR:
            return drive_cache
    except Exception:  # noqa: BLE001
        pass
    return Path(core_paths.CACHE_DIR)


# ---------------------------------------------------------------------------
# Util berkas
# ---------------------------------------------------------------------------
def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _count_pdf_pages(path: Path) -> int:
    try:
        import pymupdf

        doc = pymupdf.open(path)
        try:
            return int(doc.page_count)
        finally:
            doc.close()
    except Exception:  # noqa: BLE001 - file uji/rusak tetap boleh disimpan
        return 0


def _atomic_copy(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.resolve() == target.resolve():
        return
    tmp = target.parent / f".{target.name}.{uuid.uuid4().hex}.tmp"
    try:
        # fsync harus pada handle yang bisa ditulis; pada Windows handle "rb"
        # tidak mendukung fsync (OSError: Bad file descriptor).
        with source.open("rb") as src, tmp.open("wb") as dst:
            shutil.copyfileobj(src, dst)
            dst.flush()
            os.fsync(dst.fileno())
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _atomic_write_bytes(content: bytes, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.parent / f".{target.name}.{uuid.uuid4().hex}.tmp"
    try:
        with tmp.open("wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _normalize_source_url(source_url: str) -> str:
    """Jangan pernah menyimpan path absolut lokal di database."""
    raw = str(source_url or "").strip()
    if not raw:
        return ""
    if raw.lower().startswith(("http://", "https://", "local://")):
        return raw
    if raw.startswith(("/", "~", "\\")) or re.match(r"^[A-Za-z]:[\\/]", raw):
        name = Path(raw.replace("\\", "/")).name
        return f"local://{name}" if name else ""
    return raw


def _relative_for_sha(sha256: str) -> str:
    return f"documents/{sha256}.pdf"


def _resolve_relative_path(
    relative_path: str, documents_dir: Optional[Path] = None
) -> Optional[Path]:
    rel = str(relative_path or "").strip().replace("\\", "/")
    if not rel or rel.startswith("/") or rel.startswith("~"):
        return None
    parts = [part for part in Path(rel).parts if part not in {"", "."}]
    if not parts or any(part == ".." for part in parts):
        return None
    docs_dir = Path(documents_dir) if documents_dir is not None else get_documents_dir()
    if parts[0].lower() == "documents":
        parts = parts[1:]
    if not parts:
        return None
    target = docs_dir.joinpath(*parts)
    try:
        target.resolve().relative_to(docs_dir.resolve())
    except Exception:
        return None
    return target


def _storage_documents_dir_from_cache(cache_dir: Optional[Path]) -> Optional[Path]:
    if has_explicit_documents_dir_override():
        return get_documents_dir()
    if cache_dir is not None:
        return Path(cache_dir).parent / "documents"
    return None


def _register_document(
    *,
    sha256: Optional[str],
    original_name: str,
    relative_path: str,
    source_type: str,
    source_url: str,
    size: int,
    pages: int,
    session_factory: Optional[Callable[..., Any]],
) -> Dict[str, Any]:
    factory = _factory(session_factory)
    now = time.time()
    source_url = _normalize_source_url(source_url)
    with factory.begin() as session:
        doc: Optional[Document] = None
        if sha256:
            doc = session.scalar(
                select(Document).where(Document.sha256 == sha256).order_by(Document.id)
            )
        if doc is None:
            doc = Document(
                sha256=sha256,
                original_name=original_name or "",
                relative_path=relative_path or "",
                source_type=source_type or SOURCE_UNKNOWN,
                source_url=source_url or "",
                size=int(size or 0),
                pages=int(pages or 0),
                created_at=now,
            )
            session.add(doc)
        else:
            if relative_path and not doc.relative_path:
                doc.relative_path = relative_path
            if original_name and (
                not doc.original_name or doc.original_name == "Dokumen hilang"
            ):
                doc.original_name = original_name
            if source_type and (
                not doc.source_type or doc.source_type == SOURCE_UNKNOWN
            ):
                doc.source_type = source_type
            if source_url and not doc.source_url:
                doc.source_url = source_url
            if size and not doc.size:
                doc.size = int(size)
            if pages and not doc.pages:
                doc.pages = int(pages)
        session.flush()
        return doc.to_dict()


# ---------------------------------------------------------------------------
# API penyimpanan
# ---------------------------------------------------------------------------
def store_document_from_file(
    source_path: Path | str,
    original_name: str = "",
    source_type: str = SOURCE_LOCAL,
    source_url: str = "",
    pages: Optional[int] = None,
    session_factory: Optional[Callable[..., Any]] = None,
    documents_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Salin PDF ke penyimpanan permanen secara atomik lalu catat di DB."""
    source = Path(source_path)
    if not source.exists() or not source.is_file():
        raise ValueError(f"File PDF tidak ditemukan: {source}")
    if source.suffix.lower() != ".pdf":
        raise ValueError(f"File harus berformat PDF (.pdf): {source.name}")

    sha256 = _sha256_file(source)
    size = int(source.stat().st_size)
    docs_dir = Path(documents_dir) if documents_dir is not None else get_documents_dir()
    target = docs_dir / f"{sha256}.pdf"
    _atomic_copy(source, target)
    if pages is None:
        pages = _count_pdf_pages(target)
    return _register_document(
        sha256=sha256,
        original_name=original_name or source.name,
        relative_path=_relative_for_sha(sha256),
        source_type=source_type,
        source_url=source_url,
        size=size,
        pages=int(pages or 0),
        session_factory=session_factory,
    )


def store_document_bytes(
    content: bytes,
    original_name: str = "",
    source_type: str = SOURCE_DRIVE,
    source_url: str = "",
    pages: Optional[int] = None,
    session_factory: Optional[Callable[..., Any]] = None,
    documents_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Simpan isi PDF langsung ke penyimpanan permanen (tulis tmp lalu rename)."""
    if not isinstance(content, (bytes, bytearray)):
        raise ValueError("Isi dokumen harus berupa byte.")
    data = bytes(content)
    sha256 = hashlib.sha256(data).hexdigest()
    docs_dir = Path(documents_dir) if documents_dir is not None else get_documents_dir()
    target = docs_dir / f"{sha256}.pdf"
    _atomic_write_bytes(data, target)
    if pages is None:
        pages = _count_pdf_pages(target)
    return _register_document(
        sha256=sha256,
        original_name=original_name or f"{sha256[:12]}.pdf",
        relative_path=_relative_for_sha(sha256),
        source_type=source_type,
        source_url=source_url,
        size=len(data),
        pages=int(pages or 0),
        session_factory=session_factory,
    )


def create_missing_document(
    original_name: str = "",
    source_type: str = SOURCE_UNKNOWN,
    source_url: str = "",
    session_factory: Optional[Callable[..., Any]] = None,
) -> Dict[str, Any]:
    """Catat dokumen legacy yang berkasnya tidak ditemukan (path relatif kosong)."""
    return _register_document(
        sha256=None,
        original_name=original_name or "Dokumen hilang",
        relative_path="",
        source_type=source_type or SOURCE_UNKNOWN,
        source_url=source_url or "",
        size=0,
        pages=0,
        session_factory=session_factory,
    )


def update_document_pages(
    document_id: Optional[int],
    pages: int,
    session_factory: Optional[Callable[..., Any]] = None,
) -> None:
    if not document_id or int(pages or 0) <= 0:
        return
    factory = _factory(session_factory)
    with factory.begin() as session:
        doc = session.get(Document, int(document_id))
        if doc is not None:
            doc.pages = int(pages)


def update_document_from_file(
    document_id: int,
    new_path: Path | str,
    original_name: Optional[str] = None,
    source_type: Optional[str] = None,
    source_url: Optional[str] = None,
    session_factory: Optional[Callable[..., Any]] = None,
    documents_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Ganti berkas untuk ``document_id`` yang sama (tautkan ulang/unduh ulang)."""
    source = Path(new_path)
    if not source.exists() or not source.is_file():
        raise ValueError(f"File PDF tidak ditemukan: {source}")
    if source.suffix.lower() != ".pdf":
        raise ValueError(f"File harus berformat PDF (.pdf): {source.name}")

    sha256 = _sha256_file(source)
    size = int(source.stat().st_size)
    docs_dir = Path(documents_dir) if documents_dir is not None else get_documents_dir()
    target = docs_dir / f"{sha256}.pdf"
    _atomic_copy(source, target)
    pages = _count_pdf_pages(target)

    factory = _factory(session_factory)
    with factory.begin() as session:
        doc = session.get(Document, int(document_id))
        if doc is None:
            raise ValueError("Dokumen tidak ditemukan.")
        doc.sha256 = sha256
        doc.relative_path = _relative_for_sha(sha256)
        doc.size = size
        doc.pages = pages
        if original_name:
            doc.original_name = original_name
        if source_type:
            doc.source_type = source_type
        if source_url is not None:
            doc.source_url = _normalize_source_url(source_url)
    return resolve_document(int(document_id), session_factory=factory)


def relink_document(
    document_id: int,
    new_path: Path | str,
    session_factory: Optional[Callable[..., Any]] = None,
    documents_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Tautkan ulang berkas lokal ke dokumen yang sama."""
    source = Path(new_path)
    return update_document_from_file(
        int(document_id),
        source,
        original_name=source.name,
        source_type=SOURCE_LOCAL,
        session_factory=session_factory,
        documents_dir=documents_dir,
    )


def redownload_document(
    document_id: int,
    drive_url: str = "",
    session_factory: Optional[Callable[..., Any]] = None,
) -> Dict[str, Any]:
    """Unduh ulang dokumen Drive lalu perbarui berkas permanennya."""
    factory = _factory(session_factory)
    with factory() as session:
        doc = session.get(Document, int(document_id))
        if doc is None:
            raise ValueError("Dokumen tidak ditemukan.")
        url = (drive_url or doc.source_url or "").strip()
        original_name = doc.original_name or ""
        if not url.lower().startswith("http"):
            raise ValueError(
                "Dokumen ini tidak memiliki tautan Google Drive untuk diunduh ulang."
            )

    from core.engine.drive_fetcher import download_pdf_from_drive, resolve_pdf_name

    pdf_path, file_id, canonical_url = download_pdf_from_drive(
        url, force_redownload=True
    )
    name = resolve_pdf_name(file_id, canonical_url) or original_name or f"{file_id}.pdf"
    return update_document_from_file(
        int(document_id),
        pdf_path,
        original_name=name,
        source_type=SOURCE_DRIVE,
        source_url=canonical_url,
        session_factory=factory,
    )


# ---------------------------------------------------------------------------
# Resolusi pratinjau
# ---------------------------------------------------------------------------
def _missing_message(
    *,
    original_name: str,
    can_redownload: bool,
    row_found: bool = True,
    relative_path: str = "",
) -> str:
    if not row_found:
        return (
            "Data dokumen tidak ditemukan di database. "
            "Tautkan ulang file PDF dari komputer untuk memulihkan pratinjau."
        )
    label = original_name or "Dokumen"
    if relative_path:
        reason = (
            f"File dokumen '{label}' tidak ditemukan di penyimpanan permanen. "
            "File mungkin terhapus atau dipindahkan dari folder data."
        )
    else:
        reason = (
            f"File dokumen '{label}' belum tersimpan di penyimpanan permanen. "
            "Data lama ini tidak mencatat lokasi file asli."
        )
    if can_redownload:
        return (
            reason
            + " Tautkan ulang file dari komputer atau unduh ulang dari Google Drive."
        )
    return reason + " Tautkan ulang file dari komputer untuk membuka pratinjau kembali."


def resolve_document(
    document_id: Optional[int],
    session_factory: Optional[Callable[..., Any]] = None,
    documents_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Resolusi tunggal dokumen untuk semua pratinjau.

    Mengembalikan metadata + path absolut hanya saat berkas tersedia. Tidak
    pernah menyimpan path absolut ke database.
    """
    if document_id in (None, "", 0, "0"):
        message = (
            "Dokumen ini belum memiliki berkas tersimpan. "
            "Tautkan ulang file PDF dari komputer untuk membuka pratinjau."
        )
        return {
            "ok": False,
            "found": False,
            "exists": False,
            "missing": True,
            "document_id": None,
            "id": None,
            "path": None,
            "file_path": None,
            "relative_path": "",
            "original_name": "",
            "sha256": "",
            "source_type": SOURCE_UNKNOWN,
            "source_url": "",
            "size": 0,
            "pages": 0,
            "can_relink": False,
            "can_redownload": False,
            "message": message,
        }

    try:
        doc_id = int(document_id)
    except (TypeError, ValueError):
        doc_id = 0
    factory = _factory(session_factory)
    with factory() as session:
        doc = session.get(Document, doc_id) if doc_id else None
        data = doc.to_dict() if doc is not None else None

    if data is None:
        return {
            "ok": False,
            "found": False,
            "exists": False,
            "missing": True,
            "document_id": doc_id or None,
            "id": doc_id or None,
            "path": None,
            "file_path": None,
            "relative_path": "",
            "original_name": "",
            "sha256": "",
            "source_type": SOURCE_UNKNOWN,
            "source_url": "",
            "size": 0,
            "pages": 0,
            "can_relink": False,
            "can_redownload": False,
            "message": _missing_message(
                original_name="", can_redownload=False, row_found=False
            ),
        }

    docs_dir = Path(documents_dir) if documents_dir is not None else get_documents_dir()
    path = _resolve_relative_path(data["relative_path"], documents_dir=docs_dir)
    exists = bool(path is not None and path.exists() and path.is_file())
    source_url = str(data.get("source_url") or "")
    can_redownload = bool(not exists and source_url.lower().startswith("http"))
    data.update(
        {
            "ok": exists,
            "found": True,
            "exists": exists,
            "missing": not exists,
            "path": path if exists else None,
            "file_path": path if exists else None,
            "can_relink": not exists,
            "can_redownload": can_redownload,
            "message": ""
            if exists
            else _missing_message(
                original_name=data.get("original_name") or "",
                can_redownload=can_redownload,
                row_found=True,
                relative_path=str(data.get("relative_path") or ""),
            ),
        }
    )
    return data


def delete_document_file(
    relative_path: str,
    documents_dir: Optional[Path] = None,
) -> bool:
    path = _resolve_relative_path(relative_path, documents_dir=documents_dir)
    if path is None:
        return False
    try:
        if path.exists():
            path.unlink()
            return True
    except OSError:
        pass
    return False


# ---------------------------------------------------------------------------
# Migrasi data lama
# ---------------------------------------------------------------------------
def _extract_drive_id(url: str) -> str:
    if not url:
        return ""
    try:
        from core.engine.drive_fetcher import extract_drive_file_id

        return extract_drive_file_id(url)
    except Exception:  # noqa: BLE001
        return ""


def _cache_file_id_from_link(link: str) -> str:
    raw = str(link or "").strip()
    if raw.startswith("local://"):
        return raw[len("local://") :].strip()
    if raw.lower().startswith("http"):
        return _extract_drive_id(raw)
    return ""


def _cache_name(cache_dir: Path, file_id: str, fallback: str) -> str:
    if file_id:
        name_path = cache_dir / f"{file_id}.name"
        try:
            if name_path.exists():
                name = name_path.read_text(encoding="utf-8").strip()
                if name:
                    return name
        except OSError:
            pass
    return fallback or (f"{file_id}.pdf" if file_id else "Dokumen hilang")


def migrate_legacy_documents(
    session_factory: Optional[Callable[..., Any]] = None,
    cache_dir: Optional[Path] = None,
    documents_dir: Optional[Path] = None,
) -> Dict[str, int]:
    """Buat dokumen permanen untuk data lama; tandai hilang bila cache tak ada."""
    factory = _factory(session_factory)
    cache = _resolve_cache_dir(cache_dir)
    docs_dir = (
        Path(documents_dir)
        if documents_dir is not None
        else _storage_documents_dir_from_cache(cache)
    )

    from core.engine.jobs import DibRow, Job, ReviewCorrection
    from core.sekre_models import SekreBundle

    stats = {"migrated": 0, "missing": 0}

    def _store_or_missing(
        *,
        file_id: str,
        link: str,
        original_name: str,
        source_type: str,
    ) -> tuple[int, bool]:
        candidate = cache / f"{file_id}.pdf" if file_id else None
        if candidate is not None and candidate.exists() and candidate.is_file():
            doc = store_document_from_file(
                candidate,
                original_name=_cache_name(cache, file_id, original_name),
                source_type=source_type,
                source_url=link,
                session_factory=factory,
                documents_dir=docs_dir,
            )
            stats["migrated"] += 1
            return int(doc["id"]), False
        doc = create_missing_document(
            original_name=original_name or _cache_name(cache, file_id, ""),
            source_type=source_type,
            source_url=link,
            session_factory=factory,
        )
        stats["missing"] += 1
        return int(doc["id"]), True

    # Job lama
    with factory() as session:
        legacy_jobs = [
            {
                "id": job.id,
                "file_id": job.file_id or "",
                "drive_url": job.drive_url or "",
                "name": job.name or "",
            }
            for job in session.scalars(
                select(Job).where(Job.document_id.is_(None))
            ).all()
        ]
    for item in legacy_jobs:
        source = item["drive_url"]
        file_id = str(item["file_id"] or "") or _cache_file_id_from_link(source)
        source_type = (
            SOURCE_DRIVE
            if source.lower().startswith("http")
            else (
                SOURCE_LOCAL
                if source.lower().startswith("local://") or file_id.startswith("local-")
                else SOURCE_UNKNOWN
            )
        )
        doc_id, _miss = _store_or_missing(
            file_id=file_id,
            link=source,
            original_name=item["name"],
            source_type=source_type,
        )
        with factory.begin() as session:
            job = session.get(Job, item["id"])
            if job is not None and job.document_id is None:
                job.document_id = doc_id

    # Review corrections lama (menyimpan file_id walau job sudah dihapus)
    with factory() as session:
        legacy_corr = [
            {
                "id": corr.id,
                "job_id": corr.job_id,
                "file_id": corr.file_id or "",
                "name": corr.name or "",
            }
            for corr in session.scalars(
                select(ReviewCorrection).where(ReviewCorrection.document_id.is_(None))
            ).all()
        ]
        job_docs = {
            jid: did
            for jid, did in session.execute(
                select(Job.id, Job.document_id).where(Job.document_id.is_not(None))
            ).all()
        }
    for item in legacy_corr:
        existing = job_docs.get(item["job_id"])
        if existing:
            with factory.begin() as session:
                corr = session.get(ReviewCorrection, item["id"])
                if corr is not None and corr.document_id is None:
                    corr.document_id = int(existing)
            continue
        file_id = str(item["file_id"] or "")
        doc_id, _miss = _store_or_missing(
            file_id=file_id,
            link="",
            original_name=item["name"],
            source_type=SOURCE_LOCAL
            if file_id.startswith("local-")
            else (SOURCE_DRIVE if file_id else SOURCE_UNKNOWN),
        )
        with factory.begin() as session:
            corr = session.get(ReviewCorrection, item["id"])
            if corr is not None and corr.document_id is None:
                corr.document_id = doc_id

    # Baris DIB tersimpan
    with factory() as session:
        legacy_rows = [
            {
                "id": row.id,
                "job_id": row.job_id or "",
                "drive_url": row.drive_url or "",
            }
            for row in session.scalars(
                select(DibRow).where(DibRow.document_id.is_(None))
            ).all()
        ]
        job_docs = {
            jid: did
            for jid, did in session.execute(
                select(Job.id, Job.document_id).where(Job.document_id.is_not(None))
            ).all()
        }
        corr_docs = {
            jid: did
            for jid, did in session.execute(
                select(ReviewCorrection.job_id, ReviewCorrection.document_id).where(
                    ReviewCorrection.document_id.is_not(None)
                )
            ).all()
        }
    for item in legacy_rows:
        existing = job_docs.get(item["job_id"]) or corr_docs.get(item["job_id"])
        if existing:
            with factory.begin() as session:
                row = session.get(DibRow, item["id"])
                if row is not None and row.document_id is None:
                    row.document_id = int(existing)
            continue
        link = item["drive_url"]
        file_id = _cache_file_id_from_link(link)
        source_type = (
            SOURCE_DRIVE
            if link.lower().startswith("http")
            else (SOURCE_LOCAL if file_id else SOURCE_UNKNOWN)
        )
        doc_id, _miss = _store_or_missing(
            file_id=file_id,
            link=link,
            original_name="",
            source_type=source_type,
        )
        with factory.begin() as session:
            row = session.get(DibRow, item["id"])
            if row is not None and row.document_id is None:
                row.document_id = doc_id

    # Bundle Sekre lama
    with factory() as session:
        legacy_bundles = [
            {
                "id": bundle.id,
                "link_url": bundle.link_url or "",
                "source_name": bundle.source_name or "",
            }
            for bundle in session.scalars(
                select(SekreBundle).where(SekreBundle.document_id.is_(None))
            ).all()
        ]
    for item in legacy_bundles:
        link = item["link_url"]
        file_id = _cache_file_id_from_link(link)
        if link.lower().startswith("http"):
            source_type = SOURCE_DRIVE
        elif file_id or link.lower().endswith(".pdf"):
            source_type = SOURCE_LOCAL
        else:
            source_type = SOURCE_LOCAL if item["source_name"] else SOURCE_UNKNOWN
        doc_id, _miss = _store_or_missing(
            file_id=file_id,
            link=link,
            original_name=item["source_name"],
            source_type=source_type,
        )
        with factory.begin() as session:
            bundle = session.get(SekreBundle, item["id"])
            if bundle is not None and bundle.document_id is None:
                bundle.document_id = doc_id

    return stats


def referenced_document_ids(session: Any) -> set[int]:
    """Semua ``document_id`` yang masih dipakai data permanen/aktif."""
    from core.engine.jobs import DibRow, Job, ReviewCorrection
    from core.sekre_models import SekreBundle

    referenced: set[int] = set()
    for model in (Job, DibRow, ReviewCorrection, SekreBundle):
        ids = session.scalars(select(model.document_id)).all()
        for value in ids:
            if value is not None:
                referenced.add(int(value))
    return referenced


def _rel_key(relative_path: str) -> str:
    rel = str(relative_path or "").strip().replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    if rel.lower().startswith("documents/"):
        rel = rel[len("documents/") :]
    return rel


def cleanup_unreferenced_documents(
    session_factory: Optional[Callable[..., Any]] = None,
    documents_dir: Optional[Path] = None,
) -> list[str]:
    """Hapus dokumen permanen yang tidak direferensikan data apa pun.

    Baris ``documents`` yang tidak lagi dirujuk job/baris DIB/koreksi/bundle
    dihapus beserta berkasnya. Berkas yatim di folder ``documents/`` yang
    tidak tercatat pada baris mana pun juga dibersihkan.

    Mengembalikan daftar path relatif yang berkasnya dihapus.
    """
    factory = _factory(session_factory)
    docs_dir = Path(documents_dir) if documents_dir is not None else get_documents_dir()
    deleted: list[str] = []
    with factory.begin() as session:
        referenced = referenced_document_ids(session)
        docs = session.scalars(select(Document).order_by(Document.id)).all()
        keep_rel = {
            _rel_key(str(doc.relative_path or ""))
            for doc in docs
            if doc.id in referenced and doc.relative_path
        }
        for doc in docs:
            if doc.id in referenced:
                continue
            rel = str(doc.relative_path or "")
            if rel and _rel_key(rel) not in keep_rel:
                if delete_document_file(rel, documents_dir=docs_dir):
                    deleted.append(rel)
            session.delete(doc)
    if docs_dir.exists():
        for path in sorted(docs_dir.rglob("*.pdf")):
            if not path.is_file():
                continue
            key = _rel_key(path.relative_to(docs_dir).as_posix())
            if key in keep_rel:
                continue
            try:
                path.unlink()
                deleted.append(f"documents/{key}")
            except OSError:
                pass
    return deleted


__all__ = [
    "Document",
    "DOCUMENTS_DIR",
    "SOURCE_DRIVE",
    "SOURCE_LOCAL",
    "SOURCE_UNKNOWN",
    "cleanup_unreferenced_documents",
    "create_missing_document",
    "default_session_factory",
    "delete_document_file",
    "get_documents_dir",
    "has_explicit_documents_dir_override",
    "migrate_legacy_documents",
    "redownload_document",
    "referenced_document_ids",
    "relink_document",
    "resolve_document",
    "store_document_bytes",
    "store_document_from_file",
    "update_document_from_file",
    "update_document_pages",
]
