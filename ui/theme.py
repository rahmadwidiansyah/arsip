"""Tema visual aplikasi desktop OCR Arsip (light & dark)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from core.settings import load_public_settings

_ASSETS_DIR = Path(__file__).resolve().parent / "assets"
_CHECK_ICON_URL = (_ASSETS_DIR / "check_white.svg").as_posix()

PALETTES: Dict[str, Dict[str, str]] = {
    "light": {
        "navy": "#0F172A",
        "ink": "#14181F",
        "muted": "#5B6472",
        "subtle": "#6E7785",
        "paper": "#F5F6F8",
        "card": "#FFFFFF",
        "card_alt": "#F0F2F5",
        "input_bg": "#FFFFFF",
        "canvas_bg": "#E8EBF0",
        "border": "#E1E4EA",
        "border_hover": "#C8CED8",
        "gridline": "#ECEEF2",
        "scrim": "rgba(15, 23, 42, 0.22)",
        "sidebar": "#11161F",
        "sidebar_border": "rgba(255, 255, 255, 0.08)",
        "sidebar_hover": "rgba(255, 255, 255, 0.07)",
        "sidebar_active": "rgba(255, 255, 255, 0.12)",
        "sidebar_text": "#E5E7EB",
        "sidebar_muted": "#94A0B2",
        "accent": "#4F46E5",
        "accent_hover": "#4338CA",
        "accent_soft": "#EEF2FF",
        "accent_soft_text": "#3730A3",
        "accent_ghost": "rgba(79, 70, 229, 0.08)",
        "amber": "#D97706",
        "gold": "#F59E0B",
        "warn_bg": "#FEF3C7",
        "warn_border": "#D97706",
        "warn_text": "#92400E",
        "danger": "#DC2626",
        "danger_soft": "#FEE2E2",
        "danger_border": "#FCA5A5",
        "success": "#15803D",
        "success_soft": "#DCFCE7",
        "success_text": "#166534",
        "disabled_text": "#9CA3AF",
        "disabled_bg": "#F3F4F6",
        "disabled_border": "#E5E7EB",
        "tooltip_border": "#2A3140",
        "scroll_handle": "rgba(20, 24, 31, 0.22)",
        "scroll_handle_hover": "rgba(20, 24, 31, 0.36)",
        "focus_ring": "#4F46E5",
        "row_hover": "#F5F7FA",
    },
    "dark": {
        "navy": "#0F172A",
        "ink": "#ECEFF4",
        "muted": "#9BA3B0",
        "subtle": "#858E9C",
        "paper": "#111318",
        "card": "#171A21",
        "card_alt": "#1E222B",
        "input_bg": "#13161C",
        "canvas_bg": "#0C0E12",
        "border": "#2A303B",
        "border_hover": "#3B4352",
        "gridline": "#222730",
        "scrim": "rgba(0, 0, 0, 0.48)",
        "sidebar": "#0D0F14",
        "sidebar_border": "rgba(255, 255, 255, 0.07)",
        "sidebar_hover": "rgba(255, 255, 255, 0.06)",
        "sidebar_active": "rgba(255, 255, 255, 0.11)",
        "sidebar_text": "#E5E7EB",
        "sidebar_muted": "#8E97A6",
        "accent": "#4F46E5",
        "accent_hover": "#4338CA",
        "accent_soft": "#2A2866",
        "accent_soft_text": "#C7D2FE",
        "accent_ghost": "rgba(99, 102, 241, 0.16)",
        "amber": "#D97706",
        "gold": "#F59E0B",
        "warn_bg": "#33250B",
        "warn_border": "#B45309",
        "warn_text": "#FCD34D",
        "danger": "#E5484D",
        "danger_soft": "#3A151B",
        "danger_border": "#7F1D2B",
        "success": "#4CC38A",
        "success_soft": "#123026",
        "success_text": "#6EE7B7",
        "disabled_text": "#636B78",
        "disabled_bg": "#171A21",
        "disabled_border": "#262B35",
        "tooltip_border": "#333B48",
        "scroll_handle": "rgba(236, 239, 244, 0.18)",
        "scroll_handle_hover": "rgba(236, 239, 244, 0.30)",
        "focus_ring": "#818CF8",
        "row_hover": "#1D212A",
    },
}

_ACTIVE_MODE: str = "light"
PALETTE: Dict[str, str] = PALETTES["light"]

_STYLESHEET = """
* {
    font-family: "Inter", "Noto Sans", "Segoe UI", "DejaVu Sans", sans-serif;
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
    border-right: 1px solid @sidebar_border;
}
QLabel#brandEyebrow {
    color: @sidebar_muted;
    font-size: 11px;
    font-weight: 500;
}
QLabel#brandTitle {
    color: #FFFFFF;
    font-size: 20px;
    font-weight: 600;
}
QLabel#brandSubtitle {
    color: @sidebar_muted;
    font-size: 12px;
}
QLabel#sidebarSection {
    color: @sidebar_muted;
    font-size: 11px;
    font-weight: 500;
    padding: 16px 8px 4px 8px;
}
QPushButton[nav="true"] {
    background: transparent;
    color: @sidebar_text;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 8px 12px;
    text-align: left;
    font-size: 13px;
    font-weight: 400;
}
QPushButton[nav="true"]:hover {
    background: @sidebar_hover;
    color: #FFFFFF;
}
QPushButton[nav="true"]:checked {
    background: @sidebar_active;
    border: 1px solid @sidebar_border;
    color: #FFFFFF;
    font-weight: 500;
}
QPushButton[nav="true"][collapsed="true"] {
    padding: 8px;
    text-align: center;
}
QPushButton[role="sidebar"] {
    background: transparent;
    color: @sidebar_text;
    border: 1px solid @sidebar_border;
    border-radius: 8px;
    padding: 8px 12px;
    text-align: left;
    font-size: 13px;
    font-weight: 400;
}
QPushButton[role="sidebar"]:hover {
    background: @sidebar_hover;
    color: #FFFFFF;
}
QPushButton[role="sidebar"][collapsed="true"] {
    padding: 8px;
    text-align: center;
}
QPushButton[role="sidebarIcon"] {
    background: transparent;
    color: @sidebar_muted;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 4px;
}
QPushButton[role="sidebarIcon"]:hover {
    background: @sidebar_hover;
    color: #FFFFFF;
}
QFrame#sidebarStatusCard {
    background: rgba(255, 255, 255, 0.04);
    border: 1px solid @sidebar_border;
    border-radius: 8px;
}
QFrame#sidebarStatusCard QLabel {
    color: @sidebar_text;
    font-size: 12px;
}
QLabel#sidebarStatusMuted {
    color: @sidebar_muted;
    font-size: 11px;
}
QLabel#sidebarStatusMuted[tone="warn"] {
    color: #FCD34D;
}
QLabel#pageTitle {
    font-size: 24px;
    font-weight: 600;
    color: @ink;
}
QLabel#pageSubtitle {
    font-size: 13px;
    color: @muted;
}
QWidget#moduleTabBar {
    border-bottom: 1px solid @border;
    background: transparent;
}
QPushButton[segment="true"] {
    background: transparent;
    color: @muted;
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0px;
    padding: 8px 16px;
    font-size: 13px;
    font-weight: 500;
}
QPushButton[segment="true"]:hover:!checked {
    color: @ink;
}
QPushButton[segment="true"]:checked {
    color: @accent_soft_text;
    border-bottom: 2px solid @accent;
    font-weight: 600;
}
QFrame[card="true"] {
    background: @card;
    border: 1px solid @border;
    border-radius: 12px;
}
QFrame[card="true"][clickable="true"]:hover {
    background: @row_hover;
    border-color: @border_hover;
}
QLabel[sectionTitle="true"] {
    font-size: 14px;
    font-weight: 600;
    color: @ink;
}
QLabel[cardTitle="true"] {
    font-size: 16px;
    font-weight: 600;
    color: @ink;
}
QLabel[cardDesc="true"] {
    font-size: 13px;
    color: @muted;
}
QLabel[cardMeta="true"] {
    font-size: 12px;
    font-weight: 500;
    color: @accent_soft_text;
}
QLabel[cardMeta="true"][tone="muted"] {
    color: @subtle;
    font-weight: 400;
}
QLabel[cardMeta="true"][tone="warn"] {
    color: @warn_text;
}
QLabel[fieldLabel="true"] {
    font-size: 12px;
    font-weight: 500;
    color: @muted;
}
QLabel[statValue="true"] {
    font-size: 28px;
    font-weight: 500;
    color: @ink;
}
QLabel[helper="true"] {
    font-size: 12px;
    color: @muted;
}
QLabel[bodyText="true"] {
    font-size: 13px;
    color: @ink;
}
QLabel[mono="true"] {
    font-family: "JetBrains Mono", "IBM Plex Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
}
QLabel#codeBadge {
    background: @card_alt;
    color: @ink;
    border: 1px solid @border;
    border-radius: 8px;
    font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace;
    font-size: 13px;
    font-weight: 600;
}
QLabel[tone="muted"] { color: @muted; }
QLabel[tone="danger"] { color: @danger; }
QLabel[tone="success"] { color: @success_text; }
QLabel[tone="warn"] { color: @warn_text; }
QLabel[tone="accent"] { color: @accent_soft_text; font-weight: 500; }
QLabel[scoreValue="true"] {
    font-family: "JetBrains Mono", "IBM Plex Mono", "DejaVu Sans Mono", monospace;
    font-size: 24px;
    font-weight: 600;
}
QLabel[scoreValue="true"][tone="success"] { color: @success_text; }
QLabel[scoreValue="true"][tone="warn"] { color: @warn_text; }
QLabel[scoreValue="true"][tone="danger"] { color: @danger; }
QLabel[scoreValue="true"][tone="neutral"] { color: @muted; }

