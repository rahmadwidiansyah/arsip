"""Factory pembuat adapter LLM, mengikuti pola AiProviderFactory Bendaharaku."""

from __future__ import annotations

from typing import Any, Dict

from .exceptions import AiConfigurationException
from .adapters.base import BaseAdapter
from .adapters.gemini import GeminiAdapter
from .adapters.openai_compatible import OpenAICompatibleAdapter

PROVIDER_GEMINI = "gemini"
PROVIDER_OPENAI_COMPATIBLE = "openai_compatible"


class LLMAdapterFactory:
    @staticmethod
    def make(provider: str, settings: Dict[str, Any] | None = None) -> BaseAdapter:
        s = settings or {}
        normalized = (provider or "").strip().lower()

        if normalized == PROVIDER_GEMINI:
            return GeminiAdapter()

        if normalized in (PROVIDER_OPENAI_COMPATIBLE, "openai", "custom"):
            base_url = str(s.get("openai_base_url") or "").strip()
            return OpenAICompatibleAdapter(base_url=base_url)

        raise AiConfigurationException(
            "factory", f"Provider LLM tidak dikenal: {provider or '(kosong)'}"
        )

    @staticmethod
    def supported_providers() -> list[str]:
        return [PROVIDER_GEMINI, PROVIDER_OPENAI_COMPATIBLE]
