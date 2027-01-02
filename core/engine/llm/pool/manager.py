"""CRUD akun AI, test koneksi nyata, discovery, dan pengaturan routing."""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select

from core.db import SessionLocal
from ..factory import LLMAdapterFactory
from ..schemas import LLMRequest
from . import discovery
from .crypto import (
    delete_account_api_key,
    get_account_api_key,
    set_account_api_key,
)
from .health import in_cooldown, reset_account
from .models import AiAccount, AiModel, AiRouting
from .normalizer import normalize_compatible

logger = logging.getLogger("ocr-arsip.llm.manager")

VALID_PROVIDERS = {"gemini", "openai_compatible"}


def list_accounts() -> List[Dict[str, Any]]:
    with SessionLocal() as session:
        accounts = session.scalars(
            select(AiAccount).order_by(
                AiAccount.provider, AiAccount.priority, AiAccount.id
            )
        ).all()
        result = []
        for account in accounts:
            count = (
                session.scalar(
                    select(func.count(AiModel.id)).where(
                        AiModel.account_id == account.id
                    )
                )
                or 0
            )
            result.append(
                account.to_safe_dict(
                    model_count=count, in_cooldown=in_cooldown(account)
                )
            )
        return result


def _add_manual_model(account_id: int, model: str, now: float) -> None:
    info = normalize_compatible(model, "openai_compatible")
    with SessionLocal.begin() as session:
        account = session.get(AiAccount, account_id)
        if account is None:
            return
        session.add(
            AiModel(
                account_id=account_id,
                model_id=info["id"],
                display_name=info["display_name"],
                supports_generate=True,
                category=info["category"],
                variant=info["variant"],
                release_channel=info["release_channel"],
                free_tier=info["free_tier"],
                is_eligible=True,
                is_enabled=True,
                last_seen_at=now,
            )
        )
        account.discovery_status = "manual"
        account.updated_at = now


def create_account(
    provider: str,
    alias: str,
    api_key: str,
    base_url: str = "",
    priority: int = 1,
    model: str = "",
) -> Dict[str, Any]:
    provider = provider.strip().lower()
    if provider not in VALID_PROVIDERS:
        raise ValueError(f"Provider tidak dikenal: {provider}")
    if provider != "openai_compatible" and not api_key.strip():
        raise ValueError("API key wajib diisi.")
    if provider == "openai_compatible" and not base_url.strip():
        raise ValueError("Base URL wajib diisi untuk OpenAI-compatible.")

    model = model.strip()
    if provider == "openai_compatible" and not model:
        raise ValueError("Nama model wajib diisi untuk OpenAI-compatible.")

    now = time.time()
    account = AiAccount(
        provider=provider,
        alias=(alias or "Utama").strip()[:120],
        api_key="",
        base_url=(base_url or "").strip() or None,
        priority=max(1, int(priority)),
        is_active=True,
        is_valid=True,
        health_status="unknown",
        discovery_status="manual",
        created_at=now,
        updated_at=now,
    )
    account_id = 0
    with SessionLocal.begin() as session:
        session.add(account)
        session.flush()
        account_id = account.id
        set_account_api_key(account_id, api_key.strip())

    if provider == "openai_compatible":
        _add_manual_model(account_id, model, now)
    else:
        try:
            discovery.discover(account_id, force=True)
        except Exception:
            logger.warning(
                "Discovery model gagal untuk akun %s", account_id, exc_info=True
            )
    return get_account(account_id)


def get_account(account_id: int) -> Dict[str, Any]:
    with SessionLocal() as session:
        account = session.get(AiAccount, account_id)
        if account is None:
            raise ValueError("Akun tidak ditemukan.")
        count = (
            session.scalar(
                select(func.count(AiModel.id)).where(AiModel.account_id == account.id)
            )
            or 0
        )
        return account.to_safe_dict(model_count=count, in_cooldown=in_cooldown(account))


def update_account(
    account_id: int,
    alias: Optional[str] = None,
    is_active: Optional[bool] = None,
    priority: Optional[int] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
) -> Dict[str, Any]:
    changed_key = bool(api_key and api_key.strip())
    with SessionLocal.begin() as session:
        account = session.get(AiAccount, account_id)
        if account is None:
            raise ValueError("Akun tidak ditemukan.")
        if alias is not None:
            account.alias = alias.strip()[:120] or account.alias
        if is_active is not None:
            account.is_active = bool(is_active)
            if not account.is_active:
                account.health_status = "disabled"
            elif account.health_status == "disabled":
                account.health_status = "unknown"
        if priority is not None:
            account.priority = max(1, int(priority))
        if changed_key:
            set_account_api_key(account.id, api_key.strip())
            account.api_key = ""
            account.is_valid = True
            account.consecutive_failures = 0
            account.cooldown_until = None
            account.health_status = "unknown"
        if base_url is not None:
            account.base_url = base_url.strip() or None
        account.updated_at = time.time()

    if changed_key:
        try:
            discovery.discover(account_id, force=True)
        except Exception:
            logger.warning(
                "Discovery model gagal setelah ganti kunci akun %s",
                account_id,
                exc_info=True,
            )
    return get_account(account_id)


