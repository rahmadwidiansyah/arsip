"""Penanda field bermasalah di UI review, memakai aturan dari ``core.field_rules``.

Aturan wajib tinggal di lapisan domain (``core/field_rules.py``) agar UI dan
service tidak pernah berbeda. Modul ini hanya menambahkan bagian UI: properti
``invalid`` pada widget (ditangani QSS: garis merah + latar danger lembut),
tooltip pesan, dan ringkasan teks untuk baris status validasi.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QWidget

from core.field_rules import (  # noqa: F401 - diekspor ulang untuk UI/tests
    REQUIRED_FIELD_SPECS,
    SEKRE_HEADER_FIELDS,
    TU_HEADER_FIELDS,
    describe_problem_count,
    message_for,
    normalize_empty,
    summary_text,
    validate_required_fields,
    validate_sekre_payload,
    validate_tu_item,
    validate_tu_payload,
)
from ui.button_roles import repolish


class FieldErrorMarker:
    """Penanda satu field: properti ``invalid`` + pesan tooltip."""

    def __init__(self, widget: QWidget) -> None:
        self._widget = widget
        self._message = ""

    def set_error(self, message: str) -> None:
        self._widget.setProperty("invalid", True)
        self._widget.setToolTip(f"⚠ {message}")
        repolish(self._widget)
        self._message = message

    def clear(self) -> None:
        self._widget.setProperty("invalid", False)
        self._widget.setToolTip("")
        repolish(self._widget)
        self._message = ""

    def message(self) -> str:
        return self._message

    def is_active(self) -> bool:
        return bool(self._message) and bool(self._widget.property("invalid"))


class FieldErrorManager(QObject):
    """Kelola penanda field bermasalah pada satu form review.

    Kunci field mengikuti ``field_rules`` (``tanggal_agenda``,
    ``item:<index>:<field>``, ...). Field tanpa widget terdaftar tetap masuk
    ringkasan, sehingga pesan bawah tetap muncul meski widget belum dipetakan.
    """

    def __init__(
        self,
        widgets: Optional[Dict[str, QWidget]] = None,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self._widgets: Dict[str, QWidget] = dict(widgets or {})
        self._markers: Dict[str, FieldErrorMarker] = {}
        self._problems: Dict[str, str] = {}

    # -- pemetaan field ---------------------------------------------------
    def register(self, key: str, widget: QWidget) -> None:
        self._widgets[key] = widget

    def register_many(self, widgets: Dict[str, QWidget]) -> None:
        self._widgets.update(widgets)

    def widgets(self) -> Dict[str, QWidget]:
        return dict(self._widgets)

    # -- status -----------------------------------------------------------
    def show_problems(self, problems: Dict[str, str]) -> None:
        """Tandai field sesuai peta ``field -> pesan``; lainnya dibersihkan."""
        self.clear()
        self._problems = dict(problems)
        for field, message in problems.items():
            widget = self._widgets.get(field)
            if widget is None:
                continue
            marker = self._markers.setdefault(field, FieldErrorMarker(widget))
            marker.set_error(message)

    def clear(self) -> None:
        self._problems = {}
        for marker in self._markers.values():
            marker.clear()

    def problems(self) -> Dict[str, str]:
        return dict(self._problems)

    def invalid_keys(self) -> List[str]:
        return [key for key, marker in self._markers.items() if marker.is_active()]

    def has_problems(self) -> bool:
        return bool(self._problems)

    def first_key(self) -> str:
        """Kunci masalah pertama sesuai urutan validasi."""
        for key in self._problems:
            return key
        return ""

    def first_widget(self) -> Optional[QWidget]:
        """Widget pertama yang bermasalah (target fokus setelah validasi)."""
        for key in self._problems:
            widget = self._widgets.get(key)
            if widget is not None:
                return widget
        return None

    def summary(self) -> str:
        return summary_text(self._problems)

    def count_text(self) -> str:
        return describe_problem_count(self._problems)


__all__ = [
    "REQUIRED_FIELD_SPECS",
    "SEKRE_HEADER_FIELDS",
    "TU_HEADER_FIELDS",
    "FieldErrorManager",
    "FieldErrorMarker",
    "describe_problem_count",
    "message_for",
    "normalize_empty",
    "summary_text",
    "validate_required_fields",
    "validate_sekre_payload",
    "validate_tu_item",
    "validate_tu_payload",
]
