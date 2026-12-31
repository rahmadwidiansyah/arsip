"""Ikon garis SVG ringan untuk sidebar dan kontrol desktop (tanpa dependensi eksternal)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
CHECK_ICON_PATH = ASSETS_DIR / "check_white.svg"

_ICON_PATHS: Dict[str, str] = {
    "home": (
        '<path d="M3 10.5L12 3l9 7.5" stroke="{c}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M5.5 9.5V20h13V9.5" stroke="{c}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "settings": (
        '<path d="M4 7h10M18 7h2M4 17h4M12 17h8M4 12h6M14 12h6" stroke="{c}" stroke-width="1.75" stroke-linecap="round"/>'
        '<circle cx="16" cy="7" r="2" stroke="{c}" stroke-width="1.75"/>'
        '<circle cx="12" cy="12" r="2" stroke="{c}" stroke-width="1.75"/>'
        '<circle cx="10" cy="17" r="2" stroke="{c}" stroke-width="1.75"/>'
    ),
    "back": (
        '<path d="M19 12H5M11 6l-6 6 6 6" stroke="{c}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "dashboard": (
        '<rect x="3.5" y="3.5" width="7" height="7" rx="1.5" stroke="{c}" stroke-width="1.75"/>'
        '<rect x="13.5" y="3.5" width="7" height="7" rx="1.5" stroke="{c}" stroke-width="1.75"/>'
        '<rect x="3.5" y="13.5" width="7" height="7" rx="1.5" stroke="{c}" stroke-width="1.75"/>'
        '<rect x="13.5" y="13.5" width="7" height="7" rx="1.5" stroke="{c}" stroke-width="1.75"/>'
    ),
    "tasks": (
        '<path d="M9 6h11M9 12h11M9 18h11" stroke="{c}" stroke-width="1.75" stroke-linecap="round"/>'
        '<circle cx="4.5" cy="6" r="1.2" fill="{c}"/>'
        '<circle cx="4.5" cy="12" r="1.2" fill="{c}"/>'
        '<circle cx="4.5" cy="18" r="1.2" fill="{c}"/>'
    ),
    "review": (
        '<path d="M14 3.5H6.5A1.5 1.5 0 0 0 5 5v14a1.5 1.5 0 0 0 1.5 1.5h11A1.5 1.5 0 0 0 19 19V8.5L14 3.5z" '
        'stroke="{c}" stroke-width="1.75" stroke-linejoin="round"/>'
        '<path d="M14 3.5V8.5h5M8.5 13h7M8.5 16.5h4.5" stroke="{c}" stroke-width="1.75" stroke-linecap="round"/>'
    ),
    "database": (
        '<ellipse cx="12" cy="6" rx="7.5" ry="2.8" stroke="{c}" stroke-width="1.75"/>'
        '<path d="M4.5 6v6c0 1.55 3.36 2.8 7.5 2.8s7.5-1.25 7.5-2.8V6" stroke="{c}" stroke-width="1.75"/>'
        '<path d="M4.5 12v6c0 1.55 3.36 2.8 7.5 2.8s7.5-1.25 7.5-2.8v-6" stroke="{c}" stroke-width="1.75"/>'
    ),
    "sun": (
        '<circle cx="12" cy="12" r="4" stroke="{c}" stroke-width="1.75"/>'
        '<path d="M12 2.5v2M12 19.5v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M2.5 12h2M19.5 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4" '
        'stroke="{c}" stroke-width="1.75" stroke-linecap="round"/>'
    ),
    "moon": (
        '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z" '
        'stroke="{c}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "collapse": (
        '<rect x="3" y="4" width="18" height="16" rx="2" stroke="{c}" stroke-width="1.75"/>'
        '<path d="M9 4v16M15.5 9.5L13 12l2.5 2.5" stroke="{c}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "expand": (
        '<rect x="3" y="4" width="18" height="16" rx="2" stroke="{c}" stroke-width="1.75"/>'
        '<path d="M9 4v16M13.5 9.5L16 12l-2.5 2.5" stroke="{c}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "chevron_left": (
        '<path d="M15 6l-6 6 6 6" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "circle_half": (
        '<circle cx="12" cy="12" r="8.5" stroke="{c}" stroke-width="1.75"/>'
        '<path d="M12 3.5v17A8.5 8.5 0 0 0 12 3.5z" fill="{c}" stroke="{c}" stroke-width="1.75"/>'
    ),
    "play": (
        '<path d="M8 5.5v13l10.5-6.5z" stroke="{c}" stroke-width="1.75" stroke-linejoin="round" fill="{c}"/>'
    ),
    "chevron_right": (
        '<path d="M9 6l6 6-6 6" stroke="{c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "minus": (
        '<path d="M6 12h12" stroke="{c}" stroke-width="2" stroke-linecap="round"/>'
    ),
    "plus": (
        '<path d="M12 6v12M6 12h12" stroke="{c}" stroke-width="2" stroke-linecap="round"/>'
    ),
    "rotate_cw": (
        '<path d="M20 12a8 8 0 1 1-2.34-5.66L20 8.5" stroke="{c}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M20 4v4.5h-4.5" stroke="{c}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "fit_width": (
        '<path d="M4 5v14M20 5v14M8 12h8M10.5 9.5L8 12l2.5 2.5M13.5 9.5L16 12l-2.5 2.5" '
        'stroke="{c}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "fit_page": (
        '<path d="M4 9V5.5A1.5 1.5 0 0 1 5.5 4H9M15 4h3.5A1.5 1.5 0 0 1 20 5.5V9'
        'M20 15v3.5a1.5 1.5 0 0 1-1.5 1.5H15M9 20H5.5A1.5 1.5 0 0 1 4 18.5V15" '
        'stroke="{c}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "download": (
        '<path d="M12 4v11M7.5 11.5L12 16l4.5-4.5M5 19.5h14" '
        'stroke="{c}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "edit": (
        '<path d="M17 3a2.828 2.828 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5L17 3z" '
        'stroke="{c}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "close": (
        '<path d="M6 6l12 12M18 6L6 18" stroke="{c}" stroke-width="1.75" stroke-linecap="round"/>'
    ),
}


def make_icon(name: str, color: str = "#E5E7EB", size: int = 16) -> QIcon:
    body = _ICON_PATHS.get(name, "").format(c=color)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none">{body}</svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    dpr = 2.0
    px = int(round(size * dpr))
    pixmap = QPixmap(QSize(px, px))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(dpr)
    return QIcon(pixmap)
