"""Halaman modul Sekretariat: shell workspace 4 tab (Tugas, Review, Data, Pengaturan)."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from PySide6.QtWidgets import QWidget

from ui.pages.sekre.data_tab import SekreDataTab
from ui.pages.sekre.review_tab import SekreReviewTab
from ui.pages.sekre.settings_tab import SekreSettingsTab
from ui.pages.sekre.tasks_tab import SekreTasksTab
from ui.widgets.module_shell import ModuleWorkspaceShell


class SekrePage(ModuleWorkspaceShell):
    """Modul Sekretariat: proses PDF async, review form KK/DIB, data lokal, pengaturan."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        on_back: Optional[Callable[[], None]] = None,
    ) -> None:
        self._on_back = on_back or (lambda: None)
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

        self.add_tab("tasks", "Tugas & Proses", self.tasks_tab)
        self.add_tab("review", "Review", self.review_tab)
        self.add_tab("data", "Data Tersimpan", self.data_tab)
        self.add_tab("settings", "Pengaturan", self.settings_tab)

        self.tasks_tab.result_ready.connect(self._on_process_result)
        self.data_tab.load_into_review_requested.connect(self.open_bundle)
        self.review_tab.bundle_saved.connect(self._on_review_saved)
        self.data_tab.refresh()
        self.settings_tab.refresh()

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def open_bundle(
        self,
        bundle: Dict[str, Any],
        pdf_path: str = "",
        flags: Optional[List[str]] = None,
    ) -> None:
        """Muat bundle ke tab Review (opsional PDF + flag) dan pindah ke sana."""
        self.review_tab.load_bundle(bundle, pdf_path=pdf_path, flags=flags)
        self.set_current_tab("review")

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _on_process_result(self, payload: Dict[str, Any]) -> None:
        result = payload.get("result") or {}
        self.open_bundle(
            payload.get("bundle") or {},
            pdf_path=str(payload.get("pdf_path") or ""),
            flags=list(result.get("review_flags") or []),
        )

    def _on_review_saved(self, _res: Dict[str, Any]) -> None:
        self.data_tab.refresh()
        self.settings_tab.refresh()
