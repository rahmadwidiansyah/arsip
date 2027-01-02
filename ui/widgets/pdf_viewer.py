"""Penampil PDF interaktif untuk halaman review/preview (berbasis PyMuPDF)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, Optional

import pymupdf
from PySide6.QtCore import QEvent, QPoint, QPointF, QSize, Qt
from PySide6.QtGui import QImage, QPixmap, QWheelEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ui.icons import make_icon
from ui.theme import active_palette

ZOOM_MIN = 0.25
ZOOM_MAX = 5.0
ZOOM_STEP = 1.25
WHEEL_ZOOM_STEP = 1.15
READABLE_ZOOM = 1.75
FIT_BASE = 1.0
_CANVAS_PAD = 16

logger = logging.getLogger("ocr-arsip.ui.pdf_viewer")


class _PdfCanvas(QLabel):
    """Kanvas PDF dengan drag-to-pan, Ctrl+scroll zoom, double-click zoom, & scroll halaman."""

    def __init__(self, viewer: "PdfViewerWidget") -> None:
        super().__init__()
        self._viewer = viewer
        self._dragging = False
        self._drag_origin = QPoint()
        self._scroll_origin = QPoint()
        self.setObjectName("pdfCanvas")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.setMouseTracking(True)
        self.setToolTip(
            "Seret untuk menggeser • Ctrl+Scroll untuk zoom • "
            "Scroll untuk geser/pindah halaman • Klik ganda untuk zoom cepat"
        )

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._viewer.has_document():
            self._dragging = True
            self._drag_origin = event.globalPosition().toPoint()
            hs = self._viewer._scroll.horizontalScrollBar()
            vs = self._viewer._scroll.verticalScrollBar()
            self._scroll_origin = QPoint(hs.value(), vs.value())
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._dragging:
            delta = event.globalPosition().toPoint() - self._drag_origin
            hs = self._viewer._scroll.horizontalScrollBar()
            vs = self._viewer._scroll.verticalScrollBar()
            hs.setValue(self._scroll_origin.x() - delta.x())
            vs.setValue(self._scroll_origin.y() - delta.y())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            self._dragging = False
            self.setCursor(
                Qt.CursorShape.OpenHandCursor
                if self._viewer.has_document()
                else Qt.CursorShape.ArrowCursor
            )
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._viewer.has_document():
            self._viewer._toggle_quick_zoom(event.position())
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class PdfViewerWidget(QWidget):
    """Menampilkan halaman PDF dengan kontrol tombol dan aksi langsung di pratinjau.

    Aksi langsung di area pratinjau:
    - Seret kiri (drag-to-pan) untuk menggeser dokumen
    - Ctrl + scroll untuk memperbesar/memperkecil di posisi kursor
    - Scroll normal untuk menggeser atau pindah halaman saat halaman muat di layar
    - Klik ganda untuk beralih Fit ↔ Zoom baca cepat
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._doc: Optional[pymupdf.Document] = None
        self._page: int = 0
        self._zoom: float = FIT_BASE
        self._rotation: int = 0
        self._fit_mode: bool = True
        self._fit_kind: str = "page"  # "page" | "width"
        self._missing: str = ""
        self._redownload: Optional[Callable[[], None]] = None
        self._relink: Optional[Callable[[], None]] = None

        self._build_ui()
        self._render()

    # ------------------------------------------------------------------
    # Konstruksi UI
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        toolbar = QWidget()
        toolbar.setObjectName("pdfToolbar")
        bar = QHBoxLayout(toolbar)
        bar.setContentsMargins(8, 4, 8, 4)
        bar.setSpacing(4)

        def make_divider() -> QFrame:
            div = QFrame()
            div.setObjectName("pdfDivider")
            div.setFrameShape(QFrame.Shape.VLine)
            return div

        self._btn_prev = QPushButton("")
        self._btn_prev.setProperty("pdfIcon", True)
        self._btn_prev.setFixedSize(26, 26)
        self._btn_prev.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_prev.setToolTip("Halaman sebelumnya (PgUp)")
        self._btn_prev.clicked.connect(self._prev_page)

        self._page_input = QLineEdit()
        self._page_input.setObjectName("pdfPageInput")
        self._page_input.setFixedSize(34, 24)
        self._page_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._page_input.setToolTip("Ketik nomor halaman lalu Enter")
        self._page_input.returnPressed.connect(self._on_page_input_entered)

        self._page_label = QLabel("/ -")
        self._page_label.setObjectName("pdfMeta")
        self._page_label.setAlignment(
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        )
        self._page_label.setMinimumWidth(24)

        self._btn_next = QPushButton("")
        self._btn_next.setProperty("pdfIcon", True)
        self._btn_next.setFixedSize(26, 26)
        self._btn_next.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_next.setToolTip("Halaman berikutnya (PgDn)")
        self._btn_next.clicked.connect(self._next_page)

        self._btn_zoom_out = QPushButton("")
        self._btn_zoom_out.setProperty("pdfIcon", True)
        self._btn_zoom_out.setFixedSize(26, 26)
        self._btn_zoom_out.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_zoom_out.setToolTip("Perkecil (Ctrl+Scroll ke bawah)")
        self._btn_zoom_out.clicked.connect(self.zoom_out)

        self._zoom_label = QLabel("100%")
        self._zoom_label.setObjectName("pdfMeta")
        self._zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._zoom_label.setMinimumWidth(36)

        self._btn_zoom_in = QPushButton("")
        self._btn_zoom_in.setProperty("pdfIcon", True)
        self._btn_zoom_in.setFixedSize(26, 26)
        self._btn_zoom_in.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_zoom_in.setToolTip("Perbesar (Ctrl+Scroll ke atas)")
        self._btn_zoom_in.clicked.connect(self.zoom_in)

        self._btn_fit_width = QPushButton("Lebar")
        self._btn_fit_width.setProperty("pdfToggle", True)
        self._btn_fit_width.setCheckable(True)
        self._btn_fit_width.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_fit_width.setToolTip("Sesuaikan lebar halaman")
        self._btn_fit_width.clicked.connect(self.zoom_fit_width)

        self._btn_fit = QPushButton("Fit")
        self._btn_fit.setProperty("pdfToggle", True)
        self._btn_fit.setCheckable(True)
        self._btn_fit.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_fit.setToolTip("Sesuaikan satu halaman penuh")
        self._btn_fit.clicked.connect(self.zoom_fit)

        self._btn_rotate = QPushButton("")
        self._btn_rotate.setProperty("pdfIcon", True)
        self._btn_rotate.setFixedSize(26, 26)
        self._btn_rotate.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_rotate.setToolTip("Putar halaman 90°")
        self._btn_rotate.clicked.connect(self.rotate_cw)

        for widget in (
            self._btn_prev,
            self._page_input,
            self._page_label,
            self._btn_next,
            make_divider(),
            self._btn_zoom_out,
            self._zoom_label,
            self._btn_zoom_in,
            make_divider(),
            self._btn_fit_width,
            self._btn_fit,
            make_divider(),
            self._btn_rotate,
        ):
            bar.addWidget(widget)
        bar.addStretch(1)

        self._btn_relink = QPushButton("Tautkan ulang file")
        self._btn_relink.setProperty("role", "secondary")
        self._btn_relink.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_relink.clicked.connect(self._on_relink_clicked)
        self._btn_relink.setVisible(False)
        bar.addWidget(self._btn_relink)

        self._btn_redownload = QPushButton("Unduh ulang")
        self._btn_redownload.setProperty("role", "secondary")
        self._btn_redownload.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_redownload.clicked.connect(self._on_redownload_clicked)
        self._btn_redownload.setVisible(False)
        bar.addWidget(self._btn_redownload)

        # Kontrol halaman & zoom disembunyikan (bukan sekadar disable) saat
        # tidak ada dokumen, agar toolbar kosong tidak membingungkan.
        self._page_controls = [
            self._btn_prev,
            self._page_input,
            self._page_label,
            self._btn_next,
            self._btn_zoom_out,
            self._zoom_label,
            self._btn_zoom_in,
            self._btn_fit_width,
            self._btn_fit,
            self._btn_rotate,
        ]
        self._page_dividers = [
            widget
            for widget in toolbar.findChildren(QFrame)
            if widget.objectName() == "pdfDivider"
        ]

        self._refresh_toolbar_icons()
        layout.addWidget(toolbar)

        self._scroll = QScrollArea()
        self._scroll.setObjectName("pdfScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._scroll.viewport().installEventFilter(self)

        self._canvas = _PdfCanvas(self)
        self._scroll.setWidget(self._canvas)
        layout.addWidget(self._scroll, 1)

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def has_document(self) -> bool:
        return self._doc is not None and self._doc.page_count > 0

    def load_pdf(
        self,
        path: Optional[Path],
        missing_hint: str = "",
        on_redownload: Optional[Callable[[], None]] = None,
        on_relink: Optional[Callable[[], None]] = None,
    ) -> None:
        """Muat PDF dari path. Bila PDF tidak ada/hilang, tampilkan pesan ramah."""
        self._close_doc()
        self._redownload = on_redownload
        self._relink = on_relink
        self._missing = ""
        self._btn_redownload.setVisible(on_redownload is not None)
        self._btn_relink.setVisible(on_relink is not None)

        target = Path(path) if path is not None else Path()
        if path is None or not target.exists():
            self._missing = (
                str(missing_hint or "")
                or f"File PDF tidak ditemukan: {target.name if str(target) else '-'}"
            )
            self._page = 0
            self._render()
            return

        try:
            doc = pymupdf.open(target)
        except Exception as exc:  # noqa: BLE001 - tampilkan pesan, bukan crash
            self._missing = f"File PDF tidak dapat dibuka: {exc}"
            self._page = 0
            self._render()
            return

        if doc.page_count == 0:
            doc.close()
            self._missing = "File PDF kosong (0 halaman)."
            self._page = 0
            self._render()
            return

        self._doc = doc
        self._page = 1
        self._rotation = 0
        self._fit_mode = True
        self._fit_kind = "page"
        self._zoom = self._compute_fit_zoom(mode="page")
        self._render()

    def set_page(self, page_num: int) -> None:
        """Pindah ke halaman 1-based. Nomor di luar rentang diabaikan."""
        if self._doc is None:
            return
        total = self._doc.page_count
        if total == 0:
            return
        self._page = max(1, min(int(page_num), total))
        if self._fit_mode:
            self._zoom = self._compute_fit_zoom(mode=self._fit_kind)
        self._scroll.verticalScrollBar().setValue(0)
        self._render()

    def current_page(self) -> int:
        return self._page

    def page_count(self) -> int:
        return self._doc.page_count if self._doc is not None else 0

    def zoom_factor(self) -> float:
        return self._zoom

    def rotation(self) -> int:
        return self._rotation

    def zoom_in(self) -> None:
        if self._doc is None:
            return
        self._apply_zoom(min(ZOOM_MAX, self._zoom * ZOOM_STEP))

    def zoom_out(self) -> None:
        if self._doc is None:
            return
        self._apply_zoom(max(ZOOM_MIN, self._zoom / ZOOM_STEP))

    def zoom_fit(self) -> None:
        if self._doc is None:
            return
        self._fit_mode = True
        self._fit_kind = "page"
        self._zoom = self._compute_fit_zoom(mode="page")
        self._render()

    def zoom_fit_width(self) -> None:
        if self._doc is None:
            return
        self._fit_mode = True
        self._fit_kind = "width"
        self._zoom = self._compute_fit_zoom(mode="width")
        self._render()

    def rotate_cw(self) -> None:
        if self._doc is None:
            return
        self._rotation = (self._rotation + 90) % 360
        if self._fit_mode:
            self._zoom = self._compute_fit_zoom(mode=self._fit_kind)
        self._render()

    def clear(self) -> None:
        """Tutup dokumen dan kosongkan tampilan."""
        self._close_doc()
        self._missing = ""
        self._redownload = None
        self._relink = None
        self._render()

    def missing_message(self) -> str:
        return self._missing

    def redownload_button(self) -> QPushButton:
        return self._btn_redownload

    def relink_button(self) -> QPushButton:
        return self._btn_relink

    # ------------------------------------------------------------------
    # Event filter: wheel langsung di pratinjau
    # ------------------------------------------------------------------
    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self._scroll.viewport() and event.type() == QEvent.Type.Wheel:
            if not self.has_document():
                return False
            wheel: QWheelEvent = event
            mods = wheel.modifiers()
            delta_y = wheel.angleDelta().y()
            if delta_y == 0:
                return False

            if mods & Qt.KeyboardModifier.ControlModifier:
                factor = WHEEL_ZOOM_STEP if delta_y > 0 else (1.0 / WHEEL_ZOOM_STEP)
                target_zoom = max(ZOOM_MIN, min(ZOOM_MAX, self._zoom * factor))
                self._apply_zoom(target_zoom, anchor=wheel.position())
                return True

            if mods & Qt.KeyboardModifier.ShiftModifier:
                hs = self._scroll.horizontalScrollBar()
                hs.setValue(hs.value() - delta_y)
                return True

            # Jika halaman tidak perlu scroll vertikal, scroll langsung pindah halaman.
            vs = self._scroll.verticalScrollBar()
            if vs.maximum() == 0:
                if delta_y < 0 and self._page < self.page_count():
                    self.set_page(self._page + 1)
                elif delta_y > 0 and self._page > 1:
                    self.set_page(self._page - 1)
                return True
        return super().eventFilter(obj, event)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _apply_zoom(self, new_zoom: float, anchor: Optional[QPointF] = None) -> None:
        old_zoom = self._zoom
        if abs(new_zoom - old_zoom) < 1e-4:
            return
        self._fit_mode = False

        hs = self._scroll.horizontalScrollBar()
        vs = self._scroll.verticalScrollBar()
        if anchor is not None and old_zoom > 0:
            ratio_x = (hs.value() + anchor.x()) / max(1, self._canvas.width())
            ratio_y = (vs.value() + anchor.y()) / max(1, self._canvas.height())
        else:
            ratio_x = None
            ratio_y = None

        self._zoom = new_zoom
        self._render()

        if anchor is not None and ratio_x is not None and ratio_y is not None:
            new_w = max(1, self._canvas.sizeHint().width())
            new_h = max(1, self._canvas.sizeHint().height())
            hs.setValue(int(ratio_x * new_w - anchor.x()))
            vs.setValue(int(ratio_y * new_h - anchor.y()))

    def _toggle_quick_zoom(self, pos: QPointF) -> None:
        if not self._fit_mode:
            self.zoom_fit_width()
        else:
            target = min(ZOOM_MAX, max(READABLE_ZOOM, self._zoom * 1.5))
            self._apply_zoom(target, anchor=pos)

    def _compute_fit_zoom(self, mode: str = "width") -> float:
        if self._doc is None or self._page < 1:
            return FIT_BASE
        viewport = self._scroll.viewport().size()
        avail_w = viewport.width() - _CANVAS_PAD
        avail_h = viewport.height() - _CANVAS_PAD
        if avail_w <= 0 or avail_h <= 0:
            return FIT_BASE
        rect = self._doc[self._page - 1].rect
        page_w, page_h = (
            (rect.height, rect.width)
            if self._rotation in {90, 270}
            else (rect.width, rect.height)
        )
        if page_w <= 0 or page_h <= 0:
            return FIT_BASE
        if mode == "width":
            scale = avail_w / page_w
        else:
            scale = min(avail_w / page_w, avail_h / page_h)
        return max(ZOOM_MIN, min(ZOOM_MAX, scale))

    def _on_page_input_entered(self) -> None:
        text = self._page_input.text().strip()
        if text.isdigit():
            self.set_page(int(text))
        else:
            self._page_input.setText(str(self._page) if self.has_document() else "")

    def _on_redownload_clicked(self) -> None:
        if self._redownload is not None:
            self._redownload()

    def _on_relink_clicked(self) -> None:
        if self._relink is not None:
            self._relink()

    def _prev_page(self) -> None:
        self.set_page(self._page - 1)

    def _next_page(self) -> None:
        self.set_page(self._page + 1)

    def _close_doc(self) -> None:
        if self._doc is not None:
            try:
                self._doc.close()
            except Exception:  # noqa: BLE001
                logger.debug("Gagal menutup dokumen PDF", exc_info=True)
            self._doc = None
        self._page = 0
        self._zoom = FIT_BASE
        self._rotation = 0
        self._fit_mode = True
        self._fit_kind = "page"

    def _refresh_toolbar_icons(self) -> None:
        pal = active_palette()
        ink = pal["ink"]
        muted = pal["muted"]
        disabled = pal["disabled_text"]
        accent = pal["accent_soft_text"]
        icon_size = QSize(15, 15)

        def apply(btn: QPushButton, icon_name: str, color: str) -> None:
            btn.setIcon(make_icon(icon_name, color, 15))
            btn.setIconSize(icon_size)

        apply(
            self._btn_prev,
            "chevron_left",
            ink if self._btn_prev.isEnabled() else disabled,
        )
        apply(
            self._btn_next,
            "chevron_right",
            ink if self._btn_next.isEnabled() else disabled,
        )
        apply(
            self._btn_zoom_out,
            "minus",
            ink if self._btn_zoom_out.isEnabled() else disabled,
        )
        apply(
            self._btn_zoom_in,
            "plus",
            ink if self._btn_zoom_in.isEnabled() else disabled,
        )
        apply(
            self._btn_rotate,
            "rotate_cw",
            ink if self._btn_rotate.isEnabled() else disabled,
        )

        fit_w_active = (
            self._btn_fit_width.isChecked() and self._btn_fit_width.isEnabled()
        )
        fit_p_active = self._btn_fit.isChecked() and self._btn_fit.isEnabled()
        apply(
            self._btn_fit_width,
            "fit_width",
            accent
            if fit_w_active
            else (muted if self._btn_fit_width.isEnabled() else disabled),
        )
        apply(
            self._btn_fit,
            "fit_page",
            accent
            if fit_p_active
            else (muted if self._btn_fit.isEnabled() else disabled),
        )
        apply(
            self._btn_redownload,
            "download",
            ink if self._btn_redownload.isEnabled() else disabled,
        )
        apply(
            self._btn_relink,
            "review",
            ink if self._btn_relink.isEnabled() else disabled,
        )

    def _render(self) -> None:
        has_doc = self.has_document()
        for widget in getattr(self, "_page_controls", []):
            widget.setVisible(has_doc)
        for divider in getattr(self, "_page_dividers", []):
            divider.setVisible(has_doc)
        self._btn_prev.setEnabled(has_doc and self._page > 1)
        self._btn_next.setEnabled(has_doc and self._page < self.page_count())
        self._page_input.setEnabled(has_doc)
        self._btn_zoom_in.setEnabled(has_doc)
        self._btn_zoom_out.setEnabled(has_doc)
        self._btn_fit.setEnabled(has_doc)
        self._btn_fit_width.setEnabled(has_doc)
        self._btn_fit.setChecked(
            has_doc and self._fit_mode and self._fit_kind == "page"
        )
        self._btn_fit_width.setChecked(
            has_doc and self._fit_mode and self._fit_kind == "width"
        )
        self._btn_rotate.setEnabled(has_doc)
        self._btn_redownload.setVisible(self._redownload is not None)
        self._btn_redownload.setEnabled(self._redownload is not None)
        self._btn_relink.setVisible(self._relink is not None)
        self._btn_relink.setEnabled(self._relink is not None)
        self._refresh_toolbar_icons()
        self._canvas.setCursor(
            Qt.CursorShape.OpenHandCursor if has_doc else Qt.CursorShape.ArrowCursor
        )

        if not has_doc:
            self._page_input.setText("")
            self._page_label.setText("/ -")
            self._zoom_label.setText("-")
            self._canvas.setPixmap(QPixmap())
            self._canvas.setText(
                self._missing or "Pilih tugas untuk menampilkan pratinjau PDF"
            )
            return

        total = self._doc.page_count  # type: ignore[union-attr]
        self._page_input.setText(str(self._page))
        self._page_label.setText(f"/ {total}")
        self._zoom_label.setText(f"{int(round(self._zoom * 100))}%")
        self._canvas.setText("")

        try:
            page = self._doc[self._page - 1]  # type: ignore[index]
            dpr = max(1.0, float(self.devicePixelRatioF() or 1.0))
            matrix = pymupdf.Matrix(self._zoom * dpr, self._zoom * dpr).prerotate(
                self._rotation
            )
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            image = QImage(
                pix.samples,
                pix.width,
                pix.height,
                pix.stride,
                QImage.Format.Format_RGB888,
            ).copy()
            pixmap = QPixmap.fromImage(image)
            pixmap.setDevicePixelRatio(dpr)
            self._canvas.setPixmap(pixmap)
        except Exception as exc:  # noqa: BLE001
            self._canvas.setText(f"Halaman gagal dirender: {exc}")
            self._canvas.setPixmap(QPixmap())

    def resizeEvent(self, event) -> None:  # noqa: N802, D102
        super().resizeEvent(event)
        if self._fit_mode and self.has_document():
            new_zoom = self._compute_fit_zoom(mode=self._fit_kind)
            if abs(new_zoom - self._zoom) > 0.01:
                self._zoom = new_zoom
                self._render()

    def showEvent(self, event) -> None:  # noqa: N802, D102
        super().showEvent(event)
        if self._fit_mode and self.has_document():
            new_zoom = self._compute_fit_zoom(mode=self._fit_kind)
            if abs(new_zoom - self._zoom) > 0.01:
                self._zoom = new_zoom
                self._render()

    def changeEvent(self, event) -> None:  # noqa: N802, D102
        super().changeEvent(event)
        if event.type() == QEvent.Type.StyleChange and hasattr(self, "_btn_prev"):
            self._refresh_toolbar_icons()

    def closeEvent(self, event) -> None:  # noqa: N802, D102
        self._close_doc()
        super().closeEvent(event)
