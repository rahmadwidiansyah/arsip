"""Kebijakan sesi untuk request: ambil pengguna dari cookie, cek CSRF."""

from __future__ import annotations

from typing import Optional

from fastapi import Request
from sqlalchemy.orm import Session

from . import config, security
from .models import SessionToken, User


def _cookie_token(request: Request) -> str:
    return str(request.cookies.get(config.SESSION_COOKIE_NAME) or "")


def current_user(request: Request, db: Session) -> Optional[SessionToken]:
    """Sesi aktif untuk request, atau ``None`` bila tidak login/kedaluwarsa."""
    return security.load_session(db, _cookie_token(request))


def session_user(db: Session, token: str) -> Optional[SessionToken]:
    return security.load_session(db, token)


def require_csrf(request: Request, session_row: SessionToken) -> None:
    """Tolak permintaan tulis tanpa token CSRF yang cocok."""
    provided = (
        request.headers.get(config.CSRF_HEADER)
        or (request.query_params.get(config.CSRF_FIELD) or "")
    ).strip()
    if not security.csrf_valid(session_row.csrf_token, provided):
        from .security import AuthError

        raise AuthError("Token CSRF tidak valid. Muat ulang halaman lalu coba lagi.")


def current_session(db: Session, request: Request) -> Optional[SessionToken]:
    return current_user(request, db)


def user_of(session_row: Optional[SessionToken]) -> Optional[User]:
    return session_row.user if session_row is not None else None


__all__ = ["current_session", "current_user", "require_csrf", "session_user", "user_of"]
