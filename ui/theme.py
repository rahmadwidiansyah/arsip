"""Tema visual aplikasi desktop OCR Arsip (light & dark)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from core.settings import load_public_settings

_ASSETS_DIR = Path(__file__).resolve().parent / "assets"
_CHECK_ICON_URL = (_ASSETS_DIR / "check_white.svg").as_posix()

# Token desain PR 3 (biru TVRI). Semua warna halaman harus lewat token ini;
# hex tidak boleh tersebar di luar modul ini. Aturan mode terang: tidak ada
# bidang besar #FFFFFF; canvas selalu lebih gelap dari kartu; putih penuh hanya
# untuk teks/ikon di atas warna pekat.
PALETTES: Dict[str, Dict[str, str]] = {
    "light": {
        "navy": "#1F3566",
        "ink": "#1C2436",
        "muted": "#505B75",
        "subtle": "#5C6880",
        "paper": "#E4E7EE",
        "card": "#F2F4F8",
        "card_alt": "#E9EDF4",
        "input_bg": "#FAFBFD",
        "canvas_bg": "#E4E7EE",
        "border": "#CDD3E0",
        "border_hover": "#B4BDD0",
        "gridline": "#DCE1EB",
        "scrim": "rgba(28, 36, 54, 0.28)",
        "sidebar": "#1F3566",
        "sidebar_border": "rgba(255, 255, 255, 0.10)",
        "sidebar_hover": "rgba(255, 255, 255, 0.08)",
        "sidebar_active": "rgba(255, 255, 255, 0.94)",
        "sidebar_active_text": "#1F3566",
        "sidebar_text": "#E8ECF6",
        "sidebar_muted": "#AEBAD6",
        "accent": "#2F55A4",
        "accent_hover": "#274686",
        "accent_soft": "#D9E1F5",
        "accent_soft_text": "#27468A",
        "accent_ghost": "rgba(47, 85, 164, 0.08)",
        "on_primary": "#FFFFFF",
        "table_header": "#3B5A93",
        "table_header_text": "#FFFFFF",
        "action_green": "#1F7556",
        "action_teal": "#0F7280",
        "action_red": "#B23A4C",
        "action_icon": "#FFFFFF",
        "amber": "#B87A00",
        "gold": "#F59E0B",
        "warn_bg": "#F5E6C4",
        "warn_border": "#E0C68A",
        "warn_text": "#7A4700",
        "danger": "#96293A",
        "danger_soft": "#F3D9DD",
        "danger_border": "#E2B4BC",
        "success": "#135C41",
        "success_soft": "#D3EBDF",
        "success_text": "#135C41",
        "disabled_text": "#8A93A6",
        "disabled_bg": "#E9ECF2",
        "disabled_border": "#D5DAE4",
        "tooltip_border": "#3A445C",
        "scroll_handle": "rgba(28, 36, 54, 0.24)",
        "scroll_handle_hover": "rgba(28, 36, 54, 0.38)",
        "focus_ring": "#2F55A4",
        "row_hover": "#E9ECF3",
        "on_sidebar": "#FFFFFF",
        "sidebar_warn": "#FCD34D",
        "danger_solid": "#96293A",
        "danger_solid_hover": "#7A2030",
        "on_danger_solid": "#FFFFFF",
        "success_solid": "#135C41",
        "success_solid_hover": "#0E4A33",
        "on_success_solid": "#FFFFFF",
        "warn_solid": "#9A6400",
        "warn_solid_hover": "#7F4F00",
        "on_warn_solid": "#FFFFFF",
        "sidebar_card_bg": "rgba(255, 255, 255, 0.04)",
        "filter_hover_overlay": "rgba(255, 255, 255, 0.10)",
        "action_border_hover": "rgba(255, 255, 255, 0.45)",
    },
    "dark": {
        "navy": "#17213C",
        "ink": "#E3E8F2",
        "muted": "#9DA8C0",
        "subtle": "#8A94AC",
        "paper": "#12151D",
        "card": "#1A1F2B",
        "card_alt": "#202737",
        "input_bg": "#222938",
        "canvas_bg": "#12151D",
        "border": "#2E374A",
        "border_hover": "#3C465E",
        "gridline": "#252D3E",
        "scrim": "rgba(0, 0, 0, 0.55)",
        "sidebar": "#17213C",
        "sidebar_border": "rgba(255, 255, 255, 0.10)",
        "sidebar_hover": "rgba(255, 255, 255, 0.08)",
        "sidebar_active": "rgba(255, 255, 255, 0.90)",
        "sidebar_active_text": "#17213C",
        "sidebar_text": "#DDE3F0",
        "sidebar_muted": "#93A0BE",
        "accent": "#8AA9EC",
        "accent_hover": "#9FB8F0",
        "accent_soft": "#222F52",
        "accent_soft_text": "#A9C0F2",
        "accent_ghost": "rgba(138, 169, 236, 0.14)",
        "on_primary": "#0E1424",
        "table_header": "#2A3B66",
        "table_header_text": "#E3E8F2",
        "action_green": "#1F7556",
        "action_teal": "#0F7280",
        "action_red": "#B23A4C",
        "action_icon": "#FFFFFF",
        "amber": "#D9A93F",
        "gold": "#F0C976",
        "warn_bg": "#3D3016",
        "warn_border": "#5C4A20",
        "warn_text": "#F0C976",
        "danger": "#F2A5B0",
        "danger_soft": "#42202A",
        "danger_border": "#6B3441",
        "success": "#8FD9BA",
        "success_soft": "#183A2E",
        "success_text": "#8FD9BA",
        "disabled_text": "#6E7890",
        "disabled_bg": "#1A1F2B",
        "disabled_border": "#2E374A",
        "tooltip_border": "#3A445C",
        "scroll_handle": "rgba(227, 232, 242, 0.20)",
        "scroll_handle_hover": "rgba(227, 232, 242, 0.32)",
        "focus_ring": "#8AA9EC",
        "row_hover": "#202737",
        "on_sidebar": "#FFFFFF",
        "sidebar_warn": "#F0C976",
        "danger_solid": "#F2A5B0",
        "danger_solid_hover": "#F8BEC6",
        "on_danger_solid": "#2A1015",
        "success_solid": "#8FD9BA",
        "success_solid_hover": "#ADE6D0",
        "on_success_solid": "#0D2A20",
        "warn_solid": "#D9A93F",
        "warn_solid_hover": "#E7BF66",
        "on_warn_solid": "#2A1D05",
        "sidebar_card_bg": "rgba(255, 255, 255, 0.04)",
        "filter_hover_overlay": "rgba(255, 255, 255, 0.10)",
        "action_border_hover": "rgba(255, 255, 255, 0.45)",
    },
}

_ACTIVE_MODE: str = "light"
PALETTE: Dict[str, str] = PALETTES["light"]

_STYLESHEET = """
* {
    font-family: "Plus Jakarta Sans", "Noto Sans", "Segoe UI", "DejaVu Sans", sans-serif;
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
    border-top-right-radius: 20px;
    border-bottom-right-radius: 20px;
}
QLabel#brandEyebrow {
    color: @sidebar_muted;
    font-size: 12px;
    font-weight: 500;
}
QLabel#brandTitle {
    color: @on_sidebar;
    font-size: 20px;
    font-weight: 600;
}
QLabel#brandSubtitle {
    color: @sidebar_muted;
    font-size: 12px;
}
QLabel#sidebarSection {
    color: @sidebar_muted;
    font-size: 12px;
    font-weight: 500;
    padding: 16px 8px 4px 8px;
}
QPushButton[nav="true"] {
    background: transparent;
    color: @sidebar_text;
    border: 1px solid transparent;
    border-radius: 17px;
    padding: 8px 12px;
    text-align: left;
    font-size: 13px;
    font-weight: 400;
}
QPushButton[nav="true"]:hover {
    background: @sidebar_hover;
    color: @on_sidebar;
}
QPushButton[nav="true"]:checked {
    background: @sidebar_active;
    border: 1px solid transparent;
    color: @sidebar_active_text;
    font-weight: 600;
}
QPushButton[nav="true"][collapsed="true"] {
    padding: 8px;
    text-align: center;
}
QPushButton[role="sidebar"] {
    background: transparent;
    color: @sidebar_text;
    border: 1px solid @sidebar_border;
    border-radius: 17px;
    padding: 8px 12px;
    text-align: left;
    font-size: 13px;
    font-weight: 400;
}
QPushButton[role="sidebar"]:hover {
    background: @sidebar_hover;
    color: @on_sidebar;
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
    color: @on_sidebar;
}
QFrame#sidebarStatusCard {
    background: @sidebar_card_bg;
    border: 1px solid @sidebar_border;
    border-radius: 10px;
}
QFrame#sidebarStatusCard QLabel {
    color: @sidebar_text;
    font-size: 12px;
}
QLabel#sidebarStatusMuted {
    color: @sidebar_muted;
    font-size: 12px;
}
QLabel#sidebarStatusMuted[tone="warn"] {
    color: @sidebar_warn;
}
QLabel#pageTitle {
    font-size: 22px;
    font-weight: 600;
    color: @ink;
}
QLabel#pageSubtitle {
    font-size: 13px;
    color: @muted;
}
QWidget#moduleTabBar {
    border-bottom: none;
    background: transparent;
}
QPushButton[segment="true"] {
    background: transparent;
    color: @muted;
    border: 1px solid transparent;
    border-radius: 16px;
    padding: 6px 16px;
    font-size: 13px;
    font-weight: 500;
}
QPushButton[segment="true"]:hover:!checked {
    background: @card;
    color: @ink;
    border-color: @border;
}
QPushButton[segment="true"]:checked {
    background: @accent_soft;
    color: @accent_soft_text;
    border-color: @accent;
    font-weight: 600;
}
QFrame[card="true"] {
    background: @card;
    border: 1px solid @border;
    border-radius: 16px;
}
/* Tabel di dalam kartu tidak perlu bingkai kedua (kartu sudah membingkai). */
QFrame[card="true"] QTableWidget, QFrame[card="true"] QTableView {
    border: none;
}
QFrame[card="true"][clickable="true"]:hover {
    background: @row_hover;
    border-color: @border_hover;
}
/* Beranda: kartu ringkasan modul (dapat diklik, hover, focus ring). */
QFrame[moduleCard="true"] {
    background: @card;
    border: 1px solid @border;
    border-radius: 16px;
    padding: 14px 16px;
}
QFrame[moduleCard="true"]:hover {
    border-color: @border_hover;
}
QFrame[moduleCard="true"]:focus {
    border-color: @focus_ring;
}
QLabel[cardName="true"] {
    font-size: 13px;
    font-weight: 600;
    color: @ink;
    background: transparent;
}
QLabel[cardValue="true"] {
    font-size: 22px;
    font-weight: 700;
    color: @ink;
    background: transparent;
}
/* Beranda: tab filter pil (wadah background tab, tombol aktif = field). */
QWidget#filterTabs {
    background: @table_header;
    border-radius: 18px;
}
QWidget#filterTabs QPushButton[filterTab="true"] {
    background: transparent;
    color: @table_header_text;
    border: 1px solid transparent;
    border-radius: 15px;
    padding: 5px 16px;
    font-size: 13px;
    font-weight: 500;
}
QWidget#filterTabs QPushButton[filterTab="true"]:hover:!checked {
    background: @filter_hover_overlay;
}
QWidget#filterTabs QPushButton[filterTab="true"]:checked {
    background: @input_bg;
    color: @ink;
    border-color: transparent;
    font-weight: 700;
}
/* Beranda: kotak cari dokumen (pil). */
QLineEdit[search="true"] {
    background: @input_bg;
    border: 1px solid @border;
    border-radius: 16px;
    padding: 7px 14px;
}
QLineEdit[search="true"]:focus {
    border-color: @focus_ring;
}
QLabel[sectionTitle="true"] {
    font-size: 15px;
    font-weight: 600;
    color: @ink;
}
QLabel[cardTitle="true"] {
    font-size: 15px;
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
    border-radius: 10px;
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
    border-radius: 12px;
    padding: 4px 10px;
    font-size: 12px;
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
    border-radius: 10px;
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
    border-radius: 12px;
    padding: 4px 10px;
    font-size: 12px;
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
    border-radius: 10px;
}
QFrame#warningBanner QLabel {
    color: @warn_text;
}
QLabel#warningIcon {
    background: @warn_border;
    color: @warn_text;
    border-radius: 12px;
    font-weight: 600;
    font-size: 13px;
}
QLabel[flagBanner="true"] {
    background: @warn_bg;
    color: @warn_text;
    border: 1px solid @warn_border;
    border-radius: 10px;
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
    border-radius: 10px;
}
QFrame#updateBanner QLabel {
    color: @ink;
}
QFrame#updateBanner QProgressBar {
    border: 1px solid @border;
    border-radius: 4px;
    background: @card_alt;
    text-align: center;
    font-size: 12px;
    color: @ink;
}
QFrame#updateBanner QProgressBar::chunk {
    background: @accent;
}
QLabel[busyBanner="true"] {
    background: @accent_soft;
    color: @accent_soft_text;
    border: 1px solid @border;
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 12px;
}
QPushButton {
    border-radius: 10px;
    padding: 6px 12px;
    font-weight: 500;
    min-height: 20px;
}
QPushButton[role="primary"] {
    background: @accent;
    color: @on_primary;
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
    background: @warn_solid;
    color: @on_warn_solid;
    border: 1px solid @warn_solid;
}
QPushButton[role="warnSolid"]:hover {
    background: @warn_solid_hover;
    border-color: @warn_solid_hover;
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
    background: @success_solid;
    color: @on_success_solid;
    border: 1px solid @success_solid;
}
QPushButton[role="successSolid"]:hover {
    background: @success_solid_hover;
    border-color: @success_solid_hover;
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
    background: @danger_solid;
    color: @on_danger_solid;
    border: 1px solid @danger_solid;
}
QPushButton[role="dangerSolid"]:hover {
    background: @danger_solid_hover;
    border-color: @danger_solid_hover;
}
QPushButton[role="actionGreen"] {
    background: @action_green;
    color: @action_icon;
    border: 1px solid @action_green;
}
QPushButton[role="actionGreen"]:hover {
    border-color: @action_border_hover;
}
QPushButton[role="actionTeal"] {
    background: @action_teal;
    color: @action_icon;
    border: 1px solid @action_teal;
}
QPushButton[role="actionTeal"]:hover {
    border-color: @action_border_hover;
}
QPushButton[role="actionRed"] {
    background: @action_red;
    color: @action_icon;
    border: 1px solid @action_red;
}
QPushButton[role="actionRed"]:hover {
    border-color: @action_border_hover;
}
QPushButton[tableAction="true"] {
    border-radius: 8px;
    padding: 2px 12px;
    font-size: 12px;
}
QLabel[errorText="true"] {
    font-size: 12px;
    color: @danger;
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
    border-radius: 10px;
    padding: 6px 8px;
    selection-background-color: @accent_soft;
    selection-color: @ink;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border: 1px solid @focus_ring;
}
QLineEdit[invalid="true"] {
    border: 1px solid @danger;
    background: @danger_soft;
}
QLineEdit[invalid="true"]:focus {
    border-color: @danger;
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
    border-radius: 10px;
    padding: 4px;
    selection-background-color: @accent_soft;
    selection-color: @accent_soft_text;
    outline: none;
}
QComboBox QAbstractItemView::item {
    min-height: 26px;
    padding: 4px 8px;
    border-radius: 6px;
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
    border-radius: 16px;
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
    border-radius: 10px;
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
QTableWidget, QTableView {
    background: @card;
    alternate-background-color: @card_alt;
    color: @ink;
    border: 1px solid @border;
    border-radius: 16px;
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
    background: @table_header;
    border: none;
    border-top-left-radius: 15px;
}
QHeaderView {
    background: @table_header;
    border: none;
}
QHeaderView::section {
    background: @table_header;
    color: @table_header_text;
    border: none;
    border-bottom: 1px solid @border;
    padding: 10px 8px;
    font-size: 12px;
    font-weight: 600;
    text-align: left;
}
QHeaderView::section:first {
    border-top-left-radius: 15px;
}
QHeaderView::section:last {
    border-top-right-radius: 15px;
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
    border: 1px solid transparent;
    border-radius: 15px;
    padding: 6px 16px;
    margin-right: 4px;
    font-size: 13px;
    font-weight: 500;
}
QTabBar::tab:selected {
    background: @accent_soft;
    color: @accent_soft_text;
    border-color: @accent;
    font-weight: 600;
}
QTabBar::tab:hover:!selected {
    color: @ink;
    background: @card;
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
    border-bottom-left-radius: 16px;
    border-bottom-right-radius: 16px;
}
QScrollArea#pdfScroll > QWidget > QWidget {
    background: @canvas_bg;
}
QWidget#pdfToolbar {
    background: @card;
    border: 1px solid @border;
    border-top-left-radius: 16px;
    border-top-right-radius: 16px;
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
    font-size: 12px;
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
    font-size: 12px;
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


