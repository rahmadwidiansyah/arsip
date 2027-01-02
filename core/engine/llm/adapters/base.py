"""BaseAdapter dengan pola HTTP, retry, dan error handling dari Bendaharaku."""

from __future__ import annotations

import json
import logging
import re
import time
from abc import ABC, abstractmethod
from typing import Any, Dict

import httpx

from ..exceptions import (
    AiProviderException,
    AiRateLimitException,
    AiTimeoutException,
    AiTokenLimitException,
)
from ..schemas import LLMRequest, LLMResponse, LLMUsage

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT = 10
DEFAULT_TIMEOUT = 30
MAX_RETRIES = 1
RETRY_BASE_MS = 2000


class BaseAdapter(ABC):
    """Abstraksi adapter LLM. Subclass menentukan format request/response per provider."""

    @abstractmethod
    def get_provider_name(self) -> str:
        """Nama provider untuk log dan pesan galat."""

    @abstractmethod
    def get_base_url(self, model: str) -> str:
        """URL endpoint generateContent / chat completions."""

    @abstractmethod
    def build_request_body(self, request: LLMRequest) -> Dict[str, Any]:
        """Bangun body request sesuai format provider."""

    @abstractmethod
    def extract_response_content(self, data: Dict[str, Any]) -> str:
        """Ambil teks dari response JSON provider."""

    @abstractmethod
    def extract_usage(self, data: Dict[str, Any]) -> LLMUsage:
        """Normalisasi informasi token usage."""

    def get_timeout(self, request: LLMRequest) -> int:
        return request.timeout or DEFAULT_TIMEOUT

    def send_request(
        self, url: str, api_key: str, body: Dict[str, Any], timeout: int
    ) -> httpx.Response:
        """Kirim POST dengan retry hanya untuk ConnectionException (Bendaharaku pattern)."""
        redacted = re.sub(r"(key=)[^&]+", r"\1[REDACTED]", url)
        start = time.monotonic()
        status: int | None = None

        try:
            with httpx.Client(
                timeout=httpx.Timeout(timeout, connect=CONNECT_TIMEOUT),
                follow_redirects=True,
            ) as client:
                for attempt in range(1, MAX_RETRIES + 2):
                    try:
                        response = client.post(
                            url,
                            json=body,
                            headers=self.build_headers(api_key),
                        )
                        status = response.status_code
                        return response
                    except httpx.TimeoutException as exc:
                        logger.warning(
                            "%s request timeout after attempt %d",
                            self.get_provider_name(),
                            attempt,
                        )
                        raise AiTimeoutException(self.get_provider_name()) from exc
                    except httpx.ConnectError as exc:
                        if attempt > MAX_RETRIES:
                            logger.warning(
                                "%s connection failed after %d attempts",
                                self.get_provider_name(),
                                attempt,
                            )
                            raise AiTimeoutException(self.get_provider_name()) from exc
                        delay_ms = RETRY_BASE_MS * (2 ** (attempt - 1))
                        logger.warning(
                            "%s retry attempt %d in %d ms",
                            self.get_provider_name(),
                            attempt,
                            delay_ms,
                        )
                        time.sleep(delay_ms / 1000)
        finally:
            logger.info(
                "LLM request finished provider=%s status=%s elapsed_ms=%d url=%s",
                self.get_provider_name(),
                status,
                round((time.monotonic() - start) * 1000),
                redacted,
            )

        raise AiTimeoutException(self.get_provider_name())

    def build_headers(self, api_key: str) -> Dict[str, str]:
        return {"Content-Type": "application/json"}

    def generate_text(self, request: LLMRequest) -> LLMResponse:
        """Kirim request dan kembalikan teks mentah dari provider."""
        response_data: Dict[str, Any] = {}
        try:
            url = self.get_base_url(request.model)
            body = self.build_request_body(request)
            response = self.send_request(
                url, request.api_key, body, self.get_timeout(request)
            )
            self.assert_successful(response)

            response_data = response.json()
            content = self.extract_response_content(response_data)
            if not content or not content.strip():
                raise AiProviderException(
                    self.get_provider_name(), "Respons LLM kosong."
                )

            return LLMResponse(
                success=True,
                content=content,
                provider=self.get_provider_name(),
                model=request.model,
                usage=self.extract_usage(response_data),
                raw=response_data,
            )
        except (
            AiRateLimitException,
            AiTimeoutException,
            AiProviderException,
            AiTokenLimitException,
        ):
            raise
        except (httpx.ConnectError, httpx.TimeoutException) as exc:
            raise AiTimeoutException(self.get_provider_name()) from exc
        except Exception as exc:
            self._log_provider_crash(exc, request.model, response_data)
            raise AiProviderException(self.get_provider_name(), str(exc)) from exc

    def parse_json(self, request: LLMRequest) -> Dict[str, Any]:
        """Kirim request dan decode respons sebagai objek JSON."""
        result = self.generate_text(request)
        return self.decode_json(result.content)

    def assert_successful(self, response: httpx.Response) -> None:
        if 200 <= response.status_code < 300:
            return

        status = response.status_code
        provider = self.get_provider_name()
        body = response.text[:500]
        logger.warning("%s HTTP error body status=%d body=%s", provider, status, body)

        if status == 429:
            raise AiRateLimitException(provider)
        if status in (408, 503, 504):
            raise AiTimeoutException(provider, status)
        if status in (401, 403):
            raise AiProviderException(provider, f"API Key tidak valid (HTTP {status}).")

        lowered = body.lower()
        if status == 400 and any(
            token in lowered
            for token in ("token", "context", "input too long", "exceeded", "maximum")
        ):
            raise AiTokenLimitException(provider, body)

        raise AiProviderException(provider, f"HTTP {status}: {body[:200]}")

    def decode_json(self, text: str) -> Dict[str, Any]:
        """Bersihkan markdown code fence lalu parse JSON, dengan fallback regex objek."""
        clean = (text or "").strip()
        if clean.startswith("```"):
            clean = re.sub(r"^```(?:json)?\s*", "", clean)
            clean = re.sub(r"\s*```$", "", clean)
        try:
            parsed = json.loads(clean)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", clean, flags=re.DOTALL)
            if not match:
                raise AiProviderException(
                    self.get_provider_name(),
                    f"Respons LLM bukan JSON valid:\n{clean[:500]}",
                )
            try:
                parsed = json.loads(match.group(0))
            except json.JSONDecodeError as exc:
                raise AiProviderException(
                    self.get_provider_name(), "Gagal decode JSON dari respons LLM."
                ) from exc
        if not isinstance(parsed, dict):
            raise AiProviderException(
                self.get_provider_name(), "Respons LLM harus berupa objek JSON."
            )
        return parsed

    def _log_provider_crash(
        self, exc: Exception, model: str, response_data: Dict[str, Any]
    ) -> None:
        logger.error(
            "LLM provider crash provider=%s model=%s error=%s raw=%s",
            self.get_provider_name(),
            model,
            str(exc),
            self._sanitize_response(response_data),
        )

    def _sanitize_response(self, data: Dict[str, Any]) -> Dict[str, Any]:
        sensitive = {
            "api_key",
            "apikey",
            "key",
            "token",
            "authorization",
            "access_token",
        }
        out: Dict[str, Any] = {}
        for key, value in data.items():
            if str(key).lower() in sensitive:
                out[key] = "[REDACTED]"
            elif isinstance(value, dict):
                out[key] = self._sanitize_response(value)
            elif isinstance(value, str) and len(value) > 2000:
                out[key] = value[:2000] + "... [truncated]"
            else:
                out[key] = value
        return out
