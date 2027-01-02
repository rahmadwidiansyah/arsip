"""Halaman modul Sekretariat: shell workspace 4 tab (Review muncul saat aktif)."""

from __future__ import annotations

import logging
from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton, QWidget

from modules.sekre.service import service as sekre_service
from ui.pages.sekre.data_tab import SekreDataTab
from ui.pages.sekre.review_tab import SekreReviewTab
from ui.pages.sekre.settings_tab import SekreSettingsTab
from ui.pages.sekre.tasks_tab import SekreTasksTab
from ui.widgets.module_shell import ModuleWorkspaceShell

logger = logging.getLogger("ocr-arsip.ui.sekre")


class SekrePage(ModuleWorkspaceShell):
    """Modul Sekretariat: proses PDF async, review KK/DIB, data lokal, pengaturan."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        on_back: Optional[Callable[[], None]] = None,
    ) -> None:
        self._on_back = on_back or (lambda: None)
        self._review_dirty = False
        super().__init__(
            "Sekretariat",
            "Nomor agenda, DIB & ekspor TSV KK/DIB",
            self._on_back,
            parent,
        )

        self.tasks_tab = SekreTasksTab()
        self.review_tab = SekreReviewTab()
        self.data_tab = SekreDataTab()
        self.settings_tab = SekreSettingsTab()

        # Sesuai sampel: sidebar modul Sekre = Tugas, Review, Data, Pengaturan.
        self.add_tab("tasks", "Tugas", self.tasks_tab, icon="tasks")
        self.add_tab("review", "Review", self.review_tab, icon="review", visible=False)
        self.add_tab("data", "Data", self.data_tab, icon="database")
        self.add_tab("settings", "Pengaturan", self.settings_tab, icon="settings")
        self.set_tab_header("settings", "Pengaturan Sekretariat")

        # Tombol "＋ Tugas baru" di samping h1, hanya di tab Tugas (sesuai sampel).
        new_task_btn = QPushButton("＋ Tugas baru")
        new_task_btn.setProperty("role", "success")
        new_task_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        new_task_btn.clicked.connect(self.tasks_tab.open_new_job_dialog)
        self.new_task_btn = new_task_btn
        self.add_header_action("tasks", new_task_btn)

        self.tasks_tab.open_bundle_requested.connect(self._open_bundle_payload)
        self.tasks_tab.data_changed.connect(self._on_tasks_data_changed)
        self.tasks_tab.sync_bundle_requested.connect(self._sync_bundle_by_id)
        self.tasks_tab.jobs_created.connect(self._on_jobs_created)
        self.data_tab.load_into_review_requested.connect(self.open_bundle)
        self.data_tab.bundle_changed.connect(self._on_data_changed)

        # Setup per modul: banner muncul sampai pengguna menyelesaikan/lewat.
        from ui.pages.module_setup import ModuleSetupBanner

        self.setup_banner = ModuleSetupBanner("sekre")
        self.setup_banner.setup_requested.connect(self.open_setup_dialog)
        self.setup_banner.skip_requested.connect(lambda _mid: self._on_setup_finished())
        self.insert_widget_above_tabs(self.setup_banner)
        # Banner disembunyikan saat tab Review aktif (fokus verifikasi data).
        self.tab_changed.connect(self._on_tab_changed_for_banner)
        self._on_tab_changed_for_banner(self.current_tab_key())
        self.review_tab.bundle_saved.connect(self._on_review_saved)
        self.review_tab.back_requested.connect(lambda: self.set_current_tab("tasks"))
        self.data_tab.refresh()
        self.settings_tab.refresh()

    def _on_tab_changed_for_banner(self, key: str) -> None:
        if getattr(self, "setup_banner", None) is None:
            return
        self.setup_banner.set_review_mode(str(key) == "review")

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def open_setup_dialog(self) -> None:
        """Buka wizard setup modul Sekretariat (pengaturan dasar)."""
        from ui.pages.module_setup import ModuleSetupDialog

        dialog = ModuleSetupDialog("sekre", parent=self)
        dialog.finished_setup.connect(lambda _mid: self._on_setup_finished())
        dialog.exec()

    def _on_setup_finished(self) -> None:
        self.settings_tab.refresh()
        if getattr(self, "setup_banner", None) is not None:
            self.setup_banner.refresh()

    def open_bundle(
        self,
        bundle: Dict[str, Any],
        pdf_path: str = "",
        flags: Optional[List[str]] = None,
    ) -> None:
        """Muat bundle ke tab Review (opsional PDF + flag) dan pindah ke sana."""
        self._review_dirty = True
        self.review_tab.load_bundle(bundle, pdf_path=pdf_path, flags=flags)
        self.set_tab_visible("review", True)
        self.set_current_tab("review")

    # ------------------------------------------------------------------
    # API pembaruan (guardrail Velopack): dipanggil MainWindow
    # ------------------------------------------------------------------
    def is_busy(self) -> bool:
        return bool(
            self.tasks_tab.is_busy()
            or getattr(self.tasks_tab, "has_active_jobs", lambda: False)()
        )

    def has_unsaved_review(self) -> bool:
        return self._review_dirty

    def save_current_review(self) -> None:
        if not self._review_dirty:
            return
        self.review_tab.save_and_sync()
        self._review_dirty = False

    def discard_current_review(self) -> None:
        self._review_dirty = False
        self.set_current_tab("tasks")
        self.set_tab_visible("review", False)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _open_bundle_payload(self, payload: Dict[str, Any]) -> None:
        self.open_bundle(
            payload.get("bundle") or {},
            pdf_path=str(payload.get("pdf_path") or ""),
            flags=list(payload.get("flags") or []),
        )

    def _on_review_saved(self, res: Dict[str, Any]) -> None:
        self._review_dirty = False
        agenda = (res or {}).get("agenda_number")
        if agenda is not None:
            self.tasks_tab.mark_agenda_saved(agenda)
        bid = (res or {}).get("bundle_id")
        if bid is not None:
            try:
                sekre_service.complete_job_for_bundle(int(bid))
            except Exception:  # noqa: BLE001
                logger.warning(
                    "Gagal menandai job selesai untuk bundle %s", bid, exc_info=True
                )
            self.tasks_tab.sync_finished()
        self.tasks_tab.refresh()
        self.data_tab.refresh()
        self.settings_tab.refresh()

    def _sync_bundle_by_id(self, bundle_id: int) -> None:
        """Sinkronkan bundle spesifik ke Sheets (dipicu tombol 'Kirim' di tab Tugas)."""
        try:
            bundle = sekre_service.get_bundle(bundle_id)
        except Exception:  # noqa: BLE001
            return
        self.review_tab.save_bundle_and_sync(bundle)

    def _on_jobs_created(self, _jobs: Any = None) -> None:
        self.tasks_tab.refresh()
        self.data_tab.refresh()
        self.settings_tab.refresh()

    def _on_data_changed(self) -> None:
        self.tasks_tab.refresh()
        self.settings_tab.refresh()

    def _on_tasks_data_changed(self) -> None:
        self.data_tab.refresh()
        self.settings_tab.refresh()
