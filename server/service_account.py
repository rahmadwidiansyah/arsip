"""Service account Google untuk server (di luar browser, tidak pernah di log).

Kredensial dibaca dari berkas JSON di path yang diberikan lewat variabel
lingkungan; isi berkas (private key) tidak pernah dicetak, disimpan di database,
maupun dikirim ke template. Yang boleh muncul di log hanya ``client_email``.

Token akses dibuat dengan menandatangani JWT RS256 memakai ``cryptography``
(sudah menjadi dependensi inti), lalu ditukar di endpoint OAuth2 Google.
Proses token ini sepenuhnya server-side: peramban tidak pernah melihat
kredensial maupun token.

BELUM TERVERIFIKASI terhadap Google sungguhan: pengujian memakai transport
HTTP palsu karena berkas service account pengguna belum tersedia.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

logger = logging.getLogger("ocr-arsip.server.service_account")

SHEETS_SCOPE = "https://www.googleapis.com/auth/spreadsheets"
TOKEN_URI = "https://oauth2.googleapis.com/token"
# Perpanjang lebih awal agar tidak ada permintaan dengan token hampir habis.
TOKEN_SAFETY_SECONDS = 120

ENV_SERVICE_ACCOUNT_FILE = "OCR_ARSIP_SERVER_SERVICE_ACCOUNT_FILE"


class ServiceAccountError(RuntimeError):
    """Kredensial service account tidak ada/tidak valid."""


@dataclass(frozen=True)
class ServiceAccount:
    client_email: str
    private_key: str
    token_uri: str

    def __repr__(self) -> str:  # jangan pernah bocorkan private key
        return f"ServiceAccount(client_email={self.client_email!r})"


def service_account_path() -> Optional[Path]:
    raw = (os.environ.get(ENV_SERVICE_ACCOUNT_FILE) or "").strip()
    return Path(raw) if raw else None


def load_service_account(path: Optional[Path] = None) -> ServiceAccount:
    """Muat berkas JSON service account; rahasia tidak ikut ke pesan galat."""
    target = path or service_account_path()
    if target is None:
        raise ServiceAccountError(
            f"Set {ENV_SERVICE_ACCOUNT_FILE} ke berkas JSON service account Google."
        )
    if not target.exists():
        raise ServiceAccountError(
            f"Berkas service account tidak ditemukan: {target.name}"
        )
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        # Pesan galat sengaja tidak memuat isi berkas.
        raise ServiceAccountError("Berkas service account tidak dapat dibaca.") from exc

    email = str(raw.get("client_email") or "").strip()
    private_key = str(raw.get("private_key") or "").strip()
    if not email or not private_key:
        raise ServiceAccountError(
            "Berkas service account tidak memuat client_email/private_key."
        )
    return ServiceAccount(
        client_email=email,
        private_key=private_key,
        token_uri=str(raw.get("token_uri") or TOKEN_URI),
    )


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def build_assertion(
    account: ServiceAccount,
    *,
    now: Optional[float] = None,
    lifetime: int = 3600,
) -> str:
    """JWT RS256 untuk penukaran token (klaim ``scope`` = Sheets)."""
    issued = int(now if now is not None else time.time())
    header = {"alg": "RS256", "typ": "JWT"}
    claims = {
        "iss": account.client_email,
        "scope": SHEETS_SCOPE,
        "aud": account.token_uri or TOKEN_URI,
        "exp": issued + int(lifetime),
        "iat": issued,
    }
    signing_input = (
        f"{_b64url(json.dumps(header, separators=(',', ':')).encode())}."
        f"{_b64url(json.dumps(claims, separators=(',', ':')).encode())}"
    ).encode("ascii")
    key = serialization.load_pem_private_key(
        account.private_key.encode("utf-8"), password=None
    )
    signature = key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{signing_input.decode('ascii')}.{_b64url(signature)}"


_cache: Dict[str, Any] = {"token": "", "expires_at": 0.0, "email": ""}


def reset_token_cache() -> None:
    _cache.update({"token": "", "expires_at": 0.0, "email": ""})


def access_token(
    account: Optional[ServiceAccount] = None,
    *,
    transport: Optional[httpx.BaseTransport] = None,
    now: Optional[float] = None,
) -> str:
    """Token akses Sheets untuk service account (di-cache sampai kedaluwarsa)."""
    current = float(now if now is not None else time.time())
    target = account or load_service_account()
    if (
        _cache["token"]
        and _cache["email"] == target.client_email
        and _cache["expires_at"] - TOKEN_SAFETY_SECONDS > current
    ):
        return str(_cache["token"])

    assertion = build_assertion(target, now=current)
    try:
        with httpx.Client(timeout=30.0, transport=transport) as http:
            response = http.post(
                target.token_uri or TOKEN_URI,
                data={
                    "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                    "assertion": assertion,
                },
            )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ServiceAccountError(
            "Gagal menukar token service account ke Google."
        ) from exc

    token = str(payload.get("access_token") or "").strip()
    if not token:
        raise ServiceAccountError("Google tidak mengembalikan access_token.")
    try:
        expires_in = int(payload.get("expires_in") or 3600)
    except (TypeError, ValueError):
        expires_in = 3600
    _cache.update(
        {
            "token": token,
            "expires_at": current + expires_in,
            "email": target.client_email,
        }
    )
    logger.info("Token Sheets dibuat untuk service account %s.", target.client_email)
    return token


__all__ = [
    "ENV_SERVICE_ACCOUNT_FILE",
    "SHEETS_SCOPE",
    "ServiceAccount",
    "ServiceAccountError",
    "access_token",
    "build_assertion",
    "load_service_account",
    "reset_token_cache",
    "service_account_path",
]
