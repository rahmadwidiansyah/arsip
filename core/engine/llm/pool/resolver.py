"""Menyusun kandidat akun/model berdasarkan kebijakan routing."""

from __future__ import annotations

from typing import Any, Dict, List

from sqlalchemy import select

from core.engine.config import load_settings
from core.db import SessionLocal
from .health import is_usable, load_accounts
from .models import AiRouting
from .normalizer import (
    free_tier_status,
    infer_channel,
    internal_score,
    parse_generation,
    release_channel,
    variant,
)


def _seed_free_tier(model_id: str) -> str:
    return free_tier_status(variant(model_id), release_channel(model_id)[0])


PROVIDER_PRIORITY = {"gemini": 0, "openai_compatible": 1}
PER_ACCOUNT_QUOTA = {"gemini": 4, "openai_compatible": 4}
MAX_TOTAL_CANDIDATES = 12


def get_routing() -> Dict[str, Any]:
    defaults = {
        "mode": "auto",
        "free_policy": "free_first",
        "allow_paid_fallback": False,
        "max_candidates": 12,
        "max_attempts": 12,
        "primary_provider": "",
        "primary_model": "",
        "fallback_models": [],
    }
    with SessionLocal() as session:
        row = session.scalar(select(AiRouting).where(AiRouting.id == 1))
        if row is None:
            return defaults
        return row.to_dict()


def _passes_free_policy(free_tier: str, policy: str, allow_paid: bool) -> bool:
    tier = str(free_tier).lower()
    if policy == "free_only":
        return tier == "free"
    if policy == "free_first":
        return tier == "free" or allow_paid
    return True


def _score(model: Dict[str, Any], provider: str, account_priority: int) -> float:
    info = {
        "eligible": bool(model.get("is_eligible") and model.get("supports_generate")),
        "free_tier": model.get("free_tier", "unknown"),
        "release_channel": infer_channel(model.get("model_id", "")),
        "variant": variant(model.get("model_id", "")),
        "generation": parse_generation(model.get("model_id", "")),
    }
    score = internal_score(info, free_only=False)
    provider_rank = PROVIDER_PRIORITY.get(provider, 99)
    score += (10 - min(10, provider_rank)) * 5.0
    score += max(0, 5 - int(account_priority or 1)) * 2.0
    score -= min(20, int(model.get("failure_count") or 0))
    return score