def delete_account(account_id: int) -> None:
    with SessionLocal.begin() as session:
        account = session.get(AiAccount, account_id)
        if account is None:
            raise ValueError("Akun tidak ditemukan.")
        remaining = (
            session.scalar(
                select(func.count(AiAccount.id)).where(
                    AiAccount.is_active.is_(True), AiAccount.id != account_id
                )
            )
            or 0
        )
        if remaining == 0:
            raise ValueError("Tidak dapat menghapus satu-satunya akun AI aktif.")
        session.delete(account)
    delete_account_api_key(account_id)


def list_models(account_id: int) -> List[Dict[str, Any]]:
    with SessionLocal() as session:
        rows = session.scalars(
            select(AiModel)
            .where(AiModel.account_id == account_id)
            .order_by(AiModel.model_id)
        ).all()
        return [row.to_dict() for row in rows]


def set_model_enabled(model_id: int, enabled: bool) -> Dict[str, Any]:
    with SessionLocal.begin() as session:
        model = session.get(AiModel, model_id)
        if model is None:
            raise ValueError("Model tidak ditemukan.")
        model.is_enabled = bool(enabled)
        return model.to_dict()


def discover_account(account_id: int, force: bool = True) -> Dict[str, Any]:
    return discovery.discover(account_id, force=force)


def test_account(account_id: int, model: Optional[str] = None) -> Dict[str, Any]:
    with SessionLocal() as session:
        account = session.get(AiAccount, account_id)
        if account is None:
            raise ValueError("Akun tidak ditemukan.")
        provider = account.provider
        api_key = get_account_api_key(account)
        base_url = account.base_url or ""
        models = [
            row.to_dict()
            for row in session.scalars(
                select(AiModel)
                .where(AiModel.account_id == account_id, AiModel.is_eligible.is_(True))
                .order_by(AiModel.model_id)
                .limit(4)
            ).all()
        ]

    if provider == "gemini" and not api_key:
        return {
            "ok": False,
            "model": "",
            "latency_ms": None,
            "error_code": "missing_api_key",
            "message": "API key belum diisi.",
        }
    if provider == "openai_compatible" and not base_url:
        return {
            "ok": False,
            "model": "",
            "latency_ms": None,
            "error_code": "missing_base_url",
            "message": "Base URL belum diisi.",
        }

    effective_key = api_key or "not-needed"

    candidates: List[str] = []
    if model:
        candidates = [model]
    elif models:
        candidates = [row["model_id"] for row in models]
    elif provider == "gemini":
        candidates = ["gemini-2.5-flash"]
    else:
        candidates = ["gpt-4o-mini"]

    adapter = LLMAdapterFactory.make(provider, {"openai_base_url": base_url})
    last_error = ""
    for candidate in candidates:
        started = time.monotonic()
        try:
            adapter.generate_text(
                LLMRequest(
                    system_prompt="Balas hanya dengan teks: ok",
                    user_prompt="Tes koneksi.",
                    api_key=effective_key,
                    model=candidate,
                    timeout=20,
                )
            )
            latency = round((time.monotonic() - started) * 1000)
            reset_account(account_id)
            with SessionLocal.begin() as session:
                row = session.get(AiAccount, account_id)
                if row is not None:
                    row.last_tested_at = time.time()
                    row.last_test_status = "ok"
                    row.last_test_message = "Koneksi berhasil."
                tested_model = session.scalar(
                    select(AiModel).where(
                        AiModel.account_id == account_id, AiModel.model_id == candidate
                    )
                )
                if tested_model is not None:
                    tested_model.is_enabled = True
                    tested_model.failure_count = 0
                    tested_model.last_error = None
            return {
                "ok": True,
                "model": candidate,
                "latency_ms": latency,
                "error_code": None,
                "message": "Koneksi berhasil.",
            }
        except Exception as exc:
            last_error = str(exc)

    with SessionLocal.begin() as session:
        row = session.get(AiAccount, account_id)
        if row is not None:
            row.last_tested_at = time.time()
            row.last_test_status = "error"
            row.last_test_message = last_error[:500]
    return {
        "ok": False,
        "model": candidates[0],
        "latency_ms": None,
        "error_code": "connection_failed",
        "message": last_error[:500],
    }


def get_routing() -> Dict[str, Any]:
    with SessionLocal.begin() as session:
        row = session.scalar(select(AiRouting).where(AiRouting.id == 1))
        if row is None:
            row = AiRouting(
                id=1,
                mode="auto",
                free_policy="free_first",
                allow_paid_fallback=False,
                max_candidates=12,
                max_attempts=12,
                updated_at=time.time(),
            )
            session.add(row)
            session.flush()
        return row.to_dict()


def update_routing(patch: Dict[str, Any]) -> Dict[str, Any]:
    with SessionLocal.begin() as session:
        row = session.scalar(select(AiRouting).where(AiRouting.id == 1))
        if row is None:
            row = AiRouting(id=1)
            session.add(row)
        for key in ("mode", "free_policy", "primary_provider", "primary_model"):
            if key in patch:
                setattr(row, key, str(patch[key] or ""))
        for key in ("allow_paid_fallback",):
            if key in patch:
                setattr(row, key, bool(patch[key]))
        for key in ("max_candidates", "max_attempts"):
            if key in patch:
                setattr(row, key, max(1, min(12, int(patch[key]))))
        if "fallback_models" in patch:
            value = patch["fallback_models"]
            if isinstance(value, str):
                value = [item.strip() for item in value.split(",") if item.strip()]
            import json

            row.fallback_models = json.dumps(list(value or [])[:12])
        row.updated_at = time.time()
    return get_routing()
