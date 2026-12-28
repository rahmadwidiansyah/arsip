from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = BASE_DIR / "config"
SKILLS_DIR = BASE_DIR / "skills"
CACHE_DIR = BASE_DIR / "cache"
OUTPUT_DIR = BASE_DIR / "output"
WEB_DIR = BASE_DIR / "web"

SETTINGS_FILE = CONFIG_DIR / "settings.json"
ENV_FILE = BASE_DIR / ".env"
MASTER_XLSX_FILE = CONFIG_DIR / "master_reference.xlsx"
OUTPUT_XLSX_FILE = OUTPUT_DIR / "hasil_input_dib.xlsx"
SKILL_FILE = SKILLS_DIR / "arsip_tvri_extractor.md"

for _d in (CONFIG_DIR, SKILLS_DIR, CACHE_DIR, OUTPUT_DIR):
    _d.mkdir(parents=True, exist_ok=True)

DEFAULT_SETTINGS: Dict[str, Any] = {
    "llm_provider": "gemini",
    "gemini_api_key": "",
    "gemini_model": "gemini-2.5-flash",
    "openai_base_url": "https://openrouter.ai/api/v1",
    "openai_api_key": "",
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
}

# Pemetaan variabel lingkungan ke kunci settings (dipakai Docker/.env).
ENV_KEYS: Dict[str, str] = {
    "LLM_PROVIDER": "llm_provider",
    "GEMINI_API_KEY": "gemini_api_key",
    "GEMINI_MODEL": "gemini_model",
    "OPENAI_BASE_URL": "openai_base_url",
    "OPENAI_API_KEY": "openai_api_key",
    "OPENAI_MODEL": "openai_model",
    "SEND_VISION_PAGE1": "send_vision_page1",
    "CONFIDENCE_THRESHOLD": "confidence_threshold",
    "DESKTOP_NOTIFICATION": "desktop_notification",
    "DEFAULT_DISPOSITION_FROM": "default_disposition_from",
    "DEFAULT_DISPOSITION_TO": "default_disposition_to",
    "DEFAULT_DEVELOPMENT": "default_development",
    "DEFAULT_UNIT": "default_unit",
    "DEFAULT_LOCATION": "default_location",
    "DEFAULT_RACK": "default_rack",
    "LLM_TIMEOUT": "llm_timeout",
}

_BOOL_KEYS = {"send_vision_page1", "desktop_notification"}
_INT_KEYS = {"llm_timeout"}
_FLOAT_KEYS = {"confidence_threshold"}


def read_env_file(path: Path = ENV_FILE) -> Dict[str, str]:
    """Baca file .env sederhana (KEY=VALUE) tanpa dependency tambahan."""
    result: Dict[str, str] = {}
    if not path.exists():
        return result
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            result[key] = value
    except OSError:
        pass
    return result


def write_env_file(values: Dict[str, Any], path: Path = ENV_FILE) -> None:
    """Tulis ulang .env dari settings, mempertahankan komentar sederhana."""
    env_values = read_env_file(path)
    for env_name, setting_key in ENV_KEYS.items():
        if setting_key not in values:
            continue
        value = values[setting_key]
        if isinstance(value, bool):
            env_values[env_name] = "true" if value else "false"
        else:
            env_values[env_name] = str(value)

    lines = ["# Dikelola otomatis oleh aplikasi OCR Arsip.", "# Edit lewat tab Pengaturan atau ubah manual di sini.", ""]
    lines.extend(f"{key}={env_values[key]}" for key in ENV_KEYS if key in env_values)
    for key, value in env_values.items():
        if key not in ENV_KEYS:
            lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _coerce_env_value(key: str, value: Any) -> Any:
    if key in _BOOL_KEYS:
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {"1", "true", "yes", "on"}
    if key in _INT_KEYS:
        try:
            return int(value)
        except (TypeError, ValueError):
            return DEFAULT_SETTINGS[key]
    if key in _FLOAT_KEYS:
        try:
            return float(value)
        except (TypeError, ValueError):
            return DEFAULT_SETTINGS[key]
    return value


def load_settings() -> Dict[str, Any]:
    merged = dict(DEFAULT_SETTINGS)

    if SETTINGS_FILE.exists():
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            merged.update(
                {k: v for k, v in data.items() if k in DEFAULT_SETTINGS and v is not None}
            )
        except Exception:
            pass

    env_values = read_env_file()
    for env_name, setting_key in ENV_KEYS.items():
        raw = env_values.get(env_name)
        if raw is None or raw == "":
            continue
        merged[setting_key] = _coerce_env_value(setting_key, raw)

    for env_name, setting_key in ENV_KEYS.items():
        raw = os.environ.get(env_name)
        if raw is None or raw == "":
            continue
        merged[setting_key] = _coerce_env_value(setting_key, raw)

    return merged


def save_settings(new_settings: Dict[str, Any]) -> Dict[str, Any]:
    current = load_settings()
    for k, v in new_settings.items():
        if k in DEFAULT_SETTINGS:
            current[k] = v
    SETTINGS_FILE.write_text(
        json.dumps(current, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if ENV_FILE.exists():
        write_env_file(current)
    return current
