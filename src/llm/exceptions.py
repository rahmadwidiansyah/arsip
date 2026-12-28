from __future__ import annotations


class AiProviderException(RuntimeError):
    def __init__(self, provider: str, message: str):
        self.provider = provider
        super().__init__(f"[{provider}] {message}")


class AiRateLimitException(AiProviderException):
    def __init__(self, provider: str):
        super().__init__(provider, "Rate limit terlampaui (HTTP 429).")


class AiTimeoutException(AiProviderException):
    def __init__(self, provider: str, status: int | None = None):
        suffix = f" HTTP {status}" if status else ""
        super().__init__(provider, f"Koneksi atau respons timeout.{suffix}")


class AiTokenLimitException(AiProviderException):
    def __init__(self, provider: str, detail: str = ""):
        msg = "Input terlalu panjang atau melebihi batas token."
        if detail:
            msg = f"{msg} {detail[:200]}"
        super().__init__(provider, msg)


class AiConfigurationException(AiProviderException):
    def __init__(self, provider: str, message: str):
        super().__init__(provider, message)
