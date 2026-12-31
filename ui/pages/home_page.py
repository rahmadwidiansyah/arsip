"""Halaman Beranda: 3 kartu modul + ringkasan 5 tugas terakhir."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from modules import list_modules
from ui.icons import make_icon
from ui.theme import active_palette

_STATUS_LABELS = {
    "queued": "Antre",
    "running": "Diproses",
    "review": "Perlu review",
    "completed": "Selesai",
    "failed": "Gagal",
    "cancelled": "Dibatalkan",
}


_MODULE_ICONS = {
    "tu": "database",
    "sekre": "review",
    "humas": "tasks",
}


class _ModuleCard(QFrame):
    def __init__(
        self,
        module_id: str,
        title: str,
        description: str,
        status_text: str,
        count_text: str,
        on_click,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.module_id = module_id
        self.setProperty("card", True)
        self.setProperty("clickable", True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(132)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        name = QLabel(title)
        name.setProperty("cardTitle", True)
        badge = QLabel(status_text)
        badge.setObjectName("statusPill")
        tone = "success" if "siap" in status_text.lower() else ("neutral" if "persiapan" in status_text.lower() else "accent")
        badge.setProperty("tone", tone)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        head.addWidget(name, 1)
        head.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(head)

        pal = active_palette()
        icon_name = _MODULE_ICONS.get(module_id, "tasks")
        icon_label = QLabel()
        icon_label.setPixmap(make_icon(icon_name, pal["accent"], 28).pixmap(28, 28))
        icon_label.setFixedSize(36, 36)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(icon_label)
        layout.addStretch(1)

        self.count_label = QLabel(count_text)
        self.count_label.setProperty("cardMeta", True)
        if module_id == "humas":
            self.count_label.setProperty("tone", "muted")
        layout.addWidget(self.count_label)

        self._on_click = on_click
        self.clicked = None

    def set_count_text(self, text: str) -> None:
        self.count_label.setText(text)
        if self.module_id == "tu":
            tone = "warn" if "perlu review" in text.lower() else "muted"
            self.count_label.setProperty("tone", tone)
        elif self.module_id == "humas":
            self.count_label.setProperty("tone", "muted")
        else:
            self.count_label.setProperty("tone", "accent")
        style = self.count_label.style()
        if style is not None:
            style.unpolish(self.count_label)
            style.polish(self.count_label)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._on_click is not None:
            self._on_click(self.module_id)
        super().mousePressEvent(event)

    def click(self) -> None:
        """Klik programatik untuk pengujian/headless."""
        if self._on_click is not None:
            self._on_click(self.module_id)


class HomePage(QWidget):
    """Beranda aplikasi: kartu modul dan daftar 5 tugas terakhir."""

    open_module_requested = Signal(str)
    open_job_requested = Signal(str)
    open_bundle_requested = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.module_cards: Dict[str, _ModuleCard] = {}
        self._recent_jobs: List[Dict[str, Any]] = []
        self._build_ui()

    # ------------------------------------------------------------------
    # Konstruksi
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(16)
        for module in list_modules():
            count_text = self._module_count_text(module.id)
            card = _ModuleCard(
                module.id,
                module.name,
                module.description,
                module.status_label,
                count_text,
                on_click=self._on_card_clicked,
                parent=self,
            )
            card.set_count_text(count_text)
            self.module_cards[module.id] = card
            cards_row.addWidget(card, 1)
        layout.addLayout(cards_row)

        layout.addWidget(self._build_recent_card(), 1)

    def _build_recent_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("card", True)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("5 Tugas Terakhir")
        title.setProperty("sectionTitle", True)
        self.recent_hint = QLabel("")
        self.recent_hint.setProperty("helper", True)
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.recent_hint)
        layout.addLayout(header)

        self.recent_list = QVBoxLayout()
        self.recent_list.setSpacing(4)
        layout.addLayout(self.recent_list)
        layout.addStretch(1)
        return card

    # ------------------------------------------------------------------
    # Ringkasan data
    # ------------------------------------------------------------------
    def _module_count_text(self, module_id: str) -> str:
        """Teks hitungan ringkas per modul (aman saat data belum tersedia)."""
        try:
            if module_id == "tu":
                jobs = self._tu_pending_review_count()
                return f"{jobs} perlu review" if jobs else "Tidak ada tugas menunggu review"
            if module_id == "sekre":
                total = self._sekre_saved_count()
                return f"{total} tersimpan"
        except Exception:
            pass
        return "Segera hadir" if module_id == "humas" else ""

    def _tu_pending_review_count(self) -> int:
        from modules.tu import service as tu_service

        jobs = tu_service.list_jobs(limit=100) or []
        return sum(1 for job in jobs if job.get("status") == "review")

    def _sekre_saved_count(self) -> int:
        from modules.sekre import service as sekre_service

        return len(sekre_service.list_bundles(limit=500) or [])

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def refresh_summary(self) -> None:
        """Perbarui hitungan kartu modul dan daftar 5 tugas terakhir."""
        for module_id, card in self.module_cards.items():
            card.set_count_text(self._module_count_text(module_id))
        self._refresh_recent_jobs()

    def _refresh_recent_jobs(self) -> None:
        while self.recent_list.count():
            item = self.recent_list.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        entries: List[Dict[str, Any]] = []
        try:
            from modules.tu import service as tu_service

            for job in (tu_service.list_jobs(limit=5) or [])[:5]:
                raw_status = str(job.get("status") or "").strip().lower()
                entries.append(
                    {
                        "kind": "job",
                        "module": "tu",
                        "id": str(job.get("id") or ""),
                        "title": str(job.get("label") or job.get("name") or job.get("id", "-")),
                        "status": raw_status,
                        "created_at": float(job.get("created_at") or 0.0),
                    }
                )
        except Exception:
            pass
        try:
            from modules.sekre import service as sekre_service

            for bundle in (sekre_service.list_bundles(limit=5) or [])[:5]:
                state = str(bundle.get("state") or "completed").lower()
                raw_status = "review" if state == "review" else "completed"
                if str(bundle.get("sync_status") or "") == "failed":
                    raw_status = "failed"
                title = str(
                    bundle.get("source_name")
                    or f"Agenda {bundle.get('agenda_number', '-')} — {bundle.get('hal') or 'Sekre'}"
                )
                entries.append(
                    {
                        "kind": "bundle",
                        "module": "sekre",
                        "id": bundle.get("id"),
                        "title": title,
                        "status": raw_status,
                        "created_at": float(bundle.get("created_at") or 0.0),
                    }
                )
        except Exception:
            pass
        entries.sort(key=lambda item: item.get("created_at") or 0.0, reverse=True)
        entries = entries[:5]

        if not entries:
            self.recent_hint.setText("Belum ada tugas")
            empty = QLabel("Belum ada tugas. Buka modul Tata Usaha untuk menambahkan tugas baru")
            empty.setProperty("helper", True)
            self.recent_list.addWidget(empty)
            return

        self.recent_hint.setText(f"{len(entries)} terbaru")
        for entry in entries:
            raw_status = str(entry.get("status") or "").strip().lower()
            status_text = _STATUS_LABELS.get(raw_status, raw_status or "-")
            module_prefix = "TU" if entry.get("module") == "tu" else "Sekre"
            label = f"[{module_prefix}] {entry.get('title') or '-'}"

            row_btn = QPushButton()
            row_btn.setProperty("cardRow", True)
            row_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            row_btn.setMinimumHeight(40)
            row_btn.setText("")

            row_layout = QHBoxLayout(row_btn)
            row_layout.setContentsMargins(12, 8, 12, 8)
            row_layout.setSpacing(12)

            name_label = QLabel(label)
            name_label.setProperty("bodyText", True)
            name_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            name_label.setToolTip(label)
            row_layout.addWidget(name_label, 1)

            status_badge = QLabel(status_text)
            status_badge.setObjectName("statusPill")
            status_badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            tone = (
                "success"
                if raw_status == "completed"
                else ("warn" if raw_status == "review" else ("neutral" if raw_status in {"queued", "cancelled"} else "accent"))
            )
            status_badge.setProperty("tone", tone)
            row_layout.addWidget(status_badge, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            if entry.get("kind") == "bundle":
                def _emit(_checked=False, bid=entry.get("id")) -> None:
                    if bid is not None:
                        self.open_bundle_requested.emit(int(bid))
            else:
                def _emit(_checked=False, jid=entry.get("id")) -> None:
                    self.open_job_requested.emit(str(jid or ""))

            row_btn.clicked.connect(_emit)
            self.recent_list.addWidget(row_btn)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _on_card_clicked(self, module_id: str) -> None:
        self.open_module_requested.emit(module_id)