_font_files_loaded = False


def load_application_fonts() -> None:
    """Muat font lokal (Plus Jakarta Sans, OFL) sekali per proses."""
    global _font_files_loaded
    if _font_files_loaded:
        return
    from PySide6.QtGui import QFontDatabase

    fonts_dir = _ASSETS_DIR / "fonts"
    for path in sorted(fonts_dir.glob("*.ttf")) if fonts_dir.exists() else []:
        QFontDatabase.addApplicationFont(str(path))
    _font_files_loaded = True


def app_font_family() -> str:
    return "Plus Jakarta Sans"


def resolve_system_mode() -> str:
    """Mode terang/gelap dari preferensi sistem (ikon 'Ikut sistem')."""
    try:
        from PySide6.QtGui import QGuiApplication

        hints = QGuiApplication.styleHints()
        scheme = hints.colorScheme()
        name = str(getattr(scheme, "name", scheme) or "")
        return "dark" if "dark" in name.lower() else "light"
    except Exception:  # noqa: BLE001
        return "light"


def apply_theme(app: Any, mode: Optional[str] = None) -> str:
    """Terapkan tema. ``mode``: 'light', 'dark', atau 'system' (ikuti sistem).

    Nilai yang disimpan/dikembalikan adalah mode yang diminta; palet efektif
    untuk 'system' diresolusi ke terang/gelap saat ini.
    """
    global _ACTIVE_MODE
    from PySide6.QtGui import QFont

    raw_mode = mode if mode is not None else load_public_settings().get("theme", "light")
    normalized = str(raw_mode or "light").strip().lower()
    if normalized not in ("light", "dark", "system"):
        normalized = "light"

    load_application_fonts()
    effective = resolve_system_mode() if normalized == "system" else normalized
    _ACTIVE_MODE = effective

    font = QFont(app_font_family(), 10)
    font.setStyleHint(QFont.StyleHint.SansSerif)
    app.setFont(font)
    app.setStyleSheet(build_stylesheet(effective))
    return normalized
