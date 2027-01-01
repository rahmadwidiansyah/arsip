"""Tab Tugas modul TU: filter chip, tabel penuh, highlight status, dan drawer detail."""

from __future__ import annotations

import datetime as _dt
from html import escape
from typing import Any, Dict, List, Optional

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.engine import stages as stage_map
from core.engine.stages import stage_label as _stage_text
from modules.tu import service as tu_service
from ui.theme import ROW_HEIGHT, active_palette, log_level_color, score_band_label, score_tone
from ui.widgets.flow_layout import FlowLayout
from ui.widgets.row_hover import install_table_row_hover

_MSG_YES = QMessageBox.StandardButton.Yes
_DRAWER_MAX_WIDTH = 420

STATUS_LABELS = {
    "queued": "Antre",
    "running": "Diproses",
    "review": "Perlu review",
    "completed": "Selesai",
    "failed": "Gagal",
    "cancelled": "Dibatalkan",
}

_STATUS_TONES = {
    "queued": "neutral",
    "running": "accent",
    "review": "warn",
    "completed": "success",
    "failed": "danger",
    "cancelled": "muted",
}

_FILTER_CHOICES = (
    ("Semua", "neutral"),
    ("Diproses", "accent"),
    ("Perlu review", "warn"),
    ("Selesai", "success"),
    ("Gagal", "danger"),
    ("Antre", "neutral"),
    ("Dibatalkan", "neutral"),
)

# Langkah strip pipeline: dari pemetaan terpusat (sumber tunggal).
_PIPELINE_STEPS = tuple(stage_map.STAGE_STEPS)

# Label tahap & indeks langkah: sumber tunggal core.engine.stages.


def _status_text(status: str) -> str:
    key = str(status or "").strip().lower()
    return STATUS_LABELS.get(key, status or "-")


def _status_tone(status: str) -> str:
    return _STATUS_TONES.get(status, "neutral")


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def _fmt_time(value: Any) -> str:
    try:
        ts = float(value)
        if ts <= 0:
            return "-"
        return _dt.datetime.fromtimestamp(ts).strftime("%d/%m %H:%M")
    except Exception:
        return "-"


def _dot_color(tone: str) -> str:
    pal = active_palette()
    return {
        "accent": pal["accent"],
        "warn": pal["amber"],
        "success": pal["success"],
        "danger": pal["danger"],
        "neutral": pal["muted"],
        "muted": pal["subtle"],
    }.get(tone, pal["muted"])


