"""Shell utama aplikasi desktop OCR Arsip: Beranda, modul, dan pengaturan."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.references import MasterReferenceStatus, check_master_reference
from core.settings import load_public_settings, save_settings
from core.updater import AUTO_CHECK_INTERVAL_SECONDS
from core.version import APP_VERSION
from modules import get_module, list_modules
from ui.icons import make_icon
from ui.pages.home_page import HomePage
from ui.pages.settings_global import SettingsGlobalPage
from ui.theme import active_palette, apply_theme
from ui.widgets.update_banner import UpdateBanner

_SIDEBAR_EXPANDED_WIDTH = 232
_SIDEBAR_COLLAPSED_WIDTH = 72

_MODULE_SIDEBAR_LABELS: Dict[str, str] = {"tu": "TU"}
_MODULE_ICONS: Dict[str, str] = {"tu": "database", "sekre": "review", "humas": "tasks"}


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


class MainWindow(QMainWindow):
    # Sinyal agar pembaruan UI dari thread unduhan selalu dijalankan di thread utama.
    update_progress = Signal(int)
    update_download_succeeded = Signal(object)
    update_download_failed = Signal(str)

    def __init__(
        self,
        worker_controller: Any = None,
        master_status: Optional[MasterReferenceStatus] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("OCR Arsip - Pengelolaan Arsip Digital")
        self.resize(1366, 768)
        self.setMinimumSize(1020, 650)

        self._worker_controller = worker_controller
        self._master_status = (
            master_status if master_status is not None else check_master_reference()
        )
        self._master_fixed = master_status is not None
        stored_theme = str(load_public_settings().get("theme") or "light")
        self._theme = stored_theme if stored_theme in {"light", "dark"} else "light"
        self._sidebar_collapsed = False
        self._sidebar_before_review: Optional[bool] = None
        self._in_review_mode = False
        self._active_module_id: Optional[str] = None
        self._module_nav_buttons: Dict[str, QPushButton] = {}
        self._module_nav_meta: Dict[str, tuple[str, str]] = {}
        self._global_module_buttons: Dict[str, QPushButton] = {}
        self._global_module_meta: Dict[str, tuple[str, str]] = {}

        self._nav_entries: List[Dict[str, Any]] = []
        self._nav_buttons: Dict[str, QPushButton] = {}
        self._nav_meta: Dict[str, tuple[str, str]] = {}
        self.module_pages: Dict[str, QWidget] = {}

        # Label internal untuk kompatibilitas test/status; tidak ditampilkan di sidebar.
        self.master_status_label = QLabel("")
        self.master_status_label.setVisible(False)
        self.worker_status_label = QLabel("Worker belum dijalankan")
        self.worker_status_label.setVisible(False)

        # Pembaruan (Velopack): banner permanen di atas konten + scheduler 6 jam.
        self.update_banner = UpdateBanner(parent=self)
        self._update_tasks: set = set()
        self._update_checking = False
        self._pending_update_after_jobs = False
        self._update_banner_dismissed = False
        self._update_apply_started = False
        self._update_release_notes: str = ""
        self._build_ui()
        self.settings_page.theme_combo.currentIndexChanged.connect(
            self._sync_theme_from_settings
        )
        self._sync_theme_button()
        self.set_sidebar_collapsed(False)
        self._refresh_master_status()

        # Scheduler pengecekan otomatis: saat dibuka, lalu tiap 6 jam.
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(AUTO_CHECK_INTERVAL_SECONDS * 1000)
        self._update_timer.timeout.connect(self.check_for_updates)
        self._update_timer.start()
        self._maybe_check_updates_on_start()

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
        sidebar.setFixedWidth(_SIDEBAR_EXPANDED_WIDTH)
        self._sidebar = sidebar
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 20, 16, 16)
        layout.setSpacing(4)
        self._sidebar_layout = layout

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(0, 0, 0, 0)
        brand_row.setSpacing(8)
        self._brand_row = brand_row

        self._brand_block = QWidget()
        brand_layout = QVBoxLayout(self._brand_block)
        brand_layout.setContentsMargins(0, 0, 0, 0)
        brand_layout.setSpacing(4)
        title = QLabel("OCR Arsip")
        title.setObjectName("brandTitle")
        subtitle = QLabel(f"v{APP_VERSION}")
        subtitle.setObjectName("brandSubtitle")
        brand_layout.addWidget(title)
        brand_layout.addWidget(subtitle)
        brand_row.addWidget(self._brand_block, 1)

        layout.addLayout(brand_row)
        layout.addSpacing(8)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)

        self.stack = QStackedWidget()

        # Container navigasi global (Beranda + Pengaturan). Tersembunyi saat modul aktif.
        self._global_nav_box = QWidget()
        global_nav_layout = QVBoxLayout(self._global_nav_box)
        global_nav_layout.setContentsMargins(0, 0, 0, 0)
        global_nav_layout.setSpacing(4)

        self._section_main = QLabel("Menu")
        self._section_main.setObjectName("sidebarSection")
        global_nav_layout.addWidget(self._section_main)
        self._global_nav_box.setVisible(True)
        layout.addWidget(self._global_nav_box)

        self.home_page = HomePage(parent=self.stack)
        self.stack.addWidget(self.home_page)
        home_button = self._make_nav_button(
            "Beranda", "Halaman beranda: ringkasan modul dan riwayat tugas"
        )
        self._nav_meta["home"] = ("Beranda", "home")
        self._register_nav(
            key="home",
            button=home_button,
            page_index=self.stack.indexOf(self.home_page),
            title="Beranda",
            subtitle="Ringkasan modul dan riwayat tugas terbaru",
            layout=global_nav_layout,
        )
        self.home_page.open_module_requested.connect(self.open_module)
        self.home_page.open_job_requested.connect(self._open_job_from_home)
        self.home_page.open_bundle_requested.connect(self._open_bundle_from_home)

        # Daftar modul di sidebar global (sesuai sampel: NAV home/tu/sekre/humas/set).
        for module in list_modules():
            icon_name = _MODULE_ICONS.get(module.id, "tasks")
            label = _MODULE_SIDEBAR_LABELS.get(module.id, module.name)
            module_button = self._make_nav_button(label, f"Buka modul {module.name}")
            module_button.clicked.connect(
                lambda _checked=False, mid=module.id: self.open_module(mid)
            )
            self.nav_group.addButton(module_button)
            self._global_module_buttons[module.id] = module_button
            self._global_module_meta[module.id] = (label, icon_name)
            self._bind_nav_icon(module_button, icon_name)
            global_nav_layout.addWidget(module_button)

        # Modul: SIDEBAR KONTEKSTUAL. Saat Beranda/Pengaturan aktif, box ini
        # tersembunyi (daftar modul ada lewat kartu Beranda). Saat modul dibuka,
        # isinya digantikan menu modul (kembali + subhalaman). Sesuai sampel.
        self._module_nav_box = QWidget()
        self._module_nav_layout = QVBoxLayout(self._module_nav_box)
        self._module_nav_layout.setContentsMargins(0, 0, 0, 0)
        self._module_nav_layout.setSpacing(4)

        self.sidebar_back_btn = QPushButton("Semua modul")
        self.sidebar_back_btn.setProperty("role", "sidebar")
        self.sidebar_back_btn.setMinimumHeight(36)
        self.sidebar_back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sidebar_back_btn.setToolTip("Kembali ke daftar modul")
        self.sidebar_back_btn.clicked.connect(self.show_home)
        self._module_nav_layout.addWidget(self.sidebar_back_btn)

        self._module_nav_title = QLabel("")
        self._module_nav_title.setObjectName("sidebarSection")
        self._module_nav_layout.addWidget(self._module_nav_title)

        self._module_items_layout = QVBoxLayout()
        self._module_items_layout.setContentsMargins(0, 0, 0, 0)
        self._module_items_layout.setSpacing(4)
        self._module_nav_layout.addLayout(self._module_items_layout)
        self._module_nav_group = QButtonGroup(self)
        self._module_nav_group.setExclusive(True)
        self._module_nav_box.setVisible(False)
        layout.addWidget(self._module_nav_box)

        self.settings_page = SettingsGlobalPage(parent=self.stack)
        self.stack.addWidget(self.settings_page)
        settings_button = self._make_nav_button(
            "Pengaturan",
            "Akun AI, katalog model, routing, dan penyimpanan kunci API",
        )
        self._nav_meta["settings"] = ("Pengaturan", "settings")
        self._register_nav(
            key="settings",
            button=settings_button,
            page_index=self.stack.indexOf(self.settings_page),
            title="Pengaturan",
            subtitle="Kelola akun AI, katalog model, kebijakan routing, dan penyimpanan kunci API",
            layout=global_nav_layout,
        )

        layout.addStretch(1)
        self.theme_button = QPushButton("Mode Gelap")
        self.theme_button.setProperty("role", "sidebar")
        self.theme_button.setMinimumHeight(36)
        self.theme_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_button.clicked.connect(self.toggle_theme)
        layout.addWidget(self.theme_button)

        self.sidebar_toggle_btn = QPushButton("Ciutkan sidebar")
        self.sidebar_toggle_btn.setProperty("role", "sidebar")
        self.sidebar_toggle_btn.setMinimumHeight(36)
        self.sidebar_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sidebar_toggle_btn.setToolTip("Ciutkan sidebar")
        self.sidebar_toggle_btn.clicked.connect(self.toggle_sidebar)
        layout.addWidget(self.sidebar_toggle_btn)
        return sidebar

    def _make_nav_button(self, text: str, tooltip: str) -> QPushButton:
        button = QPushButton(text)
        button.setCheckable(True)
        button.setProperty("nav", True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setMinimumHeight(36)
        button.setToolTip(tooltip)
        return button

    def _apply_nav_icon(self, button: QPushButton, icon_name: str) -> None:
        """Ikon menu mengikuti status aktif: warna teks aktif di latar aktif.

        Saat sidebar ciut teks tombol kosong sehingga ikon satu-satunya penanda;
        tombol tercentang memakai ``sidebar_active_text`` agar kontras di atas
        latar pill aktif (bukan warna teks tidak aktif yang nyaris hilang).
        """
        pal = active_palette()
        color = (
            pal["sidebar_active_text"] if button.isChecked() else pal["sidebar_text"]
        )
        button.setIcon(make_icon(icon_name or "tasks", color, 16))

    def _bind_nav_icon(self, button: QPushButton, icon_name: str) -> None:
        self._apply_nav_icon(button, icon_name)
        button.toggled.connect(
            lambda _checked=False, b=button, name=icon_name: self._apply_nav_icon(
                b, name
            )
        )

    def _refresh_nav_icons(self) -> None:
        for key, button in self._nav_buttons.items():
            _, icon_name = self._nav_meta.get(key, ("", "home"))
            self._apply_nav_icon(button, icon_name)
        for key, button in self._global_module_buttons.items():
            _, icon_name = self._global_module_meta.get(key, ("", "tasks"))
            self._apply_nav_icon(button, icon_name)
        for key, button in self._module_nav_buttons.items():
            _, icon_name = self._module_nav_meta.get(key, ("", "tasks"))
            self._apply_nav_icon(button, icon_name)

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
        _, icon_name = self._nav_meta.get(key, ("", "home"))
        self._bind_nav_icon(button, icon_name)
        layout.addWidget(button)

    def _build_content(self) -> QWidget:
        content = QWidget()
        content.setObjectName("contentArea")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)
        self._content_layout = layout

        self._header_bar = QWidget()
        header = QHBoxLayout(self._header_bar)
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(4)
        self.page_title = QLabel("")
        self.page_title.setObjectName("pageTitle")
        self.page_subtitle = QLabel("")
        self.page_subtitle.setObjectName("pageSubtitle")
        self.page_subtitle.setWordWrap(True)
        titles.addWidget(self.page_title)
        titles.addWidget(self.page_subtitle)
        header.addLayout(titles, 1)

        # Banner pembaruan di paling atas konten (tetap terlihat sampai ditanggapi).
        layout.addWidget(self.update_banner)
        self._wire_update_banner()
        layout.addWidget(self._header_bar)

        self.warning_banner = QFrame()
        self.warning_banner.setObjectName("warningBanner")
        banner_layout = QHBoxLayout(self.warning_banner)
        banner_layout.setContentsMargins(16, 12, 16, 12)
        banner_layout.setSpacing(12)
        icon = QLabel("!")
        icon.setObjectName("warningIcon")
        icon.setFixedSize(24, 24)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        banner_layout.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)
        banner_text = QVBoxLayout()
        banner_text.setSpacing(4)
        self.warning_title = QLabel("Master referensi belum ditemukan")
        self.warning_title.setStyleSheet("font-weight: 600;")
        self.warning_guidance = QLabel("")
        self.warning_guidance.setWordWrap(True)
        banner_text.addWidget(self.warning_title)
        banner_text.addWidget(self.warning_guidance)
        banner_layout.addLayout(banner_text, 1)
        self.warning_open_btn = QPushButton("Buka pengaturan")
        self.warning_open_btn.setProperty("role", "secondary")
        self.warning_open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.warning_open_btn.clicked.connect(self._open_tu_settings)
        banner_layout.addWidget(self.warning_open_btn, 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(self.warning_banner)

        layout.addWidget(self.stack, 1)
        return content

    # ---------- Navigasi ----------
    def show_page(self, index: int) -> None:
        if index < 0 or index >= len(self._nav_entries):
            return
        entry = self._nav_entries[index]
        self._active_module_id = None
        self._exit_review_density()
        self._header_bar.setVisible(True)
        self.stack.setCurrentIndex(int(entry["page_index"]))
        self.page_title.setText(str(entry["title"]))
        subtitle = str(entry["subtitle"])
        self.page_subtitle.setText(subtitle)
        self.page_subtitle.setVisible(bool(subtitle))
        button = self._nav_buttons.get(str(entry["key"]))
        if button is not None and not button.isChecked():
            button.setChecked(True)
        self._sync_sidebar_mode()
        if entry["key"] == "home":
            self.home_page.refresh_summary()
        if entry["key"] == "settings":
            self.settings_page.refresh_secret_status()
        self._refresh_master_status()

    def current_page_key(self) -> str:
        for entry in self._nav_entries:
            if self.stack.currentIndex() == int(entry["page_index"]):
                return str(entry["key"])
        widget = self.stack.currentWidget()
        for module_id, page in self.module_pages.items():
            if widget is page:
                return module_id
        return ""

    def set_current_page(self, key: str) -> None:
        """Kompatibilitas lama: 'home'/'settings'/id modul."""
        for index, entry in enumerate(self._nav_entries):
            if entry["key"] == key:
                self.show_page(index)
                return
        if key in self._global_module_buttons or key in self._module_nav_buttons:
            self.open_module(key)
            return
        raise KeyError(f"Halaman '{key}' tidak ditemukan.")

    # ---------- API Task 4 ----------
    def show_home(self) -> None:
        for index, entry in enumerate(self._nav_entries):
            if entry["key"] == "home":
                self.show_page(index)
                return

    def open_module(self, module_id: str, subtab: Optional[str] = None) -> None:
        """Buka workspace modul; tombol modul di sidebar menandai halaman aktif."""
        try:
            get_module(module_id)
        except KeyError:
            return
        page = self.module_pages.get(module_id)
        if page is None:
            module = get_module(module_id)
            page = module.create_page(parent=self.stack)
            if hasattr(page, "_on_back"):
                page._on_back = self.show_home
            if hasattr(page, "set_sidebar_hosted"):
                page.set_sidebar_hosted(True)
            if hasattr(page, "nav_changed"):
                page.nav_changed.connect(
                    lambda mid=module_id: self._rebuild_module_nav(mid)
                    if self._active_module_id == mid
                    else None
                )
            if hasattr(page, "tab_changed"):
                page.tab_changed.connect(
                    lambda key, mid=module_id: self._on_module_tab_changed(mid, key)
                )
            self.stack.addWidget(page)
            self.module_pages[module_id] = page

        self._active_module_id = module_id
        module_button = self._global_module_buttons.get(module_id)
        if module_button is not None and not module_button.isChecked():
            module_button.setChecked(True)
        # Halaman ber-shell (TU/Sekre) punya header & tab sendiri.
        has_shell = hasattr(page, "set_sidebar_hosted")
        self._header_bar.setVisible(not has_shell)
        self.stack.setCurrentWidget(page)
        self.page_title.setText(get_module(module_id).name)
        self.page_subtitle.setText("")
        self.page_subtitle.setVisible(False)
        self._sync_sidebar_mode()
        if subtab and hasattr(page, "set_current_tab"):
            page.set_current_tab(subtab)
            self._rebuild_module_nav(module_id)
        self._refresh_master_status()

    def _sync_sidebar_mode(self) -> None:
        """Sidebar kontekstual: global (Beranda/Pengaturan) vs menu modul."""
        in_module = self._active_module_id is not None
        c = self._sidebar_collapsed
        self._section_main.setVisible(not in_module and not c)
        self._global_nav_box.setVisible(not in_module)
        self._module_nav_box.setVisible(in_module)
        if in_module:
            self._rebuild_module_nav(self._active_module_id)

    def _rebuild_module_nav(self, module_id: str) -> None:
        """Isi sidebar: kembali + judul modul + item subhalaman modul."""
        page = self.module_pages.get(module_id)
        if page is None:
            return
        pal = active_palette()
        c = self._sidebar_collapsed

        while self._module_items_layout.count():
            item = self._module_items_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                self._module_nav_group.removeButton(widget)
                # Lepaskan dari box sidebar agar tombol generasi lama tidak
                # tergambar di atas layout baru sebelum deleteLater() dieksekusi
                # loop event.
                widget.setParent(None)
                widget.deleteLater()
        self._module_nav_buttons.clear()
        self._module_nav_meta.clear()

        module_info = get_module(module_id)
        self._module_nav_title.setText(module_info.name)
        self._module_nav_title.setVisible(not c)

        self.sidebar_back_btn.setIcon(make_icon("back", pal["sidebar_text"], 16))
        self.sidebar_back_btn.setText("" if c else "Semua modul")
        self.sidebar_back_btn.setProperty("collapsed", c)
        _repolish(self.sidebar_back_btn)

        if not hasattr(page, "nav_items"):
            return
        current_key = page.current_tab_key() if hasattr(page, "current_tab_key") else ""
        for entry in page.nav_items():
            if not entry.get("visible", True):
                continue
            key = str(entry["key"])
            label = str(entry["label"])
            icon_name = str(entry.get("icon") or "tasks")
            btn = self._make_nav_button(label, label)
            btn.setText("" if c else label)
            btn.setProperty("collapsed", c)
            btn.setChecked(key == current_key)
            btn.clicked.connect(
                lambda _checked=False, p=page, k=key: p.set_current_tab(k)
            )
            self._module_nav_group.addButton(btn)
            self._module_items_layout.addWidget(btn)
            self._module_nav_buttons[key] = btn
            self._module_nav_meta[key] = (label, icon_name)
            self._bind_nav_icon(btn, icon_name)
            _repolish(btn)

    def _on_module_tab_changed(self, module_id: str, key: str) -> None:
        if self._active_module_id != module_id:
            return
        if key == "review":
            self._enter_review_density()
        else:
            self._exit_review_density()
        # Banner master TU disembunyikan di tab Review (sesuai sampel).
        self._refresh_master_status()

    def _enter_review_density(self) -> None:
        """Optimalkan ruang layar (mis. 1366x768) saat membandingkan PDF & form."""
        if self._in_review_mode:
            return
        self._in_review_mode = True
        self._sidebar_before_review = self._sidebar_collapsed
        self._content_layout.setContentsMargins(12, 8, 12, 8)
        self._content_layout.setSpacing(8)
        if not self._sidebar_collapsed:
            self.set_sidebar_collapsed(True)

    def _exit_review_density(self) -> None:
        if not self._in_review_mode:
            return
        self._in_review_mode = False
        self._content_layout.setContentsMargins(24, 20, 24, 20)
        self._content_layout.setSpacing(16)
        if self._sidebar_before_review is not None:
            restore = self._sidebar_before_review
            self._sidebar_before_review = None
            if restore != self._sidebar_collapsed:
                self.set_sidebar_collapsed(restore)

    def open_settings(self) -> None:
        for index, entry in enumerate(self._nav_entries):
            if entry["key"] == "settings":
                self.show_page(index)
                return

    def current_theme(self) -> str:
        return self._theme

    def is_sidebar_collapsed(self) -> bool:
        return self._sidebar_collapsed

    def toggle_sidebar(self) -> None:
        self.set_sidebar_collapsed(not self._sidebar_collapsed)

    def set_sidebar_collapsed(self, collapsed: bool) -> None:
        self._sidebar_collapsed = bool(collapsed)
        pal = active_palette()
        c = self._sidebar_collapsed

        self._sidebar.setFixedWidth(
            _SIDEBAR_COLLAPSED_WIDTH if c else _SIDEBAR_EXPANDED_WIDTH
        )
        self._sidebar_layout.setContentsMargins(
            10 if c else 16, 16 if c else 20, 10 if c else 16, 16
        )
        self._brand_block.setVisible(not c)
        self._brand_row.setAlignment(
            self.sidebar_toggle_btn,
            Qt.AlignmentFlag.AlignCenter if c else Qt.AlignmentFlag.AlignTop,
        )
        label = "Luaskan sidebar" if c else "Ciutkan sidebar"
        self.sidebar_toggle_btn.setIcon(
            make_icon("expand" if c else "collapse", pal["sidebar_text"], 16)
        )
        self.sidebar_toggle_btn.setToolTip(label)
        self.sidebar_toggle_btn.setText("" if c else label)
        self.sidebar_toggle_btn.setProperty("collapsed", c)
        _repolish(self.sidebar_toggle_btn)

        self._section_main.setVisible(not c and self._active_module_id is None)

        for key, button in self._nav_buttons.items():
            label, icon_name = self._nav_meta.get(key, ("", "home"))
            button.setText("" if c else label)
            self._apply_nav_icon(button, icon_name)
            button.setProperty("collapsed", c)
            _repolish(button)

        for key, button in self._global_module_buttons.items():
            label, icon_name = self._global_module_meta.get(key, ("", "tasks"))
            button.setText("" if c else label)
            self._apply_nav_icon(button, icon_name)
            button.setProperty("collapsed", c)
            _repolish(button)

        if self._active_module_id is not None:
            self._rebuild_module_nav(self._active_module_id)

        self._sync_theme_button()
        self.theme_button.setProperty("collapsed", c)
        _repolish(self.theme_button)

    def _sync_theme_button(self) -> None:
        pal = active_palette()
        meta = {
            "light": ("Mode Gelap", "moon"),
            "dark": ("Mode Terang", "sun"),
        }
        label, icon_name = meta.get(self._theme, ("Mode Gelap", "moon"))
        self.theme_button.setIcon(make_icon(icon_name, pal["sidebar_text"], 16))
        self.theme_button.setToolTip(label)
        self.theme_button.setText("" if self._sidebar_collapsed else label)
        self._refresh_nav_icons()

    def _sync_theme_from_settings(self, _index: int) -> None:
        mode = str(self.settings_page.theme_combo.currentData() or "")
        if mode not in {"light", "dark"}:
            return
        self._theme = mode
        self._sync_theme_button()

    def toggle_theme(self) -> None:
        new_mode = "light" if self._theme == "dark" else "dark"
        from PySide6.QtWidgets import QApplication

        qapp = QApplication.instance()
        if qapp is not None:
            apply_theme(qapp, mode=new_mode)
        self._theme = new_mode
        self._sync_theme_button()
        theme_index = self.settings_page.theme_combo.findData(new_mode)
        if theme_index >= 0:
            self.settings_page.theme_combo.blockSignals(True)
            try:
                self.settings_page.theme_combo.setCurrentIndex(theme_index)
            finally:
                self.settings_page.theme_combo.blockSignals(False)
        if hasattr(self, "settings_page") and hasattr(
            self.settings_page, "refresh_accounts"
        ):
            self.settings_page.refresh_accounts()
        settings = load_public_settings()
        settings["theme"] = new_mode
        save_settings(settings)
        self._refresh_master_status()

    def maybe_show_first_run_wizard(self) -> None:
        """Tampilkan wizard sekali jika belum selesai dan belum ada akun AI."""
        from core.engine.llm.pool import manager as ai_manager

        try:
            settings = load_public_settings()
        except Exception:  # noqa: BLE001
            return
        if settings.get("first_run_completed"):
            return
        try:
            if ai_manager.list_accounts():
                return
        except Exception:
            logging.getLogger("ocr-arsip.ui.main").warning(
                "Gagal memeriksa akun AI saat cek wizard awal", exc_info=True
            )
        from ui.pages.first_run_wizard import FirstRunWizard

        wizard = FirstRunWizard(self)
        wizard.exec()

    def _open_job_from_home(self, job_id: str) -> None:
        """Buka modul pemilik job (kolom `module`) lalu tampilkan job-nya."""
        module_id = "tu"
        try:
            from core.engine.jobs import get_job

            job = get_job(job_id)
            if job:
                module_id = str(job.get("module") or "tu")
        except Exception:  # noqa: BLE001
            logging.getLogger("ocr-arsip.ui.main").debug(
                "Gagal membaca modul pemilik job %s, jatuh ke TU", job_id, exc_info=True
            )
        self.open_module(module_id)
        page = self.module_pages.get(module_id)
        if page is not None and hasattr(page, "open_job_by_id"):
            page.open_job_by_id(job_id)

    def _open_bundle_from_home(self, bundle_id: int) -> None:
        """Buka modul Sekre lalu tampilkan bundle tersimpan (pratinjau via resolver)."""
        from modules.sekre.service import service as sekre_service

        self.open_module("sekre")
        page = self.module_pages.get("sekre")
        if page is None or not hasattr(page, "open_bundle"):
            return
        try:
            bundle = sekre_service.get_bundle(int(bundle_id))
        except Exception:  # noqa: BLE001
            return
        page.open_bundle(bundle)

    # ---------- Status runtime ----------
    def _open_tu_settings(self) -> None:
        """Buka tab Pengaturan modul TU dari tombol banner peringatan master."""
        self.open_module("tu", subtab="settings")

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
        else:
            # Peringatan master hanya di scope modul TU (sumber master TU),
            # dan disembunyikan saat tab Review (sesuai sampel).
            scoped = self._active_module_id == "tu"
            if scoped:
                page = self.module_pages.get("tu")
                current = getattr(page, "current_tab_key", lambda: "")()
                scoped = current != "review"
            self.warning_banner.setVisible(scoped)
            self.warning_title.setText(status.message)
            self.warning_guidance.setText(status.guidance)
            self.master_status_label.setText("Master referensi belum ada")

    def _refresh_statuses(self) -> None:
        self._refresh_master_status(recheck=True)
        if self._pending_update_after_jobs:
            self.on_jobs_finished_check()

    # ---------- Pembaruan (Velopack) ----------
    def _wire_update_banner(self) -> None:
        self.update_progress.connect(self._on_update_progress)
        self.update_download_succeeded.connect(self._on_update_download_succeeded)
        self.update_download_failed.connect(self._on_update_download_failed)
        self.update_banner.update_requested.connect(self._on_update_requested)
        self.update_banner.defer_requested.connect(self._on_update_deferred)
        self.update_banner.notes_requested.connect(self._on_update_notes_requested)
        self.update_banner.retry_requested.connect(self._on_update_retry)

    def _maybe_check_updates_on_start(self) -> None:
        """Cek pembaruan saat aplikasi dibuka, kecuali banner sudah ditunda atau dari source."""
        if self._update_banner_dismissed:
            return
        self.check_for_updates()

    def check_for_updates(self, manual: bool = False) -> None:
        """Jalankan pengecekan di luar thread UI; biarkan bila dari source / offline gagal."""
        import logging

        if self._update_checking or self._update_banner_dismissed:
            return
        self._update_checking = True

        from core.updater import check_for_updates
        from ui.async_utils import submit_task

        def on_success(result) -> None:
            if not manual and not result.supported:
                logging.getLogger("ocr-arsip.update").info(
                    "Pengecekan dilewati: %s", result.detail
                )
                return
            if result.has_update:
                self._show_update_available(result)
            elif result.error and manual:
                logging.getLogger("ocr-arsip.update").info(
                    "Cek gagal/terputus: %s", result.error
                )
                self._set_activity_status(f"Cek pembaruan gagal: {result.error}")

        def on_error(message: str) -> None:
            logging.getLogger("ocr-arsip.update").info(
                "Cek pembaruan error: %s", message
            )

        submit_task(
            check_for_updates,
            on_success=on_success,
            on_error=on_error,
            on_finished=lambda: setattr(self, "_update_checking", False),
            keep_alive=self._update_tasks,
        )

    def _show_update_available(self, result) -> None:
        self._update_release_notes = result.release_notes
        self.update_banner.show_update(result)

    def _on_update_requested(self) -> None:
        """'Update sekarang': unduh dengan progres, lalu pasang & restart.

        Guardrail:
        - Ada job berjalan → tunggu selesai, beri tahu user (job antre tidak hilang).
        - Ada review belum disimpan → minta simpan atau batalkan; batal = jangan unduh.
        """
        if self._jobs_running_hint():
            self._pending_update_after_jobs = True
            self.update_banner.show_blocked_by_jobs()
            return
        if not self._unsaved_review_prompt():
            return
        self._start_update_download()

    def _jobs_running_hint(self) -> bool:
        """Ada pekerjaan antre/berjalan di DB (worker masih hidup, antrean tidak hilang)."""
        try:
            from core.db import engine
            from sqlalchemy import text

            with engine.connect() as conn:
                row = conn.execute(
                    text(
                        "SELECT COUNT(*) FROM jobs WHERE status IN ('queued', 'running')"
                    )
                ).scalar()
            return int(row or 0) > 0
        except Exception:  # noqa: BLE001
            return False

    def _unsaved_review_prompt(self) -> bool:
        """Bila ada review belum disimpan, minta simpan / batalkan.

        Return True = lanjut update; False = dibatalkan user.
        """
        from PySide6.QtWidgets import QMessageBox

        for page in self.module_pages.values():
            if not hasattr(page, "has_unsaved_review"):
                continue
            if not page.has_unsaved_review():
                continue
            answer = QMessageBox.question(
                self,
                "Review belum disimpan",
                "Masih ada review yang belum disimpan. Simpan sebelum melanjutkan pembaruan?",
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save,
            )
            if answer == QMessageBox.StandardButton.Save:
                save = getattr(page, "save_current_review", None)
                if callable(save):
                    save()
            elif answer == QMessageBox.StandardButton.Discard:
                discard = getattr(page, "discard_current_review", None)
                if callable(discard):
                    discard()
            else:
                return False
        return True

    def _start_update_download(self) -> None:
        from core.updater import download_updates
        from ui.async_utils import submit_task

        self.update_btn_state_guard = True

        def progress(percent: int) -> None:
            # Callback ini dipanggil dari thread unduhan; sinyal mengantrekan
            # pembaruan widget ke thread utama.
            self.update_progress.emit(int(percent))

        def on_error(message: str) -> None:
            self.update_download_failed.emit(str(message))

        def on_success(info: Any) -> None:
            self.update_download_succeeded.emit(info)

        submit_task(
            lambda: download_updates(progress_callback=progress),
            on_success=on_success,
            on_error=on_error,
            keep_alive=self._update_tasks,
        )

    def _on_update_progress(self, percent: int) -> None:
        self.update_banner.show_download_progress(percent)

    def _on_update_download_failed(self, message: str) -> None:
        self.update_btn_state_guard = False
        self.update_banner.show_download_failed(message)

    def _on_update_download_succeeded(self, _info: Any) -> None:
        """Unduhan selesai: tutup UI lalu terapkan update dari thread utama."""
        if self._update_apply_started:
            return
        self._update_apply_started = True
        self.update_btn_state_guard = False
        self.update_banner.show_download_progress(100)
        self._update_timer.stop()
        self._status_timer.stop()
        self.hide()
        # Beri event loop kesempatan menutup jendela sebelum proses diganti.
        QTimer.singleShot(0, self._apply_update_now)

    def _apply_update_now(self) -> None:
        from core.updater import apply_and_restart
        from PySide6.QtWidgets import QApplication

        try:
            apply_and_restart()
            app = QApplication.instance()
            if app is not None:
                app.quit()
        except Exception as exc:  # noqa: BLE001
            self._update_apply_started = False
            self._update_timer.start()
            self._status_timer.start()
            self.show()
            self.update_banner.show_download_failed(str(exc))

    def _on_update_deferred(self) -> None:
        """'Nanti': banner hilang sampai aplikasi dibuka lagi."""
        self._update_banner_dismissed = True
        self.update_banner.dismiss()

    def _on_update_notes_requested(self) -> None:
        from PySide6.QtWidgets import QDialog, QTextBrowser, QVBoxLayout

        notes = self._update_release_notes or "Tidak ada catatan rilis."
        dialog = QDialog(self)
        dialog.setWindowTitle("Catatan rilis")
        dialog.resize(560, 420)
        text = QTextBrowser(dialog)
        text.setOpenExternalLinks(True)
        text.setPlainText(notes)
        vbox = QVBoxLayout(dialog)
        vbox.addWidget(text)
        dialog.exec()

    def _on_update_retry(self) -> None:
        # Coba lagi tetap melewati guardrail job/review yang sama.
        self._on_update_requested()

    def _set_activity_status(self, text: str) -> None:
        label = getattr(self, "worker_status_label", None)
        if label is not None:
            label.setText(text)

    def on_jobs_finished_check(self) -> None:
        """Panggil setelah job selesai; lanjutkan update yang ditunda bila ada."""
        if self._pending_update_after_jobs and not self._jobs_running_hint():
            self._pending_update_after_jobs = False
            if not self._unsaved_review_prompt():
                # Batal: kembalikan banner ke aksi semula, jangan unduh.
                result = self.update_banner.current_result()
                if result is not None:
                    self.update_banner.show_update(result)
                return
            self._start_update_download()

    def closeEvent(self, event: Any) -> None:  # noqa: N802
        self._status_timer.stop()
        self._update_timer.stop()
        super().closeEvent(event)
