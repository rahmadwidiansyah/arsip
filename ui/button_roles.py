"""Peran tombol dari token desain: satu peta aksi -> role QSS.

Semua halaman dan dialog memakai peta ini agar warna tombol konsisten:
``primary`` untuk Simpan, ``success`` untuk Kirim/Tambah, ``warning`` untuk
Batalkan/Reset/Bersihkan, ``danger`` untuk Hapus, ``secondary`` untuk
Salin/Unduh, dan ``ghost`` untuk Kembali. Nilai role dibaca dari
``design/tokens.json`` (bagian ``role``) sehingga perubahan palet cukup di
satu tempat.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from PySide6.QtWidgets import QPushButton, QWidget

from ui.theme import TOKENS

_DEFAULT_ROLES: Dict[str, str] = {
    "simpan": "primary",
    "kirim": "success",
    "tambah": "success",
    "batalkan": "warning",
    "reset": "warning",
    "bersihkan": "warning",
    "hapus": "danger",
    "salin": "secondary",
    "unduh": "secondary",
    "kembali": "ghost",
}

ROLE_TOKENS: Dict[str, str] = {
    str(key): str(value)
    for key, value in (TOKENS.get("role") or {}).items()
    if str(key) in _DEFAULT_ROLES
} or dict(_DEFAULT_ROLES)

ALLOWED_ROLES = frozenset(
    {"primary", "secondary", "ghost", "danger", "success", "warning"}
)


def button_role(action: str, default: Optional[str] = None) -> str:
    """Role QSS untuk sebuah aksi (``simpan``, ``kirim``, ``hapus``, ...)."""
    key = str(action or "").strip().lower()
    return ROLE_TOKENS.get(key) or default or _DEFAULT_ROLES.get(key, "secondary")


def apply_button_role(button: QPushButton, action: str) -> QPushButton:
    """Pasang ``role`` sesuai aksi lalu polish ulang agar QSS langsung berlaku."""
    button.setProperty("role", button_role(action))
    repolish(button)
    return button


def repolish(widget: QWidget) -> None:
    """Paksa QSS dievaluasi ulang setelah properti dinamis berubah."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def button_action(button: QPushButton) -> Any:
    """Aksi yang tersimpan pada tombol (untuk test peran tombol)."""
    return button.property("action")


def set_button_action(button: QPushButton, action: str) -> QPushButton:
    """Tandai aksi tombol + pasang role token; dipakai semua halaman."""
    button.setProperty("action", str(action or "").strip().lower())
    return apply_button_role(button, action)


def role_problems(widget: QWidget) -> list[str]:
    """Daftar tombol dengan role/aksi yang tidak sesuai peta token."""
    problems: list[str] = []
    for button in widget.findChildren(QPushButton):
        action = button.property("action")
        role = str(button.property("role") or "")
        if action:
            expected = button_role(str(action))
            if role != expected:
                problems.append(
                    f"{button.text()!r}: aksi {action!r} memakai role {role!r}, "
                    f"seharusnya {expected!r}"
                )
        elif role and role not in ALLOWED_ROLES:
            problems.append(f"{button.text()!r}: role tidak dikenal {role!r}")
    return problems


__all__ = [
    "ALLOWED_ROLES",
    "ROLE_TOKENS",
    "apply_button_role",
    "button_action",
    "button_role",
    "repolish",
    "role_problems",
    "set_button_action",
]
