"""Model server: pengguna, divisi, sesi, dan percobaan login.

Model ini sengaja terpisah dari tabel desktop (``jobs``, ``dokumen``) agar data
lokal pengguna tidak tercampur dengan data server. Skema dibuat lewat
:mod:`core.server_schema` (portable SQLite/PostgreSQL).
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class ServerBase(DeclarativeBase):
    """Metadata terpisah dari ``core.db.Base`` (desktop)."""


class Division(ServerBase):
    __tablename__ = "divisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    created_at: Mapped[float] = mapped_column(Float, nullable=False)


class User(ServerBase):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="user", nullable=False)
    division_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("divisions.id", ondelete="SET NULL"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    created_at: Mapped[float] = mapped_column(Float, nullable=False)
    last_login_at: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    division: Mapped[Optional[Division]] = relationship("Division", lazy="joined")


class SessionToken(ServerBase):
    """Sesi login; yang disimpan hanya hash token, bukan token aslinya."""

    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    token_hash: Mapped[str] = mapped_column(
        String(128), unique=True, nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    csrf_token: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[float] = mapped_column(Float, nullable=False)
    expires_at: Mapped[float] = mapped_column(Float, nullable=False)
    user_agent: Mapped[str] = mapped_column(String(255), default="", nullable=False)

    user: Mapped[User] = relationship("User", lazy="joined")


class LoginAttempt(ServerBase):
    """Catatan percobaan login untuk rate-limit sederhana per email/IP."""

    __tablename__ = "login_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(
        String(255), default="", nullable=False, index=True
    )
    ip_address: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[float] = mapped_column(Float, nullable=False)


__all__ = ["Division", "LoginAttempt", "ServerBase", "SessionToken", "User"]
