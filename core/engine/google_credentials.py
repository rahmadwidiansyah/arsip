"""Penyimpanan kredensial Google (OAuth Desktop + PKCE) di SecretStore.

Access token, refresh token, dan client id OAuth TIDAK pernah ditulis ke
``settings.json``, log, atau berkas lain; semua lewat ``core.secrets``
(keyring OS atau vault Fernet lokal).
"""

from __future__ import annotations

import time
from typing import Any, Dict, Optional

from core.secrets import SecretStore, delete_secret, get_secret, set_secret
from core.settings import load_public_settings, save_settings

SECRET_GOOGLE_CLIENT_ID = "google_oauth_client_id"
SECRET_GOOGLE_REFRESH_TOKEN = "google_oauth_refresh_token"
SECRET_GOOGLE_ACCESS_TOKEN = "google_oauth_access_token"
SECRET_GOOGLE_ACCESS_EXPIRES = "google_oauth_access_expires_at"
SECRET_GOOGLE_ACCOUNT_EMAIL = "google_oauth_account_email"

SETTING_SPREADSHEET = "sekre_google_spreadsheet_url"

# Access token dianggap kedaluwarsa 60 detik lebih awal agar tidak ditolak API.
_EXPIRY_MARGIN_SECONDS = 60


def load_google_config(store: Optional[SecretStore] = None) -> Dict[str, Any]:
    """Status konfigurasi Google (tanpa membocorkan nilai token)."""
    store = store or SecretStore()
    settings = load_public_settings()
    client_id = get_secret(SECRET_GOOGLE_CLIENT_ID, store=store)
    refresh_token = get_secret(SECRET_GOOGLE_REFRESH_TOKEN, store=store)
    email = get_secret(SECRET_GOOGLE_ACCOUNT_EMAIL, store=store)
    spreadsheet = str(settings.get(SETTING_SPREADSHEET) or "").strip()
    return {
        "client_id": client_id,
        "has_client_id": bool(client_id),
        "has_refresh_token": bool(refresh_token),
        "account_email": email,
        "spreadsheet_url": spreadsheet,
        "configured": bool(client_id and refresh_token and spreadsheet),
    }


def save_client_id(client_id: str, store: Optional[SecretStore] = None) -> None:
    clean = str(client_id or "").strip()
    if clean and not clean.endswith(".apps.googleusercontent.com"):
        # Client ID Desktop umumnya berakhiran .apps.googleusercontent.com.
        # Nilai lain tetap disimpan agar pengguna tidak terkunci bila format berubah.
        clean = clean
    set_secret(SECRET_GOOGLE_CLIENT_ID, clean, store=store)


def save_spreadsheet_url(url: str) -> None:
    settings = load_public_settings()
    settings[SETTING_SPREADSHEET] = str(url or "").strip()
    save_settings(settings)


def save_tokens(
    token_response: Dict[str, Any],
    *,
    email: str = "",
    store: Optional[SecretStore] = None,
) -> None:
    """Simpan access token + refresh token (bila ada) dan waktu kedaluwarsa."""
    store = store or SecretStore()
    access = str(token_response.get("access_token") or "").strip()
    if not access:
        raise ValueError("Respons token Google tidak memuat access_token.")
    expires_in = token_response.get("expires_in")
    try:
        lifetime = int(expires_in)
    except (TypeError, ValueError):
        lifetime = 3600
    set_secret(SECRET_GOOGLE_ACCESS_TOKEN, access, store=store)
    set_secret(SECRET_GOOGLE_ACCESS_EXPIRES, str(int(time.time()) + lifetime), store=store)
    refresh = str(token_response.get("refresh_token") or "").strip()
    if refresh:
        set_secret(SECRET_GOOGLE_REFRESH_TOKEN, refresh, store=store)
    if email:
        set_secret(SECRET_GOOGLE_ACCOUNT_EMAIL, str(email).strip(), store=store)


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
    client_id = get_secret(SECRET_GOOGLE_CLIENT_ID, store=store)
    refresh = refresh_token(store=store)
    if not client_id or not refresh:
        raise GoogleAuthError(
            "Belum terhubung ke Google. Hubungkan akun di Pengaturan modul Sekre."
        )
    data = refresh_access_token(client_id, refresh, transport=transport)
    save_tokens(data, store=store)
    return str(data["access_token"])


def disconnect(store: Optional[SecretStore] = None) -> None:
    """Hapus token & client id dari SecretStore (spreadsheet URL tetap)."""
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
    "SECRET_GOOGLE_REFRESH_TOKEN",
    "SETTING_SPREADSHEET",
    "cached_access_token",
    "disconnect",
    "get_access_token",
    "load_google_config",
    "refresh_token",
    "save_client_id",
    "save_spreadsheet_url",
    "save_tokens",
]
