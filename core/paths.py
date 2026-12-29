"""Lokasi berkas dan folder aplikasi."""

from __future__ import annotations

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = BASE_DIR / "config"
SKILLS_DIR = BASE_DIR / "skills"
CACHE_DIR = BASE_DIR / "cache"
OUTPUT_DIR = BASE_DIR / "output"
WEB_DIR = BASE_DIR / "web"
DATA_DIR = BASE_DIR / "data"

SETTINGS_FILE = CONFIG_DIR / "settings.json"
ENV_FILE = BASE_DIR / ".env"
MASTER_XLSX_FILE = CONFIG_DIR / "master_reference.xlsx"
OUTPUT_XLSX_FILE = OUTPUT_DIR / "hasil_input_dib.xlsx"
SKILL_FILE = SKILLS_DIR / "arsip_tvri_extractor.md"

DATABASE_PATH = DATA_DIR / "ocr_arsip.db"
SECRET_KEY_PATH = DATA_DIR / "secret.key"
SECRET_VAULT_PATH = DATA_DIR / "secrets.vault"


def ensure_runtime_dirs() -> None:
    for directory in (CONFIG_DIR, SKILLS_DIR, CACHE_DIR, OUTPUT_DIR, DATA_DIR):
        directory.mkdir(parents=True, exist_ok=True)
