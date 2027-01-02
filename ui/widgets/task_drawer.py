"""Slide-over drawer detail tugas yang dipakai bersama oleh tab Tugas TU & Sekre."""

from __future__ import annotations

import datetime as _dt
from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.engine import stages as stage_map
from ui.theme import active_palette, log_level_color, score_tone

DRAWER_MAX_WIDTH = 420
DRAWER_MIN_WIDTH = 320


def repolish(widget: QWidget) -> None:
    """Paksa Qt memakai ulang QSS setelah properti dinamis berubah."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def fmt_time(value: Any) -> str:
    try:
        ts = float(value)
        if ts <= 0:
            return "-"
        return _dt.datetime.fromtimestamp(ts).strftime("%d/%m %H:%M")
    except Exception:
        return "-"


def dot_color(tone: str) -> str:
    pal = active_palette()
    return {
        "accent": pal["accent"],
        "warn": pal["amber"],
        "success": pal["success"],
        "danger": pal["danger"],
        "neutral": pal["muted"],
        "muted": pal["subtle"],
    }.get(tone, pal["muted"])


def status_tone(status: str) -> str:
    return {
        "queued": "neutral",
        "running": "accent",
        "review": "warn",
        "completed": "success",
        "failed": "danger",
        "cancelled": "muted",
    }.get(status, "neutral")


class DrawerBackdrop(QWidget):
    """Lapisan gelap di belakang drawer; klik untuk menutup."""

    clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class TaskDetailDrawer(QFrame):
    """Panel detail tugas: status, tahap pipeline, skor, log peristiwa, aksi."""

    def __init__(self, host: QWidget, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent if parent is not None else host)
        self._host = host
        self._open = False
        self._anim: Optional[QPropertyAnimation] = None
        # Diisi pemilik tab: (status, job) -> dict tombol yang relevan.
        self.action_plan: Callable[[str], Dict[str, Any]] = lambda _status: {}
        self.setObjectName("taskDrawer")
        self._build_ui()
        self.hide()

    # ------------------------------------------------------------------
    # Konstruksi
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(8)
        title_box = QVBoxLayout()
        title_box.setSpacing(4)
        heading = QLabel("Detail Tugas")
        heading.setProperty("sectionTitle", True)
        self.status_pill = QLabel("-")
        self.status_pill.setObjectName("statusPill")
        self.status_pill.setProperty("tone", "neutral")
        pill_row = QHBoxLayout()
        pill_row.setSpacing(8)
        pill_row.addWidget(heading)
        pill_row.addWidget(self.status_pill)
        pill_row.addStretch(1)
        title_box.addLayout(pill_row)

        self.detail_label = QLabel("Pilih tugas untuk melihat detail.")
        self.detail_label.setProperty("bodyText", True)
        self.detail_label.setWordWrap(True)
        title_box.addWidget(self.detail_label)
        head.addLayout(title_box, 1)

        self.close_btn = QPushButton("×")
        self.close_btn.setProperty("role", "ghost")
        self.close_btn.setFixedSize(32, 32)
        self.close_btn.setStyleSheet("font-size: 16px; padding: 0;")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setToolTip("Tutup detail (Esc)")
        self.close_btn.clicked.connect(self.close)
        head.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(head)

        # Strip tahap pipeline.
        stage_row = QHBoxLayout()
        stage_row.setSpacing(4)
        self.stage_badges: List[QLabel] = []
        for idx, (_key, text) in enumerate(stage_map.STAGE_STEPS):
            badge = QLabel(text)
            badge.setProperty("stageStep", True)
            badge.setProperty("state", "pending")
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.stage_badges.append(badge)
            stage_row.addWidget(badge, 1)
            if idx < len(stage_map.STAGE_STEPS) - 1:
                arrow = QLabel("→")
                arrow.setProperty("helper", True)
                stage_row.addWidget(arrow)
        layout.addLayout(stage_row)

        # Banner error.
        self.error_banner = QFrame()
        self.error_banner.setObjectName("errorBanner")
        err_layout = QVBoxLayout(self.error_banner)
        err_layout.setContentsMargins(12, 8, 12, 8)
        err_layout.setSpacing(4)
        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        err_layout.addWidget(self.error_label)
        self.error_banner.setVisible(False)
        layout.addWidget(self.error_banner)

        # Editor label.
        self.label_host = QWidget()
        self.label_layout = QHBoxLayout(self.label_host)
        self.label_layout.setContentsMargins(0, 0, 0, 0)
        self.label_layout.setSpacing(8)
        lab = QLabel("Label")
        lab.setProperty("fieldLabel", True)
        self.label_layout.addWidget(lab)
        layout.addWidget(self.label_host)

        self.stage_label = QLabel("Tahap: -")
        self.stage_label.setProperty("helper", True)
        self.queue_label = QLabel("")
        self.queue_label.setProperty("helper", True)
        self.queue_label.setVisible(False)
        self.score_label = QLabel("Skor AI: -")
        self.score_label.setProperty("helper", True)
        self.score_label.setWordWrap(True)
        self.routing_label = QLabel("Routing: -")
        self.routing_label.setProperty("helper", True)
        self.routing_label.setWordWrap(True)
        layout.addWidget(self.stage_label)
        layout.addWidget(self.queue_label)
        layout.addWidget(self.score_label)
        layout.addWidget(self.routing_label)

        log_head = QHBoxLayout()
        log_head.setSpacing(8)
        log_title = QLabel("Log peristiwa")
        log_title.setProperty("fieldLabel", True)
        self.copy_log_btn = QPushButton("Salin log")
        self.copy_log_btn.setProperty("role", "secondary")
        self.copy_log_btn.setFixedHeight(28)
        log_head.addWidget(log_title)
        log_head.addStretch(1)
        log_head.addWidget(self.copy_log_btn)
        layout.addLayout(log_head)

        self.events_box = QPlainTextEdit()
        self.events_box.setReadOnly(True)
        self.events_box.setProperty("mono", True)
        self.events_box.setPlaceholderText("Log peristiwa tugas tampil di sini")
        layout.addWidget(self.events_box, 1)

        self.action_row = QHBoxLayout()
        self.action_row.setSpacing(8)
        layout.addLayout(self.action_row)

        QShortcut(QKeySequence("Escape"), self, activated=self.close)

    # ------------------------------------------------------------------
    # Buka/tutup + posisi
    # ------------------------------------------------------------------
    def is_open(self) -> bool:
        return self._open

    def open(self, animate: bool = True) -> None:
        if self._open:
            self.position(animate=False)
            return
        self._open = True
        self.position(animate=animate and self._host.isVisible())

    def close(self) -> None:
        if not self._open:
            return
        self._open = False
        if self._anim is not None:
            self._anim.stop()
        self.hide()

    def position(self, animate: bool = False) -> None:
        if not self._open:
            return
        w = self._host.width()
        h = self._host.height()
        if w <= 0 or h <= 0:
            return
        width = min(DRAWER_MAX_WIDTH, max(DRAWER_MIN_WIDTH, int(w * 0.52)))
        target_x = max(0, w - width)
        self.setFixedSize(width, h)
        if animate:
            if self._anim is not None:
                self._anim.stop()
            anim = QPropertyAnimation(self, b"pos", self)
            anim.setDuration(140)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.setStartValue(QPoint(w, 0))
            anim.setEndValue(QPoint(target_x, 0))
            self._anim = anim
            self.show()
            self.raise_()
            anim.start()
        else:
            self.move(target_x, 0)
            self.show()
            self.raise_()

    # ------------------------------------------------------------------
    # Pengisian data
    # ------------------------------------------------------------------
    def set_actions(self, buttons: List[QPushButton]) -> None:
        """Ganti isi baris aksi; ``buttons`` urut kiri→kanan, terakhir = utama."""
        while self.action_row.count():
            item = self.action_row.takeAt(0)
            widget = item.widget()
            if widget is not None and widget is not self:
                widget.setParent(self._host)
                widget.hide()
        for button in buttons:
            button.setVisible(True)
            self.action_row.addWidget(button)

    def set_events(self, lines: List[tuple[str, str, str]]) -> None:
        self.events_box.clear()
        for text, level, _status in lines:
            color = log_level_color(level)
            self.events_box.appendHtml(
                f"<span style='color:{color}; white-space:pre-wrap'>{_escape(text)}</span>"
            )

    def fill(
        self,
        *,
        title: str,
        status: str,
        status_text: str,
        stage_text: str,
        progress: int,
        error: str = "",
        score_parts: Optional[List[str]] = None,
        confidence: Any = None,
        routing_text: str = "",
        queue_position: Optional[tuple[int, int]] = None,
        events: Optional[List[tuple[str, str, str]]] = None,
        stage_states: Optional[List[str]] = None,
    ) -> None:
        self.detail_label.setText(title)

        tone = status_tone(status)
        self.status_pill.setText(f"●  {status_text}")
        self.status_pill.setProperty("tone", tone)
        repolish(self.status_pill)

        self.stage_label.setText(f"Tahap: {stage_text} ({progress}%)")
        if queue_position is not None:
            pos, total = queue_position
            self.queue_label.setText(f"Posisi antrean: {pos} dari {total}")
            self.queue_label.setVisible(True)
        else:
            self.queue_label.setText("")
            self.queue_label.setVisible(False)

        self._update_stage_strip(stage_states or [])

        self.error_banner.setVisible(bool(error))
        self.error_label.setText(f"Kesalahan: {error}" if error else "")

        self.score_label.setText(
            "  •  ".join(score_parts) if score_parts else "Skor AI: -"
        )
        score_tone_value = score_tone(confidence)
        if score_tone_value == "danger":
            score_tone_value = "warn"
        self.score_label.setProperty("tone", score_tone_value)
        repolish(self.score_label)

        self.routing_label.setText(routing_text or "Routing: -")
        if events is not None:
            self.set_events(events)

    def _update_stage_strip(self, states: List[str]) -> None:
        for badge, state in zip(self.stage_badges, states):
            badge.setProperty("state", state)
            badge.setProperty("tone", stage_map.stage_tone(state))
            badge.setToolTip(
                f"{badge.text()}: {stage_map.STAGE_STATE_LABEL.get(state, state)}"
            )
            repolish(badge)


def _escape(text: str) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
