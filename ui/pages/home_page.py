"""Halaman Beranda: kartu ringkasan modul + riwayat tugas semua modul.

Sesuai referensi/sampel-ui.html:
- Kartu ringkasan per modul (klik = buka modul).
- Riwayat tugas gabungan (TU/Sekre/Humas) dalam QTableView + model + delegate:
  baris dikelompokkan per hari, chip status, tombol aksi.
- Filter tab pil (Semua / Perlu review / Gagal) + kotak cari dokumen.
- Keadaan kosong dan gagal memiliki tampilan sendiri dengan tombol aksi.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import unquote, urlsplit

from PySide6.QtCore import (
    QAbstractTableModel,
    QEvent,
    QObject,
    QModelIndex,
    QRect,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStyle,
    QStyleOptionButton,
    QTableView,
    QVBoxLayout,
    QWidget,
    QStyledItemDelegate,
)

from modules import get_module, list_modules
from ui.icons import make_icon
from core.engine import stages as stage_map
from ui.widgets.row_hover import RowHoverController
from ui.theme import active_palette

_ROLE_SUBTITLE = Qt.ItemDataRole.UserRole + 1
_ROLE_KIND = Qt.ItemDataRole.UserRole + 2
_ROLE_STATUS = Qt.ItemDataRole.UserRole + 3
_KIND_JOB = "job"
_KIND_GROUP = "group"

# status -> (label chip, tone). Label dari core.engine.stages (satu sumber
# dengan tab Tugas TU/Sekre); tone memetakan ke token warna (lihat theme.py).
_STATUS_TONE: Dict[str, str] = {
    "queued": "info",
    "running": "info",
    "review": "warn",
    "completed": "ok",
    "failed": "bad",
    "cancelled": "neutral",
}
_STATUS_META: Dict[str, tuple[str, str]] = {
    key: (stage_map.STATUS_LABELS[key], tone) for key, tone in _STATUS_TONE.items()
}

_MONTHS_ID = [
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "Mei",
    "Jun",
    "Jul",
    "Agu",
    "Sep",
    "Okt",
    "Nov",
    "Des",
]

_DEFAULT_LIMIT = 10
_MAX_LIMIT = 50

# Tombol aksi baris riwayat (sesuai sampel: ✎ review, ↻ ulangi, ✕ hapus).
_ACTION_BTN = 32
_ACTION_GAP = 4
_ACTION_SPECS: tuple[tuple[str, str, str], ...] = (
    ("review", "edit", "action_green"),
    ("retry", "rotate_cw", "action_teal"),
    ("delete", "close", "action_red"),
)
_ACTION_TOTAL_W = (
    len(_ACTION_SPECS) * _ACTION_BTN + (len(_ACTION_SPECS) - 1) * _ACTION_GAP
)
_ROW_H_GROUP = 32
_ROW_H_JOB = 52


def _action_button_rects(rect: QRect) -> List[tuple[str, QRect]]:
    """Lokasi 3 tombol aksi di dalam sel kolom Aksi (selaras dengan _paint_action)."""
    x0 = rect.center().x() - _ACTION_TOTAL_W // 2
    y = rect.center().y() - _ACTION_BTN // 2
    return [
        (
            action,
            QRect(x0 + i * (_ACTION_BTN + _ACTION_GAP), y, _ACTION_BTN, _ACTION_BTN),
        )
        for i, (action, _icon, _color) in enumerate(_ACTION_SPECS)
    ]


def _time_label(timestamp: float) -> str:
    if not timestamp:
        return "-"
    dt = datetime.fromtimestamp(float(timestamp))
    return f"{dt.hour:02d}.{dt.minute:02d}"


def _day_label(timestamp: float) -> str:
    if not timestamp:
        return "Tanpa tanggal"
    dt = datetime.fromtimestamp(float(timestamp))
    today = datetime.now().date()
    if dt.date() == today:
        return "Hari ini"
    if dt.date() == today - timedelta(days=1):
        return "Kemarin"
    return f"{dt.day} {_MONTHS_ID[dt.month - 1]} {dt.year}"


def _job_title(job: Dict[str, Any]) -> str:
    """Judul dari perihal (label); bila kosong pakai nama file asli. Tanpa ID internal."""
    label = str(job.get("label") or "").strip()
    if label:
        return label
    name = str(job.get("name") or "").strip()
    if name.startswith(("http://", "https://")):
        base = Path(unquote(urlsplit(name).path)).name
        if base and "." in base:
            return base
        return "Tanpa judul"
    if name:
        return Path(name).name or "Tanpa judul"
    url = str(job.get("drive_url") or "").strip()
    if url:
        base = Path(unquote(urlsplit(url).path)).name
        if base and "." in base:
            return base
    return "Tanpa judul"


def _job_subtitle(job: Dict[str, Any]) -> str:
    no_berkas = str(job.get("no_berkas_override") or "").strip()
    if no_berkas:
        return f"Agenda {no_berkas}"
    detail = str(job.get("stage_detail") or "").strip()
    if detail:
        return detail[:80]
    # Tanpa detail: tampilkan tahap berjalan dengan label pipeline bersama.
    if str(job.get("status") or "") in {"queued", "running"}:
        return stage_map.progress_text(job)
    return ""


def _status_label(job: Dict[str, Any]) -> str:
    status = str(job.get("status") or "")
    label, _tone = _STATUS_META.get(status, (status or "-", "neutral"))
    if status == "running":
        progress = int(job.get("progress") or 0)
        if 0 < progress < 100:
            return f"Diproses {progress}%"
    return label


class HistoryModel(QAbstractTableModel):
    """Model riwayat tugas: baris tugas + baris pembatas hari (group)."""

    COLUMNS = ("Dokumen", "Modul", "Waktu", "Status", "Aksi")

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._rows: List[Dict[str, Any]] = []

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def set_entries(self, entries: List[Dict[str, Any]]) -> None:
        self.beginResetModel()
        rows: List[Dict[str, Any]] = []
        last_day: Optional[str] = None
        for entry in entries:
            day = str(entry.get("day") or _day_label(entry.get("created_at") or 0.0))
            if day != last_day:
                rows.append({"kind": _KIND_GROUP, "label": day})
                last_day = day
            rows.append({"kind": _KIND_JOB, "entry": entry})
        self._rows = rows
        self.endResetModel()

    def entries_in_view(self) -> List[Dict[str, Any]]:
        return [row["entry"] for row in self._rows if row["kind"] == _KIND_JOB]

    # ------------------------------------------------------------------
    # QAbstractTableModel
    # ------------------------------------------------------------------
    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.COLUMNS)

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if (
            orientation == Qt.Orientation.Horizontal
            and role == Qt.ItemDataRole.DisplayRole
        ):
            return self.COLUMNS[section] if section < len(self.COLUMNS) else ""
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or index.row() >= len(self._rows):
            return None
        row = self._rows[index.row()]
        col = index.column()
        if role == _ROLE_KIND:
            return row["kind"]
        if row["kind"] == _KIND_GROUP:
            if col == 0 and role == Qt.ItemDataRole.DisplayRole:
                return row["label"]
            return None
        entry: Dict[str, Any] = row["entry"]
        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return str(entry.get("title") or "Tanpa judul")
            if col == 1:
                return str(entry.get("module_label") or "-")
            if col == 2:
                return _time_label(entry.get("created_at") or 0.0)
            if col == 3:
                return str(entry.get("status_label") or "-")
            return ""
        if role == _ROLE_SUBTITLE:
            return str(entry.get("subtitle") or "")
        if role == _ROLE_STATUS:
            return str(entry.get("status") or "")
        if role == Qt.ItemDataRole.ToolTipRole:
            return f"{entry.get('title')}\n{entry.get('subtitle')}".strip()
        return None

    def flags(self, index: QModelIndex) -> Qt.ItemFlag:
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        row = self._rows[index.row()]
        if row["kind"] == _KIND_GROUP:
            return Qt.ItemFlag.NoItemFlags
        return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable


class HistoryDelegate(QStyledItemDelegate):
    """Delegate baris riwayat: dua baris teks (elide, tidak menumpuk), chip status, tombol aksi."""

    def __init__(
        self, on_action, view: QTableView, parent: Optional[QWidget] = None
    ) -> None:
        super().__init__(parent)
        self._on_action = on_action
        self._view = view
        self._hover_row = -1

    def set_hover_row(self, row: int) -> None:
        if row == self._hover_row:
            return
        self._hover_row = row
        self._view.viewport().update()

    # ------------------------------------------------------------------
    # Ukur
    # ------------------------------------------------------------------
    def sizeHint(self, option: QStyleOptionButton, index: QModelIndex) -> QSize:
        kind = index.model().data(index, _ROLE_KIND) if index.isValid() else _KIND_GROUP
        h = _ROW_H_GROUP if kind == _KIND_GROUP else _ROW_H_JOB
        return QSize(0, h)

    # ------------------------------------------------------------------
    # Gambar
    # ------------------------------------------------------------------
    def paint(
        self, painter: Any, option: QStyleOptionButton, index: QModelIndex
    ) -> None:
        model = index.model()
        kind = model.data(index, _ROLE_KIND) if index.isValid() else _KIND_GROUP
        pal = active_palette()
        painter.save()
        if kind == _KIND_GROUP:
            self._paint_group(painter, option, index, pal)
        else:
            self._paint_job(painter, option, index, model, pal)
        painter.restore()

    def _paint_group(
        self,
        painter: Any,
        option: QStyleOptionButton,
        index: QModelIndex,
        pal: Dict[str, str],
    ) -> None:
        label = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        font = option.font
        font.setBold(True)
        font.setPixelSize(12)
        painter.setFont(font)
        painter.setPen(QColor(pal["muted"]))
        painter.drawText(
            option.rect.adjusted(16, 0, -16, 0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )

    def _paint_job(
        self,
        painter: Any,
        option: QStyleOptionButton,
        index: QModelIndex,
        model: Any,
        pal: Dict[str, str],
    ) -> None:
        col = index.column()
        rect = option.rect
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, QColor(pal["accent_soft"]))
        elif index.row() == self._hover_row:
            painter.fillRect(rect, QColor(pal["row_hover"]))
        title = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        subtitle = str(model.data(index, _ROLE_SUBTITLE) or "")
        ink, muted = QColor(pal["ink"]), QColor(pal["muted"])

        if col == 0:
            f_title = QFont(option.font)
            f_title.setBold(True)
            f_title.setPixelSize(13)
            f_sub = QFont(option.font)
            f_sub.setPixelSize(12)
            if subtitle:
                fm_t = QFontMetrics(f_title)
                fm_s = QFontMetrics(f_sub)
                title_w = rect.width() - 32
                sub_w = rect.width() - 32
                elided_title = fm_t.elidedText(
                    title, Qt.TextElideMode.ElideRight, title_w
                )
                elided_sub = fm_s.elidedText(
                    subtitle, Qt.TextElideMode.ElideRight, sub_w
                )
                painter.setFont(f_title)
                painter.setPen(ink)
                painter.drawText(
                    rect.adjusted(16, 0, -16, -24),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    elided_title,
                )
                painter.setFont(f_sub)
                painter.setPen(muted)
                painter.drawText(
                    rect.adjusted(16, 24, -16, -4),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    elided_sub,
                )
            else:
                fm_t = QFontMetrics(f_title)
                elided_title = fm_t.elidedText(
                    title, Qt.TextElideMode.ElideRight, rect.width() - 32
                )
                painter.setFont(f_title)
                painter.setPen(ink)
                painter.drawText(
                    rect.adjusted(16, 0, -16, 0),
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                    elided_title,
                )
        elif col == 1:
            f_mod = QFont(option.font)
            f_mod.setPixelSize(12)
            fm_m = QFontMetrics(f_mod)
            elided = fm_m.elidedText(
                title, Qt.TextElideMode.ElideRight, rect.width() - 24
            )
            painter.setFont(f_mod)
            painter.setPen(muted)
            painter.drawText(
                rect.adjusted(12, 0, -12, 0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                elided,
            )
        elif col == 2:
            painter.setFont(option.font)
            painter.setPen(ink)
            painter.drawText(
                rect.adjusted(12, 0, -12, 0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                title,
            )
        elif col == 3:
            self._paint_status_chip(painter, option, rect, title, index, pal)
        else:
            self._paint_action(painter, rect, pal)

    def _paint_status_chip(
        self,
        painter: Any,
        option: QStyleOptionButton,
        rect,
        label: str,
        index: QModelIndex,
        pal: Dict[str, str],
    ) -> None:
        status_value = index.model().data(index, _ROLE_STATUS)
        status = str(status_value or "")
        tone = _STATUS_META.get(status, ("", "neutral"))[1]
        tones = {
            "ok": (pal["success_soft"], pal["success_text"]),
            "warn": (pal["warn_bg"], pal["warn_text"]),
            "bad": (pal["danger_soft"], pal["danger"]),
            "info": (pal["accent_soft"], pal["accent_soft_text"]),
            "neutral": (pal["card_alt"], pal["muted"]),
        }
        bg, fg = tones.get(tone, tones["neutral"])
        font = QFont(option.font)
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        fm = QFontMetrics(font)
        # Chip tidak boleh melampaui lebar kolom (elide bila perlu).
        max_w = max(rect.width() - 24, 40)
        elided = fm.elidedText(label, Qt.TextElideMode.ElideRight, max_w - 20)
        chip_w = min(fm.horizontalAdvance(elided) + 20, max_w)
        chip_h = 24
        chip_x = rect.left() + 12
        chip_y = rect.center().y() - chip_h // 2
        chip = QRect(chip_x, chip_y, chip_w, chip_h)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(bg))
        painter.drawRoundedRect(chip, 12, 12)
        painter.setPen(QColor(fg))
        painter.drawText(chip, Qt.AlignmentFlag.AlignCenter, elided)

    def _paint_action(self, painter: Any, rect, pal: Dict[str, str]) -> None:
        icon_color = pal["action_icon"]
        for i, (_action, icon_name, color_key) in enumerate(_ACTION_SPECS):
            box = _action_button_rects(rect)[i][1]
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(pal[color_key]))
            painter.drawRoundedRect(box, 8, 8)
            icon = make_icon(icon_name, icon_color, 16)
            pixmap = icon.pixmap(16, 16)
            if not pixmap.isNull():
                painter.drawPixmap(box.center().x() - 8, box.center().y() - 8, pixmap)


class _ActionEventFilter(QObject):
    """Filter event viewport QTableView: klik 3 tombol di kolom Aksi.

    Tekan-dan-lepas di atas satu tombol memanggil on_action(row, action):
    "review" (buka job), "retry" (ulang), "delete" (hapus).
    """

    def __init__(
        self, view: QTableView, on_action, parent: Optional[QWidget] = None
    ) -> None:
        super().__init__(parent)
        self._view = view
        self._on_action = on_action
        self._pressed: Optional[tuple[int, str]] = None

    def eventFilter(self, obj: Any, event: Any) -> bool:  # noqa: ARG001
        etype = event.type()
        if etype in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
            if event.button() == Qt.MouseButton.LeftButton:
                pos = event.position().toPoint()
                index = self._view.indexAt(pos)
                action = self._hit_action(index, pos)
                if etype == QEvent.Type.MouseButtonPress:
                    self._pressed = (
                        (index.row(), action) if (index.isValid() and action) else None
                    )
                    return bool(action)
                if self._pressed:
                    row, pressed_action = self._pressed
                    self._pressed = None
                    if pressed_action and index.isValid() and index.row() == row:
                        self._on_action(row, pressed_action)
                        return True
        return False

    def _hit_action(self, index: QModelIndex, pos: Any) -> Optional[str]:
        if not index.isValid() or index.column() != 4:
            return None
        if index.model().data(index, _ROLE_KIND) != _KIND_JOB:
            return None
        rect = self._view.visualRect(index)
        for action, box in _action_button_rects(rect):
            if box.contains(pos):
                return action
        return None

    # ------------------------------------------------------------------
    # Editor
    # ------------------------------------------------------------------
    def createEditor(self, parent, option, index) -> QWidget:  # noqa: ARG002
        return None  # baris riwayat tidak dapat diedit


class _ModuleCard(QFrame):
    """Kartu ringkasan modul: nama modul + nilai (klik = buka modul)."""

    clicked = Signal()

    def __init__(
        self, module_id: str, module_name: str, parent: Optional[QWidget] = None
    ) -> None:
        super().__init__(parent)
        self.module_id = module_id
        self.setProperty("moduleCard", True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"Buka modul {module_name}")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.name_label = QLabel(module_name)
        self.name_label.setProperty("cardName", True)
        self.name_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.name_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.NoTextInteraction
        )
        self.value_label = QLabel("–")
        self.value_label.setProperty("cardValue", True)
        self.value_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.value_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.NoTextInteraction
        )
        layout.addWidget(self.name_label)
        layout.addWidget(self.value_label)

    # ------------------------------------------------------------------
    # API
    # ------------------------------------------------------------------
    def set_value(self, value: str) -> None:
        self.value_label.setText(value)

    def value(self) -> str:
        return self.value_label.text()

    def click(self) -> None:
        """Untuk test: sama dengan klik mouse."""
        self.clicked.emit()

    # ------------------------------------------------------------------
    # Input
    # ------------------------------------------------------------------
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(event)


class HomePage(QWidget):
    """Beranda aplikasi: ringkasan modul dan riwayat tugas semua modul."""

    open_module_requested = Signal(str)
    open_job_requested = Signal(str)
    open_bundle_requested = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.module_cards: Dict[str, _ModuleCard] = {}
        self._entries: List[Dict[str, Any]] = []
        self._filter = "all"
        self._query = ""
        self._show_all = False
        self._loading = False
        self._error = ""
        self._build_ui()

    # ------------------------------------------------------------------
    # Konstruksi
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        # Kartu ringkasan modul (grid 3 kolom, sama rata).
        cards_row = QHBoxLayout()
        cards_row.setSpacing(12)
        for module in list_modules():
            card = _ModuleCard(module.id, module.name, parent=self)
            card.clicked.connect(
                lambda _c=False, mid=module.id: self.open_module_requested.emit(mid)
            )
            self.module_cards[module.id] = card
            cards_row.addWidget(card, 1)
        layout.addLayout(cards_row)

        # Baris judul bagian + filter tab + kotak cari.
        header = QHBoxLayout()
        header.setSpacing(12)
        title = QLabel("Riwayat tugas")
        title.setProperty("sectionTitle", True)
        header.addWidget(title, 0, Qt.AlignmentFlag.AlignVCenter)

        # Filter tab pil (QButtonGroup eksklusif; wadah diberi background tab).
        self._filter_group = QButtonGroup(self)
        self._filter_group.setExclusive(True)
        self._filter_buttons: Dict[str, QPushButton] = {}
        tabs_container = QWidget()
        tabs_container.setObjectName("filterTabs")
        tabs_layout = QHBoxLayout(tabs_container)
        tabs_layout.setContentsMargins(4, 4, 4, 4)
        tabs_layout.setSpacing(0)
        for key, text in (
            ("all", "Semua"),
            ("review", "Perlu review"),
            ("failed", "Gagal"),
        ):
            tab = QPushButton(text)
            tab.setCheckable(True)
            tab.setProperty("filterTab", True)
            tab.setCursor(Qt.CursorShape.PointingHandCursor)
            tab.setChecked(key == "all")
            tab.clicked.connect(lambda _checked=False, k=key: self._set_filter(k))
            self._filter_group.addButton(tab)
            tabs_layout.addWidget(tab)
            self._filter_buttons[key] = tab
        header.addWidget(tabs_container, 0, Qt.AlignmentFlag.AlignVCenter)

        self._show_all_btn = QPushButton("Lihat semua")
        self._show_all_btn.setProperty("role", "ghost")
        self._show_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._show_all_btn.clicked.connect(self._toggle_show_all)
        header.addWidget(self._show_all_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        self._search_edit = QLineEdit()
        self._search_edit.setProperty("search", True)
        self._search_edit.setPlaceholderText("Cari dokumen")
        self._search_edit.setClearButtonEnabled(True)
        self._search_edit.setFixedWidth(240)
        self._search_edit.textChanged.connect(self._on_search_changed)
        header.addWidget(self._search_edit, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addStretch(1)
        layout.addLayout(header)

        # Kartu riwayat tugas.
        card = QFrame()
        card.setProperty("card", True)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(8, 12, 8, 12)
        card_layout.setSpacing(12)

        # Tabel riwayat.
        self._history_model = HistoryModel(self)
        self.history_view = QTableView()
        self.history_view.setModel(self._history_model)
        self.history_view.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Fixed
        )
        self.history_view.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        self.history_view.setColumnWidth(1, 130)
        self.history_view.setColumnWidth(2, 64)
        self.history_view.setColumnWidth(3, 130)
        self.history_view.setColumnWidth(4, _ACTION_TOTAL_W + 24)
        self.history_view.verticalHeader().setVisible(False)
        self.history_view.setShowGrid(False)
        self.history_view.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.history_view.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.history_view.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        self.history_view.setFrameShape(QFrame.Shape.NoFrame)
        self._history_delegate = HistoryDelegate(
            self._on_action_clicked, self.history_view, parent=self
        )
        self.history_view.setItemDelegate(self._history_delegate)
        self._history_hover = RowHoverController(
            self.history_view,
            self._history_delegate.set_hover_row,
            parent=self,
        )
        self._action_filter = _ActionEventFilter(
            self.history_view, self._on_action_clicked, parent=self
        )
        self.history_view.viewport().installEventFilter(self._action_filter)
        self.history_view.clicked.connect(self._on_row_clicked)
        card_layout.addWidget(self.history_view, 1)

        # Keadaan kosong (sesuai sampel: "Tidak ada dokumen" + tombol Tugas baru).
        self._empty_state = QWidget()
        empty_layout = QVBoxLayout(self._empty_state)
        empty_layout.setContentsMargins(0, 24, 0, 24)
        empty_layout.setSpacing(12)
        empty_title = QLabel("Tidak ada dokumen")
        empty_title.setProperty("sectionTitle", True)
        empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_sub = QLabel("Ubah filter atau tambah tugas baru.")
        empty_sub.setProperty("helper", True)
        empty_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_btn = QPushButton("Tugas baru")
        empty_btn.setProperty("role", "primary")
        empty_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        empty_btn.clicked.connect(lambda: self.open_module_requested.emit("tu"))
        empty_layout.addStretch(1)
        empty_layout.addWidget(empty_title)
        empty_layout.addWidget(empty_sub)
        empty_layout.addWidget(empty_btn, 0, Qt.AlignmentFlag.AlignCenter)
        empty_layout.addStretch(1)
        self._empty_state.hide()
        card_layout.addWidget(self._empty_state)

        # Keadaan gagal.
        self._error_state = QWidget()
        error_layout = QVBoxLayout(self._error_state)
        error_layout.setContentsMargins(0, 12, 0, 12)
        error_layout.setSpacing(8)
        self._error_label = QLabel("")
        self._error_label.setProperty("helper", True)
        self._error_label.setWordWrap(True)
        retry_btn = QPushButton("Coba lagi")
        retry_btn.setProperty("role", "secondary")
        retry_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        retry_btn.clicked.connect(self.refresh_summary)
        error_layout.addWidget(self._error_label)
        error_layout.addWidget(retry_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self._error_state.hide()
        card_layout.addWidget(self._error_state)

        layout.addWidget(card, 1)

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------
    def _load_entries(self) -> List[Dict[str, Any]]:
        from core.engine.jobs import list_jobs

        raw = list_jobs(limit=_MAX_LIMIT) or []
        entries: List[Dict[str, Any]] = []
        for job in raw:
            module_id = str(job.get("module") or "tu")
            try:
                module_label = get_module(module_id).name
            except KeyError:
                module_label = module_id
            created = float(job.get("created_at") or 0.0)
            entries.append(
                {
                    "module": module_id,
                    "job_id": str(job.get("id") or ""),
                    "title": _job_title(job),
                    "subtitle": _job_subtitle(job),
                    "status": str(job.get("status") or ""),
                    "progress": int(job.get("progress") or 0),
                    "status_label": _status_label(job),
                    "module_label": module_label,
                    "created_at": created,
                    "day": _day_label(created),
                }
            )
        entries.sort(key=lambda e: e.get("created_at") or 0.0, reverse=True)
        return entries

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def refresh_summary(self) -> None:
        """Perbarui kartu ringkasan modul dan daftar riwayat tugas."""
        self._loading = True
        self._error = ""
        self._error_state.hide()
        try:
            self._entries = self._load_entries()
        except Exception as exc:  # noqa: BLE001
            self._error = str(exc)
            self._entries = []
        finally:
            self._loading = False
        self._update_module_cards(self._entries)
        self._rebuild_history()
        if self._error:
            self._error_label.setText(f"Gagal memuat riwayat tugas: {self._error}")
            self._error_state.show()
            self.history_view.hide()
            self._empty_state.hide()
        else:
            self._error_state.hide()

    def _update_module_cards(self, entries: List[Dict[str, Any]]) -> None:
        for module in list_modules():
            card = self.module_cards.get(module.id)
            if card is None:
                continue
            if module.id == "humas":
                card.set_value("Segera hadir")
                continue
            mod_entries = [e for e in entries if e.get("module") == module.id]
            failed = sum(1 for e in mod_entries if e.get("status") == "failed")
            review = sum(1 for e in mod_entries if e.get("status") == "review")
            if failed:
                card.set_value(f"{failed} gagal")
            elif review:
                card.set_value(f"{review} perlu review")
            else:
                card.set_value("Tidak ada")

    def _visible_entries(self) -> List[Dict[str, Any]]:
        entries = self._entries
        if self._filter == "review":
            entries = [e for e in entries if e.get("status") == "review"]
        elif self._filter == "failed":
            entries = [e for e in entries if e.get("status") == "failed"]
        q = self._query.strip().lower()
        if q:
            entries = [
                e
                for e in entries
                if q in str(e.get("title") or "").lower()
                or q in str(e.get("subtitle") or "").lower()
            ]
        return entries

    def _rebuild_history(self) -> None:
        entries = self._visible_entries()
        limit = _MAX_LIMIT if self._show_all else _DEFAULT_LIMIT
        entries = entries[:limit]
        self._history_model.set_entries(entries)
        # Tinggi baris eksplisit: hint sizeHint tidak diadopsi vertical header Qt.
        for r in range(self._history_model.rowCount()):
            kind = self._history_model.data(self._history_model.index(r, 0), _ROLE_KIND)
            self.history_view.setRowHeight(
                r, _ROW_H_GROUP if kind == _KIND_GROUP else _ROW_H_JOB
            )

        visible_entries = self._history_model.entries_in_view()
        if not visible_entries:
            self.history_view.hide()
            self._empty_state.show()
        else:
            self._empty_state.hide()
            self.history_view.show()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _set_filter(self, key: str) -> None:
        self._filter = key
        btn = self._filter_buttons.get(key)
        if btn is not None and not btn.isChecked():
            btn.setChecked(True)
        self._rebuild_history()

    def _on_search_changed(self, text: str) -> None:
        self._query = text
        self._rebuild_history()

    def _toggle_show_all(self) -> None:
        self._show_all = not self._show_all
        self._show_all_btn.setText(
            "Tampilkan 10 terbaru" if self._show_all else "Lihat semua"
        )
        self._rebuild_history()

    def _on_row_clicked(self, index: QModelIndex) -> None:
        if not index.isValid():
            return
        kind = self._history_model.data(index, _ROLE_KIND)
        if kind != _KIND_JOB:
            return
        row_data = self._history_model._rows[index.row()]  # noqa: SLF001
        entry = row_data.get("entry") or {}
        job_id = str(entry.get("job_id") or "")
        if job_id:
            self.open_job_requested.emit(job_id)

    def _on_action_clicked(self, row: int, action: str) -> None:
        """Tombol aksi baris riwayat: review (buka job), retry (ulang), delete (hapus)."""
        row_data = self._history_model._rows[row]  # noqa: SLF001
        entry = row_data.get("entry") or {}
        job_id = str(entry.get("job_id") or "")
        if not job_id:
            return
        if action == "review":
            self.open_job_requested.emit(job_id)
            return
        if action == "retry":
            from core.engine.jobs import retry_job

            if retry_job(job_id):
                self.refresh_summary()
            return
        if action == "delete":
            from core.engine.jobs import delete_job

            if not self._confirm_delete():
                return
            if delete_job(job_id):
                self.refresh_summary()

    def _confirm_delete(self) -> bool:
        box = QMessageBox(self)
        box.setWindowTitle("Hapus tugas")
        box.setText("Hapus tugas ini dari riwayat?")
        box.setInformativeText("Tindakan tidak dapat dibatalkan.")
        box.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        box.setDefaultButton(QMessageBox.StandardButton.No)
        return box.exec() == QMessageBox.StandardButton.Yes
