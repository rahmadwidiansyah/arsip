"""Penyimpanan kredensial Google (OAuth Desktop + PKCE) di SecretStore.

Client ID, Client secret, access token, dan refresh token TIDAK pernah ditulis
ke ``settings.json``, log, atau berkas lain; semua lewat ``core.secrets``
(keyring OS atau vault Fernet lokal).

Client ID + Client secret bawaan ditanam saat build dari GitHub Secrets
(``GOOGLE_CLIENT_ID`` / ``GOOGLE_CLIENT_SECRET``) ke modul
``core/engine/_google_build_config.py`` yang tidak di-commit. Isian di
Pengaturan Sekre disimpan di SecretStore dan menimpa bawaan tersebut. Bila
keduanya kosong, fitur Google nonaktif dan jalur Apps Script tetap tersedia.
"""

from __future__ import annotations

import time
from typing import Any, Dict, Optional, Tuple

from core.secrets import SecretStore, delete_secret, get_secret, set_secret
from core.settings import load_public_settings, save_settings

SECRET_GOOGLE_CLIENT_ID = "google_oauth_client_id"
SECRET_GOOGLE_CLIENT_SECRET = "google_oauth_client_secret"
SECRET_GOOGLE_REFRESH_TOKEN = "google_oauth_refresh_token"
SECRET_GOOGLE_ACCESS_TOKEN = "google_oauth_access_token"
SECRET_GOOGLE_ACCESS_EXPIRES = "google_oauth_access_expires_at"
SECRET_GOOGLE_ACCOUNT_EMAIL = "google_oauth_account_email"

SETTING_SPREADSHEET = "sekre_google_spreadsheet_url"

# Access token dianggap kedaluwarsa 60 detik lebih awal agar tidak ditolak API.
_EXPIRY_MARGIN_SECONDS = 60

try:  # Dibuat oleh packaging/embed_google_credentials.py saat build.
    from . import _google_build_config as _build_cfg
except Exception:  # noqa: BLE001 - modul build tidak ada di lingkungan sumber
    _build_cfg = None


def _clean(value: Any) -> str:
    return str(value or "").strip()


def builtin_credentials() -> Tuple[str, str]:
    """Client ID + secret yang ditanam saat build (kosong bila tidak ada)."""
    if _build_cfg is None:
        return "", ""
    return (
        _clean(getattr(_build_cfg, "GOOGLE_CLIENT_ID", "")),
        _clean(getattr(_build_cfg, "GOOGLE_CLIENT_SECRET", "")),
    )


def resolve_client_credentials(
    store: Optional[SecretStore] = None,
    *,
    client_id: str = "",
    client_secret: str = "",
) -> Tuple[str, str]:
    """Kredensial OAuth efektif: isian pengguna > tersimpan > bawaan build.

    Parameter ``client_id`` / ``client_secret`` adalah nilai isian UI yang
    belum tentu tersimpan; string kosong berarti memakai nilai tersimpan atau
    bawaan build.
    """
    store = store or SecretStore()
    saved_id = _clean(get_secret(SECRET_GOOGLE_CLIENT_ID, store=store))
    saved_secret = _clean(get_secret(SECRET_GOOGLE_CLIENT_SECRET, store=store))
    builtin_id, builtin_secret = builtin_credentials()
    return (
        _clean(client_id) or saved_id or builtin_id,
        _clean(client_secret) or saved_secret or builtin_secret,
    )


def load_google_config(store: Optional[SecretStore] = None) -> Dict[str, Any]:
    """Status konfigurasi Google (tanpa membocorkan nilai secret/token)."""
    store = store or SecretStore()
    settings = load_public_settings()
    saved_id = _clean(get_secret(SECRET_GOOGLE_CLIENT_ID, store=store))
    saved_secret = _clean(get_secret(SECRET_GOOGLE_CLIENT_SECRET, store=store))
    refresh = _clean(get_secret(SECRET_GOOGLE_REFRESH_TOKEN, store=store))
    email = _clean(get_secret(SECRET_GOOGLE_ACCOUNT_EMAIL, store=store))
    spreadsheet = _clean(settings.get(SETTING_SPREADSHEET))
    builtin_id, builtin_secret = builtin_credentials()

    effective_id = saved_id or builtin_id
    effective_secret = saved_secret or builtin_secret
    credentials_ready = bool(effective_id and effective_secret)
    return {
        "client_id": saved_id,
        "has_client_id": bool(effective_id),
        "has_client_secret": bool(effective_secret),
        "has_client_id_override": bool(saved_id),
        "has_client_secret_override": bool(saved_secret),
        "has_builtin_client_id": bool(builtin_id),
        "has_builtin_client_secret": bool(builtin_secret),
        "has_oauth_client": credentials_ready,
        "has_refresh_token": bool(refresh),
        "account_email": email,
        "spreadsheet_url": spreadsheet,
        "configured": bool(credentials_ready and refresh and spreadsheet),
    }


