"""Sumber tunggal pengaturan aplikasi di ``config/settings.json``.

Variabel lingkungan dan berkas ``.env`` tidak menimpa pilihan pengguna.
Kunci API tidak pernah ditulis ke berkas pengaturan; nilai rahasia disimpan
melalui :mod:`core.secrets`.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional

from .paths import SETTINGS_FILE, ensure_runtime_dirs
from .secrets import (
    SECRET_LEGACY_GEMINI,
    SECRET_LEGACY_OPENAI,
    SecretStore,
)

logger = logging.getLogger("ocr-arsip.settings")

DEFAULT_SETTINGS: Dict[str, Any] = {
    "llm_provider": "gemini",
    "gemini_model": "gemini-2.5-flash",
    "openai_base_url": "https://openrouter.ai/api/v1",
    "openai_model": "google/gemini-2.5-flash",
    "send_vision_page1": True,
    "confidence_threshold": 0.85,
    "desktop_notification": True,
    "default_disposition_from": "Kepala TVRI Stasiun Jawa Tengah",
    "default_disposition_to": "Kepala Sub Bagian Tata Usaha",
    "default_development": "Copy",
    "default_unit": "Kasubbag TU",
    "default_location": "Ruang Subbag TU",
    "default_rack": "1",
    "llm_timeout": 120,
    "sekre_uraian_disposisi_nomor": "nomor_surat",
    "sekre_no_berkas_terakhir": "",
}

SECRET_SETTING_FIELDS = {
    "gemini_api_key": SECRET_LEGACY_GEMINI,
    "openai_api_key": SECRET_LEGACY_OPENAI,
}

_BOOL_KEYS = {"send_vision_page1", "desktop_notification"}
_INT_KEYS = {"llm_timeout"}
_FLOAT_KEYS = {"confidence_threshold"}
_SECRET_FIELDS = set(SECRET_SETTING_FIELDS)
_DISPOSITION_NUMBER_CHOICES = {"nomor_surat", "nomor_agenda"}


def _coerce(key: str, value: Any) -> Any:
    default = DEFAULT_SETTINGS[key]
    if key in _BOOL_KEYS:
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        return str(value).strip().lower() in {"1", "true", "yes", "on"}
    if key in _INT_KEYS:
        try:
            number = int(value)
        except (TypeError, ValueError):
            return default
        if key == "llm_timeout":
            return max(1, min(3600, number))
        return number
    if key in _FLOAT_KEYS:
        try:
            number = float(value)
        except (TypeError, ValueError):
            return default
        if key == "confidence_threshold":
            return max(0.0, min(1.0, number))
        return number
    if key == "sekre_uraian_disposisi_nomor":
        text = str(value or "").strip().lower()
        return text if text in _DISPOSITION_NUMBER_CHOICES else default
    if key == "llm_provider":
        text = str(value or "").strip().lower()
        return text if text in {"gemini", "openai_compatible"} else default
    return str(value if value is not None else "").strip()


def _read_file(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        logger.warning("Berkas pengaturan tidak dapat dibaca; memakai nilai bawaan.")
        return {}


def atomic_write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def load_public_settings(path: Optional[Path] = None) -> Dict[str, Any]:
    target = Path(path or SETTINGS_FILE)
    raw = _read_file(target)
    result = dict(DEFAULT_SETTINGS)
    for key in DEFAULT_SETTINGS:
        if key in raw and raw[key] is not None:
            result[key] = _coerce(key, raw[key])
    return result


def load_runtime_settings(
    path: Optional[Path] = None,
    store: Optional[SecretStore] = None,
) -> Dict[str, Any]:
    result = load_public_settings(path)
    secret_store = store or SecretStore()
    result["gemini_api_key"] = secret_store.get(SECRET_LEGACY_GEMINI)
    result["openai_api_key"] = secret_store.get(SECRET_LEGACY_OPENAI)
    return result


def load_settings(
    path: Optional[Path] = None,
    store: Optional[SecretStore] = None,
) -> Dict[str, Any]:
    """Alias kompatibilitas untuk pemanggil lama yang membutuhkan kunci runtime."""
    return load_runtime_settings(path=path, store=store)


def save_settings(
    new_settings: Dict[str, Any],
    path: Optional[Path] = None,
    store: Optional[SecretStore] = None,
) -> Dict[str, Any]:
    target = Path(path or SETTINGS_FILE)
    ensure_runtime_dirs()
    current = load_public_settings(target)

    secret_store = store or SecretStore()
    for field, secret_name in SECRET_SETTING_FIELDS.items():
        if field not in new_settings:
            continue
        raw_secret = new_settings.get(field)
        if raw_secret is None:
            continue
        text = str(raw_secret).strip()
        if text:
            secret_store.set(secret_name, text)

    for key, value in new_settings.items():
        if key in DEFAULT_SETTINGS and key not in _SECRET_FIELDS:
            current[key] = _coerce(key, value)

    # Kunci rahasia lama tidak boleh ikut tersimpan di settings.json.
    persisted = {key: current[key] for key in DEFAULT_SETTINGS}
    atomic_write_json(target, persisted)
    return load_public_settings(target)
