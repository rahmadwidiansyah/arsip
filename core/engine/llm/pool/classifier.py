"""Klasifikasi error AI: model vs akun, retry vs pindah kandidat."""

from __future__ import annotations

import re
from typing import Any, Dict, Optional

from ..exceptions import (
    AiConfigurationException,
    AiProviderException,
    AiRateLimitException,
    AiTimeoutException,
    AiTokenLimitException,
)

CAT_MODEL_NOT_FOUND = "MODEL_NOT_FOUND"
CAT_AUTH = "AUTH"
CAT_RATE_LIMIT_MODEL = "RATE_LIMIT_MODEL"
CAT_QUOTA = "QUOTA"
CAT_SERVER = "SERVER"
CAT_TIMEOUT = "TIMEOUT"
CAT_NETWORK = "NETWORK"
CAT_INVALID_REQUEST = "INVALID_REQUEST"
CAT_CONTEXT_LIMIT = "CONTEXT_LIMIT"
CAT_INVALID_RESPONSE = "INVALID_RESPONSE"
CAT_UNKNOWN = "UNKNOWN"

ACTION_RETRY_SAME = "RETRY_SAME"
ACTION_NEXT_MODEL = "NEXT_MODEL"
ACTION_NEXT_ACCOUNT = "NEXT_ACCOUNT"
ACTION_NEXT_PROVIDER = "NEXT_PROVIDER"
ACTION_PERMANENT = "PERMANENT"


def _out(
    category: str,
    action: str,
    scope: str,
    retryable: bool = False,
    retry_after: Optional[float] = None,
    safe_message: str = "Kegagalan AI.",
) -> Dict[str, Any]:
    return {
        "category": category,
        "action": action,
        "scope": scope,
        "retryable": retryable,
        "retry_after_s": min(max(0.0, retry_after or 0.0), 300.0) or None,
        "safe_message": safe_message,
    }


def _status(exc: Exception) -> Optional[int]:
    match = re.search(r"HTTP\s+(\d{3})", str(exc), flags=re.IGNORECASE)
    if match:
        return int(match.group(1))
    code = getattr(exc, "status_code", None)
    if isinstance(code, int) and 100 <= code <= 599:
        return code
    return None


def _retry_after(exc: Exception) -> Optional[float]:
    match = re.search(
        r"retry[_\s-]*after[:\s]+(\d+(?:\.\d+)?)", str(exc), flags=re.IGNORECASE
    )
    if match:
        return float(match.group(1))
    match = re.search(
        r"try again in (\d+(?:\.\d+)?)\s*s", str(exc), flags=re.IGNORECASE
    )
    if match:
        return float(match.group(1))
    return None


def classify(exc: Exception) -> Dict[str, Any]:
    text = f"{exc} {type(exc).__name__}".lower()
    status = _status(exc)

    if (
        status in (401, 403)
        or "api key tidak valid" in text
        or "api_key_invalid" in text
    ):
        return _out(
            CAT_AUTH,
            ACTION_NEXT_ACCOUNT,
            "account",
            safe_message="API key tidak valid atau akses ditolak.",
        )

    if isinstance(exc, AiTokenLimitException) or (
        status == 400
        and any(
            h in text
            for h in ("token", "context", "input too long", "exceeded", "maximum")
        )
    ):
        return _out(
            CAT_CONTEXT_LIMIT,
            ACTION_NEXT_MODEL,
            "model",
            safe_message="Konteks/token melebihi batas.",
        )

    if (
        status == 404
        or "no active credentials" in text
        or "model is unavailable" in text
        or any(
            h in text
            for h in ("model_not_found", "not found", "no such model", "not supported")
        )
    ):
        return _out(
            CAT_MODEL_NOT_FOUND,
            ACTION_NEXT_MODEL,
            "model",
            safe_message="Model tidak ditemukan atau tidak tersedia di provider.",
        )

    if (
        isinstance(exc, AiRateLimitException)
        or status == 429
        or "rate limit" in text
        or "resource exhausted" in text
    ):
        after = _retry_after(exc)
        if any(h in text for h in ("quota", "billing", "project", "account")):
            return _out(
                CAT_QUOTA,
                ACTION_NEXT_ACCOUNT,
                "account",
                retry_after=after,
                safe_message="Kuota akun/project habis.",
            )
        return _out(
            CAT_RATE_LIMIT_MODEL,
            ACTION_NEXT_MODEL,
            "model",
            retry_after=after,
            safe_message="Rate limit model tercapai.",
        )

    if isinstance(exc, AiTimeoutException) or status in (408, 500, 502, 503, 504):
        category = CAT_SERVER if status in (500, 502, 503, 504) else CAT_TIMEOUT
        return _out(
            category,
            ACTION_RETRY_SAME,
            "pair",
            retryable=True,
            retry_after=_retry_after(exc),
            safe_message="Provider sibuk atau timeout.",
        )

    if any(
        h in text
        for h in ("connecterror", "connection", "network", "timed out", "timeout")
    ):
        return _out(
            CAT_NETWORK,
            ACTION_RETRY_SAME,
            "pair",
            retryable=True,
            safe_message="Gangguan jaringan ke provider.",
        )

    if status == 400 or isinstance(exc, ValueError):
        return _out(
            CAT_INVALID_REQUEST,
            ACTION_PERMANENT,
            "request",
            safe_message="Permintaan tidak valid.",
        )

    if isinstance(exc, AiProviderException) and any(
        h in text for h in ("kosong", "decode json", "tidak valid", "bukan json")
    ):
        return _out(
            CAT_INVALID_RESPONSE,
            ACTION_NEXT_MODEL,
            "model",
            safe_message="Respons provider tidak valid.",
        )

    if isinstance(exc, AiConfigurationException):
        return _out(
            CAT_AUTH,
            ACTION_NEXT_ACCOUNT,
            "account",
            safe_message="Konfigurasi akun tidak valid.",
        )

    return _out(
        CAT_UNKNOWN, ACTION_NEXT_MODEL, "model", safe_message="Kegagalan tidak dikenal."
    )
