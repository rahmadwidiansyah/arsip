"""Keamanan autentikasi server: hash Argon2, sesi, CSRF, dan rate-limit."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from typing import Optional, Tuple

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import config
from .models import LoginAttempt, SessionToken, User

# Parameter Argon2id yang wajar untuk server kantor (sesuai rekomendasi OWASP).
_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4)

MIN_PASSWORD_LENGTH = 12


class AuthError(RuntimeError):
    """Kegagalan autentikasi/otorisasi yang aman ditampilkan ke pengguna."""


def hash_password(password: str) -> str:
    text = str(password or "")
    if len(text) < MIN_PASSWORD_LENGTH:
        raise AuthError(f"Kata sandi minimal {MIN_PASSWORD_LENGTH} karakter.")
    return _hasher.hash(text)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(str(password_hash or ""), str(password or ""))
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def hash_session_token(token: str) -> str:
    """Hash sesi (SHA-256) — token asli tidak pernah disimpan di database."""
    return hashlib.sha256(str(token or "").encode("utf-8")).hexdigest()


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def create_session(
    session: Session,
    user: User,
    *,
    user_agent: str = "",
    now: Optional[float] = None,
) -> Tuple[str, str]:
    """Buat sesi baru; kembalikan (token_cookie, csrf_token)."""
    created = float(now if now is not None else time.time())
    ttl_seconds = config.session_ttl_minutes() * 60
    token = new_token()
    csrf = new_token(24)
    row = SessionToken(
        token_hash=hash_session_token(token),
        user_id=int(user.id),
        csrf_token=csrf,
        created_at=created,
        expires_at=created + ttl_seconds,
        user_agent=str(user_agent or "")[:255],
    )
    session.add(row)
    session.flush()
    return token, csrf


def load_session(
    session: Session,
    token: str,
    *,
    now: Optional[float] = None,
) -> Optional[SessionToken]:
    """Ambil sesi valid (tidak kedaluwarsa) untuk token cookie."""
    if not token:
        return None
    current = float(now if now is not None else time.time())
    row = session.scalars(
        select(SessionToken).where(SessionToken.token_hash == hash_session_token(token))
    ).first()
    if row is None:
        return None
    if row.expires_at <= current:
        session.delete(row)
        session.flush()
        return None
    if not row.user or not row.user.is_active:
        return None
    return row


def revoke_session(session: Session, token: str) -> None:
    row = session.scalars(
        select(SessionToken).where(SessionToken.token_hash == hash_session_token(token))
    ).first()
    if row is not None:
        session.delete(row)
        session.flush()


def csrf_valid(expected: str, provided: str) -> bool:
    if not expected or not provided:
        return False
    return hmac.compare_digest(str(expected), str(provided))


def login_blocked(
    session: Session,
    email: str,
    *,
    now: Optional[float] = None,
) -> bool:
    """True bila email sudah gagal login terlalu sering pada jendela waktu."""
    current = float(now if now is not None else time.time())
    window_start = current - config.LOGIN_WINDOW_MINUTES * 60
    failures = session.scalar(
        select(func.count(LoginAttempt.id)).where(
            LoginAttempt.email == str(email or "").strip().lower(),
            LoginAttempt.success.is_(False),
            LoginAttempt.created_at >= window_start,
        )
    )
    return int(failures or 0) >= config.MAX_LOGIN_ATTEMPTS


def record_attempt(
    session: Session,
    email: str,
    ip_address: str,
    *,
    success: bool,
    now: Optional[float] = None,
) -> None:
    """Catat percobaan login pada transaksi pemanggil (tanpa commit)."""
    session.add(
        LoginAttempt(
            email=str(email or "").strip().lower(),
            ip_address=str(ip_address or "")[:64],
            success=bool(success),
            created_at=float(now if now is not None else time.time()),
        )
    )
    session.flush()


def authenticate(
    session: Session,
    email: str,
    password: str,
    ip_address: str = "",
) -> User:
    """Verifikasi kredensial; lempar :class:`AuthError` bila gagal/terblokir."""
    clean_email = str(email or "").strip().lower()
    if not clean_email or not password:
        raise AuthError("Email dan kata sandi wajib diisi.")
    if login_blocked(session, clean_email):
        raise AuthError(
            "Terlalu banyak percobaan login. Tunggu beberapa menit lalu coba lagi."
        )
    user = session.scalars(select(User).where(User.email == clean_email)).first()
    if (
        user is None
        or not user.is_active
        or not verify_password(password, user.password_hash)
    ):
        record_attempt(session, clean_email, ip_address, success=False)
        # Commit di sini: percobaan gagal biasanya diikuti rollback oleh
        # pemanggil, dan catatan itu WAJIB tersimpan agar rate-limit bekerja.
        session.commit()
        raise AuthError("Email atau kata sandi salah.")
    record_attempt(session, clean_email, ip_address, success=True)
    user.last_login_at = time.time()
    session.commit()
    return user


__all__ = [
    "AuthError",
    "MIN_PASSWORD_LENGTH",
    "authenticate",
    "create_session",
    "csrf_valid",
    "hash_password",
    "hash_session_token",
    "load_session",
    "login_blocked",
    "new_token",
    "record_attempt",
    "revoke_session",
    "verify_password",
]
