"""Migrasi aman data lama: kunci API ke penyimpanan rahasia dan pembersihan berkas konfigurasi."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from .paths import ENV_FILE, SETTINGS_FILE
from .secrets import (
    SECRET_LEGACY_GEMINI,
    SECRET_LEGACY_OPENAI,
    SECRET_TELEGRAM_TOKEN,
    SecretStore,
    account_secret_name,
)
from .settings import atomic_write_json

logger = logging.getLogger("ocr-arsip.migrations")

_SECRET_ENV_KEYS = {
    "GEMINI_API_KEY": SECRET_LEGACY_GEMINI,
    "OPENAI_API_KEY": SECRET_LEGACY_OPENAI,
}


def _migrate_settings_file(
    store: SecretStore, path: Path, counts: Dict[str, int]
) -> None:
    if not path.exists():
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    if not isinstance(data, dict):
        return

    changed = False
    for field, secret_name in (
        ("gemini_api_key", SECRET_LEGACY_GEMINI),
        ("openai_api_key", SECRET_LEGACY_OPENAI),
    ):
        if field not in data:
            continue
        changed = True
        raw = str(data.pop(field) or "").strip()
        if raw and not store.get(secret_name):
            store.set(secret_name, raw)
            counts["settings_keys"] += 1
    if changed:
        atomic_write_json(path, data)


def _migrate_env_file(store: SecretStore, path: Path, counts: Dict[str, int]) -> None:
    if not path.exists():
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return

    kept: list[str] = []
    changed = False
    for line in lines:
        stripped = line.strip()
        matched_key = ""
        if stripped and not stripped.startswith("#") and "=" in stripped:
            name = stripped.split("=", 1)[0].strip()
            if name in _SECRET_ENV_KEYS:
                matched_key = name
        if not matched_key:
            kept.append(line)
            continue

        changed = True
        _, raw_value = stripped.split("=", 1)
        value = raw_value.strip().strip('"').strip("'")
        secret_name = _SECRET_ENV_KEYS[matched_key]
        if value and not store.get(secret_name):
            store.set(secret_name, value)
            counts["env_keys"] += 1

    if changed:
        try:
            path.write_text("\n".join(kept).rstrip() + "\n", encoding="utf-8")
        except OSError:
            logger.warning("Gagal menulis ulang berkas .env setelah migrasi.")


def _decrypt_legacy(raw: str) -> str:
    from core.engine.llm.pool.crypto import decrypt

    plain = decrypt(raw)
    if plain:
        return plain
    # Data lama semestinya terenkripsi Fernet. Nilai non-Fernet ditangani
    # sebagai teks biasa agar tidak hilang saat migrasi.
    if raw and not raw.startswith("gAAAA"):
        return raw
    return ""


def _migrate_database(
    store: SecretStore,
    counts: Dict[str, int],
    session_factory: Optional[Callable[[], Any]] = None,
) -> None:
    from sqlalchemy import select

    if session_factory is None:
        from .db import SessionLocal as session_factory  # type: ignore[no-redef]

    from core.engine.llm.pool.models import AiAccount
    from core.engine.notifications import TelegramSetting

    with session_factory.begin() as session:
        accounts = session.scalars(select(AiAccount)).all()
        for account in accounts:
            raw = str(account.api_key or "").strip()
            if not raw:
                continue
            plain = _decrypt_legacy(raw)
            if not plain:
                counts["unreadable_secrets"] += 1
                continue
            secret_name = account_secret_name(account.id)
            try:
                if not store.get(secret_name):
                    store.set(secret_name, plain)
                    counts["ai_accounts"] += 1
                account.api_key = ""
            except Exception:
                logger.exception("Gagal memigrasikan kunci akun AI id=%s", account.id)

        telegram = session.get(TelegramSetting, 1)
        if telegram is not None and str(telegram.bot_token or "").strip():
            raw = str(telegram.bot_token).strip()
            plain = _decrypt_legacy(raw)
            if plain:
                try:
                    if not store.get(SECRET_TELEGRAM_TOKEN):
                        store.set(SECRET_TELEGRAM_TOKEN, plain)
                        counts["telegram_tokens"] += 1
                    telegram.bot_token = ""
                except Exception:
                    logger.exception("Gagal memigrasikan token Telegram.")
            else:
                counts["unreadable_secrets"] += 1


def migrate_legacy_secrets(
    store: Optional[SecretStore] = None,
    settings_path: Optional[Path] = None,
    env_path: Optional[Path] = None,
    session_factory: Optional[Callable[[], Any]] = None,
    include_database: bool = True,
) -> Dict[str, int]:
    """Pindahkan rahasia dari settings.json, .env, dan kolom DB lama ke SecretStore."""
    secret_store = store or SecretStore()
    counts: Dict[str, int] = {
        "settings_keys": 0,
        "env_keys": 0,
        "ai_accounts": 0,
        "telegram_tokens": 0,
        "unreadable_secrets": 0,
    }
    _migrate_settings_file(secret_store, Path(settings_path or SETTINGS_FILE), counts)
    _migrate_env_file(secret_store, Path(env_path or ENV_FILE), counts)
    if include_database:
        _migrate_database(secret_store, counts, session_factory=session_factory)
    counts["total"] = (
        counts["settings_keys"]
        + counts["env_keys"]
        + counts["ai_accounts"]
        + counts["telegram_tokens"]
    )
    return counts
