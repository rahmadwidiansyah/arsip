"""Shell utama aplikasi desktop OCR Arsip."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QButtonGroup,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.references import MasterReferenceStatus, check_master_reference
from modules import list_modules
from ui.pages.settings_global import SettingsGlobalPage

_SIDEBAR_MUTED = "#9FAFA7"


class MainWindow(QMainWindow):
    def __init__(
        self,
        worker_controller: Any = None,
        master_status: Optional[MasterReferenceStatus] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("OCR Arsip — Pengelolaan Arsip Digital")
        self.resize(1180, 760)
        self.setMinimumSize(1020, 650)

        self._worker_controller = worker_controller
        self._master_status = (
            master_status if master_status is not None else check_master_reference()
        )
        self._master_fixed = master_status is not None

        self._nav_entries: List[Dict[str, Any]] = []
        self._nav_buttons: Dict[str, QPushButton] = {}
        self.module_pages: Dict[str, QWidget] = {}

        self._build_ui()
        self._refresh_master_status()
        self._refresh_worker_status()

        self._status_timer = QTimer(self)
        self._status_timer.setInterval(2000)
        self._status_timer.timeout.connect(self._refresh_statuses)
        self._status_timer.start()

        if self._nav_entries:
            self.show_page(0)

    # ---------- Layout ----------
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("appRoot")
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        root_layout.addWidget(self._build_sidebar())
        root_layout.addWidget(self._build_content(), 1)

    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(250)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(18, 24, 18, 18)
        layout.setSpacing(4)

        eyebrow = QLabel("TVRI JAWA TENGAH")
        eyebrow.setObjectName("brandEyebrow")
        title = QLabel("OCR Arsip")
        title.setObjectName("brandTitle")
        subtitle = QLabel("Pengelolaan arsip digital")
        subtitle.setObjectName("brandSubtitle")
        layout.addWidget(eyebrow)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(18)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)

        section_modules = QLabel("MODUL")
        section_modules.setObjectName("sidebarSection")
        layout.addWidget(section_modules)

        self.stack = QStackedWidget()
        for module in list_modules():
            page = module.create_page(parent=self.stack)
            self.stack.addWidget(page)
            self.module_pages[module.id] = page
            button = self._make_nav_button(module.name, module.description)
            self._register_nav(
                key=module.id,
                button=button,
                page_index=self.stack.indexOf(page),
                title=module.name,
                subtitle=module.description,
                layout=layout,
            )

        section_system = QLabel("SISTEM")
        section_system.setObjectName("sidebarSection")
        layout.addWidget(section_system)

        self.settings_page = SettingsGlobalPage(parent=self.stack)
        self.stack.addWidget(self.settings_page)
        settings_button = self._make_nav_button(
            "Pengaturan Global",
            "Akun AI, katalog model, routing, dan penyimpanan kunci API.",
        )
        self._register_nav(
            key="settings",
            button=settings_button,
            page_index=self.stack.indexOf(self.settings_page),
            title="Pengaturan Global",
            subtitle="Kelola akun AI, katalog model, kebijakan routing, dan penyimpanan kunci API.",
            layout=layout,
        )

        layout.addStretch(1)
        layout.addWidget(self._build_sidebar_status())
        return sidebar

    def _make_nav_button(self, text: str, tooltip: str) -> QPushButton:
        button = QPushButton(text)
        button.setCheckable(True)
        button.setProperty("nav", True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setMinimumHeight(40)
        button.setToolTip(tooltip)
        return button

    def _register_nav(
        self,
        *,
        key: str,
        button: QPushButton,
        page_index: int,
        title: str,
        subtitle: str,
        layout: QVBoxLayout,
    ) -> None:
        index = len(self._nav_entries)
        self._nav_entries.append(
            {
                "key": key,
                "page_index": page_index,
                "title": title,
                "subtitle": subtitle,
            }
        )
        self._nav_buttons[key] = button
        self.nav_group.addButton(button, index)
        button.clicked.connect(lambda _checked=False, i=index: self.show_page(i))
        layout.addWidget(button)

    def _build_sidebar_status(self) -> QWidget:
        card = QFrame()
        card.setObjectName("sidebarStatusCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 11)
        layout.setSpacing(6)

        worker_row = QHBoxLayout()
        worker_row.setSpacing(7)
        self.worker_dot = QLabel("")
        self.worker_dot.setFixedSize(8, 8)
        self.worker_status_label = QLabel("Worker belum berjalan")
        self.worker_status_label.setWordWrap(True)
        worker_row.addWidget(self.worker_dot)
        worker_row.addWidget(self.worker_status_label, 1)
        layout.addLayout(worker_row)

        self.master_status_label = QLabel("Memeriksa master referensi…")
        self.master_status_label.setObjectName("sidebarStatusMuted")
        self.master_status_label.setWordWrap(True)
        layout.addWidget(self.master_status_label)

        note = QLabel("Data tersimpan lokal di perangkat ini")
        note.setObjectName("sidebarStatusMuted")
        note.setWordWrap(True)
        layout.addWidget(note)
        return card

    def _build_content(self) -> QWidget:
        content = QWidget()
        content.setObjectName("contentArea")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 22, 28, 22)
        layout.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(3)
        self.page_title = QLabel("")
        self.page_title.setObjectName("pageTitle")
        self.page_subtitle = QLabel("")
        self.page_subtitle.setObjectName("pageSubtitle")
        self.page_subtitle.setWordWrap(True)
        titles.addWidget(self.page_title)
        titles.addWidget(self.page_subtitle)
        header.addLayout(titles, 1)
        mode_pill = QLabel("Mode Desktop")
        mode_pill.setObjectName("modePill")
        mode_pill.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        header.addWidget(mode_pill, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        self.warning_banner = QFrame()
        self.warning_banner.setObjectName("warningBanner")
        banner_layout = QHBoxLayout(self.warning_banner)
        banner_layout.setContentsMargins(14, 12, 14, 12)
        banner_layout.setSpacing(12)
        icon = QLabel("!")
        icon.setObjectName("warningIcon")
        icon.setFixedSize(26, 26)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        banner_layout.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)
        banner_text = QVBoxLayout()
        banner_text.setSpacing(2)
        self.warning_title = QLabel("Master referensi belum ditemukan")
        self.warning_title.setStyleSheet("font-weight: 700;")
        self.warning_guidance = QLabel("")
        self.warning_guidance.setWordWrap(True)
        banner_text.addWidget(self.warning_title)
        banner_text.addWidget(self.warning_guidance)
        banner_layout.addLayout(banner_text, 1)
        layout.addWidget(self.warning_banner)

        layout.addWidget(self.stack, 1)
        return content

    # ---------- Navigasi ----------
    def show_page(self, index: int) -> None:
        if index < 0 or index >= len(self._nav_entries):
            return
        entry = self._nav_entries[index]
        self.stack.setCurrentIndex(int(entry["page_index"]))
        self.page_title.setText(str(entry["title"]))
        self.page_subtitle.setText(str(entry["subtitle"]))
        button = self._nav_buttons.get(str(entry["key"]))
        if button is not None and not button.isChecked():
            button.setChecked(True)
        if entry["key"] == "settings":
            self.settings_page.refresh_secret_status()

    def set_current_page(self, key: str) -> None:
        for index, entry in enumerate(self._nav_entries):
            if entry["key"] == key:
                self.show_page(index)
                return
        raise KeyError(f"Halaman '{key}' tidak ditemukan.")

    # ---------- Status runtime ----------
    def _set_worker_dot(self, color: str) -> None:
        self.worker_dot.setStyleSheet(
            f"background: {color}; border-radius: 4px; min-width: 8px; max-width: 8px;"
            "min-height: 8px; max-height: 8px;"
        )

    def _refresh_worker_status(self) -> None:
        controller = self._worker_controller
        if controller is None:
            self._set_worker_dot("#7D8C85")
            self.worker_status_label.setText("Worker belum dijalankan")
            return
        try:
            running = bool(controller.is_running())
            pid = getattr(controller, "pid", None)
        except Exception:  # noqa: BLE001
            running = False
            pid = None
        if running:
            self._set_worker_dot("#63C39A")
            self.worker_status_label.setText("Worker aktif")
            self.worker_dot.setToolTip(f"Proses worker PID {pid}" if pid else "Worker aktif")
        else:
            self._set_worker_dot("#D8A24A")
            self.worker_status_label.setText("Worker berhenti")
            self.worker_dot.setToolTip("")

    def _refresh_master_status(self, recheck: bool = False) -> None:
        if recheck and not self._master_fixed:
            self._master_status = check_master_reference()
        status = self._master_status
        if status is None:
            status = check_master_reference()
            self._master_status = status
        if status.exists:
            self.warning_banner.setVisible(False)
            self.master_status_label.setText("Master referensi siap")
            self.master_status_label.setStyleSheet(f"color: {_SIDEBAR_MUTED};")
        else:
            self.warning_banner.setVisible(True)
            self.warning_title.setText(status.message)
            self.warning_guidance.setText(status.guidance)
            self.master_status_label.setText("Master referensi belum ada")
            self.master_status_label.setStyleSheet("color: #E8B86D;")

    def _refresh_statuses(self) -> None:
        self._refresh_worker_status()
        self._refresh_master_status(recheck=True)

    def closeEvent(self, event: Any) -> None:  # noqa: N802
        self._status_timer.stop()
        super().closeEvent(event)
