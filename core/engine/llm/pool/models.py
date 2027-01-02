"""Tabel akun, katalog model, dan preferensi routing AI."""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from sqlalchemy import (
    Boolean,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db import Base
from .crypto import get_account_api_key


class AiAccount(Base):
    __tablename__ = "ai_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(32), default="gemini", nullable=False)
    alias: Mapped[str] = mapped_column(String(120), default="Utama", nullable=False)
    api_key: Mapped[str] = mapped_column(Text, default="", nullable=False)
    base_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_valid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    health_status: Mapped[str] = mapped_column(
        String(32), default="unknown", nullable=False
    )
    consecutive_failures: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    cooldown_until: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    last_tested_at: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    last_test_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    last_test_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_discovery_at: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    discovery_status: Mapped[str] = mapped_column(
        String(24), default="manual", nullable=False
    )
    created_at: Mapped[float] = mapped_column(Float, nullable=False)
    updated_at: Mapped[float] = mapped_column(Float, nullable=False)

    models: Mapped[list["AiModel"]] = relationship(
        "AiModel", cascade="all, delete-orphan", passive_deletes=True
    )

    def to_safe_dict(
        self, model_count: int = 0, in_cooldown: bool = False
    ) -> Dict[str, Any]:
        plain = get_account_api_key(self)
        suffix = (
            plain[-4:] if len(plain) >= 4 else ("belum-diisi" if not plain else "••••")
        )
        return {
            "id": self.id,
            "provider": self.provider,
            "alias": self.alias,
            "base_url": self.base_url or "",
            "is_active": bool(self.is_active),
            "is_valid": bool(self.is_valid),
            "priority": self.priority,
            "health_status": self.health_status,
            "key_suffix": suffix,
            "key_configured": bool(plain),
            "last_tested_at": self.last_tested_at,
            "last_test_status": self.last_test_status or "",
            "last_test_message": self.last_test_message or "",
            "last_discovery_at": self.last_discovery_at,
            "discovery_status": self.discovery_status,
            "consecutive_failures": self.consecutive_failures,
            "cooldown_until": self.cooldown_until,
            "in_cooldown": bool(in_cooldown),
            "model_count": model_count,
        }


class AiModel(Base):
    __tablename__ = "ai_models"
    __table_args__ = (
        UniqueConstraint("account_id", "model_id", name="uq_ai_model_account"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("ai_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    model_id: Mapped[str] = mapped_column(String(200), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    supports_generate: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    category: Mapped[str] = mapped_column(
        String(32), default="text_generation", nullable=False
    )
    variant: Mapped[str] = mapped_column(String(32), default="other", nullable=False)
    release_channel: Mapped[str] = mapped_column(
        String(32), default="unknown", nullable=False
    )
    free_tier: Mapped[str] = mapped_column(
        String(16), default="unknown", nullable=False
    )
    is_eligible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    failure_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_seen_at: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    input_token_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    output_token_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "account_id": self.account_id,
            "model_id": self.model_id,
            "display_name": self.display_name or self.model_id,
            "supports_generate": bool(self.supports_generate),
            "category": self.category,
            "variant": self.variant,
            "release_channel": self.release_channel,
            "free_tier": self.free_tier,
            "is_eligible": bool(self.is_eligible),
            "is_enabled": bool(self.is_enabled),
            "failure_count": self.failure_count,
            "last_error": self.last_error or "",
            "last_seen_at": self.last_seen_at,
            "input_token_limit": self.input_token_limit,
            "output_token_limit": self.output_token_limit,
        }


class AiRouting(Base):
    __tablename__ = "ai_routing"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    mode: Mapped[str] = mapped_column(String(16), default="auto", nullable=False)
    free_policy: Mapped[str] = mapped_column(
        String(20), default="free_first", nullable=False
    )
    allow_paid_fallback: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    max_candidates: Mapped[int] = mapped_column(Integer, default=12, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=12, nullable=False)
    primary_provider: Mapped[str] = mapped_column(
        String(32), default="", nullable=False
    )
    primary_model: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    fallback_models: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_at: Mapped[float] = mapped_column(Float, nullable=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode,
            "free_policy": self.free_policy,
            "allow_paid_fallback": bool(self.allow_paid_fallback),
            "max_candidates": self.max_candidates,
            "max_attempts": self.max_attempts,
            "primary_provider": self.primary_provider,
            "primary_model": self.primary_model,
            "fallback_models": json.loads(self.fallback_models or "[]"),
            "updated_at": self.updated_at,
        }