def save_client_id(client_id: str, store: Optional[SecretStore] = None) -> None:
    """Simpan Client ID isian pengguna (string kosong menghapus override)."""
    set_secret(SECRET_GOOGLE_CLIENT_ID, _clean(client_id), store=store)


def save_client_secret(client_secret: str, store: Optional[SecretStore] = None) -> None:
    """Simpan Client secret OAuth di SecretStore (tidak ke settings.json)."""
    set_secret(SECRET_GOOGLE_CLIENT_SECRET, _clean(client_secret), store=store)


def save_spreadsheet_url(url: str) -> None:
    settings = load_public_settings()
    settings[SETTING_SPREADSHEET] = _clean(url)
    save_settings(settings)


def save_tokens(
    token_response: Dict[str, Any],
    *,
    email: str = "",
    store: Optional[SecretStore] = None,
) -> None:
    """Simpan access token + refresh token (bila ada) dan waktu kedaluwarsa."""
    store = store or SecretStore()
    access = _clean(token_response.get("access_token"))
    if not access:
        raise ValueError("Respons token Google tidak memuat access_token.")
    expires_in = token_response.get("expires_in")
    try:
        lifetime = int(expires_in)
    except (TypeError, ValueError):
        lifetime = 3600
    set_secret(SECRET_GOOGLE_ACCESS_TOKEN, access, store=store)
    set_secret(
        SECRET_GOOGLE_ACCESS_EXPIRES, str(int(time.time()) + lifetime), store=store
    )
    refresh = _clean(token_response.get("refresh_token"))
    if refresh:
        set_secret(SECRET_GOOGLE_REFRESH_TOKEN, refresh, store=store)
    if email:
        set_secret(SECRET_GOOGLE_ACCOUNT_EMAIL, email, store=store)


def cached_access_token(store: Optional[SecretStore] = None) -> str:
    """Access token yang masih berlaku, atau string kosong bila perlu refresh."""
    store = store or SecretStore()
    token = get_secret(SECRET_GOOGLE_ACCESS_TOKEN, store=store)
    if not token:
        return ""
    raw_expiry = get_secret(SECRET_GOOGLE_ACCESS_EXPIRES, store=store)
    try:
        expiry = int(raw_expiry)
    except (TypeError, ValueError):
        return ""
    if expiry - _EXPIRY_MARGIN_SECONDS <= int(time.time()):
        return ""
    return token


def refresh_token(store: Optional[SecretStore] = None) -> str:
    return get_secret(SECRET_GOOGLE_REFRESH_TOKEN, store=store)


def get_access_token(
    store: Optional[SecretStore] = None,
    transport=None,
) -> str:
    """Ambil access token valid; refresh otomatis memakai refresh token."""
    from .google_sheets import GoogleAuthError, refresh_access_token

    store = store or SecretStore()
    cached = cached_access_token(store=store)
    if cached:
        return cached
    client_id, client_secret = resolve_client_credentials(store=store)
    refresh = refresh_token(store=store)
    if not (client_id and client_secret and refresh):
        raise GoogleAuthError(
            "Belum terhubung ke Google. Lengkapi Client ID dan Client secret "
            "OAuth lalu hubungkan akun di Pengaturan Global."
        )
    data = refresh_access_token(
        client_id,
        refresh,
        client_secret=client_secret,
        transport=transport,
    )
    save_tokens(data, store=store)
    return str(data["access_token"])


def disconnect(store: Optional[SecretStore] = None) -> None:
    """Hapus token dari SecretStore (kredensial klien & URL tetap)."""
    store = store or SecretStore()
    for name in (
        SECRET_GOOGLE_REFRESH_TOKEN,
        SECRET_GOOGLE_ACCESS_TOKEN,
        SECRET_GOOGLE_ACCESS_EXPIRES,
        SECRET_GOOGLE_ACCOUNT_EMAIL,
    ):
        delete_secret(name, store=store)


def load_config(store: Optional[SecretStore] = None) -> Dict[str, Any]:
    """Alias eksplisit untuk ``load_google_config`` (dipakai service Sekre)."""
    return load_google_config(store=store)


__all__ = [
    "load_config",
    "SECRET_GOOGLE_ACCOUNT_EMAIL",
    "SECRET_GOOGLE_ACCESS_EXPIRES",
    "SECRET_GOOGLE_ACCESS_TOKEN",
    "SECRET_GOOGLE_CLIENT_ID",
    "SECRET_GOOGLE_CLIENT_SECRET",
    "SECRET_GOOGLE_REFRESH_TOKEN",
    "SETTING_SPREADSHEET",
    "builtin_credentials",
    "cached_access_token",
    "disconnect",
    "get_access_token",
    "load_google_config",
    "refresh_token",
    "resolve_client_credentials",
    "save_client_id",
    "save_client_secret",
    "save_spreadsheet_url",
    "save_tokens",
]
