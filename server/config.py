"""Konfigurasi server OCR Arsip (Fase 7).

Semua nilai dibaca dari variabel lingkungan; tidak ada rahasia dalam kode.
- ``OCR_ARSIP_SERVER_DATABASE_URL``: PostgreSQL (wajib untuk produksi);
  SQLite hanya untuk pengujian.
- ``OCR_ARSIP_SERVER_SECRET_KEY``: kunci penandatanganan cookie sesi (wajib).
- ``OCR_ARSIP_SERVER_COOKIE_SECURE``: ``1`` di produksi (HTTPS saja).
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

DEFAULT_SESSION_TTL_MINUTES = 240
MAX_LOGIN_ATTEMPTS = 5
LOGIN_WINDOW_MINUTES = 15
MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB per PDF
MAX_PDF_PAGES = 100

SESSION_COOKIE_NAME = "ocr_session"
CSRF_FIELD = "csrf_token"
CSRF_HEADER = "X-CSRF-Token"


class ServerConfigError(RuntimeError):
    """Konfigurasi server tidak lengkap atau tidak aman."""


def _clean_env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def database_url() -> str:
    """URL database server; SQLite hanya diizinkan untuk pengujian."""
    raw = _clean_env("OCR_ARSIP_SERVER_DATABASE_URL") or _clean_env("DATABASE_URL")
    if not raw:
        raise ServerConfigError(
            "Set OCR_ARSIP_SERVER_DATABASE_URL (PostgreSQL) sebelum menjalankan server."
        )
    if raw.startswith("sqlite") and not _clean_env("OCR_ARSIP_SERVER_ALLOW_SQLITE"):
        raise ServerConfigError(
            "SQLite tidak diizinkan untuk server produksi; pakai PostgreSQL."
        )
    return raw


def secret_key() -> str:
    raw = _clean_env("OCR_ARSIP_SERVER_SECRET_KEY")
    if not raw:
        raise ServerConfigError(
            "Set OCR_ARSIP_SERVER_SECRET_KEY (mis. keluaran `secrets.token_hex(32)`)."
        )
    if len(raw) < 32:
        raise ServerConfigError("OCR_ARSIP_SERVER_SECRET_KEY minimal 32 karakter.")
    return raw


def cookie_secure() -> bool:
    return _clean_env("OCR_ARSIP_SERVER_COOKIE_SECURE") not in {"", "0", "false", "no"}


def session_ttl_minutes() -> int:
    raw = _clean_env("OCR_ARSIP_SERVER_SESSION_TTL_MINUTES")
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_SESSION_TTL_MINUTES
    return value if value > 0 else DEFAULT_SESSION_TTL_MINUTES


def generate_secret_key() -> str:
    """Bantu admin membuat kunci baru (perintah server ``create-secret-key``)."""
    return secrets.token_hex(32)


def static_dir() -> Path:
    return Path(__file__).resolve().parent / "static"


def templates_dir() -> Path:
    return Path(__file__).resolve().parent / "templates"


__all__ = [
    "CSRF_FIELD",
    "CSRF_HEADER",
    "LOGIN_WINDOW_MINUTES",
    "MAX_LOGIN_ATTEMPTS",
    "MAX_PDF_PAGES",
    "MAX_UPLOAD_BYTES",
    "SESSION_COOKIE_NAME",
    "ServerConfigError",
    "cookie_secure",
    "database_url",
    "generate_secret_key",
    "secret_key",
    "session_ttl_minutes",
    "static_dir",
    "templates_dir",
]
