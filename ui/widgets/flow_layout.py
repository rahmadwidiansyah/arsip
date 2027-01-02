"""Layout yang membungkus widget ke baris berikutnya saat lebar sempit."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QLayout, QLayoutItem, QSizePolicy, QWidget


class FlowLayout(QLayout):
    def __init__(
        self,
        parent: QWidget | None = None,
        margin: int = 0,
        hspacing: int = -1,
        vspacing: int = -1,
    ) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._hspace = hspacing
        self._vspace = vspacing
        self.setContentsMargins(margin, margin, margin, margin)

    def __del__(self) -> None:
        item = self.takeAt(0)
        while item:
            item = self.takeAt(0)

    def addItem(self, item: QLayoutItem) -> None:  # noqa: N802
        self._items.append(item)

    def horizontalSpacing(self) -> int:  # noqa: N802
        if self._hspace >= 0:
            return self._hspace
        return self._smart_spacing(
            QSizePolicy.ControlType.PushButton, Qt.Orientation.Horizontal
        )

    def verticalSpacing(self) -> int:  # noqa: N802
        if self._vspace >= 0:
            return self._vspace
        return self._smart_spacing(
            QSizePolicy.ControlType.PushButton, Qt.Orientation.Vertical
        )

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self) -> Qt.Orientation:  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        size += QSize(
            margins.left() + margins.right(), margins.top() + margins.bottom()
        )
        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        margins = self.contentsMargins()
        effective = rect.adjusted(
            margins.left(), margins.top(), -margins.right(), -margins.bottom()
        )
        x = effective.x()
        y = effective.y()
        line_height = 0
        hspace = self.horizontalSpacing()
        if hspace < 0:
            hspace = 8
        vspace = self.verticalSpacing()
        if vspace < 0:
            vspace = 8

        for item in self._items:
            widget = item.widget()
            if widget is not None and not widget.isVisible():
                continue
            next_x = x + item.sizeHint().width() + hspace
            if next_x - hspace > effective.right() and line_height > 0:
                x = effective.x()
                y = y + line_height + vspace
                next_x = x + item.sizeHint().width() + hspace
                line_height = 0

            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), item.sizeHint()))

            x = next_x
            line_height = max(line_height, item.sizeHint().height())

        return y + line_height - rect.y() + margins.bottom()

    def _smart_spacing(
        self, pm: QSizePolicy.ControlType, orientation: Qt.Orientation
    ) -> int:
        parent = self.parent()
        if not parent:
            return -1
        if parent.isWidgetType():
            if orientation == Qt.Orientation.Horizontal:
                return parent.style().layoutSpacing(pm, pm, Qt.Orientation.Horizontal)
            return parent.style().layoutSpacing(pm, pm, Qt.Orientation.Vertical)
        return parent.spacing()