class _DrawerBackdrop(QWidget):
    clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class TuTasksTab(QWidget):
    """Daftar job TU lebar penuh dengan highlight status dan slide-over detail drawer."""

    open_review_requested = Signal(str, bool)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._jobs: List[Dict[str, Any]] = []
        self._selected_id: str = ""
        self._drawer_open = False
        self._syncing_filter = False
        self._drawer_anim: Optional[QPropertyAnimation] = None
        self._filter_chips: Dict[str, QPushButton] = {}
        self._build_ui()
        self.refresh()

        # Polling hanya saat tab terlihat (dihentikan saat disembunyikan).
        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()

    # ------------------------------------------------------------------
    # Konstruksi
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        filters = FlowLayout(margin=0, hspacing=8, vspacing=8)
        self.filter_edit = QLineEdit()
        self.filter_edit.setPlaceholderText("Cari tugas")
        self.filter_edit.setMinimumWidth(180)
        self.filter_edit.setMaximumWidth(320)
        self.filter_edit.textChanged.connect(self.apply_filters)
        filters.addWidget(self.filter_edit)

        self._chip_group = QButtonGroup(self)
        self._chip_group.setExclusive(True)
        for label, tone in _FILTER_CHOICES:
            chip = QPushButton(label)
            chip.setCheckable(True)
            chip.setProperty("chip", True)
            chip.setProperty("tone", tone)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            if label == "Semua":
                chip.setChecked(True)
            chip.clicked.connect(lambda _checked=False, name=label: self._on_chip_clicked(name))
            self._chip_group.addButton(chip)
            self._filter_chips[label] = chip
            filters.addWidget(chip)

        # Tetap sediakan status_filter (sinkron dua arah) untuk kompatibilitas pemanggil/test.
        self.status_filter = QComboBox()
        self.status_filter.addItems([label for label, _tone in _FILTER_CHOICES])
        self.status_filter.currentTextChanged.connect(self._on_status_combo_changed)
        self.status_filter.setVisible(False)
        filters.addWidget(self.status_filter)

        filters_host = QWidget()
        filters_host.setLayout(filters)
        layout.addWidget(filters_host)

        queue_row = QHBoxLayout()
        queue_row.setSpacing(8)
        self.queue_label = QLabel("Tidak ada antrean aktif")
        self.queue_label.setProperty("helper", True)
        self.queue_label.setWordWrap(True)
        queue_row.addWidget(self.queue_label, 1)
        layout.addLayout(queue_row)

        layout.addWidget(self._build_table_card(), 1)
        layout.addWidget(self._build_cleanup_panel())

        # Backdrop + slide-over drawer overlay
        self.drawer_backdrop = _DrawerBackdrop(self)
        self.drawer_backdrop.setObjectName("taskBackdrop")
        self.drawer_backdrop.hide()
        self.drawer_backdrop.clicked.connect(self.close_drawer)

        self.detail_drawer = self._build_detail_drawer()
        self.detail_drawer.setParent(self)
        self.detail_drawer.hide()

        esc_shortcut = QShortcut(QKeySequence("Escape"), self)
        esc_shortcut.activated.connect(self.close_drawer)

    def _build_table_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("card", True)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self.jobs_table = QTableWidget(0, 6)
        self.jobs_table.setHorizontalHeaderLabels(
            ["Nama", "Status", "Tahap", "Progres", "Diperbarui", "Aksi"]
        )
        self.jobs_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.jobs_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.jobs_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.jobs_table.verticalHeader().setVisible(False)
        self.jobs_table.setAlternatingRowColors(True)
        self.jobs_table.setShowGrid(False)
        self.jobs_table.setWordWrap(False)
        self.jobs_table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.jobs_table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        self.jobs_table.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        header = self.jobs_table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setMinimumSectionSize(68)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col, width in ((1, 132), (2, 116), (3, 124), (4, 108), (5, 118)):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
            self.jobs_table.setColumnWidth(col, width)

        install_table_row_hover(self.jobs_table)
        self.jobs_table.itemSelectionChanged.connect(self._on_row_selected)
        self.jobs_table.cellClicked.connect(self._on_cell_clicked)
        layout.addWidget(self.jobs_table)
        return card

    def _build_detail_drawer(self) -> QFrame:
        drawer = QFrame()
        drawer.setObjectName("taskDrawer")
        layout = QVBoxLayout(drawer)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        # Header
        head = QHBoxLayout()
        head.setSpacing(8)
        title_box = QVBoxLayout()
        title_box.setSpacing(4)
        heading = QLabel("Detail Tugas")
        heading.setProperty("sectionTitle", True)
        self.drawer_status_pill = QLabel("-")
        self.drawer_status_pill.setObjectName("statusPill")
        self.drawer_status_pill.setProperty("tone", "neutral")
        pill_row = QHBoxLayout()
        pill_row.setSpacing(8)
        pill_row.addWidget(heading)
        pill_row.addWidget(self.drawer_status_pill)
        pill_row.addStretch(1)
        title_box.addLayout(pill_row)

        self.detail_label = QLabel("Pilih tugas untuk melihat detail.")
        self.detail_label.setProperty("bodyText", True)
        self.detail_label.setWordWrap(True)
        title_box.addWidget(self.detail_label)
        head.addLayout(title_box, 1)

        self.drawer_close_btn = QPushButton("×")
        self.drawer_close_btn.setProperty("role", "ghost")
        self.drawer_close_btn.setFixedSize(32, 32)
        self.drawer_close_btn.setStyleSheet("font-size: 16px; padding: 0;")
        self.drawer_close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.drawer_close_btn.setToolTip("Tutup detail (Esc)")
        self.drawer_close_btn.clicked.connect(self.close_drawer)
        head.addWidget(self.drawer_close_btn, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(head)

        # Strip 4 tahap pipeline
        stage_row = QHBoxLayout()
        stage_row.setSpacing(4)
        self._stage_badges: List[QLabel] = []
        for idx, (_key, text) in enumerate(_PIPELINE_STEPS):
            badge = QLabel(text)
            badge.setProperty("stageStep", True)
            badge.setProperty("state", "pending")
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._stage_badges.append(badge)
            stage_row.addWidget(badge, 1)
            if idx < len(_PIPELINE_STEPS) - 1:
                arrow = QLabel("→")
                arrow.setProperty("helper", True)
                stage_row.addWidget(arrow)
        layout.addLayout(stage_row)

        # Banner error untuk status failed
        self.error_banner = QFrame()
        self.error_banner.setObjectName("errorBanner")
        err_layout = QVBoxLayout(self.error_banner)
        err_layout.setContentsMargins(12, 8, 12, 8)
        err_layout.setSpacing(4)
        self.error_banner_label = QLabel("")
        self.error_banner_label.setWordWrap(True)
        err_layout.addWidget(self.error_banner_label)
        self.error_banner.setVisible(False)
        layout.addWidget(self.error_banner)

        # Label editor
        label_row = QHBoxLayout()
        label_row.setSpacing(8)
        lab = QLabel("Label")
        lab.setProperty("fieldLabel", True)
        self.label_edit = QLineEdit()
        self.label_edit.setPlaceholderText("Label bebas untuk tugas ini")
        save_label_btn = QPushButton("Simpan Label")
        save_label_btn.setProperty("role", "secondary")
        save_label_btn.clicked.connect(self.save_label)
        label_row.addWidget(lab)
        label_row.addWidget(self.label_edit, 1)
        label_row.addWidget(save_label_btn)
        layout.addLayout(label_row)

        self.stage_label = QLabel("Tahap: -")
        self.stage_label.setProperty("helper", True)
        self.queue_position_label = QLabel("")
        self.queue_position_label.setProperty("helper", True)
        self.queue_position_label.setVisible(False)
        self.score_label = QLabel("Skor AI: -")
        self.score_label.setProperty("helper", True)
        self.score_label.setWordWrap(True)
        self.routing_label = QLabel("Routing: -")
        self.routing_label.setProperty("helper", True)
        self.routing_label.setWordWrap(True)
        layout.addWidget(self.stage_label)
        layout.addWidget(self.queue_position_label)
        layout.addWidget(self.score_label)
        layout.addWidget(self.routing_label)

        log_head = QHBoxLayout()
        log_head.setSpacing(8)
        log_title = QLabel("Log peristiwa")
        log_title.setProperty("fieldLabel", True)
        self.copy_log_btn = QPushButton("Salin log")
        self.copy_log_btn.setProperty("role", "ghost")
        self.copy_log_btn.setFixedHeight(28)
        self.copy_log_btn.clicked.connect(self.copy_events_log)
        log_head.addWidget(log_title)
        log_head.addStretch(1)
        log_head.addWidget(self.copy_log_btn)
        layout.addLayout(log_head)

        self.events_box = QPlainTextEdit()
        self.events_box.setReadOnly(True)
        self.events_box.setProperty("mono", True)
        self.events_box.setPlaceholderText("Log peristiwa tugas tampil di sini")
        layout.addWidget(self.events_box, 1)

        # Satu baris aksi: "Hapus" terpisah di kiri, aksi utama paling kanan.
        self.action_row = QHBoxLayout()
        self.action_row.setSpacing(8)
        self.delete_btn = QPushButton("Hapus")
        self.delete_btn.setProperty("role", "danger")
        self.delete_btn.clicked.connect(self.delete_selected)
        self.cancel_btn = QPushButton("Batalkan")
        self.cancel_btn.setProperty("role", "secondary")
        self.cancel_btn.clicked.connect(self.cancel_selected)
        self.review_btn = QPushButton("Tinjau")
        self.review_btn.setProperty("role", "primary")
        self.review_btn.clicked.connect(lambda: self.request_review(preview=False))
        self.save_direct_btn = QPushButton("Simpan Langsung")
        self.save_direct_btn.setProperty("role", "secondary")
        self.save_direct_btn.clicked.connect(self.save_direct)
        self.preview_btn = QPushButton("Pratinjau")
        self.preview_btn.setProperty("role", "secondary")
        self.preview_btn.clicked.connect(lambda: self.request_review(preview=True))
        self.retry_btn = QPushButton("Ulangi")
        self.retry_btn.setProperty("role", "secondary")
        self.retry_btn.clicked.connect(self.retry_selected)

        self._action_buttons = {
            "cancel": self.cancel_btn,
            "review": self.review_btn,
            "save_direct": self.save_direct_btn,
            "preview": self.preview_btn,
            "retry": self.retry_btn,
        }
        self.action_row.addWidget(self.delete_btn)
        self.action_row.addStretch(1)
        layout.addLayout(self.action_row)
        self._apply_action_row("queued")
        return drawer

    def _build_cleanup_panel(self) -> QFrame:
        panel = QFrame()
        panel.setProperty("card", True)
        row = QHBoxLayout(panel)
        row.setContentsMargins(16, 8, 16, 8)
        row.setSpacing(12)
        self.cleanup_check = QCheckBox("Hapus juga berkas cache PDF")
        self.cleanup_btn = QPushButton("Bersihkan tugas selesai")
        self.cleanup_btn.setProperty("role", "secondary")
        self.cleanup_btn.clicked.connect(self.run_cleanup)
        self.cleanup_result = QLabel("")
        self.cleanup_result.setProperty("helper", True)
        row.addWidget(self.cleanup_check)
        row.addWidget(self.cleanup_btn)
        row.addWidget(self.cleanup_result, 1)
        return panel

    # ------------------------------------------------------------------
    # Cell widget helpers
    # ------------------------------------------------------------------
    def _make_name_cell(self, name: str, status: str, error: str) -> QWidget:
        box = QWidget()
        box.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(8, 4, 8, 4)
        lay.setSpacing(4)

        name_lbl = QLabel(name)
        name_lbl.setProperty("bodyText", True)
        name_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        name_lbl.setToolTip(name)
        lay.addWidget(name_lbl)

        if status == "failed" and error:
            err_lbl = QLabel(" ".join(str(error).split())[:96])
            err_lbl.setProperty("tone", "danger")
            err_lbl.setProperty("errorText", True)
            err_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            err_lbl.setToolTip(str(error))
            lay.addWidget(err_lbl)
        return box

    def _make_status_cell(self, status: str, status_text: str) -> QWidget:
        tone = _status_tone(status)
        box = QWidget()
        box.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        lay = QHBoxLayout(box)
        lay.setContentsMargins(8, 0, 4, 0)
        lay.setSpacing(0)

        pill = QLabel(f"●  {status_text}")
        pill.setObjectName("statusPill")
        pill.setProperty("tone", tone)
        pill.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        lay.addWidget(pill, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        lay.addStretch(1)
        return box

    def _make_progress_cell(self, progress: int, status: str) -> QWidget:
        tone = _status_tone(status)
        box = QWidget()
        box.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        lay = QHBoxLayout(box)
        lay.setContentsMargins(8, 0, 8, 0)
        lay.setSpacing(8)

        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(max(0, min(100, int(progress))))
        bar.setTextVisible(False)
        bar.setFixedHeight(6)
        bar.setProperty("tone", tone if tone != "muted" else "neutral")
        bar.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        pct = QLabel(f"{int(progress)}%")
        pct.setProperty("mono", True)
        pct.setProperty("helper", True)
        pct.setFixedWidth(36)
        pct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        pct.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        lay.addWidget(bar, 1)
        lay.addWidget(pct)
        return box

    def _make_action_cell(self, job: Dict[str, Any]) -> QWidget:
        job_id = str(job.get("id") or "")
        status = str(job.get("status") or "").strip().lower()
        box = QWidget()
        lay = QHBoxLayout(box)
        lay.setContentsMargins(4, 4, 8, 4)
        lay.setSpacing(4)

        btn_text, role, handler = self._quick_action_spec(job_id, status)
        btn = QPushButton(btn_text)
        btn.setProperty("role", role)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFixedHeight(28)
        btn.setProperty("tableAction", True)
        btn.clicked.connect(lambda _checked=False, fn=handler: fn())
        lay.addWidget(btn)
        return box

    def _quick_action_spec(self, job_id: str, status: str):
        if status == "review":
            return (
                "Tinjau",
                "warnSoft",
                lambda: self._emit_review_for_id(job_id, preview=False),
            )
        if status == "completed":
            return (
                "Pratinjau",
                "successSoft",
                lambda: self._emit_review_for_id(job_id, preview=True),
            )
        if status == "failed":
            return ("Ulangi", "dangerSoft", lambda: self._retry_id(job_id))
        if status in {"running", "queued"}:
            return ("Batalkan", "dangerSoft" if status == "running" else "secondary", lambda: self._cancel_id(job_id))
        if status == "cancelled":
            return ("Ulangi", "accentSoft", lambda: self._retry_id(job_id))
        return ("Detail", "secondary", lambda: self._open_job_id(job_id))

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def refresh(self) -> None:
        try:
            jobs = tu_service.list_jobs(limit=100, include_events=True) or []
        except Exception as exc:  # noqa: BLE001
            self.detail_label.setText(f"Gagal memuat tugas: {exc}")
            return
        self._jobs = jobs
        self._update_chip_counts()
        self._update_queue_summary()
        self.apply_filters()
        if self._selected_id:
            job = self._find_job(self._selected_id)
            if job is None:
                self._selected_id = ""
                self.close_drawer()
                return
            selected_row = -1
            for row in range(self.jobs_table.rowCount()):
                item = self.jobs_table.item(row, 0)
                if item is not None and str(item.data(Qt.ItemDataRole.UserRole) or "") == self._selected_id:
                    selected_row = row
                    break
            if selected_row >= 0:
                self.jobs_table.blockSignals(True)
                try:
                    self.jobs_table.selectRow(selected_row)
                finally:
                    self.jobs_table.blockSignals(False)
            self._load_detail(job)

    def _queued_jobs(self) -> List[Dict[str, Any]]:
        queued = [j for j in self._jobs if str(j.get("status") or "") == "queued"]
        return sorted(
            queued,
            key=lambda j: (float(j.get("created_at") or 0.0), str(j.get("id") or "")),
        )

    def _queue_position(self, job_id: str) -> Optional[tuple[int, int]]:
        queued = self._queued_jobs()
        for index, job in enumerate(queued, start=1):
            if str(job.get("id") or "") == str(job_id or ""):
                return index, len(queued)
        return None

    def _update_queue_summary(self) -> None:
        queued = self._queued_jobs()
        running = [j for j in self._jobs if str(j.get("status") or "") == "running"]
        if queued:
            next_name = str(queued[0].get("label") or queued[0].get("name") or queued[0].get("id") or "-")
            parts = [f"Antrean: {len(queued)} menunggu"]
            if running:
                parts.append(f"{len(running)} diproses")
            parts.append(f"berikutnya {next_name}")
            self.queue_label.setText("  •  ".join(parts))
        elif running:
            self.queue_label.setText(f"Antrean kosong  •  {len(running)} tugas sedang diproses")
        else:
            self.queue_label.setText("Tidak ada antrean aktif")

    def _update_chip_counts(self) -> None:
        counts: Dict[str, int] = {label: 0 for label, _tone in _FILTER_CHOICES}
        counts["Semua"] = len(self._jobs)
        for job in self._jobs:
            status_text = _status_text(str(job.get("status") or ""))
            if status_text in counts:
                counts[status_text] += 1
        for label, chip in self._filter_chips.items():
            chip.setText(f"{label} {counts.get(label, 0)}")

    def _on_chip_clicked(self, label: str) -> None:
        if self._syncing_filter:
            return
        self._syncing_filter = True
        try:
            self.status_filter.setCurrentText(label)
        finally:
            self._syncing_filter = False
        self.apply_filters()

    def _on_status_combo_changed(self, label: str) -> None:
        if self._syncing_filter:
            return
        self._syncing_filter = True
        try:
            chip = self._filter_chips.get(label)
            if chip is not None:
                chip.setChecked(True)
        finally:
            self._syncing_filter = False
        self.apply_filters()

    def apply_filters(self) -> None:
        needle = self.filter_edit.text().strip().lower()
        status_choice = self.status_filter.currentText()

        self.jobs_table.blockSignals(True)
        try:
            self.jobs_table.setRowCount(0)
            for job in self._jobs:
                name = str(job.get("label") or job.get("name") or "") or str(job.get("id", "-"))
                file_id = str(job.get("file_id") or "")
                if needle and needle not in name.lower() and needle not in file_id.lower():
                    continue
                status = str(job.get("status") or "").strip().lower()
                status_text = _status_text(status)
                if status_choice != "Semua" and status_text != status_choice:
                    continue

                row = self.jobs_table.rowCount()
                self.jobs_table.insertRow(row)
                error = str(job.get("error") or "").strip()
                self.jobs_table.setRowHeight(row, ROW_HEIGHT + 2 if status == "failed" and error else ROW_HEIGHT)

                # Simpan teks/UserRole di item agar pencarian/test tetap kompatibel.
                id_item = QTableWidgetItem("")
                id_item.setData(Qt.ItemDataRole.UserRole, str(job.get("id") or ""))
                self.jobs_table.setItem(row, 0, id_item)
                self.jobs_table.setCellWidget(row, 0, self._make_name_cell(name, status, error))

                self.jobs_table.setItem(row, 1, QTableWidgetItem(""))
                self.jobs_table.setCellWidget(row, 1, self._make_status_cell(status, status_text))

                stage_item = QTableWidgetItem(_stage_text(job.get("stage")))
                self.jobs_table.setItem(row, 2, stage_item)

                progress = int(job.get("progress") or 0)
                self.jobs_table.setItem(row, 3, QTableWidgetItem(""))
                self.jobs_table.setCellWidget(row, 3, self._make_progress_cell(progress, status))

                self.jobs_table.setItem(row, 4, QTableWidgetItem(_fmt_time(job.get("updated_at"))))

                self.jobs_table.setItem(row, 5, QTableWidgetItem(""))
                self.jobs_table.setCellWidget(row, 5, self._make_action_cell(job))
        finally:
            self.jobs_table.blockSignals(False)

    def is_drawer_open(self) -> bool:
        return self._drawer_open

    def open_drawer(self) -> None:
        if self._drawer_open:
            self._position_drawer(animate=False)
            return
        self._drawer_open = True
        self.drawer_backdrop.setGeometry(self.rect())
        self.drawer_backdrop.show()
        self.drawer_backdrop.raise_()
        self.detail_drawer.show()
        self.detail_drawer.raise_()
        self._position_drawer(animate=self.isVisible() and self.width() > 0)

    def close_drawer(self) -> None:
        if not self._drawer_open:
            return
        self._drawer_open = False
        if self._drawer_anim is not None:
            self._drawer_anim.stop()
        self.detail_drawer.hide()
        self.drawer_backdrop.hide()

    def _position_drawer(self, animate: bool = False) -> None:
        if not self._drawer_open:
            return
        w = self.width()
        h = self.height()
        if w <= 0 or h <= 0:
            return
        self.drawer_backdrop.setGeometry(self.rect())
        drawer_w = min(_DRAWER_MAX_WIDTH, max(320, int(w * 0.52)))
        target_x = max(0, w - drawer_w)
        self.detail_drawer.setFixedSize(drawer_w, h)
        if animate:
            if self._drawer_anim is not None:
                self._drawer_anim.stop()
            anim = QPropertyAnimation(self.detail_drawer, b"pos", self)
            anim.setDuration(140)
            anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            anim.setStartValue(QPoint(w, 0))
            anim.setEndValue(QPoint(target_x, 0))
            self._drawer_anim = anim
            anim.start()
        else:
            self.detail_drawer.move(target_x, 0)

    def request_review(self, preview: bool = False) -> None:
        job = self._current_job()
        if job is None:
            QMessageBox.information(self, "Tata Usaha", "Pilih tugas terlebih dahulu.")
            return
        self.open_review_requested.emit(str(job.get("id") or ""), bool(preview))

    # ------------------------------------------------------------------
    # Aksi
    # ------------------------------------------------------------------
    def _emit_review_for_id(self, job_id: str, preview: bool) -> None:
        if not job_id:
            return
        self.open_review_requested.emit(job_id, bool(preview))

    def _open_job_id(self, job_id: str) -> None:
        job = self._find_job(job_id)
        if job is None:
            return
        self._selected_id = job_id
        self._load_detail(job)
        self.open_drawer()

    def _cancel_id(self, job_id: str) -> None:
        if not job_id:
            return
        try:
            tu_service.cancel_job(job_id)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal membatalkan", str(exc))
        self.refresh()

    def _retry_id(self, job_id: str) -> None:
        if not job_id:
            return
        try:
            tu_service.retry_job(job_id)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal mengulang", str(exc))
        self.refresh()

    def save_label(self) -> None:
        job = self._current_job()
        if job is None:
            return
        job_id = str(job.get("id") or "")
        label = self.label_edit.text().strip()
        try:
            tu_service.update_label(job_id, label)
            self._show_detail_info(f"Label disimpan: {label}")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal menyimpan label", str(exc))

    def cancel_selected(self) -> None:
        job = self._current_job()
        if job is None:
            return
        self._cancel_id(str(job.get("id") or ""))

    def retry_selected(self) -> None:
        job = self._current_job()
        if job is None:
            return
        self._retry_id(str(job.get("id") or ""))

    def delete_selected(self) -> None:
        job = self._current_job()
        if job is None:
            return
        if (
            QMessageBox.question(self, "Hapus tugas", "Hapus tugas ini dari daftar?")
            != _MSG_YES
        ):
            return
        try:
            tu_service.delete_job(str(job.get("id") or ""))
            if self._selected_id == job.get("id"):
                self._selected_id = ""
                self.close_drawer()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal menghapus", str(exc))
        self.refresh()

    def save_direct(self) -> None:
        job = self._current_job()
        if job is None:
            return
        job_id = str(job.get("id") or "")
        try:
            result = tu_service.save_job_result(job_id)
            self._show_detail_info(
                f"Hasil disimpan langsung: berkas {result.get('no_berkas', '')} "
                f"({result.get('item_count', 0)} item)."
            )
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Gagal menyimpan langsung", str(exc))
        self.refresh()

    def run_cleanup(self) -> None:
        try:
            result = tu_service.cleanup_jobs(
                statuses=["completed"],
                remove_cache=self.cleanup_check.isChecked(),
            )
            self.cleanup_result.setText(
                f"{result.get('deleted_jobs', 0)} tugas dihapus, "
                f"{len(result.get('deleted_files') or [])} berkas cache dibersihkan."
            )
        except Exception as exc:  # noqa: BLE001
            self.cleanup_result.setText(f"Gagal membersihkan: {exc}")
        self.refresh()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _find_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        for job in self._jobs:
            if str(job.get("id") or "") == job_id:
                return job
        return None

    def _current_job(self) -> Optional[Dict[str, Any]]:
        row = self.jobs_table.currentRow()
        if row >= 0:
            item = self.jobs_table.item(row, 0)
            if item is not None:
                job = self._find_job(str(item.data(Qt.ItemDataRole.UserRole) or ""))
                if job is not None:
                    return job
        if self._selected_id:
            return self._find_job(self._selected_id)
        return None

    def _on_row_selected(self) -> None:
        job = self._current_job()
        if job is None:
            return
        self._selected_id = str(job.get("id") or "")
        self._load_detail(job)
        self.open_drawer()

    def _on_cell_clicked(self, row: int, col: int) -> None:
        if col == 5 or row < 0:
            return
        item = self.jobs_table.item(row, 0)
        if item is None:
            return
        self._open_job_id(str(item.data(Qt.ItemDataRole.UserRole) or ""))

    def _update_stage_strip(self, status: str, stage: str) -> None:
        """Warnai strip tahap dari state semantik: selesai/berjalan/gagal."""
        states = stage_map.stage_states(status, stage)
        for badge, state in zip(self._stage_badges, states):
            badge.setProperty("state", state)
            badge.setProperty("tone", stage_map.stage_tone(state))
            badge.setToolTip(
                f"{badge.text()}: {stage_map.STAGE_STATE_LABEL.get(state, state)}"
            )
            _repolish(badge)

    # Aksi relevan per status. Urutan tuple = urutan tampil kiri→kanan, jadi
    # tombol utama (aksi utama) selalu paling kanan.
    _ACTION_PLAN: Dict[str, tuple[tuple[str, ...], str]] = {
        "queued": (("cancel",), "cancel"),
        "running": (("cancel",), "cancel"),
        "review": (("retry", "save_direct", "review"), "review"),
        "completed": (("retry", "preview"), "preview"),
        "failed": (("retry",), "retry"),
        "cancelled": (("retry",), "retry"),
    }

    # Role token untuk tombol utama tiap status.
    _PRIMARY_ROLE: Dict[str, str] = {
        "queued": "dangerSoft",
        "running": "dangerSoft",
        "review": "warnSolid",
        "completed": "successSolid",
        "failed": "dangerSolid",
        "cancelled": "warnSolid",
    }

    def _apply_action_row(self, status: str) -> None:
        """Satu baris aksi: hanya yang relevan, Hapus terpisah di kiri."""
        plan, primary = self._ACTION_PLAN.get(status, ((), ""))
        while self.action_row.count():
            item = self.action_row.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
        self.action_row.addWidget(self.delete_btn)
        self.delete_btn.setVisible(True)
        self.action_row.addStretch(1)
        for key in plan:
            button = self._action_buttons[key]
            button.setProperty("role", "secondary")
            button.setVisible(True)
            self.action_row.addWidget(button)
        for button in self._action_buttons.values():
            _repolish(button)
        main_button = self._action_buttons.get(primary)
        if main_button is not None:
            main_button.setProperty("role", self._PRIMARY_ROLE.get(status, "primary"))
            _repolish(main_button)

    def _load_detail(self, job: Dict[str, Any]) -> None:
        name = str(job.get("label") or job.get("name") or "-")
        status = str(job.get("status") or "").strip().lower()
        tone = _status_tone(status)
        status_text = _status_text(status)

        self.detail_label.setText(name)
        self.drawer_status_pill.setText(f"●  {status_text}")
        self.drawer_status_pill.setProperty("tone", tone)
        _repolish(self.drawer_status_pill)

        if not self.label_edit.hasFocus():
            self.label_edit.setText(str(job.get("label") or ""))

        stage = str(job.get("stage") or "-")
        progress = int(job.get("progress") or 0)
        self.stage_label.setText(f"Tahap: {_stage_text(stage)} ({progress}%)")
        queue_position = self._queue_position(str(job.get("id") or ""))
        if queue_position is not None:
            pos, total = queue_position
            self.queue_position_label.setText(f"Posisi antrean: {pos} dari {total}")
            self.queue_position_label.setVisible(True)
        else:
            self.queue_position_label.setVisible(False)
            self.queue_position_label.setText("")
        self._update_stage_strip(status, stage)
        self._apply_action_row(status)

        error_text = str(job.get("error") or "").strip()
        self.error_banner.setVisible(bool(error_text))
        self.error_banner_label.setText(f"Kesalahan: {error_text}" if error_text else "")

        result = job.get("result") or {}
        ocr_meta = job.get("ocr_meta") or {}
        confidence = result.get("confidence_score") if isinstance(result, dict) else None
        ocr_quality = ocr_meta.get("ocr_quality_score") if isinstance(ocr_meta, dict) else None
        score_parts: List[str] = []
        if confidence is not None:
            try:
                score_parts.append(f"Skor AI {float(confidence):.0%} ({score_band_label(confidence).lower()})")
            except (TypeError, ValueError):
                pass
        if ocr_quality is not None:
            try:
                score_parts.append(f"Kualitas OCR {float(ocr_quality):.0%}")
            except (TypeError, ValueError):
                pass
        if isinstance(ocr_meta, dict) and ocr_meta.get("total_pages") is not None:
            score_parts.append(f"{ocr_meta.get('total_pages')} hal")
        if isinstance(ocr_meta, dict) and ocr_meta.get("scan_pages") is not None:
            score_parts.append(f"{ocr_meta.get('scan_pages')} pindaian")
        self.score_label.setText("  •  ".join(score_parts) if score_parts else "Skor AI: -")
        confidence_tone = score_tone(confidence)
        if confidence_tone == "danger":
            confidence_tone = "warn"
        self.score_label.setProperty("tone", confidence_tone)
        _repolish(self.score_label)

        routing = job.get("routing") or {}
        if routing.get("status") == "success":
            self.routing_label.setText(
                f"Routing AI: {routing.get('selected_account')} / {routing.get('selected_model')}"
            )
        else:
            self.routing_label.setText("Routing: -")

        events = job.get("events")
        if events is None and job.get("id"):
            try:
                full = tu_service.get_job(str(job.get("id") or ""))
                events = (full or {}).get("events") or []
            except Exception:  # noqa: BLE001
                events = []
        events = sorted(
            events or [],
            key=lambda e: (float(e.get("created_at") or 0.0), int(e.get("id") or 0)),
        )
        lines: List[tuple[str, str, str]] = []
        for event in events:
            time_txt = _fmt_time(event.get("created_at"))
            stage_txt = _stage_text(event.get("stage"))
            event_status = str(event.get("status") or "-")
            status_txt = _status_text(event_status)
            detail_txt = str(event.get("detail") or "")
            level = stage_map.log_level(
                event_status,
                has_error=bool(str(event.get("error") or "").strip()),
            )
            prefix = f"[{time_txt}]" if time_txt != "-" else ""
            body = detail_txt if stage_txt == status_txt else f"{stage_txt} {detail_txt}"
            text = f"{prefix} [{stage_map.log_level_label(level)}] {body}".strip()
            lines.append((text, level, status_txt))
        self._render_event_log(lines)

    def _render_event_log(self, lines: List[tuple[str, str, str]]) -> None:
        """Tampilkan log dengan warna token per tingkat (info/peringatan/gagal)."""
        self.events_box.clear()
        for text, level, _status_txt in lines:
            color = log_level_color(level)
            self.events_box.appendHtml(
                "<span style='color:%s; white-space:pre-wrap'>%s</span>"
                % (color, escape(text, quote=False))
            )

    def copy_events_log(self) -> None:
        text = self.events_box.toPlainText()
        if not text:
            return
        QGuiApplication.clipboard().setText(text)
        self._show_detail_info("Log peristiwa disalin ke clipboard.")

    def _show_detail_info(self, message: str) -> None:
        self.detail_label.setText(message)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._position_drawer(animate=False)

    def showEvent(self, event) -> None:  # noqa: N802
        if hasattr(self, "_timer"):
            self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802
        if hasattr(self, "_timer"):
            self._timer.stop()
        super().hideEvent(event)