def _interleave(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if len(rows) < 2:
        return rows
    buckets: Dict[str, List[Dict[str, Any]]] = {}
    order: List[str] = []
    for row in rows:
        key = str(row["account_id"])
        if key not in buckets:
            buckets[key] = []
            order.append(key)
        buckets[key].append(row)
    if len(order) < 2:
        return rows
    out: List[Dict[str, Any]] = []
    round_index = 0
    while True:
        added = False
        for key in order:
            if round_index < len(buckets[key]):
                out.append(buckets[key][round_index])
                added = True
        if not added:
            break
        round_index += 1
    return out


def resolve() -> Dict[str, Any]:
    routing = get_routing()
    settings = load_settings()
    policy = str(routing["free_policy"])
    allow_paid = bool(routing["allow_paid_fallback"])
    max_candidates = max(1, min(12, int(routing["max_candidates"])))

    accounts = [account for account in load_accounts() if is_usable(account)]
    skipped: List[Dict[str, str]] = []

    has_gemini = any(account.get("provider") == "gemini" for account in accounts)
    if not has_gemini and settings.get("gemini_api_key"):
        accounts.append(
            {
                "id": 0,
                "provider": "gemini",
                "alias": "Default (pengaturan)",
                "priority": 99,
                "api_key": str(settings.get("gemini_api_key") or ""),
                "base_url": "",
                "models": [
                    {
                        "model_id": str(
                            settings.get("gemini_model") or "gemini-2.5-flash"
                        ),
                        "display_name": str(
                            settings.get("gemini_model") or "gemini-2.5-flash"
                        ),
                        "free_tier": _seed_free_tier(
                            str(settings.get("gemini_model") or "gemini-2.5-flash")
                        ),
                        "is_eligible": True,
                        "supports_generate": True,
                        "failure_count": 0,
                        "model_db_id": None,
                    }
                ],
            }
        )

    has_compatible = any(
        account.get("provider") == "openai_compatible" for account in accounts
    )
    if (
        not has_compatible
        and settings.get("openai_base_url")
        and (
            settings.get("openai_api_key")
            or str(settings.get("llm_provider") or "").strip().lower()
            == "openai_compatible"
        )
    ):
        accounts.append(
            {
                "id": 0,
                "provider": "openai_compatible",
                "alias": "Default (pengaturan)",
                "priority": 99,
                "api_key": str(settings.get("openai_api_key") or "").strip()
                or "not-needed",
                "base_url": str(settings.get("openai_base_url") or ""),
                "models": [
                    {
                        "model_id": str(settings.get("openai_model") or "gpt-4o-mini"),
                        "display_name": str(
                            settings.get("openai_model") or "gpt-4o-mini"
                        ),
                        "free_tier": "unknown",
                        "is_eligible": True,
                        "supports_generate": True,
                        "failure_count": 0,
                        "model_db_id": None,
                    }
                ],
            }
        )

    if not accounts:
        return {
            "candidates": [],
            "skipped": [
                {"provider": "*", "model": "*", "reason": "tidak ada akun aktif/sehat"}
            ],
            "method": "none",
            "routing": routing,
        }

    all_rows: List[Dict[str, Any]] = []
    rows: List[Dict[str, Any]] = []
    for account in accounts:
        account_id = int(account.get("id") or 0)
        provider = account["provider"]
        alias = account["alias"]
        priority = account["priority"]
        api_key = account["api_key"]
        base_url = account["base_url"]
        models = list(account["models"])
        if not models:
            default = (
                str(settings.get("gemini_model") or "gemini-2.5-flash")
                if provider == "gemini"
                else str(settings.get("openai_model") or "gpt-4o-mini")
            )
            models = [
                {
                    "model_id": default,
                    "display_name": default,
                    "free_tier": _seed_free_tier(default),
                    "is_eligible": True,
                    "supports_generate": True,
                    "failure_count": 0,
                    "model_db_id": None,
                }
            ]

        for model in models:
            if not model.get("is_eligible") or not model.get("supports_generate"):
                continue
            if not model.get("is_enabled", True):
                continue
            candidate_row = {
                "account_id": account_id,
                "alias": alias,
                "provider": provider,
                "api_key": api_key,
                "base_url": base_url,
                "model_id": str(model.get("model_id") or ""),
                "model_db_id": model.get("model_db_id"),
                "free_tier": str(model.get("free_tier") or "unknown"),
                "source": "auto",
                "score": _score(model, provider, priority),
            }
            all_rows.append(candidate_row)
            if not _passes_free_policy(
                model.get("free_tier", "unknown"), policy, allow_paid
            ):
                skipped.append(
                    {
                        "provider": provider,
                        "model": str(model.get("model_id") or ""),
                        "reason": "difilter kebijakan model gratis",
                    }
                )
                continue
            rows.append(candidate_row)

    rows.sort(key=lambda row: (-row["score"], row["model_id"]))

    account_rows: Dict[Any, List[Dict[str, Any]]] = {}
    for row in rows:
        account_rows.setdefault(row["account_id"], []).append(row)

    buckets: Dict[Any, List[Dict[str, Any]]] = {}
    for key, items in account_rows.items():
        provider = items[0]["provider"]
        quota = PER_ACCOUNT_QUOTA.get(provider, 1)
        if provider == "gemini" and allow_paid:
            free_rows = [row for row in items if row["free_tier"] == "free"]
            other_rows = [row for row in items if row["free_tier"] != "free"]
            chosen = free_rows[:3] + other_rows[:1]
            for row in free_rows[3:]:
                if len(chosen) >= quota:
                    break
                chosen.append(row)
        else:
            chosen = items[:quota]
        buckets[key] = chosen[:quota]

    selected = [row for bucket in buckets.values() for row in bucket]
    candidates = _interleave(selected)[: min(max_candidates, MAX_TOTAL_CANDIDATES)]

    if routing["mode"] == "manual" and routing["primary_model"]:
        wanted = [(routing["primary_provider"] or "gemini", routing["primary_model"])]
        for entry in routing["fallback_models"]:
            if "/" in entry:
                provider_name, model_name = entry.split("/", 1)
                wanted.append((provider_name, model_name))
        manual_candidates = []
        for provider_name, model_name in wanted:
            for row in all_rows:
                if row["provider"] == provider_name and row["model_id"] == model_name:
                    row = dict(row)
                    row["source"] = "manual"
                    row["score"] = 1000.0
                    manual_candidates.append(row)
                    break
        if manual_candidates:
            candidates = manual_candidates[:max_candidates]

    return {
        "candidates": candidates,
        "skipped": skipped,
        "method": str(routing["mode"]),
        "routing": routing,
    }
