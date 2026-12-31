"""Lokasi berkas dan folder aplikasi.

Dua mode tata letak didukung:
- Mode dev/repo: data berada di bawah ``BASE_DIR`` (repo sendiri).
- Mode frozen/platformdirs (build termuat atau ``OCR_ARSIP_USE_PLATFORMDIRS=1``):
  data runtime berada di folder ``platformdirs`` milik user, sedangkan
  ``BASE_DIR`` tetap menjadi lokasi resource bundle (misalnya ``skills/``).
  Default bawaan dari bundle disalin ke root runtime saat pertama jalan.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from platformdirs import user_data_dir

BASE_DIR = Path(__file__).resolve().parent.parent


def resolve_runtime_root() -> Path:
    """Akar data runtime.

    Mengembalikan ``platformdirs.user_data_dir("ocr-arsip", "TVRI")`` saat
    aplikasi frozen atau ``OCR_ARSIP_USE_PLATFORMDIRS=1``; selain itu
    ``BASE_DIR``.
    """
    frozen = getattr(sys, "frozen", False)
    use_platformdirs = os.environ.get("OCR_ARSIP_USE_PLATFORMDIRS") == "1"
    if frozen or use_platformdirs:
        return Path(user_data_dir("ocr-arsip", "TVRI"))
    return BASE_DIR


# Semua path yang bisa ditulis harus berada di root runtime. Di build frozen
# (misalnya AppImage) BASE_DIR berada di mount read-only, jadi jangan memakai
# BASE_DIR untuk data pengguna.
RUNTIME_ROOT = resolve_runtime_root()

CONFIG_DIR = RUNTIME_ROOT / "config"
SKILLS_DIR = RUNTIME_ROOT / "skills"
CACHE_DIR = RUNTIME_ROOT / "cache"
DOCUMENTS_DIR = RUNTIME_ROOT / "documents"
OUTPUT_DIR = RUNTIME_ROOT / "output"
DATA_DIR = RUNTIME_ROOT / "data"

SETTINGS_FILE = CONFIG_DIR / "settings.json"
ENV_FILE = RUNTIME_ROOT / ".env"
MASTER_XLSX_FILE = CONFIG_DIR / "master_reference.xlsx"
OUTPUT_XLSX_FILE = OUTPUT_DIR / "hasil_input_dib.xlsx"
SKILL_FILE = SKILLS_DIR / "arsip_tvri_extractor.md"

DATABASE_PATH = DATA_DIR / "ocr_arsip.db"
SECRET_KEY_PATH = DATA_DIR / "secret.key"
SECRET_VAULT_PATH = DATA_DIR / "secrets.vault"

# Subfolder runtime yang pasti dibuat di root runtime.
_RUNTIME_SUBDIRS = ("config", "skills", "cache", "documents", "output", "data")
# Subfolder bawaan yang disalin dari bundle saat seed.
_SEED_SUBDIRS = ("config", "skills")


def _seed_dir(src_dir: Path, dst_dir: Path) -> None:
    dst_dir.mkdir(parents=True, exist_ok=True)
    for entry in src_dir.iterdir():
        target = dst_dir / entry.name
        if entry.is_dir():
            _seed_dir(entry, target)
        elif entry.is_file() and not target.exists():
            shutil.copy2(entry, target)


def seed_bundled_defaults(bundle_root: Path, runtime_root: Path) -> None:
    """Salin default ``config/`` dan ``skills/`` dari bundle ke runtime root.

    File yang sudah ada di runtime root tidak ditimpa (seed hanya bila belum ada).
    """
    bundle_root = Path(bundle_root)
    runtime_root = Path(runtime_root)
    for sub in _SEED_SUBDIRS:
        src = bundle_root / sub
        if src.is_dir():
            _seed_dir(src, runtime_root / sub)


def ensure_runtime_dirs() -> None:
    runtime_root = resolve_runtime_root()
    seed_bundled_defaults(BASE_DIR, runtime_root)
    for directory in (runtime_root / sub for sub in _RUNTIME_SUBDIRS):
        directory.mkdir(parents=True, exist_ok=True)
