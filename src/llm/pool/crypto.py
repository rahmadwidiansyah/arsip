"""Enkripsi kunci API memakai Fernet dengan kunci lokal."""

from __future__ import annotations

import os
from pathlib import Path

from cryptography.fernet import Fernet

from ...config import BASE_DIR

SECRET_PATH = BASE_DIR / "data" / "secret.key"


def _cipher() -> Fernet:
    env_key = (os.environ.get("AI_ENCRYPTION_KEY") or "").strip()
    if env_key:
        return Fernet(env_key.encode("ascii"))

    SECRET_PATH.parent.mkdir(parents=True, exist_ok=True)
    if SECRET_PATH.exists():
        key = SECRET_PATH.read_bytes().strip()
    else:
        key = Fernet.generate_key()
        fd = os.open(SECRET_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(key)
    return Fernet(key)


def encrypt(value: str) -> str:
    if not value:
        return ""
    return _cipher().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt(value: str) -> str:
    if not value:
        return ""
    try:
        return _cipher().decrypt(value.encode("ascii")).decode("utf-8")
    except Exception:
        return ""
