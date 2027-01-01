"""Fungsi entry point LLM. Implementasi berada di paket core.engine.llm (pola Bendaharaku)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from .llm.exceptions import AiConfigurationException
from .llm.factory import LLMAdapterFactory, PROVIDER_GEMINI
from .llm.pool.executor import call_json_with_pool, get_last_routing  # noqa: F401
from .llm.pool.resolver import resolve
from .llm.schemas import LLMRequest

DEFAULT_TIMEOUT = 120


def _resolve_credentials(provider: str, settings: Dict[str, Any]) -> tuple[str, str]:
    if provider == PROVIDER_GEMINI:
        api_key = str(settings.get("gemini_api_key") or "").strip()
        if not api_key:
            raise AiConfigurationException(
                "gemini", "Gemini API Key belum diisi di tab Pengaturan."
            )
        model = str(settings.get("gemini_model") or "gemini-2.5-flash").strip()
        return api_key, model

    base_url = str(settings.get("openai_base_url") or "").strip()
    if not base_url:
        raise AiConfigurationException(
            "openai_compatible", "Custom OpenAI Base URL belum diisi di tab Pengaturan."
        )
    api_key = str(settings.get("openai_api_key") or "").strip() or "not-needed"
    model = str(settings.get("openai_model") or "gpt-4o-mini").strip()
    return api_key, model


def _pool_has_candidates() -> bool:
    try:
        return bool(resolve()["candidates"])
    except Exception:
        return False


def call_llm_json(
    system_prompt: str,
    user_prompt: str,
    settings: Dict[str, Any],
    image_b64: Optional[str] = None,
) -> Dict[str, Any]:
    """Panggil provider LLM terkonfigurasi dan kembalikan objek JSON terdecoded."""
    if _pool_has_candidates():
        return call_json_with_pool(system_prompt, user_prompt, settings, image_b64)

    provider = str(settings.get("llm_provider") or PROVIDER_GEMINI).strip().lower()
    adapter = LLMAdapterFactory.make(provider, settings)
    api_key, model = _resolve_credentials(provider, settings)

    use_vision = bool(settings.get("send_vision_page1", True)) and bool(image_b64)
    try:
        timeout = int(settings.get("llm_timeout", DEFAULT_TIMEOUT))
    except (TypeError, ValueError):
        timeout = DEFAULT_TIMEOUT

    request = LLMRequest(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        api_key=api_key,
        model=model,
        image_b64=image_b64 if use_vision else None,
        timeout=timeout,
    )
    return adapter.parse_json(request)
