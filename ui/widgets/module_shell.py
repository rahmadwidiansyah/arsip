"""Shell halaman kerja modul: breadcrumb, tab segmen, dan stack konten."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)


class ModuleWorkspaceShell(QWidget):
    """Kerangka kerja modul dengan tombol kembali dan baris tab horizontal."""

    def __init__(
        self,
        title: str,
        subtitle: str,
        on_back: Callable[[], None],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._on_back = on_back
        self._tab_keys: List[str] = []
        self._tab_buttons: Dict[str, QPushButton] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_header(title, subtitle))
        layout.addWidget(self._build_tabs())
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)

    # ------------------------------------------------------------------
    # Konstruksi
    # ------------------------------------------------------------------
    def _build_header(self, title: str, subtitle: str) -> QWidget:
        header = QWidget()
        header.setObjectName("moduleHeader")
        row = QHBoxLayout(header)
        row.setContentsMargins(18, 14, 18, 4)
        row.setSpacing(10)

        self._back_button = QPushButton("← Beranda")
        self._back_button.setProperty("role", "ghost")
        self._back_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._back_button.setToolTip("Kembali ke Beranda")
        self._back_button.clicked.connect(self._back_clicked)
        row.addWidget(self._back_button)

        titles = QVBoxLayout()
        titles.setSpacing(1)
        self._title_label = QLabel(title)
        self._title_label.setObjectName("pageTitle")
        self._subtitle_label = QLabel(subtitle)
        self._subtitle_label.setObjectName("pageSubtitle")
        self._subtitle_label.setWordWrap(True)
        titles.addWidget(self._title_label)
        titles.addWidget(self._subtitle_label)
        row.addLayout(titles, 1)
        return header

    def _build_tabs(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("moduleTabBar")
        self._tabs_layout = QHBoxLayout(bar)
        self._tabs_layout.setContentsMargins(18, 2, 18, 6)
        self._tabs_layout.setSpacing(6)
        self._tabs_layout.addStretch(1)

        self._tab_group = QButtonGroup(self)
        self._tab_group.setExclusive(True)
        self._tab_group.idClicked.connect(self._on_tab_clicked)
        return bar

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def add_tab(self, key: str, label: str, widget: QWidget) -> None:
        if key in self._tab_buttons:
            raise ValueError(f"Tab '{key}' sudah ada di shell ini.")
        index = len(self._tab_keys)
        self._tab_keys.append(key)

        button = QPushButton(label)
        button.setCheckable(True)
        button.setProperty("segment", True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        button.setChecked(index == 0)
        self._tab_group.addButton(button, index)

        self.stack.addWidget(widget)
        self._tab_buttons[key] = button
        self._tabs_layout.insertWidget(index, button)

    def set_current_tab(self, key: str) -> None:
        """Pindah tab berdasarkan kunci; kunci tidak dikenal diabaikan."""
        if key not in self._tab_buttons:
            return
        index = self._tab_keys.index(key)
        button = self._tab_buttons[key]
        if not button.isChecked():
            button.setChecked(True)
        self.stack.setCurrentIndex(index)

    def tab_keys(self) -> List[str]:
        return list(self._tab_keys)

    def current_tab_key(self) -> str:
        index = self.stack.currentIndex()
        if 0 <= index < len(self._tab_keys):
            return self._tab_keys[index]
        return ""

    def back_button(self) -> QPushButton:
        return self._back_button

    def tab_button(self, key: str) -> QPushButton:
        return self._tab_buttons[key]

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _on_tab_clicked(self, index: int) -> None:
        if 0 <= index < len(self._tab_keys):
            self.stack.setCurrentIndex(index)

    def _back_clicked(self) -> None:
        if self._on_back is not None:
            self._on_back()
