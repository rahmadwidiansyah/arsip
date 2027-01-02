"""Pelacak kesehatan akun dan model dengan cooldown."""

from __future__ import annotations

import time
from typing import Any, Dict, Optional

from sqlalchemy import select

from core.db import SessionLocal
from .crypto import get_account_api_key
from .classifier import (
    CAT_AUTH,
    CAT_CONTEXT_LIMIT,
    CAT_MODEL_NOT_FOUND,
    CAT_NETWORK,
    CAT_QUOTA,
    CAT_RATE_LIMIT_MODEL,
    CAT_SERVER,
    CAT_TIMEOUT,
)
from .models import AiAccount, AiModel


def is_usable(account: Any) -> bool:
    if isinstance(account, dict):
        if not account.get("is_active") or not account.get("is_valid"):
            return False
        if account.get("health_status") in ("invalid", "disabled"):
            return False
        cooldown = account.get("cooldown_until")
    else:
        if not account.is_active or not account.is_valid:
            return False
        if account.health_status in ("invalid", "disabled"):
            return False
        cooldown = account.cooldown_until
    return not bool(cooldown and float(cooldown) > time.time())


def in_cooldown(account: AiAccount) -> bool:
    return bool(account.cooldown_until and account.cooldown_until > time.time())


def record_success(account_id: int, model_id: Optional[int] = None) -> None:
    with SessionLocal.begin() as session:
        account = session.get(AiAccount, account_id)
        if account is None:
            return
        account.consecutive_failures = 0
        account.cooldown_until = None
        account.health_status = "healthy"
        account.last_test_status = "ok"
        if model_id is not None:
            model = session.get(AiModel, model_id)
            if model is not None:
                model.failure_count = 0
                model.last_error = None


def record_failure(
    account_id: int,
    model_id: Optional[int],
    classification: Dict[str, Any],
    raw_message: str = "",
) -> None:
    category = str(classification.get("category") or "UNKNOWN")
    retry_after = classification.get("retry_after_s")
    now = time.time()

    with SessionLocal.begin() as session:
        account = session.get(AiAccount, account_id)
        if account is None:
            return
        failures = int(account.consecutive_failures or 0) + 1
        account.consecutive_failures = failures

        if category == CAT_AUTH:
            account.is_valid = False
            account.health_status = "invalid"
            account.last_test_status = "auth_error"
            account.last_test_message = (
                "API key tidak valid atau revoked (ditandai otomatis)."
            )
        elif category in (CAT_QUOTA, CAT_RATE_LIMIT_MODEL):
            account.health_status = "rate_limited"
            account.cooldown_until = now + float(retry_after or 60)
        elif category == CAT_SERVER:
            account.health_status = "unavailable" if failures >= 3 else "degraded"
            account.cooldown_until = now + float(retry_after or 30)
        elif category in (CAT_TIMEOUT, CAT_NETWORK):
            account.health_status = (
                "degraded" if failures >= 3 else account.health_status
            )
            account.cooldown_until = now + 15
        elif failures >= 5:
            account.health_status = "degraded"

        if model_id is not None:
            model = session.get(AiModel, model_id)
            if model is not None:
                model.failure_count = int(model.failure_count or 0) + 1
                if category in (CAT_MODEL_NOT_FOUND, CAT_CONTEXT_LIMIT):
                    model.is_enabled = False
                    model.last_error = (
                        "Model tidak ditemukan / tidak mendukung generate."
                        if category == CAT_MODEL_NOT_FOUND
                        else "Model menolak konteks permintaan ini."
                    )
                else:
                    model.last_error = (raw_message or category)[:500]


def reset_account(account_id: int) -> None:
    with SessionLocal.begin() as session:
        account = session.get(AiAccount, account_id)
        if account is None:
            return
        account.consecutive_failures = 0
        account.cooldown_until = None
        account.health_status = "unknown"
        account.is_valid = True
        account.last_test_status = None
        account.last_test_message = None


def load_accounts() -> list[Dict[str, Any]]:
    from sqlalchemy.orm import selectinload

    with SessionLocal() as session:
        accounts = session.scalars(
            select(AiAccount)
            .options(selectinload(AiAccount.models))
            .order_by(AiAccount.priority, AiAccount.id)
        ).all()
        result = []
        for account in accounts:
            result.append(
                {
                    "id": account.id,
                    "provider": account.provider,
                    "alias": account.alias,
                    "priority": account.priority,
                    "api_key": get_account_api_key(account),
                    "base_url": account.base_url or "",
                    "is_active": bool(account.is_active),
                    "is_valid": bool(account.is_valid),
                    "health_status": account.health_status,
                    "cooldown_until": account.cooldown_until,
                    "models": [
                        {**model.to_dict(), "model_db_id": model.id}
                        for model in account.models
                    ],
                }
            )
        return result


def load_account(account_id: int) -> Optional[AiAccount]:
    with SessionLocal() as session:
        account = session.get(AiAccount, account_id)
        if account is None:
            return None
        session.expunge(account)
        return account
