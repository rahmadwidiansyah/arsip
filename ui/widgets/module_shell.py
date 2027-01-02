"""Shell halaman kerja modul: header, tab (opsional/tersembunyi saat hosted sidebar), dan stack konten."""

from __future__ import annotations

from typing import Callable, Dict, List, Optional

from PySide6.QtCore import Qt, Signal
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
    """Kerangka kerja modul; navigasi dapat di-host di baris tab atas atau sidebar MainWindow."""

    nav_changed = Signal()
    tab_changed = Signal(str)

    def __init__(
        self,
        title: str,
        subtitle: str,
        on_back: Callable[[], None],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._title = title
        self._subtitle = subtitle
        self._on_back = on_back
        self._tab_keys: List[str] = []
        self._tab_labels: Dict[str, str] = {}
        self._tab_icons: Dict[str, str] = {}
        self._tab_visible: Dict[str, bool] = {}
        self._tab_buttons: Dict[str, QPushButton] = {}
        self._tab_header_overrides: Dict[str, str] = {}
        self._header_actions: List[tuple[str, QWidget]] = []
        self._sidebar_hosted = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        self._header = self._build_header(title, subtitle)
        layout.addWidget(self._header)
        self._tab_bar = self._build_tabs()
        layout.addWidget(self._tab_bar)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)

    # ------------------------------------------------------------------
    # Konstruksi
    # ------------------------------------------------------------------
    def _build_header(self, title: str, subtitle: str) -> QWidget:
        header = QWidget()
        header.setObjectName("moduleHeader")
        row = QHBoxLayout(header)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)

        titles = QVBoxLayout()
        titles.setSpacing(4)
        self._title_label = QLabel(title)
        self._title_label.setObjectName("pageTitle")
        self._subtitle_label = QLabel("")
        self._subtitle_label.setObjectName("pageSubtitle")
        self._subtitle_label.setWordWrap(True)
        self._subtitle_label.setVisible(False)
        titles.addWidget(self._title_label)
        titles.addWidget(self._subtitle_label)
        row.addLayout(titles, 1)

        self._header_actions_host = QWidget()
        self._header_actions_host.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, False
        )
        self._header_actions_host.setMinimumWidth(0)
        self._header_actions_layout = QHBoxLayout(self._header_actions_host)
        self._header_actions_layout.setContentsMargins(0, 0, 0, 0)
        self._header_actions_layout.setSpacing(8)
        self._header_actions_host.setLayout(self._header_actions_layout)
        row.addWidget(self._header_actions_host, 0, Qt.AlignmentFlag.AlignTop)

        self._back_button = QPushButton("Kembali ke Modul")
        self._back_button.setProperty("role", "secondary")
        self._back_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._back_button.setToolTip("Kembali ke Modul")
        self._back_button.clicked.connect(self._back_clicked)
        row.addWidget(self._back_button, 0, Qt.AlignmentFlag.AlignTop)
        return header

    def _build_tabs(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("moduleTabBar")
        self._tabs_layout = QHBoxLayout(bar)
        self._tabs_layout.setContentsMargins(0, 0, 0, 0)
        self._tabs_layout.setSpacing(4)
        self._tabs_layout.addStretch(1)

        self._tab_group = QButtonGroup(self)
        self._tab_group.setExclusive(True)
        self._tab_group.idClicked.connect(self._on_tab_clicked)
        return bar

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def module_title(self) -> str:
        return self._title

    def module_subtitle(self) -> str:
        return self._subtitle

    def set_sidebar_hosted(self, hosted: bool) -> None:
        """Saat di-host sidebar MainWindow, sembunyikan tab atas & tombol Kembali duplikat."""
        self._sidebar_hosted = bool(hosted)
        self._tab_bar.setVisible(not self._sidebar_hosted)
        self._back_button.setVisible(not self._sidebar_hosted)

    def is_sidebar_hosted(self) -> bool:
        return self._sidebar_hosted

    def add_tab(
        self,
        key: str,
        label: str,
        widget: QWidget,
        icon: str = "tasks",
        visible: bool = True,
    ) -> None:
        if key in self._tab_buttons:
            raise ValueError(f"Tab '{key}' sudah ada di shell ini.")
        index = len(self._tab_keys)
        self._tab_keys.append(key)
        self._tab_labels[key] = label
        self._tab_icons[key] = icon
        self._tab_visible[key] = bool(visible)

        button = QPushButton(label)
        button.setCheckable(True)
        button.setProperty("segment", True)
        button.setMinimumHeight(36)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        button.setChecked(index == 0)
        button.setVisible(bool(visible))
        self._tab_group.addButton(button, index)

        self.stack.addWidget(widget)
        self._tab_buttons[key] = button
        self._tabs_layout.insertWidget(index, button)
        if index == 0:
            self._sync_header()
        self.nav_changed.emit()

    def insert_widget_above_tabs(self, widget: QWidget) -> None:
        """Sisipkan widget (mis. banner setup) di antara header dan baris tab."""
        self.layout().insertWidget(1, widget)

    def open_setup_dialog(self) -> None:
        """Buka dialog setup modul ini (diimplementasi halaman modul)."""
        return None

    def set_tab_visible(self, key: str, visible: bool) -> None:
        if key not in self._tab_buttons:
            return
        self._tab_visible[key] = bool(visible)
        self._tab_buttons[key].setVisible(bool(visible))
        self.nav_changed.emit()

    def set_tab_label(self, key: str, label: str) -> None:
        if key not in self._tab_buttons:
            return
        self._tab_labels[key] = label
        self._tab_buttons[key].setText(label)
        if self.current_tab_key() == key:
            self._sync_header()
        self.nav_changed.emit()

    def nav_items(self) -> List[Dict[str, object]]:
        """Daftar item navigasi untuk sidebar host."""
        return [
            {
                "key": key,
                "label": self._tab_labels[key],
                "icon": self._tab_icons.get(key, "tasks"),
                "visible": self._tab_visible.get(key, True),
            }
            for key in self._tab_keys
        ]

    def set_tab_header(self, key: str, text: str) -> None:
        """Ganti teks h1 untuk tab tertentu (mis. 'Pengaturan Tata Usaha')."""
        if key not in self._tab_buttons:
            return
        self._tab_header_overrides[key] = text
        if self.current_tab_key() == key:
            self._sync_header()

    def add_header_action(self, key: str, widget: QWidget) -> None:
        """Tampilkan ``widget`` di samping h1 hanya saat tab ``key`` aktif."""
        if key not in self._tab_buttons:
            return
        widget.hide()
        self._header_actions.append((key, widget))
        self._header_actions_layout.addWidget(widget)
        if self.current_tab_key() == key:
            widget.show()

    def set_current_tab(self, key: str) -> None:
        """Pindah tab berdasarkan kunci; kunci tidak dikenal diabaikan."""
        if key not in self._tab_buttons:
            return
        index = self._tab_keys.index(key)
        button = self._tab_buttons[key]
        if not button.isChecked():
            button.setChecked(True)
        self.stack.setCurrentIndex(index)
        self._sync_header()
        self.tab_changed.emit(key)
        # Sinkronkan sorotan menu sidebar host dengan tab yang aktif.
        self.nav_changed.emit()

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
            key = self._tab_keys[index]
            self.stack.setCurrentIndex(index)
            self._sync_header()
            self.tab_changed.emit(key)
            # Sinkronkan sorotan menu sidebar host dengan tab yang aktif.
            self.nav_changed.emit()

    def _sync_header(self) -> None:
        key = self.current_tab_key()
        label = (
            self._tab_header_overrides.get(key)
            or self._tab_labels.get(key)
            or self._title
        )
        self._title_label.setText(label)
        for action_key, widget in self._header_actions:
            widget.setVisible(action_key == key)

    def _back_clicked(self) -> None:
        if self._on_back is not None:
            self._on_back()
