"""Halaman placeholder modul sebelum modul penuh dikerjakan."""

from __future__ import annotations

from typing import Any, Iterable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class ModulePlaceholderPage(QWidget):
    def __init__(
        self,
        *,
        code: str,
        title: str,
        description: str,
        status_text: str,
        highlights: Iterable[str] = (),
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName(f"placeholder_{code.lower()}")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 8, 0, 0)

        card = QFrame()
        card.setProperty("card", True)
        card.setMaximumWidth(760)
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(28, 28, 28, 28)
        card_layout.setSpacing(14)

        top = QHBoxLayout()
        top.setSpacing(14)
        badge = QLabel(code)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFixedSize(46, 46)
        badge.setStyleSheet(
            "background: #1F665C; color: #FFFFFF; border-radius: 12px;"
            "font-size: 15px; font-weight: 700;"
        )
        top.addWidget(badge)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title_label = QLabel(title)
        title_label.setStyleSheet("font-size: 19px; font-weight: 700; color: #1F2A27;")
        status_label = QLabel(status_text)
        status_label.setStyleSheet("font-size: 12px; color: #5E6A63;")
        status_label.setWordWrap(True)
        title_box.addWidget(title_label)
        title_box.addWidget(status_label)
        top.addLayout(title_box, 1)
        card_layout.addLayout(top)

        desc = QLabel(description)
        desc.setWordWrap(True)
        desc.setStyleSheet("font-size: 13px; color: #3F4B46; line-height: 1.45;")
        card_layout.addWidget(desc)

        if highlights:
            list_title = QLabel("Cakupan yang disiapkan")
            list_title.setProperty("sectionTitle", True)
            list_title.setStyleSheet("font-size: 13px; font-weight: 700; color: #1F2A27;")
            card_layout.addWidget(list_title)
            for item in highlights:
                row = QLabel(f"•  {item}")
                row.setWordWrap(True)
                row.setStyleSheet("font-size: 13px; color: #4A5650;")
                card_layout.addWidget(row)

        outer.addWidget(card, 0, Qt.AlignmentFlag.AlignLeft)
        outer.addStretch(1)
