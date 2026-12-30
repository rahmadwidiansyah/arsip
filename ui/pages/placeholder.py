"""Halaman placeholder modul sebelum modul penuh dikerjakan."""

from __future__ import annotations

from typing import Iterable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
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

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        root.addWidget(scroll)

        host = QWidget()
        scroll.setWidget(host)
        outer = QVBoxLayout(host)
        outer.setContentsMargins(0, 0, 0, 16)

        card = QFrame()
        card.setProperty("card", True)
        card.setMinimumWidth(480)
        card.setMaximumWidth(760)
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(24, 24, 24, 24)
        card_layout.setSpacing(16)

        top = QHBoxLayout()
        top.setSpacing(12)
        badge = QLabel(code)
        badge.setObjectName("codeBadge")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFixedSize(44, 44)
        top.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)

        title_box = QVBoxLayout()
        title_box.setSpacing(4)
        title_label = QLabel(title)
        title_label.setProperty("cardTitle", True)
        status_label = QLabel(status_text)
        status_label.setProperty("helper", True)
        status_label.setWordWrap(True)
        title_box.addWidget(title_label)
        title_box.addWidget(status_label)
        top.addLayout(title_box, 1)
        card_layout.addLayout(top)

        desc = QLabel(description)
        desc.setProperty("cardDesc", True)
        desc.setWordWrap(True)
        card_layout.addWidget(desc)

        if highlights:
            list_title = QLabel("Cakupan yang disiapkan")
            list_title.setProperty("sectionTitle", True)
            card_layout.addWidget(list_title)
            items_box = QVBoxLayout()
            items_box.setSpacing(8)
            for item in highlights:
                row = QLabel(f"-  {item}")
                row.setProperty("bodyText", True)
                row.setWordWrap(True)
                items_box.addWidget(row)
            card_layout.addLayout(items_box)

        outer.addWidget(card)
        outer.addStretch(1)
