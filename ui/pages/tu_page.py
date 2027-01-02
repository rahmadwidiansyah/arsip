"""Halaman modul Tata Usaha: shell workspace dengan 4 tab (Review muncul saat aktif)."""

from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton, QWidget

from ui.pages.tu.new_job_dialog import NewJobDialog
from ui.pages.tu.review_tab import TuReviewTab
from ui.pages.tu.saved_rows_tab import TuSavedRowsTab
from ui.pages.tu.settings_tab import TuSettingsTab
from ui.pages.tu.tasks_tab import TuTasksTab
from ui.widgets.module_shell import ModuleWorkspaceShell


class TuPage(ModuleWorkspaceShell):
    """Modul TU: Tugas, Review/Preview (kondisional), Data, Pengaturan."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        on_back: Optional[Callable[[], None]] = None,
    ) -> None:
        self._on_back = on_back or (lambda: None)
        self._review_dirty = False
        super().__init__("Tata Usaha", "Modul arsip TU", self._on_back, parent)

        self.tasks_tab = TuTasksTab()
        self.review_tab = TuReviewTab()
        self.data_tab = TuSavedRowsTab()
        self.settings_tab = TuSettingsTab()

        # Sesuai sampel: sidebar modul TU = Tugas, Review, Data, Pengaturan.
        self.add_tab("tasks", "Tugas", self.tasks_tab, icon="tasks")
        self.add_tab("review", "Review", self.review_tab, icon="review", visible=False)
        self.add_tab("data", "Data", self.data_tab, icon="database")
        self.add_tab("settings", "Pengaturan", self.settings_tab, icon="settings")
        self.set_tab_header("settings", "Pengaturan Tata Usaha")

        # Tombol "＋ Tugas baru" di samping h1, hanya di tab Tugas (sesuai sampel).
        new_task_btn = QPushButton("＋ Tugas baru")
        new_task_btn.setProperty("role", "success")
        new_task_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        new_task_btn.clicked.connect(self._open_new_job_dialog)
        self.new_task_btn = new_task_btn
        self.add_header_action("tasks", new_task_btn)

        self.tasks_tab.open_review_requested.connect(self._open_review)
        self.review_tab.back_requested.connect(self._close_review)
        self.review_tab.saved.connect(self._on_review_saved)

        # Setup per modul: banner muncul sampai pengguna menyelesaikan/lewat.
        from ui.pages.module_setup import ModuleSetupBanner

        self.setup_banner = ModuleSetupBanner("tu")
        self.setup_banner.setup_requested.connect(self.open_setup_dialog)
        self.setup_banner.skip_requested.connect(lambda _mid: self._on_setup_finished())
        self.insert_widget_above_tabs(self.setup_banner)
        # Banner disembunyikan saat tab Review aktif (fokus verifikasi data).
        self.tab_changed.connect(self._on_tab_changed_for_banner)
        self._on_tab_changed_for_banner(self.current_tab_key())

    def _on_tab_changed_for_banner(self, key: str) -> None:
        if getattr(self, "setup_banner", None) is None:
            return
        self.setup_banner.set_review_mode(str(key) == "review")

    def open_setup_dialog(self) -> None:
        """Buka wizard setup modul TU (master + skill); akun AI tetap global."""
        from ui.pages.module_setup import ModuleSetupDialog

        dialog = ModuleSetupDialog("tu", parent=self)
        dialog.finished_setup.connect(lambda _mid: self._on_setup_finished())
        dialog.exec()

    def _on_setup_finished(self) -> None:
        self.settings_tab.refresh() if hasattr(self.settings_tab, "refresh") else None
        if getattr(self, "setup_banner", None) is not None:
            self.setup_banner.refresh()

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def open_job_by_id(self, job_id: str) -> None:
        """Buka tab Review dengan job yang diminta."""
        self._review_dirty = True
        self.review_tab.load_job(job_id)
        self.set_tab_label("review", "Review")
        self.set_tab_visible("review", True)
        self.set_current_tab("review")

    # ------------------------------------------------------------------
    # API pembaruan (guardrail Velopack): dipanggil MainWindow
    # ------------------------------------------------------------------
    def is_busy(self) -> bool:
        """Ada job TU berjalan/antre."""
        statuses = {
            str(j.get("status") or "") for j in getattr(self.tasks_tab, "_jobs", [])
        }
        return bool(statuses & {"running", "queued"})

    def has_unsaved_review(self) -> bool:
        return self._review_dirty

    def save_current_review(self) -> None:
        if not self._review_dirty:
            return
        save = getattr(self.review_tab, "save", None)
        if callable(save):
            save()
        self._review_dirty = False

    def discard_current_review(self) -> None:
        self._review_dirty = False
        self._close_review()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _open_review(self, job_id: str, preview: bool) -> None:
        if not preview:
            self._review_dirty = True
        self.review_tab.load_job(job_id, preview=preview)
        self.set_tab_label("review", "Pratinjau" if preview else "Review")
        self.set_tab_visible("review", True)
        self.set_current_tab("review")

    def _close_review(self) -> None:
        self._review_dirty = False
        self.set_current_tab("tasks")
        self.set_tab_visible("review", False)

    def _open_new_job_dialog(self) -> None:
        dialog = NewJobDialog(parent=self, module="tu")
        if dialog.exec():
            self.tasks_tab.refresh()
            self.data_tab.refresh()

    def _on_review_saved(self, _job_id: str) -> None:
        self._review_dirty = False
        self.tasks_tab.refresh()
        self.data_tab.refresh()
