"""GeminiAdapter memakai REST generateContent ala Bendaharaku."""

from __future__ import annotations

import base64
from typing import Any, Dict

from ..schemas import LLMRequest, LLMUsage
from .base import BaseAdapter


class GeminiAdapter(BaseAdapter):
    def get_provider_name(self) -> str:
        return "gemini"

    def get_base_url(self, model: str) -> str:
        return (
            "https://generativelanguage.googleapis.com/v1beta/"
            f"models/{model}:generateContent"
        )

    def build_headers(self, api_key: str) -> Dict[str, str]:
        return {"Content-Type": "application/json", "x-goog-api-key": api_key}

    def build_request_body(self, request: LLMRequest) -> Dict[str, Any]:
        parts: list[Dict[str, Any]] = [{"text": request.user_prompt}]

        if request.image_b64:
            try:
                image_bytes = base64.b64decode(request.image_b64)
            except Exception:
                image_bytes = b""
            if image_bytes:
                parts.append(
                    {
                        "inline_data": {
                            "mime_type": "image/jpeg",
                            "data": base64.b64encode(image_bytes).decode("ascii"),
                        }
                    }
                )

        body: Dict[str, Any] = {"contents": [{"role": "user", "parts": parts}]}

        if request.system_prompt:
            body["systemInstruction"] = {"parts": [{"text": request.system_prompt}]}

        generation: Dict[str, Any] = {"temperature": request.temperature}
        if request.response_mime_type:
            generation["responseMimeType"] = request.response_mime_type
        body["generationConfig"] = generation
        return body

    def extract_response_content(self, data: Dict[str, Any]) -> str:
        parts = (data.get("candidates") or [{}])[0].get("content", {}).get(
            "parts"
        ) or []
        return "".join(
            part.get("text", "") for part in parts if isinstance(part.get("text"), str)
        ).strip()

    def extract_usage(self, data: Dict[str, Any]) -> LLMUsage:
        usage = data.get("usageMetadata") or {}
        prompt = int(usage.get("promptTokenCount") or 0)
        completion = int(usage.get("candidatesTokenCount") or 0)
        total = int(usage.get("totalTokenCount") or (prompt + completion))
        return LLMUsage(prompt=prompt, completion=completion, total=total)
