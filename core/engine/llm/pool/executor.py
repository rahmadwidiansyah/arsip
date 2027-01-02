"""Eksekutor routing: coba kandidat berurutan dengan fallback dan health tracking."""

from __future__ import annotations

import os
import random
import time
import uuid
from contextvars import ContextVar
from typing import Any, Dict, Optional

from ..exceptions import AiProviderException
from ..factory import LLMAdapterFactory
from ..schemas import LLMRequest
from .classifier import (
    ACTION_NEXT_ACCOUNT,
    ACTION_NEXT_PROVIDER,
    ACTION_PERMANENT,
    ACTION_RETRY_SAME,
    classify,
)
from .health import is_usable, load_account, record_failure, record_success
from .resolver import resolve

LAST_ROUTING: ContextVar[Optional[Dict[str, Any]]] = ContextVar(
    "llm_routing", default=None
)
DEFAULT_BUDGET = 300


def get_last_routing() -> Optional[Dict[str, Any]]:
    return LAST_ROUTING.get()


def _budget() -> float:
    try:
        return float(os.environ.get("AI_ROUTING_BUDGET", str(DEFAULT_BUDGET)))
    except (TypeError, ValueError):
        return DEFAULT_BUDGET


def call_json_with_pool(
    system_prompt: str,
    user_prompt: str,
    settings: Dict[str, Any],
    image_b64: Optional[str] = None,
) -> Dict[str, Any]:
    resolved = resolve()
    candidates = resolved["candidates"]
    routing = resolved["routing"]
    trace_id = uuid.uuid4().hex[:12]
    started = time.monotonic()
    budget = _budget()
    max_attempts = max(1, min(12, int(routing["max_attempts"])))
    max_calls = max_attempts * 2

    attempts: list[Dict[str, Any]] = []
    failures: list[Dict[str, Any]] = []
    skipped_accounts: set[int] = set()
    skipped_providers: set[str] = set()
    tried = 0
    calls = 0

    if not candidates:
        error = AiProviderException("ai-router", "Tidak ada kandidat model yang layak.")
        LAST_ROUTING.set(
            {
                "trace_id": trace_id,
                "status": "failed",
                "error": str(error),
                "candidates": [],
            }
        )
        raise error

    for index, candidate in enumerate(candidates):
        if (
            candidate["account_id"] in skipped_accounts
            or candidate["provider"] in skipped_providers
        ):
            attempts.append(
                {
                    "account": candidate["alias"],
                    "model": candidate["model_id"],
                    "category": "SKIPPED",
                }
            )
            continue
        if tried >= max_attempts or (time.monotonic() - started) > budget:
            break
        tried += 1

        adapter = LLMAdapterFactory.make(
            candidate["provider"], {"openai_base_url": candidate["base_url"]}
        )
        use_vision = bool(settings.get("send_vision_page1", True)) and bool(image_b64)
        request = LLMRequest(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            api_key=candidate["api_key"],
            model=candidate["model_id"],
            image_b64=image_b64 if use_vision else None,
            timeout=int(settings.get("llm_timeout") or 120),
        )

        retries_left = 1
        attempt_no = 0
        while True:
            if calls >= max_calls or (time.monotonic() - started) > budget:
                break
            calls += 1
            attempt_no += 1
            t0 = time.monotonic()
            try:
                parsed = adapter.parse_json(request)
                latency = round((time.monotonic() - t0) * 1000)
                attempts.append(
                    {
                        "account": candidate["alias"],
                        "account_id": candidate["account_id"],
                        "provider": candidate["provider"],
                        "model": candidate["model_id"],
                        "latency_ms": latency,
                        "category": "OK",
                        "attempt": attempt_no,
                    }
                )
                record_success(candidate["account_id"], candidate["model_db_id"])
                meta = {
                    "trace_id": trace_id,
                    "status": "success",
                    "selected_account": candidate["alias"],
                    "selected_account_id": candidate["account_id"],
                    "selected_provider": candidate["provider"],
                    "selected_model": candidate["model_id"],
                    "free_tier": candidate["free_tier"],
                    "selection_method": candidate["source"],
                    "resolver_method": resolved["method"],
                    "attempt_count": calls,
                    "latency_ms": round((time.monotonic() - started) * 1000),
                    "fallback_from": (
                        f"{candidates[index - 1]['provider']}/{candidates[index - 1]['model_id']}"
                        if index > 0
                        else None
                    ),
                    "fallback_reason": failures[-1]["category"] if failures else None,
                    "attempts": attempts,
                    "failures": failures,
                    "skipped": resolved["skipped"],
                    "candidate_count": len(candidates),
                }
                LAST_ROUTING.set(meta)
                return parsed
            except Exception as exc:
                classified = classify(exc)
                latency = round((time.monotonic() - t0) * 1000)
                attempts.append(
                    {
                        "account": candidate["alias"],
                        "account_id": candidate["account_id"],
                        "provider": candidate["provider"],
                        "model": candidate["model_id"],
                        "latency_ms": latency,
                        "category": classified["category"],
                        "message": classified["safe_message"],
                        "attempt": attempt_no,
                    }
                )
                failures.append(
                    {
                        "account": candidate["alias"],
                        "provider": candidate["provider"],
                        "model": candidate["model_id"],
                        "category": classified["category"],
                        "action": classified["action"],
                        "message": classified["safe_message"],
                    }
                )
                record_failure(
                    candidate["account_id"],
                    candidate["model_db_id"],
                    classified,
                    str(exc),
                )
                fresh = load_account(candidate["account_id"])
                if fresh is not None and not is_usable(fresh):
                    skipped_accounts.add(candidate["account_id"])
                action = classified["action"]
                if action == ACTION_PERMANENT:
                    error = AiProviderException(
                        candidate["provider"],
                        f"{classified['safe_message']} (tidak dicoba ke kandidat lain).",
                    )
                    LAST_ROUTING.set(
                        {
                            "trace_id": trace_id,
                            "status": "failed",
                            "error": str(error),
                            "attempts": attempts,
                            "failures": failures,
                        }
                    )
                    raise error
                if action == ACTION_NEXT_PROVIDER:
                    skipped_providers.add(candidate["provider"])
                    break
                if action == ACTION_NEXT_ACCOUNT:
                    skipped_accounts.add(candidate["account_id"])
                    break
                if (
                    action == ACTION_RETRY_SAME
                    and classified["retryable"]
                    and retries_left > 0
                ):
                    retries_left -= 1
                    delay = min(1.0, 0.2 + random.random() * 0.1)
                    time.sleep(delay)
                    continue
                break

    summary = "; ".join(
        f"{f['provider']}/{f['model']}:{f['category']}" for f in failures[:5]
    )
    error = AiProviderException(
        "ai-router", f"Semua kandidat AI gagal ({calls} percobaan): {summary}"
    )
    LAST_ROUTING.set(
        {
            "trace_id": trace_id,
            "status": "failed",
            "error": str(error),
            "attempts": attempts,
            "failures": failures,
            "candidate_count": len(candidates),
        }
    )
    raise error