QProgressBar[scoreBar="true"] {
    border-radius: 4px;
}
QProgressBar[scoreBar="true"]::chunk {
    border-radius: 4px;
}
QLabel#secretBadge, QLabel#statusPill {
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 11px;
    font-weight: 500;
}
QLabel#secretBadge[tone="success"], QLabel#statusPill[tone="success"] {
    background: @success_soft;
    color: @success_text;
}
QLabel#secretBadge[tone="warn"], QLabel#statusPill[tone="warn"] {
    background: @warn_bg;
    color: @warn_text;
}
QLabel#statusPill[tone="accent"] {
    background: @accent_soft;
    color: @accent_soft_text;
    border: 1px solid transparent;
}
QLabel#statusPill[tone="danger"] {
    background: @danger_soft;
    color: @danger;
}
QLabel#statusPill[tone="neutral"] {
    background: @card_alt;
    color: @muted;
    border: 1px solid @border;
}
QLabel#statusPill[tone="muted"] {
    background: transparent;
    color: @subtle;
    border: 1px solid @border;
}
QFrame#errorBanner {
    background: @danger_soft;
    border: 1px solid @danger_border;
    border-radius: 8px;
}
QFrame#errorBanner QLabel {
    color: @danger;
    font-size: 12px;
}
QWidget#taskBackdrop {
    background: @scrim;
}
QFrame#taskDrawer {
    background: @card;
    border-left: 1px solid @border;
}
QLabel[stageStep="true"] {
    background: @card_alt;
    color: @subtle;
    border: 1px solid @border;
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 11px;
    font-weight: 500;
}
QLabel[stageStep="true"][state="done"] {
    background: @success_soft;
    color: @success_text;
    border-color: @success_soft;
}
QLabel[stageStep="true"][state="active"] {
    background: @accent_soft;
    color: @accent_soft_text;
    border-color: @accent;
}
QLabel[stageStep="true"][state="failed"] {
    background: @danger_soft;
    color: @danger;
    border-color: @danger_border;
}
QPushButton[chip="true"] {
    background: @card;
    color: @muted;
    border: 1px solid @border;
    border-radius: 14px;
    padding: 4px 12px;
    font-size: 12px;
    font-weight: 500;
    min-height: 18px;
}
QPushButton[chip="true"]:hover:!checked {
    background: @row_hover;
    color: @ink;
    border-color: @border_hover;
}
QPushButton[chip="true"]:checked {
    background: @accent_soft;
    color: @accent_soft_text;
    border-color: @accent;
}
QPushButton[chip="true"][tone="warn"]:checked {
    background: @warn_bg;
    color: @warn_text;
    border-color: @warn_border;
}
QPushButton[chip="true"][tone="success"]:checked {
    background: @success_soft;
    color: @success_text;
    border-color: @success;
}
QPushButton[chip="true"][tone="danger"]:checked {
    background: @danger_soft;
    color: @danger;
    border-color: @danger;
}
QPushButton[chip="true"][tone="neutral"]:checked {
    background: @card_alt;
    color: @ink;
    border-color: @border_hover;
}
QFrame#warningBanner {
    background: @warn_bg;
    border: 1px solid @warn_border;
    border-radius: 8px;
}
QFrame#warningBanner QLabel {
    color: @warn_text;
}
QLabel#warningIcon {
    background: @warn_border;
    color: #FFFFFF;
    border-radius: 12px;
    font-weight: 600;
    font-size: 13px;
}
QLabel[flagBanner="true"] {
    background: @warn_bg;
    color: @warn_text;
    border: 1px solid @warn_border;
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 12px;
}
QFrame[divider="true"] {
    background: @border;
    min-height: 1px;
    max-height: 1px;
    border: none;
    margin-top: 6px;
}
QFrame#updateBanner {
    background: @accent_soft;
    border: 1px solid @accent;
    border-radius: 8px;
}
QFrame#updateBanner QLabel {
    color: @ink;
}
QFrame#updateBanner QProgressBar {
    border: 1px solid @border;
    border-radius: 4px;
    background: @card_alt;
    text-align: center;
    font-size: 11px;
    color: @ink;
}
QFrame#updateBanner QProgressBar::chunk {
    background: @accent;
}
QLabel[busyBanner="true"] {
    background: @accent_soft;
    color: @accent_soft_text;
    border: 1px solid @border;
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 12px;
}
QPushButton {
    border-radius: 8px;
    padding: 6px 12px;
    font-weight: 500;
    min-height: 20px;
}
QPushButton[role="primary"] {
    background: @accent;
    color: #FFFFFF;
    border: 1px solid @accent;
}
QPushButton[role="primary"]:hover {
    background: @accent_hover;
    border-color: @accent_hover;
}
QPushButton[role="secondary"] {
    background: @card_alt;
    color: @ink;
    border: 1px solid @border;
}
QPushButton[role="secondary"]:hover {
    background: @row_hover;
    border-color: @border_hover;
}
QPushButton[role="ghost"] {
    background: transparent;
    color: @muted;
    border: 1px solid transparent;
}
QPushButton[role="ghost"]:hover {
    background: @card_alt;
    color: @ink;
}
QPushButton[role="danger"] {
    background: transparent;
    color: @danger;
    border: 1px solid @danger_border;
}
QPushButton[role="danger"]:hover {
    background: @danger_soft;
    border-color: @danger;
}
QPushButton[role="accentSoft"] {
    background: @accent_soft;
    color: @accent_soft_text;
    border: 1px solid transparent;
}
QPushButton[role="accentSoft"]:hover {
    border-color: @accent;
}
QPushButton[role="warnSoft"] {
    background: @warn_bg;
    color: @warn_text;
    border: 1px solid transparent;
}
QPushButton[role="warnSoft"]:hover {
    border-color: @warn_border;
}
QPushButton[role="warnSolid"] {
    background: @amber;
    color: #FFFFFF;
    border: 1px solid @amber;
}
QPushButton[role="warnSolid"]:hover {
    background: @warn_border;
    border-color: @warn_border;
}
QPushButton[role="successSoft"] {
    background: @success_soft;
    color: @success_text;
    border: 1px solid transparent;
}
QPushButton[role="successSoft"]:hover {
    border-color: @success;
}
QPushButton[role="successSolid"] {
    background: @success;
    color: #FFFFFF;
    border: 1px solid @success;
}
QPushButton[role="successSolid"]:hover {
    background: @success_text;
    border-color: @success_text;
}
QPushButton[role="dangerSoft"] {
    background: @danger_soft;
    color: @danger;
    border: 1px solid transparent;
}
QPushButton[role="dangerSoft"]:hover {
    border-color: @danger;
}
QPushButton[role="dangerSolid"] {
    background: @danger;
    color: #FFFFFF;
    border: 1px solid @danger;
}
QPushButton[role="dangerSolid"]:hover {
    background: #B91C1C;
    border-color: #B91C1C;
}
QPushButton[cardRow="true"] {
    background: transparent;
    color: @ink;
    border: none;
    border-bottom: 1px solid @gridline;
    border-radius: 6px;
    padding: 8px 12px;
    text-align: left;
    font-weight: 400;
}
QPushButton[cardRow="true"]:hover {
    background: @card_alt;
}
QPushButton:disabled {
    color: @disabled_text;
    background: @disabled_bg;
    border-color: @disabled_border;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit, QPlainTextEdit {
    background: @input_bg;
    color: @ink;
    border: 1px solid @border;
    border-radius: 8px;
    padding: 6px 8px;
    selection-background-color: @accent_soft;
    selection-color: @ink;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border: 1px solid @focus_ring;
}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QPlainTextEdit:disabled {
    background: @disabled_bg;
    color: @disabled_text;
    border-color: @disabled_border;
}
QPlainTextEdit[mono="true"], QTextEdit[mono="true"] {
    font-family: "JetBrains Mono", "IBM Plex Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
}
QComboBox {
    padding-right: 26px;
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    border: none;
    width: 24px;
}
QComboBox::down-arrow {
    image: url("@chevron_down");
    width: 12px;
    height: 12px;
}
QSpinBox, QDoubleSpinBox {
    padding-right: 26px;
}
QSpinBox::up-button, QDoubleSpinBox::up-button {
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 22px;
    background: transparent;
    border: none;
    border-left: 1px solid @border;
    border-bottom: 1px solid @gridline;
    border-top-right-radius: 7px;
    margin: 1px 1px 0 0;
}
QSpinBox::down-button, QDoubleSpinBox::down-button {
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 22px;
    background: transparent;
    border: none;
    border-left: 1px solid @border;
    border-bottom-right-radius: 7px;
    margin: 0 1px 1px 0;
}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {
    background: @card_alt;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
    image: url("@chevron_up");
    width: 10px;
    height: 10px;
}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
    image: url("@chevron_down");
    width: 10px;
    height: 10px;
}
QComboBox QAbstractItemView {
    background: @card;
    color: @ink;
    border: 1px solid @border;
    selection-background-color: @accent_soft;
    selection-color: @ink;
    outline: none;
}
QCheckBox {
    spacing: 8px;
    color: @ink;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid @border_hover;
    border-radius: 4px;
    background: @input_bg;
}
QCheckBox::indicator:checked {
    background: @accent;
    border-color: @accent;
    image: url("@check_icon");
}
QCheckBox::indicator:checked:disabled {
    background: @disabled_text;
    border-color: @disabled_text;
    image: url("@check_icon");
}
QCheckBox::indicator:hover {
    border-color: @focus_ring;
}
QGroupBox {
    background: @card;
    border: 1px solid @border;
    border-radius: 12px;
    margin-top: 12px;
    padding: 20px 16px 16px 16px;
    font-size: 14px;
    font-weight: 600;
    color: @ink;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 16px;
    top: 4px;
    padding: 0 4px;
    color: @ink;
    background: transparent;
}
QListWidget {
    background: @card;
    color: @ink;
    border: 1px solid @border;
    border-radius: 8px;
    padding: 4px;
    outline: none;
}
QListWidget::item {
    color: @ink;
    padding: 6px 10px;
    border-radius: 6px;
    margin: 1px 0;
}
QListWidget::item:hover:!selected {
    background: @row_hover;
}
QListWidget::item:selected {
    background: @accent_soft;
    color: @accent_soft_text;
}
QTableWidget {
    background: @card;
    alternate-background-color: @card_alt;
    color: @ink;
    border: 1px solid @border;
    border-radius: 8px;
    gridline-color: @gridline;
    selection-background-color: @accent_soft;
    selection-color: @ink;
    outline: none;
}
QTableWidget::item {
    padding: 6px 8px;
    border: none;
}
QTableCornerButton::section {
    background: @card_alt;
    border: none;
    border-bottom: 1px solid @border;
}
QHeaderView {
    background: @card_alt;
    border: none;
}
QHeaderView::section {
    background: @card_alt;
    color: @muted;
    border: none;
    border-bottom: 1px solid @border;
    padding: 8px 8px;
    font-size: 12px;
    font-weight: 500;
    text-align: left;
}
QTabWidget::pane {
    border: none;
    background: transparent;
    top: -1px;
}
QTabWidget::tab-bar {
    alignment: left;
}
QTabBar {
    border-bottom: 1px solid @border;
}
QTabBar::tab {
    background: transparent;
    color: @muted;
    border: none;
    border-bottom: 2px solid transparent;
    padding: 8px 16px;
    margin-right: 4px;
    font-size: 13px;
    font-weight: 500;
}
QTabBar::tab:selected {
    color: @accent_soft_text;
    border-bottom: 2px solid @accent;
    font-weight: 600;
}
QTabBar::tab:hover:!selected {
    color: @ink;
}
QScrollArea {
    background: transparent;
    border: none;
}
QScrollArea > QWidget > QWidget {
    background: transparent;
}
QScrollArea#pdfScroll {
    background: @canvas_bg;
    border: 1px solid @border;
    border-top: none;
    border-bottom-left-radius: 8px;
    border-bottom-right-radius: 8px;
}
QScrollArea#pdfScroll > QWidget > QWidget {
    background: @canvas_bg;
}
QWidget#pdfToolbar {
    background: @card;
    border: 1px solid @border;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
}
QWidget#pdfToolbar QPushButton[pdfIcon="true"] {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 0px;
    min-width: 26px;
    max-width: 26px;
    min-height: 26px;
    max-height: 26px;
}
QWidget#pdfToolbar QPushButton[pdfIcon="true"]:hover:!disabled {
    background: @card_alt;
    border-color: @border;
}
QWidget#pdfToolbar QPushButton[pdfIcon="true"]:disabled {
    background: transparent;
    border-color: transparent;
}
QWidget#pdfToolbar QPushButton[pdfToggle="true"] {
    background: transparent;
    color: @muted;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 0px 6px;
    min-height: 26px;
    max-height: 26px;
    font-size: 11px;
    font-weight: 500;
}
QWidget#pdfToolbar QPushButton[pdfToggle="true"]:hover:!checked:!disabled {
    background: @card_alt;
    color: @ink;
    border-color: @border;
}
QWidget#pdfToolbar QPushButton[pdfToggle="true"]:checked {
    background: @accent_soft;
    color: @accent_soft_text;
    border-color: @accent;
}
QWidget#pdfToolbar QPushButton[pdfToggle="true"]:disabled {
    color: @disabled_text;
    background: transparent;
    border-color: transparent;
}
QWidget#pdfToolbar QLineEdit#pdfPageInput {
    background: @input_bg;
    color: @ink;
    border: 1px solid @border;
    border-radius: 6px;
    padding: 0px 4px;
    min-height: 24px;
    max-height: 24px;
    font-family: "JetBrains Mono", "IBM Plex Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
}
QWidget#pdfToolbar QLineEdit#pdfPageInput:focus {
    border-color: @focus_ring;
}
QWidget#pdfToolbar QLabel#pdfMeta {
    color: @muted;
    font-family: "JetBrains Mono", "IBM Plex Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
    padding: 0px 2px;
}
QWidget#pdfToolbar QPushButton[role="secondary"] {
    padding: 0px 6px;
    min-height: 26px;
    max-height: 26px;
    font-size: 11px;
    border-radius: 6px;
}
QFrame#pdfDivider {
    background: @border;
    border: none;
    min-width: 1px;
    max-width: 1px;
    min-height: 16px;
    max-height: 16px;
}
QLabel#pdfCanvas {
    color: @muted;
    background: transparent;
}
QWidget#wizardNav {
    background: @card;
    border-top: 1px solid @border;
}
QSplitter::handle {
    background: transparent;
}
QSplitter::handle:horizontal {
    width: 8px;
}
QSplitter::handle:vertical {
    height: 8px;
}
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px 0;
    border: none;
}
QScrollBar::handle:vertical {
    background: @scroll_handle;
    border-radius: 4px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover {
    background: @scroll_handle_hover;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
    height: 0;
    border: none;
}
QScrollBar:horizontal {
    background: transparent;
    height: 8px;
    margin: 0 2px;
    border: none;
}
QScrollBar::handle:horizontal {
    background: @scroll_handle;
    border-radius: 4px;
    min-width: 28px;
}
QScrollBar::handle:horizontal:hover {
    background: @scroll_handle_hover;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: transparent;
    width: 0;
    border: none;
}
QProgressBar {
    background: @card_alt;
    border: none;
    border-radius: 3px;
    max-height: 6px;
}
QProgressBar::chunk {
    background: @accent;
    border-radius: 3px;
}
QProgressBar[tone="warn"]::chunk {
    background: @amber;
}
QProgressBar[tone="success"]::chunk {
    background: @success;
}
QProgressBar[tone="danger"]::chunk {
    background: @danger;
}
QProgressBar[tone="neutral"]::chunk {
    background: @subtle;
}
QToolTip {
    background: @sidebar;
    color: @sidebar_text;
    border: 1px solid @tooltip_border;
    padding: 4px 8px;
    font-size: 12px;
}
QMessageBox {
    background: @paper;
}
"""


def active_mode() -> str:
    return _ACTIVE_MODE


def active_palette() -> Dict[str, str]:
    return PALETTES.get(_ACTIVE_MODE, PALETTES["light"])


def score_tone(score: Any, threshold: float = 0.85) -> str:
    """Pita warna skor: hijau (tinggi), kuning (sedang), merah (rendah)."""
    if score is None:
        return "neutral"
    try:
        value = float(score)
    except (TypeError, ValueError):
        return "neutral"
    try:
        limit = float(threshold)
    except (TypeError, ValueError):
        limit = 0.85
    limit = max(0.0, min(1.0, limit))
    if value >= limit:
        return "success"
    if value >= max(0.0, limit - 0.15):
        return "warn"
    return "danger"


def score_band_label(score: Any, threshold: float = 0.85) -> str:
    """Label singkat untuk pita skor AI."""
    return {
        "success": "Keyakinan tinggi",
        "warn": "Keyakinan sedang",
        "danger": "Keyakinan rendah",
        "neutral": "Belum tersedia",
    }[score_tone(score, threshold)]


def build_stylesheet(mode: str = "light") -> str:
    palette = PALETTES.get(mode, PALETTES["light"])
    css = _STYLESHEET
    # Ganti token terpanjang lebih dulu agar @accent tidak memotong @accent_soft.
    for token in sorted(palette, key=len, reverse=True):
        css = css.replace(f"@{token}", palette[token])
    css = css.replace("@check_icon", _CHECK_ICON_URL)
    suffix = "dark" if mode == "dark" else "light"
    css = css.replace("@chevron_up", (_ASSETS_DIR / f"chevron_up_{suffix}.svg").as_posix())
    css = css.replace("@chevron_down", (_ASSETS_DIR / f"chevron_down_{suffix}.svg").as_posix())
    return css


def apply_theme(app: Any, mode: Optional[str] = None) -> str:
    global _ACTIVE_MODE
    from PySide6.QtGui import QFont

    raw_mode = mode if mode is not None else load_public_settings().get("theme", "light")
    normalized = str(raw_mode or "light").strip().lower()
    active = normalized if normalized in PALETTES else "light"
    _ACTIVE_MODE = active

    font = QFont("Inter", 10)
    font.setStyleHint(QFont.StyleHint.SansSerif)
    app.setFont(font)
    app.setStyleSheet(build_stylesheet(active))
    return active
