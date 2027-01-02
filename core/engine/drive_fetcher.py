from __future__ import annotations

import hashlib
import html
import logging
import re
import shutil
from pathlib import Path
from typing import Tuple
from urllib.parse import unquote
import httpx

from .config import CACHE_DIR

logger = logging.getLogger("ocr-arsip.drive_fetcher")

DRIVE_ID_PATTERNS = [
    r"/file/d/([a-zA-Z0-9_-]{15,})",
    r"[?&]id=([a-zA-Z0-9_-]{15,})",
    r"/d/([a-zA-Z0-9_-]{15,})",
    r"^([a-zA-Z0-9_-]{20,})$",
]


def extract_drive_file_id(drive_url: str) -> str:
    url = (drive_url or "").strip()
    if not url:
        raise ValueError("Tautan Google Drive tidak boleh kosong.")
    for pattern in DRIVE_ID_PATTERNS:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    raise ValueError(
        "Format tautan Google Drive tidak dikenali. "
        "Gunakan format seperti https://drive.google.com/file/d/<FILE_ID>/view"
    )


def normalize_drive_view_url(file_id: str, original_url: str) -> str:
    url = (original_url or "").strip()
    if url.startswith("http"):
        return url
    return f"https://drive.google.com/file/d/{file_id}/view?usp=sharing"


def _filename_from_disposition(header: str) -> str:
    if not header:
        return ""
    encoded = re.search(r"filename\*\s*=\s*UTF-8''([^;]+)", header, flags=re.IGNORECASE)
    if encoded:
        return unquote(encoded.group(1).strip().strip('"'))
    plain = re.search(r'filename\s*=\s*"([^"]+)"', header, flags=re.IGNORECASE)
    if not plain:
        plain = re.search(r"filename\s*=\s*([^;]+)", header, flags=re.IGNORECASE)
    if plain:
        return unquote(plain.group(1).strip())
    return ""


def resolve_pdf_name(file_id: str, drive_url: str = "") -> str:
    """Nama PDF dari sidecar, judul halaman Drive, lalu fallback ke file ID."""
    name_path = CACHE_DIR / f"{file_id}.name"
    try:
        name = (
            name_path.read_text(encoding="utf-8").strip() if name_path.exists() else ""
        )
    except OSError:
        name = ""
    if name:
        return name

    try:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
            )
        }
        with httpx.Client(
            follow_redirects=True, timeout=20.0, headers=headers
        ) as client:
            response = client.get(
                f"https://drive.google.com/file/d/{file_id}/view?usp=sharing"
            )
            page = response.text
        title_match = re.search(
            r'<meta[^>]+property="og:title"[^>]+content="([^"]+)"',
            page,
            flags=re.IGNORECASE,
        )
        if not title_match:
            title_match = re.search(
                r"<title>(.*?)</title>", page, flags=re.IGNORECASE | re.DOTALL
            )
        if title_match:
            title = html.unescape(title_match.group(1)).strip()
            title = re.sub(
                r"\s*-\s*Google Drive\s*$", "", title, flags=re.IGNORECASE
            ).strip()
            if title:
                if not title.lower().endswith(".pdf"):
                    title += ".pdf"
                try:
                    name_path.write_text(title, encoding="utf-8")
                except OSError as exc:
                    logger.debug("Gagal menyimpan cache nama file %s: %s", file_id, exc)
                return title
    except Exception:
        logger.debug(
            "Gagal mengambil nama Drive untuk %s, pakai file_id", file_id, exc_info=True
        )

    return file_id


def _save_pdf_name(file_id: str, response) -> None:
    name = _filename_from_disposition(response.headers.get("content-disposition", ""))
    if not name:
        return
    if not name.lower().endswith(".pdf"):
        name += ".pdf"
    try:
        (CACHE_DIR / f"{file_id}.name").write_text(name, encoding="utf-8")
    except OSError:
        pass


