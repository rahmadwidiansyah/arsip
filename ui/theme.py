"""Tema visual aplikasi desktop: palet arsip hangat dengan aksen teal tenang."""

from __future__ import annotations

from typing import Any, Dict

PALETTE: Dict[str, str] = {
    "ink": "#1F2A27",
    "muted": "#5E6A63",
    "paper": "#F4F0E6",
    "card": "#FFFDF7",
    "card_alt": "#FAF7EF",
    "border": "#DDD5C5",
    "sidebar": "#1B2A27",
    "sidebar_text": "#EDE8DC",
    "sidebar_muted": "#9FAFA7",
    "accent": "#1F665C",
    "accent_hover": "#18534B",
    "accent_soft": "#DCEBE6",
    "gold": "#D8A24A",
    "warn_bg": "#FBF1DC",
    "warn_border": "#E2BF7A",
    "warn_text": "#6A4B13",
    "danger": "#A33A2E",
    "danger_soft": "#F7E3DF",
    "success": "#1E6B4E",
    "success_soft": "#DCEDE3",
}

_STYLESHEET = """
* {
    font-family: "Segoe UI", "Inter", "Noto Sans", "DejaVu Sans", sans-serif;
    font-size: 13px;
    color: @ink;
}
QMainWindow, QWidget#appRoot, QDialog {
    background: @paper;
}
QWidget#contentArea {
    background: @paper;
}
QWidget#sidebar {
    background: @sidebar;
}
QLabel#brandEyebrow {
    color: @gold;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.6px;
}
QLabel#brandTitle {
    color: #FFFFFF;
    font-size: 22px;
    font-weight: 700;
}
QLabel#brandSubtitle {
    color: @sidebar_muted;
    font-size: 12px;
}
QLabel#sidebarSection {
    color: @sidebar_muted;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.4px;
    padding: 10px 8px 4px 8px;
}
QPushButton[nav="true"] {
    background: transparent;
    color: @sidebar_text;
    border: none;
    border-left: 3px solid transparent;
    border-radius: 7px;
    padding: 10px 12px;
    text-align: left;
    font-size: 13px;
    font-weight: 500;
}
QPushButton[nav="true"]:hover {
    background: rgba(255, 255, 255, 0.07);
}
QPushButton[nav="true"]:checked {
    background: rgba(216, 162, 74, 0.16);
    border-left: 3px solid @gold;
    color: #FFFFFF;
    font-weight: 600;
}
QFrame#sidebarStatusCard {
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 10px;
}
QFrame#sidebarStatusCard QLabel {
    color: @sidebar_text;
    font-size: 12px;
}
QLabel#sidebarStatusMuted {
    color: @sidebar_muted;
    font-size: 11px;
}
QLabel#pageTitle {
    font-size: 24px;
    font-weight: 700;
    color: @ink;
}
QLabel#pageSubtitle {
    font-size: 13px;
    color: @muted;
}
QLabel#modePill {
    background: @accent_soft;
    color: @accent;
    border-radius: 11px;
    padding: 4px 12px;
    font-size: 11px;
    font-weight: 600;
}
QFrame[card="true"] {
    background: @card;
    border: 1px solid @border;
    border-radius: 12px;
}
QLabel[sectionTitle="true"] {
    font-size: 15px;
    font-weight: 700;
    color: @ink;
}
QLabel[helper="true"] {
    font-size: 12px;
    color: @muted;
}
QLabel[tone="muted"] { color: @muted; }
QLabel[tone="danger"] { color: @danger; }
QLabel[tone="success"] { color: @success; }
QLabel[tone="warn"] { color: @warn_text; }
QLabel[tone="accent"] { color: @accent; font-weight: 600; }
QLabel#secretBadge, QLabel#statusPill {
    border-radius: 10px;
    padding: 4px 11px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#secretBadge[tone="success"], QLabel#statusPill[tone="success"] {
    background: @success_soft;
    color: @success;
}
QLabel#secretBadge[tone="warn"], QLabel#statusPill[tone="warn"] {
    background: @warn_bg;
    color: @warn_text;
}
QLabel#statusPill[tone="accent"] {
    background: @accent_soft;
    color: @accent;
}
QFrame#warningBanner {
    background: @warn_bg;
    border: 1px solid @warn_border;
    border-radius: 10px;
}
QFrame#warningBanner QLabel {
    color: @warn_text;
}
QLabel#warningIcon {
    background: @warn_border;
    color: @warn_text;
    border-radius: 13px;
    font-weight: 700;
    font-size: 14px;
}
QPushButton {
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 500;
}
QPushButton[role="primary"] {
    background: @accent;
    color: #FFFFFF;
    border: 1px solid @accent;
    font-weight: 600;
}
QPushButton[role="primary"]:hover {
    background: @accent_hover;
    border-color: @accent_hover;
}
QPushButton[role="secondary"] {
    background: @card;
    color: @ink;
    border: 1px solid @border;
}
QPushButton[role="secondary"]:hover {
    background: @card_alt;
    border-color: #C9BFAB;
}
QPushButton[role="ghost"] {
    background: transparent;
    color: @muted;
    border: 1px solid transparent;
}
QPushButton[role="ghost"]:hover {
    background: rgba(31, 102, 92, 0.08);
    color: @accent;
}
QPushButton[role="danger"] {
    background: transparent;
    color: @danger;
    border: 1px solid #E7C4BD;
}
QPushButton[role="danger"]:hover {
    background: @danger_soft;
    border-color: #D9A79E;
}
QPushButton:disabled {
    color: #9AA39E;
    background: #EEEBE2;
    border-color: #E4DFD3;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit, QPlainTextEdit {
    background: #FFFFFF;
    border: 1px solid @border;
    border-radius: 7px;
    padding: 7px 9px;
    selection-background-color: @accent_soft;
    selection-color: @ink;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border: 1px solid @accent;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox QAbstractItemView {
    background: #FFFFFF;
    border: 1px solid @border;
    selection-background-color: @accent_soft;
    selection-color: @ink;
    outline: none;
}
QCheckBox {
    spacing: 8px;
    color: @ink;
}
QTableWidget {
    background: @card;
    alternate-background-color: @card_alt;
    border: 1px solid @border;
    border-radius: 9px;
    gridline-color: #EEE8DA;
    selection-background-color: @accent_soft;
    selection-color: @ink;
    outline: none;
}
QTableWidget::item {
    padding: 6px 8px;
}
QHeaderView::section {
    background: transparent;
    color: @muted;
    border: none;
    border-bottom: 1px solid @border;
    padding: 7px 8px;
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
}
QTabWidget::pane {
    border: none;
    background: transparent;
    top: -1px;
}
QTabBar::tab {
    background: transparent;
    color: @muted;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 9px 16px;
    margin-right: 6px;
    font-weight: 500;
}
QTabBar::tab:selected {
    color: @accent;
    border-bottom: 2px solid @accent;
    font-weight: 700;
}
QTabBar::tab:hover:!selected {
    color: @ink;
}
QScrollArea, QScrollArea > QWidget > QWidget {
    background: transparent;
    border: none;
}
QProgressBar {
    background: @accent_soft;
    border: none;
    border-radius: 3px;
    max-height: 6px;
}
QProgressBar::chunk {
    background: @accent;
    border-radius: 3px;
}
QToolTip {
    background: @sidebar;
    color: @sidebar_text;
    border: 1px solid #33443F;
    padding: 5px 8px;
}
QMessageBox {
    background: @paper;
}
"""


def build_stylesheet() -> str:
    css = _STYLESHEET
    # Ganti token terpanjang lebih dulu agar @accent tidak memotong @accent_soft.
    for token in sorted(PALETTE, key=len, reverse=True):
        css = css.replace(f"@{token}", PALETTE[token])
    return css


def apply_theme(app: Any) -> None:
    from PySide6.QtGui import QFont

    font = QFont("Segoe UI", 10)
    app.setFont(font)
    app.setStyleSheet(build_stylesheet())
