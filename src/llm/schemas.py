from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class LLMUsage:
    prompt: int = 0
    completion: int = 0
    total: int = 0

    def to_dict(self) -> Dict[str, int]:
        return {
            "prompt": self.prompt,
            "completion": self.completion,
            "total": self.total,
        }


@dataclass
class LLMResponse:
    success: bool
    content: str
    provider: str
    model: str
    usage: LLMUsage = field(default_factory=LLMUsage)
    raw: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None


@dataclass
class LLMRequest:
    system_prompt: str
    user_prompt: str
    api_key: str
    model: str
    image_b64: Optional[str] = None
    temperature: float = 0.1
    response_mime_type: str = "application/json"
    timeout: int = 30
