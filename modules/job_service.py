"""Layanan bersama pembuatan job TU/Sekre dan validasi batch campuran.

Modul ini menjadi satu-satunya pintu validasi baris tugas baru:
- tautan Google Drive atau file PDF lokal dalam satu batch,
- maksimal 10 entri per batch,
- validasi per baris (tautan rusak, bukan PDF, duplikat tautan/isi),
- kegagalan satu baris tidak membatalkan baris lain.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import parse_qs, unquote, urlsplit

MODULE_TU = "tu"
MODULE_SEKRE = "sekre"
MAX_BATCH_ITEMS = 10

_DRIVE_ID_RE = re.compile(r"https?://", re.IGNORECASE)


class BatchValidationError(ValueError):
    """Kesalahan validasi batch/entri tugas."""


def normalize_module(module: Any) -> str:
    value = str(module or "").strip().lower()
    return value or MODULE_TU


def split_pasted_links(text: str) -> List[str]:
    """Pisahkan tempelan beberapa tautan (satu per baris atau dipisah spasi)."""
    raw = str(text or "").strip()
    if not raw:
        return []
    links: List[str] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        if len(_DRIVE_ID_RE.findall(line)) > 1:
            links.extend(part.strip() for part in line.split() if part.strip())
        else:
            links.append(line)
    return links


def is_local_source(raw: str) -> bool:
    text = str(raw or "").strip()
    if not text:
        return False
    if text.lower().startswith(("http://", "https://")):
        return False
    if text.startswith("local://"):
        return True
    path = Path(text)
    if path.exists() or path.suffix.lower() == ".pdf":
        return True
    if text.startswith(("/", "~", "\\")) or re.match(r"^[A-Za-z]:[\\/]", text):
        return True
    return False


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_local_pdf(path: Path) -> Optional[str]:
    if not path.exists() or not path.is_file():
        return f"File PDF lokal tidak ditemukan: {path}"
    if path.suffix.lower() != ".pdf":
        return f"File harus berformat PDF (.pdf): {path.name}"
    try:
        with path.open("rb") as handle:
            header = handle.read(5)
    except OSError as exc:
        return f"File PDF lokal tidak dapat dibaca: {path.name} ({exc})"
    if header != b"%PDF-":
        return f"File bukan PDF valid: {path.name}"
    return None


def _cached_drive_content_hash(file_id: str) -> str:
    """Hash konten PDF Drive yang sudah ada di cache (validasi duplikat isi)."""
    fid = str(file_id or "").strip()
    if not fid:
        return ""
    try:
        from core.engine import drive_fetcher

        candidate = Path(drive_fetcher.CACHE_DIR) / f"{fid}.pdf"
        if not candidate.exists() or not candidate.is_file():
            return ""
        with candidate.open("rb") as handle:
            if handle.read(5) != b"%PDF-":
                return ""
        return _sha256_file(candidate)
    except Exception:  # noqa: BLE001
        return ""


def _validate_drive_url(raw: str) -> tuple[Optional[str], Optional[str]]:
    """Kembalikan (file_id, error)."""
    if not raw.lower().startswith(("http://", "https://")):
        return None, "Tautan Google Drive tidak valid (harus diawali http/https)."
    try:
        from core.engine.drive_fetcher import extract_drive_file_id

        file_id = extract_drive_file_id(raw)
    except Exception as exc:  # noqa: BLE001
        return None, str(exc)
    if not file_id:
        return None, "Tautan Google Drive tidak valid."
    # Tolak URL yang jelas menunjuk berkas non-PDF (mis. .../file.txt atau ?filename=).
    parsed = urlsplit(raw)
    path_text = unquote(parsed.path or "")
    for part in path_text.split("/"):
        candidate = part.strip()
        if not candidate:
            continue
        suffix = Path(candidate).suffix.lower()
        if suffix and suffix != ".pdf":
            return (
                None,
                f"Tautan Google Drive harus berupa file PDF (.pdf): {candidate}",
            )
    filename_values = parse_qs(parsed.query).get("filename") or []
    for value in filename_values:
        if Path(value).suffix.lower() not in {"", ".pdf"}:
            return None, f"Tautan Google Drive harus berupa file PDF (.pdf): {value}"
    return file_id, None


def _normalize_entry(entry: Any) -> Dict[str, Any]:
    if isinstance(entry, str):
        entry = {"source": entry}
    if not isinstance(entry, dict):
        return {
            "source": "",
            "name": "",
            "no_berkas_override": "",
            "force_redownload": False,
            "_invalid_entry": True,
        }
    source = str(
        entry.get("source")
        or entry.get("drive_url")
        or entry.get("url")
        or entry.get("path")
        or ""
    ).strip()
    return {
        "source": source,
        "name": str(entry.get("name") or "").strip(),
        "no_berkas_override": str(entry.get("no_berkas_override") or "").strip(),
        "force_redownload": bool(entry.get("force_redownload", False)),
    }


def validate_entries(entries: Iterable[Any]) -> List[Dict[str, Any]]:
    """Validasi tiap entri secara independen + deteksi duplikat dalam batch.

    Hasil berisi satu dict per entri dengan kunci ``valid``, ``error``,
    ``duplicate``, ``kind``, ``file_id``, ``content_hash``, dan field entri
    yang sudah dinormalisasi.
    """
    raw_items = list(entries or [])
    results: List[Dict[str, Any]] = []
    for index, raw_entry in enumerate(raw_items):
        entry = _normalize_entry(raw_entry)
        source = entry["source"]
        result: Dict[str, Any] = {
            "index": index,
            **entry,
            "valid": False,
            "error": "",
            "duplicate": False,
            "kind": "",
            "file_id": "",
            "content_hash": "",
            "canonical_source": source,
        }
        if entry.pop("_invalid_entry", False):
            result["error"] = "Format entri batch tidak valid."
            results.append(result)
            continue
        if not source:
            result["error"] = (
                "Sumber PDF kosong. Isi tautan Google Drive atau pilih file PDF lokal."
            )
            results.append(result)
            continue

        if is_local_source(source):
            result["kind"] = "local"
            if source.startswith("local://"):
                result["valid"] = True
                result["canonical_source"] = source
                results.append(result)
                continue
            path = Path(source).expanduser()
            error = _validate_local_pdf(path)
            if error:
                result["error"] = error
                results.append(result)
                continue
            try:
                result["content_hash"] = _sha256_file(path)
            except OSError as exc:
                result["error"] = (
                    f"File PDF lokal tidak dapat dibaca: {path.name} ({exc})"
                )
                results.append(result)
                continue
            result["canonical_source"] = str(path)
            result["valid"] = True
        else:
            result["kind"] = "drive"
            file_id, error = _validate_drive_url(source)
            if error:
                result["error"] = error
                results.append(result)
                continue
            result["file_id"] = str(file_id or "")
            result["content_hash"] = _cached_drive_content_hash(result["file_id"])
            result["canonical_source"] = source
            result["valid"] = True
        results.append(result)

    # Deteksi duplikat setelah validasi dasar agar pesan tiap baris jelas.
    seen_links: Dict[str, int] = {}
    seen_hashes: Dict[str, int] = {}
    for result in results:
        if not result["valid"]:
            continue
        index = int(result["index"])
        key = ""
        if result["kind"] == "drive":
            key = f"drive:{result.get('file_id') or result['source']}"
        elif result["kind"] == "local":
            key = f"local:{result.get('canonical_source') or result['source']}"
        if key and key in seen_links:
            first = seen_links[key]
            label = "Tautan" if result["kind"] == "drive" else "Berkas"
            result["valid"] = False
            result["duplicate"] = True
            result["error"] = f"Duplikat {label.lower()} dengan baris {first + 1}."
            continue
        if key:
            seen_links[key] = index
        content_hash = result.get("content_hash") or ""
        if content_hash:
            if content_hash in seen_hashes:
                first = seen_hashes[content_hash]
                result["valid"] = False
                result["duplicate"] = True
                result["error"] = (
                    f"Duplikat isi PDF dengan baris {first + 1} "
                    f"({Path(result['source']).name})."
                )
                continue
            seen_hashes[content_hash] = index
    return results


def create_job_for_source(
    module: str,
    source: str,
    name: str = "",
    no_berkas_override: str = "",
    force_redownload: bool = False,
) -> Dict[str, Any]:
    """Buat satu job untuk modul tertentu dari tautan Drive / PDF lokal."""
    from core.engine.jobs import MODULE_TU, create_job, normalize_module, update_job

    module_id = normalize_module(module or MODULE_TU)
    raw = str(source or "").strip()
    if not raw:
        raise BatchValidationError(
            "Sumber PDF kosong. Isi tautan Google Drive atau pilih file PDF lokal."
        )

    if is_local_source(raw):
        original_name = Path(raw).name
        if raw.startswith("local://"):
            from core.engine.drive_fetcher import resolve_pdf_source

            pdf_path, file_id, canonical = resolve_pdf_source(raw)
            original_name = f"{file_id}.pdf"
        else:
            path = Path(raw).expanduser()
            error = _validate_local_pdf(path)
            if error:
                raise BatchValidationError(error)
            from core.engine.drive_fetcher import ingest_local_pdf

            pdf_path, file_id, canonical = ingest_local_pdf(path)
            original_name = path.name
        final_name = (name or "").strip() or original_name or f"Menyiapkan {file_id}"
        from core.documents import SOURCE_LOCAL, store_document_from_file

        doc = store_document_from_file(
            pdf_path,
            original_name=original_name,
            source_type=SOURCE_LOCAL,
            source_url=canonical,
        )
        job = create_job(
            drive_url=canonical,
            name=final_name,
            no_berkas_override=no_berkas_override,
            force_redownload=False,
            document_id=int(doc["id"]),
            module=module_id,
        )
        updated = update_job(
            job["id"],
            file_id=file_id,
            name=final_name,
            document_id=int(doc["id"]),
        )
        return updated or job

    file_id, error = _validate_drive_url(raw)
    if error:
        raise BatchValidationError(error)
    from core.engine.drive_fetcher import extract_drive_file_id

    file_id = str(file_id or extract_drive_file_id(raw))
    final_name = (name or "").strip() or f"Menyiapkan {file_id}"
    return create_job(
        drive_url=raw,
        name=final_name,
        no_berkas_override=no_berkas_override,
        force_redownload=force_redownload,
        module=module_id,
    )


def create_jobs_batch_detailed(
    entries: Iterable[Any],
    module: str = MODULE_TU,
    max_items: int = MAX_BATCH_ITEMS,
) -> Dict[str, Any]:
    """Buat job untuk semua entri valid; entri gagal dicatat tanpa membatalkan lainnya."""
    raw_items = list(entries or [])
    if len(raw_items) > max_items:
        raise BatchValidationError(f"Maksimal {max_items} file per batch.")
    from core.engine.jobs import normalize_module

    module_id = normalize_module(module or MODULE_TU)
    validations = validate_entries(raw_items)
    jobs: List[Dict[str, Any]] = []
    results: List[Dict[str, Any]] = []
    failed: List[Dict[str, Any]] = []

    for validation in validations:
        index = int(validation["index"])
        source = validation.get("source") or ""
        if not validation.get("valid"):
            error = str(validation.get("error") or "Entri tidak valid.")
            exc = (
                BatchValidationError("Format entri batch tidak valid.")
                if error == "Format entri batch tidak valid."
                else BatchValidationError(error)
            )
            failure = {
                "index": index,
                "source": source,
                "name": validation.get("name") or "",
                "error": error,
                "duplicate": bool(validation.get("duplicate")),
                "exception": exc,
            }
            failed.append(failure)
            results.append({**failure, "ok": False, "job": None})
            continue
        try:
            job = create_job_for_source(
                module_id,
                source=source,
                name=str(validation.get("name") or ""),
                no_berkas_override=str(validation.get("no_berkas_override") or ""),
                force_redownload=bool(validation.get("force_redownload", False)),
            )
        except Exception as exc:  # noqa: BLE001 - kegagalan satu baris tidak membatalkan lainnya
            failure = {
                "index": index,
                "source": source,
                "name": validation.get("name") or "",
                "error": str(exc),
                "duplicate": bool(validation.get("duplicate")),
                "exception": exc,
            }
            failed.append(failure)
            results.append({**failure, "ok": False, "job": None})
            continue
        jobs.append(job)
        results.append(
            {
                "index": index,
                "source": source,
                "name": validation.get("name") or "",
                "ok": True,
                "error": "",
                "duplicate": False,
                "job": job,
            }
        )

    return {
        "ok": bool(jobs) and not failed,
        "module": module_id,
        "total": len(raw_items),
        "jobs": jobs,
        "results": results,
        "failed": failed,
        "errors": [item["error"] for item in failed],
    }


__all__ = [
    "BatchValidationError",
    "MAX_BATCH_ITEMS",
    "MODULE_SEKRE",
    "MODULE_TU",
    "create_job_for_source",
    "create_jobs_batch_detailed",
    "is_local_source",
    "normalize_module",
    "split_pasted_links",
    "validate_entries",
]
