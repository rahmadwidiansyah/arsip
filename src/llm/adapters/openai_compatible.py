"""OpenAI-compatible adapter (OpenRouter, Ollama, LM Studio, proxy)."""

from __future__ import annotations

from typing import Any, Dict

from ..exceptions import (
    AiProviderException,
    AiRateLimitException,
    AiTimeoutException,
    AiTokenLimitException,
)
from ..schemas import LLMRequest, LLMResponse, LLMUsage
from .base import BaseAdapter


class OpenAICompatibleAdapter(BaseAdapter):
    def __init__(self, base_url: str = ""):
        self.base_url = base_url.rstrip("/")

    def get_provider_name(self) -> str:
        return "openai_compatible"

    def get_base_url(self, model: str) -> str:
        if not self.base_url:
            raise AiProviderException(
                self.get_provider_name(), "Custom OpenAI Base URL belum diisi."
            )
        return f"{self.base_url}/chat/completions"

    def build_headers(self, api_key: str) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        return headers

    def build_request_body(self, request: LLMRequest) -> Dict[str, Any]:
        user_content: Any = request.user_prompt
        if request.image_b64:
            user_content = [
                {"type": "text", "text": request.user_prompt},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{request.image_b64}"
                    },
                },
            ]

        messages = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": user_content})

        body: Dict[str, Any] = {
            "model": request.model,
            "messages": messages,
            "temperature": request.temperature,
        }
        if request.response_mime_type == "application/json":
            body["response_format"] = {"type": "json_object"}
        return body

    def extract_response_content(self, data: Dict[str, Any]) -> str:
        choices = data.get("choices") or []
        if not choices:
            return ""
        raw_content = (choices[0].get("message") or {}).get("content")
        if isinstance(raw_content, list):
            parts = [
                str(part.get("text") or "")
                for part in raw_content
                if isinstance(part, dict)
            ]
            return "".join(parts).strip()
        return str(raw_content or "").strip()

    def extract_usage(self, data: Dict[str, Any]) -> LLMUsage:
        usage = data.get("usage") or {}
        prompt = int(usage.get("prompt_tokens") or 0)
        completion = int(usage.get("completion_tokens") or 0)
        total = int(usage.get("total_tokens") or (prompt + completion))
        return LLMUsage(prompt=prompt, completion=completion, total=total)

    def parse_json(self, request: LLMRequest) -> Dict[str, Any]:
        """Coba dengan response_format/vision, fallback ke teks polos bila server menolak."""
        try:
            return super().parse_json(request)
        except (AiRateLimitException, AiTimeoutException, AiTokenLimitException):
            raise
        except AiProviderException as first_error:
            lowered = str(first_error).lower()
            non_retryable = (
                "http 401",
                "http 403",
                "http 404",
                "api key tidak valid",
                "no active credentials",
                "model is unavailable",
            )
            if any(marker in lowered for marker in non_retryable):
                raise
            if not request.response_mime_type and not request.image_b64:
                raise
            fallback = LLMRequest(
                system_prompt=request.system_prompt,
                user_prompt=request.user_prompt,
                api_key=request.api_key,
                model=request.model,
                image_b64=None,
                temperature=request.temperature,
                response_mime_type="",
                timeout=request.timeout,
            )
            try:
                return super().parse_json(fallback)
            except AiProviderException:
                raise first_error