def ingest_local_pdf(source_path: Path) -> Tuple[Path, str, str]:
    """Salin PDF lokal ke cache dan kembalikan (path_cache, file_id, source_url)."""
    source = Path(source_path)
    if not source.exists() or not source.is_file():
        raise ValueError(f"File PDF lokal tidak ditemukan: {source}")
    if source.suffix.lower() != ".pdf":
        raise ValueError(f"File harus berformat PDF (.pdf): {source.name}")

    digest = hashlib.sha1()
    with source.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    file_id = f"local-{digest.hexdigest()[:16]}"

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    target_path = CACHE_DIR / f"{file_id}.pdf"
    shutil.copy2(source, target_path)
    try:
        (CACHE_DIR / f"{file_id}.name").write_text(source.name, encoding="utf-8")
    except OSError:
        pass
    return target_path, file_id, f"local://{file_id}"


def resolve_pdf_source(
    source: str, force_redownload: bool = False
) -> Tuple[Path, str, str]:
    """Resolusi sumber PDF: file lokal, local://cache, atau Google Drive."""
    raw = str(source or "").strip()
    if raw.startswith("local://"):
        file_id = raw[len("local://") :].strip()
        target = CACHE_DIR / f"{file_id}.pdf"
        if not target.exists():
            raise ValueError(f"Cache PDF lokal tidak ditemukan untuk {raw}.")
        return target, file_id, raw

    candidate = Path(raw)
    if candidate.exists() or candidate.suffix.lower() == ".pdf":
        if (
            candidate.exists()
            and candidate.is_file()
            and candidate.suffix.lower() == ".pdf"
        ):
            return ingest_local_pdf(candidate)
        if not candidate.exists():
            raise ValueError(f"File PDF lokal tidak ditemukan: {candidate}")
        raise ValueError(f"File harus berformat PDF (.pdf): {candidate.name}")

    return download_pdf_from_drive(raw, force_redownload=force_redownload)


def download_pdf_from_drive(
    drive_url: str, force_redownload: bool = False
) -> Tuple[Path, str, str]:
    """
    Mengunduh file PDF dari Google Drive ke folder cache lokal.
    Mengembalikan tuple: (pdf_path, file_id, canonical_drive_url)
    """
    file_id = extract_drive_file_id(drive_url)
    canonical_url = normalize_drive_view_url(file_id, drive_url)
    target_path = CACHE_DIR / f"{file_id}.pdf"

    if target_path.exists() and not force_redownload:
        try:
            if target_path.read_bytes()[:4] == b"%PDF":
                return target_path, file_id, canonical_url
        except OSError:
            pass

    download_url = f"https://drive.google.com/uc?export=download&id={file_id}"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        )
    }

    with httpx.Client(follow_redirects=True, timeout=60.0, headers=headers) as client:
        resp = client.get(download_url)
        resp.raise_for_status()
        content = resp.content
        _save_pdf_name(file_id, resp)

        if not content.startswith(b"%PDF"):
            html = resp.text
            confirm_match = re.search(r'name="confirm"\s+value="([^"]+)"', html)
            uuid_match = re.search(r'name="uuid"\s+value="([^"]+)"', html)
            if confirm_match:
                params = {
                    "export": "download",
                    "id": file_id,
                    "confirm": confirm_match.group(1),
                }
                if uuid_match:
                    params["uuid"] = uuid_match.group(1)
                resp2 = client.get(
                    "https://drive.usercontent.google.com/download", params=params
                )
                resp2.raise_for_status()
                content = resp2.content
                _save_pdf_name(file_id, resp2)

    if not content.startswith(b"%PDF"):
        raise RuntimeError(
            "Gagal mengunduh PDF dari Google Drive (respons bukan file PDF). "
            "Pastikan izin akses link Google Drive diatur ke "
            "'Siapa saja yang memiliki link (Anyone with the link)'."
        )

    target_path.write_bytes(content)
    return target_path, file_id, canonical_url
