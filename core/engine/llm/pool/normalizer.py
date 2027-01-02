"""Normalisasi metadata model. Capability dulu, nama hanya fallback."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

CAT_TEXT = "text_generation"
CAT_MULTIMODAL = "multimodal"
CAT_EMBEDDING = "embedding"
CAT_IMAGE = "image_generation"
CAT_TTS = "text_to_speech"
CAT_LIVE = "live"
CAT_OTHER = "other"
ELIGIBLE = {CAT_TEXT, CAT_MULTIMODAL}


def requires_interactions_api(model_id: str) -> bool:
    return "antigravity" in model_id.lower()


def parse_generation(model_id: str) -> str:
    match = re.search(r"gemini-(\d+(?:\.\d+)?)", model_id, flags=re.IGNORECASE)
    return match.group(1) if match else ""


def variant(model_id: str) -> str:
    lower = model_id.lower()
    if "flash-lite" in lower or "flash_light" in lower or lower.endswith("-lite"):
        return "flash-lite"
    if "flash" in lower:
        return "flash"
    if "pro" in lower:
        return "pro"
    if "ultra" in lower:
        return "ultra"
    return "other"


def release_channel(model_id: str) -> Tuple[str, bool, bool, bool]:
    lower = model_id.lower()
    is_latest = lower.endswith("-latest") or lower == "latest" or "-latest-" in lower
    is_preview = "preview" in lower
    is_experimental = "experimental" in lower or "-exp" in lower
    if is_experimental:
        return "experimental", is_preview, True, is_latest
    if is_preview:
        return "preview", True, False, is_latest
    if is_latest:
        return "latest_alias", False, False, True
    if re.search(r"gemini-\d+(\.\d+)?-", lower):
        return "stable", False, False, False
    return "unknown", False, False, False


def classify_category(model_id: str, methods: List[str]) -> str:
    normalized = [str(m).lower().replace("_", "") for m in methods]
    lower = model_id.lower()
    if any("embed" in m for m in normalized) or "embedding" in lower:
        return CAT_EMBEDDING
    if "imagen" in lower or ("image" in lower and "generatecontent" not in normalized):
        return CAT_IMAGE
    if (
        "tts" in lower
        or "text-to-speech" in lower
        or ("speech" in lower and "generatecontent" not in normalized)
    ):
        return CAT_TTS
    if "live" in lower and "generatecontent" not in normalized:
        return CAT_LIVE
    if "generatecontent" in normalized:
        return CAT_MULTIMODAL if lower.startswith("gemini") else CAT_TEXT
    if not methods:
        if any(x in lower for x in ("embed", "imagen", "tts", "live")):
            return CAT_OTHER
        if any(x in lower for x in ("flash", "pro", "ultra", "nano", "gemini", "gpt")):
            return CAT_TEXT
        return CAT_OTHER
    return CAT_OTHER


def free_tier_status(variant_name: str, channel: str) -> str:
    if channel in ("preview", "experimental"):
        return "unknown"
    if variant_name in ("flash", "flash-lite"):
        return "free"
    if variant_name in ("pro", "ultra"):
        return "paid"
    return "unknown"


def normalize_gemini(raw: Dict[str, Any]) -> Dict[str, Any]:
    name = str(raw.get("name") or "")
    model_id = name.split("/", 1)[1] if "/" in name else name
    methods = [str(m) for m in (raw.get("supportedGenerationMethods") or [])]
    supports_generate = any(
        m.lower().replace("_", "") == "generatecontent" for m in methods
    )
    channel, is_preview, is_experimental, is_latest = release_channel(model_id)
    category = classify_category(model_id, methods)
    variant_name = variant(model_id)
    interactions_only = requires_interactions_api(model_id)
    free_tier = free_tier_status(variant_name, channel)
    eligible = bool(
        supports_generate
        and not interactions_only
        and category in ELIGIBLE
        and model_id
    )
    return {
        "id": model_id,
        "display_name": str(raw.get("displayName") or model_id),
        "supports_generate": supports_generate and not interactions_only,
        "category": CAT_OTHER if interactions_only else category,
        "variant": variant_name,
        "release_channel": channel,
        "free_tier": free_tier,
        "is_eligible": eligible,
        "input_token_limit": raw.get("inputTokenLimit"),
        "output_token_limit": raw.get("outputTokenLimit"),
        "description": str(raw.get("description") or "")[:500],
    }


def normalize_compatible(
    model_id: str, provider: str = "openai_compatible"
) -> Dict[str, Any]:
    model_id = model_id.strip()
    lower = model_id.lower()
    unsupported = ("embed", "imagen", "tts", "whisper", "dall-e", "live")
    eligible = bool(model_id) and not any(hint in lower for hint in unsupported)
    channel, _, _, _ = release_channel(model_id)
    return {
        "id": model_id,
        "display_name": model_id,
        "supports_generate": eligible,
        "category": CAT_TEXT if eligible else CAT_OTHER,
        "variant": variant(model_id),
        "release_channel": channel,
        "free_tier": "unknown",
        "is_eligible": eligible,
        "input_token_limit": None,
        "output_token_limit": None,
        "description": "",
    }


def infer_channel(model_id: str) -> str:
    return release_channel(model_id)[0]


def internal_score(info: Dict[str, Any], free_only: bool = False) -> float:
    if not info.get("eligible"):
        return -1000.0
    if free_only and info.get("free_tier") != "free":
        return -1000.0
    score = 0.0
    score += {
        "stable": 100.0,
        "latest_alias": 40.0,
        "preview": -20.0,
        "experimental": -50.0,
    }.get(str(info.get("release_channel") or "unknown"), 0.0)
    score += {
        "flash": 80.0,
        "flash-lite": 70.0,
        "pro": 60.0,
    }.get(str(info.get("variant") or "other"), 40.0)
    generation = str(info.get("generation") or "")
    parts = generation.split(".")
    numbers: List[int] = []
    for part in parts:
        if not part.isdigit():
            break
        numbers.append(int(part))
    if numbers:
        score += ((numbers[0] * 10) + (numbers[1] if len(numbers) > 1 else 0)) * 0.5
    return score
