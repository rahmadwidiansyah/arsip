"""Discovery katalog model per akun, cache 6 jam, last-known-good."""

from __future__ import annotations

import time
from typing import Any, Dict, List
from urllib.parse import urlparse

import httpx
from sqlalchemy import select

from core.db import SessionLocal
from .crypto import get_account_api_key
from .models import AiAccount, AiModel
from .normalizer import normalize_compatible, normalize_gemini

CACHE_TTL_SECONDS = 21600
MAX_PAGES = 10
GEMINI_MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models"


class DiscoveryAuthException(RuntimeError):
    pass


def _safe_base_url(base_url: str) -> str:
    parsed = urlparse(base_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise RuntimeError("Base URL tidak valid.")
    if parsed.username or parsed.password:
        raise RuntimeError("Base URL tidak boleh memuat kredensial.")
    return base_url.rstrip("/")


def _persist(account_id: int, provider: str, normalized: List[Dict[str, Any]]) -> None:
    seen: List[str] = []
    now = time.time()
    with SessionLocal.begin() as session:
        for info in normalized:
            model_id = str(info.get("id") or "").strip()
            if not model_id:
                continue
            seen.append(model_id)
            existing = session.scalar(
                select(AiModel).where(
                    AiModel.account_id == account_id, AiModel.model_id == model_id
                )
            )
            if existing is None:
                existing = AiModel(account_id=account_id, model_id=model_id)
                session.add(existing)
            existing.display_name = str(info.get("display_name") or model_id)
            existing.supports_generate = bool(info.get("supports_generate"))
            existing.category = str(info.get("category") or "other")
            existing.variant = str(info.get("variant") or "other")
            existing.release_channel = str(info.get("release_channel") or "unknown")
            existing.free_tier = str(info.get("free_tier") or "unknown")
            existing.is_eligible = bool(info.get("is_eligible"))
            existing.input_token_limit = info.get("input_token_limit")
            existing.output_token_limit = info.get("output_token_limit")
            existing.last_seen_at = now
            existing.last_error = None

        if seen:
            for model in session.scalars(
                select(AiModel).where(AiModel.account_id == account_id)
            ).all():
                if model.model_id not in seen:
                    model.failure_count = int(model.failure_count or 0) + 1
                    model.last_error = "Tidak muncul pada discovery terakhir (ditandai, tidak dihapus)."


def _load_catalog(account_id: int) -> List[Dict[str, Any]]:
    with SessionLocal() as session:
        models = session.scalars(
            select(AiModel)
            .where(AiModel.account_id == account_id)
            .order_by(AiModel.model_id)
        ).all()
        return [model.to_dict() for model in models]


def _result(
    account_id: int,
    provider: str,
    source: str,
    models: List[Dict[str, Any]],
    error: str = "",
) -> Dict[str, Any]:
    return {
        "account_id": account_id,
        "provider": provider,
        "source": source,
        "discovered": len(models),
        "eligible": sum(
            1 for m in models if m.get("is_eligible") and m.get("supports_generate")
        ),
        "models": models,
        "error": error,
    }


def discover(account_id: int, force: bool = False, timeout: int = 20) -> Dict[str, Any]:
    with SessionLocal() as session:
        account = session.get(AiAccount, account_id)
        if account is None:
            return _result(account_id, "unknown", "error", [], "Akun tidak ditemukan.")
        provider = account.provider
        api_key = get_account_api_key(account)
        base_url = account.base_url or ""
        last_discovery = account.last_discovery_at
        discovery_status = account.discovery_status

    if not force and last_discovery and discovery_status == "live":
        if time.time() - float(last_discovery) < CACHE_TTL_SECONDS:
            return _result(account_id, provider, "cache", _load_catalog(account_id))

    try:
        if provider == "gemini" and not api_key:
            raise DiscoveryAuthException("API key kosong.")

        normalized: List[Dict[str, Any]] = []
        headers = {"User-Agent": "ocr-arsip/1.0"}

        if provider == "gemini":
            headers["x-goog-api-key"] = api_key
            page_token = ""
            with httpx.Client(
                timeout=timeout, follow_redirects=False, headers=headers
            ) as client:
                for _ in range(MAX_PAGES):
                    params = {"pageSize": 100}
                    if page_token:
                        params["pageToken"] = page_token
                    response = client.get(GEMINI_MODELS_URL, params=params)
                    if response.status_code in (401, 403):
                        raise DiscoveryAuthException("Gemini authentication failed.")
                    if response.status_code in (408, 429, 500, 502, 503, 504):
                        raise RuntimeError(
                            f"Gemini models API transient error ({response.status_code})."
                        )
                    if not (200 <= response.status_code < 300):
                        raise RuntimeError(
                            f"Gemini models API error ({response.status_code})."
                        )
                    data = response.json()
                    batch = data.get("models") or []
                    for raw in batch:
                        if isinstance(raw, dict):
                            normalized.append(normalize_gemini(raw))
                    page_token = data.get("nextPageToken") or ""
                    if not page_token:
                        break
        elif provider == "openai_compatible":
            url = f"{_safe_base_url(base_url)}/models"
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            with httpx.Client(
                timeout=timeout, follow_redirects=False, headers=headers
            ) as client:
                response = client.get(url)
            if response.status_code in (302, 301, 307, 308):
                raise RuntimeError("Endpoint me-redirect (ditolak demi keamanan).")
            if response.status_code in (401, 403):
                raise DiscoveryAuthException("Authentication failed.")
            if not (200 <= response.status_code < 300):
                raise RuntimeError(f"Models API error ({response.status_code}).")
            data = response.json()
            for item in data.get("data") or []:
                model_id = (
                    str(item.get("id") or "").strip() if isinstance(item, dict) else ""
                )
                if model_id:
                    normalized.append(normalize_compatible(model_id, provider))
        else:
            raise RuntimeError(
                f"Provider {provider} tidak mendukung discovery di aplikasi ini."
            )

        _persist(account_id, provider, normalized)
        with SessionLocal.begin() as session:
            account = session.get(AiAccount, account_id)
            if account is not None:
                account.last_discovery_at = time.time()
                account.discovery_status = "live"
                account.is_valid = True
                if account.health_status == "invalid":
                    account.health_status = "unknown"
                if account.last_test_status == "auth_error":
                    account.last_test_status = None
                    account.last_test_message = None
        return _result(account_id, provider, "live", _load_catalog(account_id))
    except DiscoveryAuthException as exc:
        with SessionLocal.begin() as session:
            account = session.get(AiAccount, account_id)
            if account is not None:
                account.is_valid = False
                account.health_status = "invalid"
                account.discovery_status = "error"
                account.last_test_status = "auth_error"
                account.last_test_message = str(exc)
        return _result(
            account_id, provider, "error", _load_catalog(account_id), str(exc)
        )
    except Exception as exc:
        with SessionLocal.begin() as session:
            account = session.get(AiAccount, account_id)
            if account is not None:
                account.discovery_status = "cache-stale"
        return _result(
            account_id,
            provider,
            "cache-stale" if _load_catalog(account_id) else "error",
            _load_catalog(account_id),
            str(exc),
        )
