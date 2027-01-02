"""Penyimpanan skill/system prompt yang dipakai agent ekstraksi.

File skill dibaca ulang oleh agent setiap kali job dijalankan, sehingga
perubahan lewat halaman Pengaturan langsung dipakai job berikutnya.

Bagian keamanan (guard injeksi prompt) dan kontrak skema JSON WAJIB TIDAK
tersimpan di file skill: keduanya selalu dilampirkan programatik oleh
``core.engine.archive_agent.build_system_prompt()``, sehingga tidak dapat dihapus
melalui editor skill.
"""

from __future__ import annotations

import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from .config import SKILL_FILE, SKILLS_DIR

DEFAULT_SKILL_FILE = SKILLS_DIR / "defaults" / SKILL_FILE.name
MAX_SKILL_BYTES = 200_000

LOCKED_FOOTER_NOTE = (
    "Bagian keamanan (guard injeksi prompt) dan kontrak skema JSON wajib "
    "ditambahkan otomatis oleh aplikasi di setiap job. Bagian itu tidak "
    "tersimpan di file skill dan tidak dapat dihapus lewat editor skill."
)


class SkillError(RuntimeError):
    """Kesalahan umum saat membaca atau menulis skill."""


class SkillNotFoundError(SkillError):
    """File skill tidak ditemukan."""


def ensure_default_copy() -> None:
    """Buat salinan bawaan sekali saja sebagai sumber tombol reset."""
    if DEFAULT_SKILL_FILE.exists():
        return
    if not SKILL_FILE.exists():
        raise SkillNotFoundError(f"File skill tidak ditemukan: {SKILL_FILE}")
    DEFAULT_SKILL_FILE.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_SKILL_FILE.write_bytes(SKILL_FILE.read_bytes())


def _parse_description(text: str) -> str:
    frontmatter = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, flags=re.DOTALL)
    if frontmatter:
        match = re.search(
            r"^description:\s*(.+)$", frontmatter.group(1), flags=re.MULTILINE
        )
        if match:
            return match.group(1).strip()
    return ""


def _metadata(path: Path, raw: Optional[bytes] = None) -> Dict[str, Any]:
    if raw is None:
        raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SkillError("File skill bukan teks UTF-8 yang valid.") from exc
    stat = path.stat()
    return {
        "name": path.stem,
        "filename": path.name,
        "description": _parse_description(text),
        "updated_at": datetime.fromtimestamp(stat.st_mtime).isoformat(
            timespec="seconds"
        ),
        "size": len(raw),
    }


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def read_skill() -> Dict[str, Any]:
    ensure_default_copy()
    if not SKILL_FILE.exists():
        raise SkillNotFoundError(f"File skill tidak ditemukan: {SKILL_FILE}")
    raw = SKILL_FILE.read_bytes()
    try:
        content = raw.decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError as exc:
        raise SkillError("File skill bukan teks UTF-8 yang valid.") from exc
    return {
        **_metadata(SKILL_FILE, raw),
        "content": content,
        "locked_footer_note": LOCKED_FOOTER_NOTE,
    }


def write_skill(content: str) -> Dict[str, Any]:
    if not isinstance(content, str) or not content.strip():
        raise SkillError("Isi skill tidak boleh kosong.")
    if "\x00" in content:
        raise SkillError("Isi skill mengandung karakter null yang tidak didukung.")
    data = content.encode("utf-8")
    if len(data) > MAX_SKILL_BYTES:
        raise SkillError(
            f"Isi skill terlalu besar (maksimal {MAX_SKILL_BYTES // 1000} KB)."
        )
    ensure_default_copy()
    _atomic_write_bytes(SKILL_FILE, data)
    return read_skill()


def reset_skill() -> Dict[str, Any]:
    ensure_default_copy()
    if not DEFAULT_SKILL_FILE.exists():
        raise SkillNotFoundError("Salinan skill bawaan tidak ditemukan.")
    _atomic_write_bytes(SKILL_FILE, DEFAULT_SKILL_FILE.read_bytes())
    return read_skill()
