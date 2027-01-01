"""Kompatibilitas konfigurasi lama.

Sumber tunggal pengaturan sekarang berada di :mod:`core.settings` dan
:mod:`core.paths`. Modul ini tidak lagi membaca atau menulis ``.env`` untuk
mengubah pilihan pengguna; helper baca/tulis ``.env`` hanya dipertahankan
untuk kebutuhan migrasi lama.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from core.paths import (
    BASE_DIR,
    CACHE_DIR,
    CONFIG_DIR,
    DATA_DIR,
    DOCUMENTS_DIR,
    ENV_FILE,
    MASTER_XLSX_FILE,
    OUTPUT_DIR,
    OUTPUT_XLSX_FILE,
    SETTINGS_FILE,
    SKILL_FILE,
    SKILLS_DIR,
)
from core.settings import (
    DEFAULT_SETTINGS as _CORE_DEFAULT_SETTINGS,
    load_public_settings,
    load_runtime_settings,
    save_settings as _save_core_settings,
)
from core.secrets import SecretStore

DEFAULT_SETTINGS: Dict[str, Any] = {
    **_CORE_DEFAULT_SETTINGS,
    "gemini_api_key": "",
    "openai_api_key": "",
}

# Nama variabel lingkungan lama. Tidak dipakai untuk menimpa settings.json;
# dipertahankan agar modul/alat lama yang mengimpor nama ini tetap berjalan.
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


def read_env_file(path: Path = ENV_FILE) -> Dict[str, str]:
    """Baca berkas KEY=VALUE lama tanpa memengaruhinya pada settings runtime."""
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
    """Tulis .env lama (legacy). Aplikasi desktop tidak memanggil fungsi ini."""
    env_values = read_env_file(path)
    for env_name, setting_key in ENV_KEYS.items():
        if setting_key not in values:
            continue
        value = values[setting_key]
        if isinstance(value, bool):
            env_values[env_name] = "true" if value else "false"
        else:
            env_values[env_name] = str(value)

    lines = [
        "# Dikelola otomatis oleh aplikasi OCR Arsip (legacy).",
        "# Sumber pengaturan utama: config/settings.json.",
        "",
    ]
    lines.extend(f"{key}={env_values[key]}" for key in ENV_KEYS if key in env_values)
    for key, value in env_values.items():
        if key not in ENV_KEYS:
            lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_settings(
    path: Optional[Path] = None, store: Optional[SecretStore] = None
) -> Dict[str, Any]:
    """Muat pengaturan runtime (settings.json + rahasia dari SecretStore)."""
    return load_runtime_settings(path=path, store=store)


def save_settings(
    new_settings: Dict[str, Any],
    path: Optional[Path] = None,
    store: Optional[SecretStore] = None,
) -> Dict[str, Any]:
    """Simpan pengaturan melalui core.settings, lalu kembalikan nilai runtime."""
    _save_core_settings(new_settings, path=path, store=store)
    return load_runtime_settings(path=path, store=store)


__all__ = [
    "BASE_DIR",
    "CACHE_DIR",
    "CONFIG_DIR",
    "DATA_DIR",
    "DEFAULT_SETTINGS",
    "DOCUMENTS_DIR",
    "ENV_FILE",
    "ENV_KEYS",
    "MASTER_XLSX_FILE",
    "OUTPUT_DIR",
    "OUTPUT_XLSX_FILE",
    "SETTINGS_FILE",
    "SKILLS_DIR",
    "SKILL_FILE",
    "load_public_settings",
    "load_settings",
    "read_env_file",
    "save_settings",
    "write_env_file",
]
