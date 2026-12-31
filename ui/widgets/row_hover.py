"""State hover baris untuk tabel (QTableWidget / QTableView).

Qt hanya memberi ``State_MouseOver`` pada sel yang ditunjuk, bukan seluruh
baris. Modul ini melacak baris yang sedang di-hover lewat viewport lalu
menerapkannya ke seluruh baris agar hover konsisten dengan tema.
"""

from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QTableView, QTableWidget

from ui.theme import active_palette


class RowHoverController(QObject):
    """Lacak baris yang di-hover dan panggil ``on_change(row)`` saat berubah."""

    def __init__(
        self,
        view: QTableView,
        on_change: Callable[[int], None],
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent or view)
        self._view = view
        self._on_change = on_change
        self._row = -1
        view.setMouseTracking(True)
        view.viewport().setMouseTracking(True)
        view.viewport().installEventFilter(self)

    def row(self) -> int:
        return self._row

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        try:
            viewport = self._view.viewport()
        except RuntimeError:
            return False
        if watched is viewport:
            etype = event.type()
            if etype == QEvent.Type.MouseMove:
                self._set_row(self._view.rowAt(int(event.position().y())))
            elif etype == QEvent.Type.Leave:
                self._set_row(-1)
        return super().eventFilter(watched, event)

    def _set_row(self, row: int) -> None:
        if row == self._row:
            return
        self._row = row
        self._on_change(row)


class TableRowHover:
    """Pasang hover baris berbasis background item pada QTableWidget."""

    def __init__(self, table: QTableWidget) -> None:
        self._table = table
        self._hovered = -1
        self._controller = RowHoverController(table, self._apply, table)

    def _apply(self, row: int) -> None:
        previous = self._hovered
        self._hovered = row
        if previous >= 0 and previous != row:
            self._paint_row(previous, None)
        if row >= 0:
            self._paint_row(row, QColor(active_palette()["row_hover"]))

    def _paint_row(self, row: int, color: Optional[QColor]) -> None:
        table = self._table
        if row < 0 or row >= table.rowCount():
            return
        selected = bool(
            table.selectionModel() is not None
            and table.selectionModel().isRowSelected(row, table.rootIndex())
        )
        brush = None if selected else color
        for col in range(table.columnCount()):
            item = table.item(row, col)
            if item is None:
                continue
            item.setData(Qt.ItemDataRole.BackgroundRole, brush)
        table.viewport().update()


def install_table_row_hover(table: QTableWidget) -> TableRowHover:
    """Aktifkan hover baris penuh pada QTableWidget (dipanggil sekali per tabel)."""
    return TableRowHover(table)
