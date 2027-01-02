"""Kebijakan peran/divisi server (Fase 7 dasar; diperluas Fase 8).

Peran:
- ``admin``      : penuh, termasuk pengguna & divisi lain.
- ``uploader``   : mengunggah/mengelola dokumen divisinya.
- ``viewer``     : hanya melihat dokumen divisinya.
"""

from __future__ import annotations

from typing import Optional, Sequence

from .models import User

ROLE_ADMIN = "admin"
ROLE_UPLOADER = "uploader"
ROLE_VIEWER = "viewer"
ROLES = (ROLE_ADMIN, ROLE_UPLOADER, ROLE_VIEWER)


class PermissionError403(RuntimeError):
    """Aksi tidak diizinkan untuk peran/divisi pengguna."""


def normalize_role(role: str) -> str:
    value = str(role or "").strip().lower()
    return value if value in ROLES else ROLE_VIEWER


def is_admin(user: Optional[User]) -> bool:
    return user is not None and normalize_role(user.role) == ROLE_ADMIN


def can_upload(user: Optional[User]) -> bool:
    return user is not None and normalize_role(user.role) in {ROLE_ADMIN, ROLE_UPLOADER}


def can_view_division(user: Optional[User], division_id: Optional[int]) -> bool:
    """Admin melihat semua divisi; lainnya hanya divisinya sendiri."""
    if user is None:
        return False
    if is_admin(user):
        return True
    return user.division_id is not None and int(division_id or -1) == int(
        user.division_id
    )


def require_upload(user: Optional[User]) -> None:
    if not can_upload(user):
        raise PermissionError403("Hanya admin/uploader yang boleh mengunggah dokumen.")


def require_division(user: Optional[User], division_id: Optional[int]) -> None:
    if not can_view_division(user, division_id):
        raise PermissionError403("Dokumen divisi lain hanya dapat dilihat admin.")


def role_choices() -> Sequence[str]:
    return ROLES


__all__ = [
    "PermissionError403",
    "ROLE_ADMIN",
    "ROLE_UPLOADER",
    "ROLE_VIEWER",
    "ROLES",
    "can_upload",
    "can_view_division",
    "is_admin",
    "normalize_role",
    "require_division",
    "require_upload",
    "role_choices",
]
