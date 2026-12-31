"""Halaman Beranda: ringkasan modul (pill) dan riwayat tugas semua modul.

Riwayat memakai QTableView + model + delegate (bukan widget per sel), sesuai
standar komponen PR 3. Baris dikelompokkan per hari ("Hari ini"/"Kemarin"),
status dibedakan dengan teks + warna, dan setiap keadaan (kosong, gagal)
memiliki tampilan sendiri dengan tombol aksi.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import unquote, urlsplit

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QSizePolicy,
    QStyleOptionButton,
    QTableView,
    QVBoxLayout,
    QWidget,
    QPushButton,
    QStyledItemDelegate,
    QStyle,
)

from modules import get_module, list_modules
from ui.icons import make_icon
from ui.theme import active_palette

_ROLE_SUBTITLE = Qt.ItemDataRole.UserRole + 1
_ROLE_KIND = Qt.ItemDataRole.UserRole + 2
_ROLE_STATUS = Qt.ItemDataRole.UserRole + 3
_KIND_JOB = "job"
_KIND_GROUP = "group"

_STATUS_META: Dict[str, tuple[str, str]] = {
    "queued": ("Antre", "neutral"),
    "running": ("Diproses", "accent"),
    "review": ("Perlu review", "warn"),
    "completed": ("Selesai", "success"),
    "failed": ("Gagal", "danger"),
    "cancelled": ("Dibatalkan", "neutral"),
}

_MODULE_SHORT_NAMES: Dict[str, str] = {"tu": "TU", "sekre": "Sekretariat"}

_MONTHS_ID = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]

_DEFAULT_LIMIT = 10
_MAX_LIMIT = 50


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
    return detail[:80] if detail else ""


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

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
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
        status_text, _tone = _STATUS_META.get(str(entry.get("status")), (str(entry.get("status") or "-"), "neutral"))
        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return str(entry.get("title") or "Tanpa judul")
            if col == 1:
                return str(entry.get("module_label") or "-")
            if col == 2:
                return _time_label(entry.get("created_at") or 0.0)
            if col == 3:
                return status_text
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
    """Delegate baris riwayat: dua baris teks, chip status, dan tombol aksi."""

    def __init__(self, on_action, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._on_action = on_action

    # ------------------------------------------------------------------
    # Ukur
    # ------------------------------------------------------------------
    def sizeHint(self, option: QStyleOptionButton, index: QModelIndex) -> QSize:
        kind = index.model().data(index, _ROLE_KIND) if index.isValid() else _KIND_GROUP
        return QSize(160, 32) if kind == _KIND_GROUP else QSize(280, 52)

    # ------------------------------------------------------------------
    # Gambar
    # ------------------------------------------------------------------
    def paint(self, painter: Any, option: QStyleOptionButton, index: QModelIndex) -> None:
        model = index.model()
        kind = model.data(index, _ROLE_KIND) if index.isValid() else _KIND_GROUP
        pal = active_palette()
        painter.save()
        if kind == _KIND_GROUP:
            self._paint_group(painter, option, index, pal)
            painter.restore()
            return
        self._paint_job(painter, option, index, model, pal)
        painter.restore()

    def _paint_group(self, painter: Any, option: QStyleOptionButton, index: QModelIndex, pal: Dict[str, str]) -> None:
        label = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        font = option.font
        font.setBold(True)
        font.setPixelSize(12)
        painter.setFont(font)
        painter.setPen(QColor(pal["muted"]))
        painter.drawText(option.rect.adjusted(16, 0, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)

    def _paint_job(self, painter: Any, option: QStyleOptionButton, index: QModelIndex, model: Any, pal: Dict[str, str]) -> None:
        col = index.column()
        rect = option.rect
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, QColor(pal["accent_soft"]))
        title = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        subtitle = str(model.data(index, _ROLE_SUBTITLE) or "")
        ink, muted = QColor(pal["ink"]), QColor(pal["muted"])

        if col == 0:
            if subtitle:
                f_title = option.font
                f_title.setBold(True)
                f_title.setPixelSize(13)
                f_sub = option.font
                f_sub.setPixelSize(12)
                painter.setFont(f_title)
                painter.setPen(ink)
                title_rect = rect.adjusted(16, 4, -16, -20)
                painter.drawText(title_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
                painter.setFont(f_sub)
                painter.setPen(muted)
                sub_rect = rect.adjusted(16, -22, -16, -4)
                painter.drawText(sub_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, subtitle)
            else:
                f_title = option.font
                f_title.setBold(True)
                f_title.setPixelSize(13)
                painter.setFont(f_title)
                painter.setPen(ink)
                painter.drawText(rect.adjusted(16, 0, -16, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
        elif col == 1:
            painter.setFont(option.font)
            painter.setPen(muted)
            painter.drawText(rect.adjusted(12, 0, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
        elif col == 2:
            painter.setFont(option.font)
            painter.setPen(ink)
            painter.drawText(rect.adjusted(0, 0, -12, 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, title)
        elif col == 3:
            self._paint_status_pill(painter, option, rect, title, index, pal)
        else:
            self._paint_action(painter, rect, pal)

    def _paint_status_pill(self, painter: Any, option: QStyleOptionButton, rect, label: str, index: QModelIndex, pal: Dict[str, str]) -> None:
        status_value = index.model().data(index, _ROLE_STATUS)
        status = str(status_value or "")
        tone = _STATUS_META.get(status, ("", "neutral"))[1]
        tones = {
            "success": (pal["success_soft"], pal["success_text"]),
            "warn": (pal["warn_bg"], pal["warn_text"]),
            "danger": (pal["danger_soft"], pal["danger"]),
            "accent": (pal["accent_soft"], pal["accent_soft_text"]),
            "neutral": (pal["card_alt"], pal["muted"]),
        }
        bg, fg = tones.get(tone, tones["neutral"])
        font = QFont(option.font)
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        fm = painter.fontMetrics()
        text_w = fm.horizontalAdvance(label)
        pill_w = text_w + 20
        pill_x = rect.left() + 8
        pill_h = 24
        pill_y = rect.center().y() - pill_h // 2
        pill = QRect(pill_x, pill_y, pill_w, pill_h)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(bg))
        painter.drawRoundedRect(pill, 12, 12)
        painter.setPen(QColor(fg))
        painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, label)

    def _paint_action(self, painter: Any, rect, pal: Dict[str, str]) -> None:
        btn_size = 32
        x = rect.center().x() - btn_size // 2
        y = rect.center().y() - btn_size // 2
        box = QRect(x, y, btn_size, btn_size)
        painter.setPen(QColor(pal["border"]))
        painter.setBrush(QColor(pal["card"]))
        painter.drawRoundedRect(box, 8, 8)
        icon = make_icon("play", pal["ink"], 16)
        pixmap = icon.pixmap(16, 16)
        painter.drawPixmap(box.center().x() - 8, box.center().y() - 8, pixmap)

    def mousePressEvent(self, event, model, index: QModelIndex) -> bool:
        """Klik kolom Aksi memanggil callback (baris tugas)."""
        if index.isValid() and index.column() == 4:
            kind = model.data(index, _ROLE_KIND)
            if kind == _KIND_JOB:
                self._on_action(index.row())
                return True
        return False

    # ------------------------------------------------------------------
    # Editor
    # ------------------------------------------------------------------
    def createEditor(self, parent, option, index) -> QWidget:
        return None  # baris riwayat tidak dapat diedit


# Role _ROLE_STATUS sudah didefinisikan di bagian atas modul.


class _ModulePill(QPushButton):
    """Pill ringkasan modul (klik = buka modul)."""

    def __init__(self, module_id: str, label: str, summary: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.module_id = module_id
        self.setProperty("chip", True)
        self.setProperty("tone", "neutral")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.set_summary(label, summary)

    def set_summary(self, label: str, summary: str) -> None:
        tone = "neutral"
        low = summary.lower()
        if "perlu review" in low and not low.startswith("tidak ada"):
            tone = "warn"
        if low.startswith("tidak ada") or low == "segera":
            tone = "muted"
        self.setProperty("tone", tone)
        self.setText(f" {label}: {summary} ")
        self.setToolTip(f"Buka modul {label}")
        style = self.style()
        if style is not None:
            style.unpolish(self)
            style.polish(self)


class HomePage(QWidget):
    """Beranda aplikasi: ringkasan modul dan riwayat tugas semua modul."""

    open_module_requested = Signal(str)
    open_job_requested = Signal(str)
    open_bundle_requested = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.module_cards: Dict[str, _ModulePill] = {}
        self._entries: List[Dict[str, Any]] = []
        self._filter = "all"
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

        # Baris ringkasan modul (pill).
        pills_row = QHBoxLayout()
        pills_row.setSpacing(8)
        for module in list_modules():
            short = _MODULE_SHORT_NAMES.get(module.id, module.name)
            summary = "–"
            pill = _ModulePill(module.id, short, summary, parent=self)
            pill.clicked.connect(lambda _checked=False, mid=module.id: self.open_module_requested.emit(mid))
            self.module_cards[module.id] = pill
            pills_row.addWidget(pill, 0, Qt.AlignmentFlag.AlignVCenter)
        pills_row.addStretch(1)
        layout.addLayout(pills_row)

        # Kartu riwayat tugas.
        card = QFrame()
        card.setProperty("card", True)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 16, 20, 16)
        card_layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel("Riwayat tugas")
        title.setProperty("sectionTitle", True)
        header.addWidget(title, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addStretch(1)

        # Filter chip (tab pil bersegmen eksklusif).
        self._filter_group = QButtonGroup(self)
        self._filter_group.setExclusive(True)
        for key, text in (("all", "Semua"), ("review", "Perlu review"), ("failed", "Gagal")):
            chip = QPushButton(text)
            chip.setCheckable(True)
            chip.setProperty("chip", True)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setChecked(key == "all")
            chip.clicked.connect(lambda _checked=False, k=key: self._set_filter(k))
            self._filter_group.addButton(chip)
            header.addWidget(chip, 0, Qt.AlignmentFlag.AlignVCenter)
        self._filter_buttons = {
            "all": self._filter_group.button(0),
            "review": self._filter_group.button(1),
            "failed": self._filter_group.button(2),
        }

        self._show_all_btn = QPushButton("Lihat semua")
        self._show_all_btn.setProperty("role", "ghost")
        self._show_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._show_all_btn.clicked.connect(self._toggle_show_all)
        header.addWidget(self._show_all_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        card_layout.addLayout(header)

        # Tabel riwayat.
        self._history_delegate = HistoryDelegate(self._on_action_clicked, parent=self)
        self._history_model = HistoryModel(self)
        self.history_view = QTableView()
        self.history_view.setModel(self._history_model)
        self.history_view.setItemDelegate(self._history_delegate)
        self.history_view.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.history_view.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.history_view.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.history_view.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.history_view.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.history_view.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.history_view.setColumnWidth(1, 110)
        self.history_view.setColumnWidth(2, 70)
        self.history_view.setColumnWidth(3, 130)
        self.history_view.setColumnWidth(4, 56)
        self.history_view.verticalHeader().setVisible(False)
        self.history_view.setShowGrid(False)
        self.history_view.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.history_view.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.history_view.setEditTriggers(QTableView.EditTrigger.NoEditTriggers)
        self.history_view.setFrameShape(QFrame.Shape.NoFrame)
        self.history_view.clicked.connect(self._on_row_clicked)
        card_layout.addWidget(self.history_view, 1)

        # Keadaan kosong / gagal.
        self._empty_state = QWidget()
        empty_layout = QVBoxLayout(self._empty_state)
        empty_layout.setContentsMargins(0, 24, 0, 24)
        empty_layout.setSpacing(12)
        empty_msg = QLabel("Belum ada tugas")
        empty_msg.setProperty("bodyText", True)
        empty_msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_sub = QLabel("Buka modul Tata Usaha untuk menambahkan tugas baru")
        empty_sub.setProperty("helper", True)
        empty_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_btn = QPushButton("Buka modul Tata Usaha")
        empty_btn.setProperty("role", "primary")
        empty_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        empty_btn.clicked.connect(lambda: self.open_module_requested.emit("tu"))
        empty_layout.addStretch(1)
        empty_layout.addWidget(empty_msg)
        empty_layout.addWidget(empty_sub)
        empty_layout.addWidget(empty_btn, 0, Qt.AlignmentFlag.AlignCenter)
        empty_layout.addStretch(1)
        self._empty_state.hide()
        card_layout.addWidget(self._empty_state)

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
        from src.jobs import list_jobs

        raw = list_jobs(limit=_MAX_LIMIT) or []
        entries: List[Dict[str, Any]] = []
        for job in raw:
            module_id = str(job.get("module") or "tu")
            try:
                module_label = get_module(module_id).name
            except KeyError:
                module_label = module_id
            entries.append(
                {
                    "module": module_id,
                    "job_id": str(job.get("id") or ""),
                    "title": _job_title(job),
                    "subtitle": _job_subtitle(job),
                    "status": str(job.get("status") or ""),
                    "module_label": module_label,
                    "created_at": float(job.get("created_at") or 0.0),
                    "day": _day_label(float(job.get("created_at") or 0.0)),
                }
            )
        entries.sort(key=lambda e: e.get("created_at") or 0.0, reverse=True)
        return entries

    def _module_review_counts(self, entries: List[Dict[str, Any]]) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for entry in entries:
            if str(entry.get("status")) == "review":
                counts[entry["module"]] = counts.get(entry["module"], 0) + 1
        return counts

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def refresh_summary(self) -> None:
        """Perbarui pill ringkasan modul dan daftar riwayat tugas."""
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
        self._update_module_pills(self._entries)
        self._rebuild_history()
        if self._error:
            self._error_label.setText(f"Gagal memuat riwayat tugas: {self._error}")
            self._error_state.show()
            self.history_view.hide()
            self._empty_state.hide()
        else:
            self._error_state.hide()

    def _update_module_pills(self, entries: List[Dict[str, Any]]) -> None:
        counts = self._module_review_counts(entries)
        for module in list_modules():
            pill = self.module_cards.get(module.id)
            if pill is None:
                continue
            short = _MODULE_SHORT_NAMES.get(module.id, module.name)
            if module.id == "humas":
                pill.set_summary(short, "segera")
                continue
            n = counts.get(module.id, 0)
            summary = f"{n} perlu review" if n else "Tidak ada tugas menunggu review"
            pill.set_summary(short, summary)

    def _rebuild_history(self) -> None:
        entries = self._entries
        if self._filter == "review":
            entries = [e for e in entries if e.get("status") == "review"]
        elif self._filter == "failed":
            entries = [e for e in entries if e.get("status") == "failed"]
        limit = _MAX_LIMIT if self._show_all else _DEFAULT_LIMIT
        entries = entries[:limit]
        self._history_model.set_entries(entries)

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

    def _toggle_show_all(self) -> None:
        self._show_all = not self._show_all
        self._show_all_btn.setText("Tampilkan 10 terbaru" if self._show_all else "Lihat semua")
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

    def _on_action_clicked(self, row: int) -> None:
        row_data = self._history_model._rows[row]  # noqa: SLF001
        entry = row_data.get("entry") or {}
        job_id = str(entry.get("job_id") or "")
        if job_id:
            self.open_job_requested.emit(job_id)
