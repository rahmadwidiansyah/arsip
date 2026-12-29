"""Enkripsi warisan Fernet dan akses kunci API akun melalui keyring/vault."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet

from core.paths import SECRET_KEY_PATH
from core.secrets import (
    SecretStore,
    account_secret_name,
    delete_secret,
    get_secret,
    set_secret,
)

SECRET_PATH = SECRET_KEY_PATH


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


def decrypt_legacy(value: str) -> str:
    return decrypt(value)


def get_account_api_key(account: Any) -> str:
    """Ambil kunci dari penyimpanan rahasia, lalu fallback ciphertext DB lama."""
    account_id = getattr(account, "id", None)
    if account_id is not None:
        stored = get_secret(account_secret_name(int(account_id)))
        if stored:
            return stored
    raw = str(getattr(account, "api_key", "") or "")
    return decrypt(raw) if raw else ""


def set_account_api_key(account_id: int, plain: str, store: SecretStore | None = None) -> None:
    if plain:
        set_secret(account_secret_name(int(account_id)), plain, store=store)
    else:
        delete_account_api_key(account_id, store=store)


def delete_account_api_key(account_id: int, store: SecretStore | None = None) -> None:
    delete_secret(account_secret_name(int(account_id)), store=store)
