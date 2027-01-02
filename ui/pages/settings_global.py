"""Halaman Pengaturan Global: akun AI, katalog model, dan routing."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
    QApplication,
)

from core.backup import create_backup_archive, restore_backup_archive
from core.paths import CONFIG_DIR, DATA_DIR
from core.secrets import secret_backend_status
from core.settings import load_public_settings, save_settings as save_core_settings
from core.engine.llm.pool import manager as ai_manager
from core.engine.llm.pool.resolver import resolve as routing_resolve
from core.engine.notifications import (
    get_public_settings as telegram_get_public_settings,
    save_settings as telegram_save_settings,
    test_connection as telegram_test_connection,
)
from core.engine.ocr_processor import _get_ocr_engine
from ui.async_utils import FunctionTask, submit_task
from ui.pages.ai_account_dialog import AccountDialog
from ui.theme import ROW_HEIGHT, active_palette, apply_theme
from ui.widgets.google_connection import GoogleConnectionCard


def _set_tone(widget: QWidget, tone: str) -> None:
    widget.setProperty("tone", tone)
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def _form_field(label: str, widget: QWidget, helper: str = "") -> QWidget:
    container = QWidget()
    layout = QVBoxLayout(container)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)
    title = QLabel(label)
    title.setProperty("fieldLabel", True)
    layout.addWidget(title)
    layout.addWidget(widget)
    if helper:
        note = QLabel(helper)
        note.setProperty("helper", True)
        note.setWordWrap(True)
        layout.addWidget(note)
    return container


def _status_text(account: Dict[str, Any]) -> tuple[str, str]:
    pal = active_palette()
    if not account.get("is_active"):
        return "Nonaktif", pal["muted"]
    if not account.get("is_valid") or account.get("health_status") == "invalid":
        return "Perlu diperbaiki", pal["danger"]
    if account.get("in_cooldown"):
        return "Jeda sementara", pal["warn_text"]
    health = str(account.get("health_status") or "unknown")
    if health == "healthy":
        return "Sehat", pal["success_text"]
    if health in {"degraded", "unavailable"}:
        return "Terganggu", pal["warn_text"]
    if health == "rate_limited":
        return "Dibatasi", pal["warn_text"]
    return "Siap", pal["accent_soft_text"]


def probe_ocr_engine() -> Dict[str, Any]:
    """Periksa kesiapan mesin OCR tanpa memproses halaman (aman dipanggil di thread)."""
    try:
        _engine, api = _get_ocr_engine()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "api": "", "detail": str(exc)}
    return {"ok": True, "api": api, "detail": f"Mesin OCR {api} siap dipakai."}


class SettingsGlobalPage(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("settingsGlobalPage")
        self._accounts: List[Dict[str, Any]] = []
        self._models: List[Dict[str, Any]] = []
        self._tasks: Set[FunctionTask] = set()
        self._busy = False
        self._populating_models = False
        self._build_ui()
        self.refresh_all()

    # ---------- Konstruksi UI ----------
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        content = QWidget()
        scroll.setWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 8, 12)
        layout.setSpacing(16)

        layout.addWidget(self._build_secret_card())

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_accounts_tab(), "Akun dan Model")
        self.tabs.addTab(self._build_routing_tab(), "Routing AI")
        self.tabs.addTab(self._build_telegram_tab(), "Notifikasi Telegram")
        self.tabs.addTab(self._build_theme_tab(), "Tampilan, OCR dan Data")
        layout.addWidget(self.tabs)

        self.activity_label = QLabel("Siap")
        self.activity_label.setProperty("tone", "muted")
        self.activity_label.setWordWrap(True)
        layout.addWidget(self.activity_label)
        layout.addStretch(1)

    def _build_secret_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("card", True)
        row = QHBoxLayout(card)
        row.setContentsMargins(20, 16, 20, 16)
        row.setSpacing(16)

        text_box = QVBoxLayout()
        text_box.setSpacing(4)
        title = QLabel("Penyimpanan kunci API")
        title.setProperty("sectionTitle", True)
        self.secret_detail_label = QLabel("")
        self.secret_detail_label.setProperty("helper", True)
        self.secret_detail_label.setWordWrap(True)
        text_box.addWidget(title)
        text_box.addWidget(self.secret_detail_label)
        row.addLayout(text_box, 1)

        self.secret_badge = QLabel("Memeriksa")
        self.secret_badge.setObjectName("secretBadge")
        self.secret_badge.setProperty("tone", "warn")
        self.secret_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.secret_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        return card

    def _build_accounts_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 16, 0, 0)
        layout.setSpacing(16)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.add_btn = QPushButton("Tambah akun")
        self.add_btn.setProperty("role", "primary")
        self.add_btn.clicked.connect(self._add_account_clicked)
        self.edit_btn = QPushButton("Ubah")
        self.edit_btn.setProperty("role", "secondary")
        self.edit_btn.clicked.connect(self._edit_account_clicked)
        self.delete_btn = QPushButton("Hapus")
        self.delete_btn.setProperty("role", "danger")
        self.delete_btn.clicked.connect(self._delete_account_clicked)
        self.test_btn = QPushButton("Tes koneksi")
        self.test_btn.setProperty("role", "secondary")
        self.test_btn.clicked.connect(self._test_account_clicked)
        self.discover_btn = QPushButton("Cari model")
        self.discover_btn.setProperty("role", "secondary")
        self.discover_btn.setToolTip(
            "Ambil katalog model terbaru dari provider akun terpilih."
        )
        self.discover_btn.clicked.connect(self._discover_clicked)
        self.refresh_btn = QPushButton("Muat ulang")
        self.refresh_btn.setProperty("role", "ghost")
        self.refresh_btn.clicked.connect(self.refresh_all)
        for button in (
            self.add_btn,
            self.edit_btn,
            self.delete_btn,
            self.test_btn,
            self.discover_btn,
        ):
            toolbar.addWidget(button)
        toolbar.addStretch(1)
        toolbar.addWidget(self.refresh_btn)
        layout.addLayout(toolbar)

        accounts_card = QFrame()
        accounts_card.setProperty("card", True)
        accounts_layout = QVBoxLayout(accounts_card)
        accounts_layout.setContentsMargins(16, 16, 16, 16)
        accounts_layout.setSpacing(8)

        header = QHBoxLayout()
        accounts_title = QLabel("Akun AI")
        accounts_title.setProperty("sectionTitle", True)
        self.accounts_count_label = QLabel("")
        self.accounts_count_label.setProperty("helper", True)
        header.addWidget(accounts_title)
        header.addStretch(1)
        header.addWidget(self.accounts_count_label)
        accounts_layout.addLayout(header)

        self.accounts_empty = QLabel(
            "Belum ada akun AI. Tambahkan akun Gemini atau OpenAI-compatible untuk mulai memakai AI."
        )
        self.accounts_empty.setProperty("helper", True)
        self.accounts_empty.setWordWrap(True)
        accounts_layout.addWidget(self.accounts_empty)

        self.accounts_table = QTableWidget(0, 6)
        self.accounts_table.setHorizontalHeaderLabels(
            ["Akun", "Provider", "Status", "Model", "Prioritas", "Kunci"]
        )
        self.accounts_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.accounts_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.accounts_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.accounts_table.verticalHeader().setVisible(False)
        self.accounts_table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        self.accounts_table.setShowGrid(False)
        self.accounts_table.setAlternatingRowColors(True)
        self.accounts_table.setWordWrap(False)
        self.accounts_table.setMinimumHeight(180)
        header_view = self.accounts_table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in range(1, 6):
            header_view.setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents
            )
        self.accounts_table.itemSelectionChanged.connect(self._on_account_selected)
        accounts_layout.addWidget(self.accounts_table)
        layout.addWidget(accounts_card)

        models_card = QFrame()
        models_card.setProperty("card", True)
        models_layout = QVBoxLayout(models_card)
        models_layout.setContentsMargins(16, 16, 16, 16)
        models_layout.setSpacing(8)

        models_header = QHBoxLayout()
        models_title = QLabel("Model akun terpilih")
        models_title.setProperty("sectionTitle", True)
        self.models_filter = QLineEdit()
        self.models_filter.setPlaceholderText("Cari model")
        self.models_filter.setMaximumWidth(240)
        self.models_filter.textChanged.connect(self._apply_model_filter)
        models_header.addWidget(models_title)
        models_header.addStretch(1)
        models_header.addWidget(self.models_filter)
        models_layout.addLayout(models_header)

        self.models_empty = QLabel("Pilih akun untuk melihat daftar model.")
        self.models_empty.setProperty("helper", True)
        self.models_empty.setWordWrap(True)
        models_layout.addWidget(self.models_empty)

        self.models_table = QTableWidget(0, 5)
        self.models_table.setHorizontalHeaderLabels(
            ["Model", "Status", "Kategori", "Gratis", "Aktif"]
        )
        self.models_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.models_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.models_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.models_table.verticalHeader().setVisible(False)
        self.models_table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        self.models_table.setShowGrid(False)
        self.models_table.setAlternatingRowColors(True)
        self.models_table.setMinimumHeight(220)
        model_header = self.models_table.horizontalHeader()
        model_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in range(1, 5):
            model_header.setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents
            )
        self.models_table.itemChanged.connect(self._on_model_item_changed)
        self.models_table.itemClicked.connect(self._on_model_item_clicked)
        models_layout.addWidget(self.models_table)
        layout.addWidget(models_card)

        self._update_action_buttons()
        return page

    def _build_routing_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 16, 0, 0)
        layout.setSpacing(16)

        card = QFrame()
        card.setProperty("card", True)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 16, 16, 16)
        card_layout.setSpacing(12)

        title = QLabel("Kebijakan routing model")
        title.setProperty("sectionTitle", True)
        card_layout.addWidget(title)

        self.routing_mode_combo = QComboBox()
        self.routing_mode_combo.addItem("Otomatis — pilih kandidat terbaik", "auto")
        self.routing_mode_combo.addItem("Manual — utamakan pilihan utama", "manual")
        card_layout.addWidget(
            _form_field(
                "Mode routing",
                self.routing_mode_combo,
                "Mode manual mencoba akun/model utama lebih dahulu, lalu cadangan.",
            )
        )

        self.routing_policy_combo = QComboBox()
        self.routing_policy_combo.addItem("Utamakan model gratis", "free_first")
        self.routing_policy_combo.addItem("Hanya model gratis", "free_only")
        self.routing_policy_combo.addItem("Semua model", "any")
        card_layout.addWidget(
            _form_field(
                "Kebijakan model",
                self.routing_policy_combo,
                "Model gratis diprioritaskan sebelum model berbayar.",
            )
        )

        self.routing_allow_paid_check = QCheckBox(
            "Izinkan model berbayar sebagai cadangan"
        )
        card_layout.addWidget(self.routing_allow_paid_check)

        counts_row = QHBoxLayout()
        counts_row.setSpacing(16)
        self.routing_max_candidates_spin = QSpinBox()
        self.routing_max_candidates_spin.setRange(1, 12)
        self.routing_max_candidates_spin.setValue(12)
        self.routing_max_attempts_spin = QSpinBox()
        self.routing_max_attempts_spin.setRange(1, 12)
        self.routing_max_attempts_spin.setValue(12)
        counts_row.addWidget(
            _form_field("Maks. kandidat", self.routing_max_candidates_spin), 1
        )
        counts_row.addWidget(
            _form_field("Maks. percobaan", self.routing_max_attempts_spin), 1
        )
        card_layout.addLayout(counts_row)

        self.routing_primary_provider_combo = QComboBox()
        self.routing_primary_provider_combo.addItem("Otomatis", "")
        self.routing_primary_provider_combo.addItem("Gemini", "gemini")
        self.routing_primary_provider_combo.addItem(
            "OpenAI-compatible", "openai_compatible"
        )
        card_layout.addWidget(
            _form_field("Provider utama (manual)", self.routing_primary_provider_combo)
        )

        self.routing_primary_model_edit = QLineEdit()
        self.routing_primary_model_edit.setPlaceholderText("mis. gemini-2.5-flash")
        card_layout.addWidget(
            _form_field("Model utama (manual)", self.routing_primary_model_edit)
        )

        self.routing_fallback_edit = QLineEdit()
        self.routing_fallback_edit.setPlaceholderText(
            "pisahkan dengan koma, mis. openai/gpt-4o-mini, llama3.2"
        )
        card_layout.addWidget(
            _form_field(
                "Model cadangan",
                self.routing_fallback_edit,
                "Daftar model cadangan dipisahkan koma (maksimal 12).",
            )
        )

        candidates_title = QLabel("Kandidat aktif")
        candidates_title.setProperty("sectionTitle", True)
        card_layout.addWidget(candidates_title)
        self.routing_candidates = QListWidget()
        self.routing_candidates.setMaximumHeight(140)
        card_layout.addWidget(self.routing_candidates)
        self.routing_skipped_label = QLabel("")
        self.routing_skipped_label.setProperty("helper", True)
        self.routing_skipped_label.setWordWrap(True)
        card_layout.addWidget(self.routing_skipped_label)

        actions = QHBoxLayout()
        self.routing_save_btn = QPushButton("Simpan routing")
        self.routing_save_btn.setProperty("role", "primary")
        self.routing_save_btn.clicked.connect(self._save_routing)
        self.routing_reload_btn = QPushButton("Muat ulang")
        self.routing_reload_btn.setProperty("role", "ghost")
        self.routing_reload_btn.clicked.connect(self.load_routing)
        actions.addWidget(self.routing_save_btn)
        actions.addWidget(self.routing_reload_btn)
        actions.addStretch(1)
        card_layout.addLayout(actions)

        self.routing_status_label = QLabel("")
        self.routing_status_label.setProperty("tone", "muted")
        self.routing_status_label.setWordWrap(True)
        card_layout.addWidget(self.routing_status_label)

        layout.addWidget(card)
        layout.addStretch(1)
        return page

    # ---------- Status & util ----------
    def _set_activity(self, text: str, tone: str = "muted") -> None:
        self.activity_label.setText(text)
        _set_tone(self.activity_label, tone)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._update_action_buttons()

    def _update_action_buttons(self) -> None:
        has_account = self._selected_account() is not None
        busy = self._busy
        for name in ("edit_btn", "delete_btn", "test_btn", "discover_btn"):
            button = getattr(self, name, None)
            if button is not None:
                button.setEnabled(has_account and not busy)
        for name in (
            "add_btn",
            "refresh_btn",
            "routing_save_btn",
            "routing_reload_btn",
            "telegram_save_btn",
            "telegram_test_btn",
            "ocr_test_btn",
            "backup_create_btn",
            "backup_restore_btn",
        ):
            button = getattr(self, name, None)
            if button is not None:
                button.setEnabled(not busy)

    def _run_task(
        self,
        fn: Callable[[], Any],
        on_success: Callable[[Any], None],
        on_error: Optional[Callable[[str], None]] = None,
    ) -> None:
        self._set_busy(True)
        self._set_activity("Memproses…", "muted")

        def handle_error(message: str) -> None:
            if on_error is not None:
                on_error(message)
            else:
                self._show_error(message)

        def handle_success(result: Any) -> None:
            try:
                on_success(result)
            except Exception as exc:  # noqa: BLE001
                self._show_error(str(exc))

        def handle_finished() -> None:
            self._set_busy(False)

        submit_task(
            fn,
            on_success=handle_success,
            on_error=handle_error,
            on_finished=handle_finished,
            keep_alive=self._tasks,
        )

    def _show_error(self, message: str) -> None:
        self._set_activity(f"Gagal: {message}", "danger")
        QMessageBox.warning(self, "Terjadi kesalahan", message)

    # ---------- Rahasia ----------
    def refresh_secret_status(self) -> None:
        try:
            status = secret_backend_status()
        except Exception as exc:  # noqa: BLE001
            self.secret_badge.setText("Tidak diketahui")
            _set_tone(self.secret_badge, "warn")
            self.secret_detail_label.setText(
                f"Status penyimpanan rahasia tidak dapat diperiksa: {exc}"
            )
            return
        backend = status.get("backend")
        self.secret_badge.setText(str(status.get("label") or backend or "Fallback"))
        _set_tone(self.secret_badge, "success" if backend == "keyring" else "warn")
        self.secret_detail_label.setText(
            str(status.get("detail") or "")
            + " Kunci API tidak pernah ditulis ke config/settings.json."
        )

    # ---------- Akun ----------
    def refresh_all(self) -> None:
        self.refresh_secret_status()
        self.refresh_accounts()
        self.load_routing()
        self.refresh_telegram()
        self.refresh_theme_tab()
        if hasattr(self, "google_card"):
            self.google_card.refresh()

    def refresh_accounts(self, select_id: Optional[int] = None) -> None:
        previous = select_id
        if previous is None:
            selected = self._selected_account()
            if selected is not None:
                previous = selected.get("id")
        try:
            accounts = ai_manager.list_accounts()
        except Exception as exc:  # noqa: BLE001
            self._accounts = []
            self._populate_accounts(None)
            self._set_activity(f"Gagal memuat akun AI: {exc}", "danger")
            return
        self._accounts = list(accounts)
        self._populate_accounts(previous)
        self._update_action_buttons()

    def _populate_accounts(self, select_id: Optional[int]) -> None:
        self.accounts_count_label.setText(
            f"{len(self._accounts)} akun" if self._accounts else ""
        )
        self.accounts_empty.setVisible(not self._accounts)
        self.accounts_table.setVisible(bool(self._accounts))

        self.accounts_table.blockSignals(True)
        self.accounts_table.clearContents()
        self.accounts_table.setRowCount(len(self._accounts))
        target_row = 0 if self._accounts else -1
        for row, account in enumerate(self._accounts):
            alias_item = QTableWidgetItem(str(account.get("alias") or "-"))
            alias_item.setData(Qt.ItemDataRole.UserRole, account.get("id"))
            font = QFont(alias_item.font())
            font.setBold(True)
            alias_item.setFont(font)
            self.accounts_table.setItem(row, 0, alias_item)

            provider_text = (
                "Gemini" if account.get("provider") == "gemini" else "OpenAI-compatible"
            )
            self.accounts_table.setItem(row, 1, QTableWidgetItem(provider_text))

            status_text, status_color = _status_text(account)
            status_item = QTableWidgetItem(status_text)
            status_item.setForeground(QColor(status_color))
            self.accounts_table.setItem(row, 2, status_item)

            model_item = QTableWidgetItem(str(int(account.get("model_count") or 0)))
            model_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.accounts_table.setItem(row, 3, model_item)

            priority_item = QTableWidgetItem(str(int(account.get("priority") or 1)))
            priority_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.accounts_table.setItem(row, 4, priority_item)

            if account.get("key_configured"):
                suffix = str(account.get("key_suffix") or "")
                key_text = f"•••• {suffix}" if suffix else "Tersimpan"
            else:
                key_text = account.get("key_suffix") or "Belum diisi"
            self.accounts_table.setItem(row, 5, QTableWidgetItem(key_text))

            if select_id is not None and account.get("id") == select_id:
                target_row = row

        if target_row >= 0:
            self.accounts_table.setCurrentCell(target_row, 0)
            self.accounts_table.selectRow(target_row)
        self.accounts_table.blockSignals(False)
        self._on_account_selected()

    def _selected_account(self) -> Optional[Dict[str, Any]]:
        row = (
            self.accounts_table.currentRow() if hasattr(self, "accounts_table") else -1
        )
        if row is None or row < 0 or row >= len(self._accounts):
            return None
        return self._accounts[row]

    def _on_account_selected(self) -> None:
        self._update_action_buttons()
        self._load_models_for_selected()

    def _load_models_for_selected(self) -> None:
        account = self._selected_account()
        if account is None:
            self._models = []
            self.models_empty.setText("Pilih akun untuk melihat daftar model.")
            _set_tone(self.models_empty, "muted")
            self.models_empty.setVisible(True)
            self.models_table.setVisible(False)
            self.models_table.setRowCount(0)
            return
        try:
            models = ai_manager.list_models(int(account["id"]))
        except Exception as exc:  # noqa: BLE001
            self._models = []
            self.models_empty.setText(f"Gagal memuat model: {exc}")
            _set_tone(self.models_empty, "danger")
            self.models_empty.setVisible(True)
            self.models_table.setVisible(False)
            self.models_table.setRowCount(0)
            return
        self._models = list(models)
        self._apply_model_filter()

    def _apply_model_filter(self) -> None:
        query = self.models_filter.text().strip().lower()
        filtered = [
            model
            for model in self._models
            if not query
            or query in str(model.get("model_id") or "").lower()
            or query in str(model.get("display_name") or "").lower()
        ]
        if not filtered:
            if not self._models:
                self.models_empty.setText(
                    "Belum ada model tersimpan. Klik “Cari model” untuk memuat katalog dari provider."
                )
            else:
                self.models_empty.setText(
                    "Tidak ada model yang cocok dengan pencarian."
                )
            _set_tone(self.models_empty, "muted")
            self.models_empty.setVisible(True)
            self.models_table.setVisible(False)
            self.models_table.blockSignals(True)
            self.models_table.clearContents()
            self.models_table.setRowCount(0)
            self.models_table.blockSignals(False)
            return

        self.models_empty.setVisible(False)
        self.models_table.setVisible(True)
        self._populating_models = True
        self.models_table.blockSignals(True)
        self.models_table.clearContents()
        self.models_table.setRowCount(len(filtered))
        for row, model in enumerate(filtered):
            model_name = str(model.get("model_id") or "")
            name_item = QTableWidgetItem(model_name)
            display = str(model.get("display_name") or "")
            if display and display != model_name:
                name_item.setToolTip(display)
            last_error = str(model.get("last_error") or "")
            if last_error:
                name_item.setToolTip(last_error)
            self.models_table.setItem(row, 0, name_item)

            if not model.get("supports_generate") or not model.get("is_eligible"):
                pal = active_palette()
                status_text, status_color = "Tidak didukung", pal["muted"]
            elif int(model.get("failure_count") or 0) > 0:
                pal = active_palette()
                status_text = f"Gagal {int(model.get('failure_count') or 0)}x"
                status_color = pal["warn_text"]
            else:
                pal = active_palette()
                status_text, status_color = "Siap", pal["success_text"]
            status_item = QTableWidgetItem(status_text)
            status_item.setForeground(QColor(status_color))
            self.models_table.setItem(row, 1, status_item)

            self.models_table.setItem(
                row, 2, QTableWidgetItem(str(model.get("category") or "other"))
            )
            tier = str(model.get("free_tier") or "unknown").lower()
            tier_text = {
                "free": "Gratis",
                "paid": "Berbayar",
                "unknown": "Belum diketahui",
            }.get(tier, tier)
            self.models_table.setItem(row, 3, QTableWidgetItem(tier_text))

            enabled_item = QTableWidgetItem("")
            enabled_item.setFlags(
                Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
            )
            enabled_item.setCheckState(
                Qt.CheckState.Checked
                if model.get("is_enabled", True)
                else Qt.CheckState.Unchecked
            )
            enabled_item.setData(Qt.ItemDataRole.UserRole, model.get("id"))
            enabled_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.models_table.setItem(row, 4, enabled_item)
        self.models_table.blockSignals(False)
        self._populating_models = False

    def _on_model_item_clicked(self, item: QTableWidgetItem) -> None:
        if self._populating_models or item.column() != 4:
            return
        if not (item.flags() & Qt.ItemFlag.ItemIsUserCheckable):
            return
        current = item.checkState() == Qt.CheckState.Checked
        item.setCheckState(
            Qt.CheckState.Unchecked if current else Qt.CheckState.Checked
        )

    def _on_model_item_changed(self, item: QTableWidgetItem) -> None:
        if self._populating_models or item.column() != 4:
            return
        model_id = item.data(Qt.ItemDataRole.UserRole)
        target = next((m for m in self._models if m.get("id") == model_id), None)
        if target is None:
            return
        enabled = item.checkState() == Qt.CheckState.Checked
        if bool(target.get("is_enabled", True)) == enabled:
            return
        try:
            ai_manager.set_model_enabled(int(model_id), enabled)
        except Exception as exc:  # noqa: BLE001
            self.models_table.blockSignals(True)
            item.setCheckState(
                Qt.CheckState.Checked
                if target.get("is_enabled", True)
                else Qt.CheckState.Unchecked
            )
            self.models_table.blockSignals(False)
            self._set_activity(f"Gagal mengubah status model: {exc}", "danger")
            return
        target["is_enabled"] = enabled
        state_word = "diaktifkan" if enabled else "dinonaktifkan"
        self._set_activity(f"Model {target.get('model_id')} {state_word}.", "muted")

    def _add_account_clicked(self) -> None:
        dialog = AccountDialog(parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        payload = dialog.payload()
        self._run_task(
            lambda: ai_manager.create_account(**payload),
            self._on_account_created,
        )

    def _on_account_created(self, account: Dict[str, Any]) -> None:
        self.refresh_accounts(select_id=account.get("id"))
        alias = account.get("alias") or "Akun"
        if (
            account.get("provider") == "gemini"
            and account.get("discovery_status") != "live"
        ):
            self._set_activity(
                f"Akun {alias} ditambahkan. Pencarian model otomatis belum berhasil; klik “Cari model”.",
                "warn",
            )
        else:
            self._set_activity(f"Akun {alias} ditambahkan.", "success")

    def _edit_account_clicked(self) -> None:
        account = self._selected_account()
        if account is None:
            return
        dialog = AccountDialog(account=account, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        payload = dialog.payload()
        account_id = int(account["id"])
        self._run_task(
            lambda: ai_manager.update_account(account_id, **payload),
            self._on_account_updated,
        )

    def _on_account_updated(self, account: Dict[str, Any]) -> None:
        self.refresh_accounts(select_id=account.get("id"))
        self._set_activity(f"Akun {account.get('alias') or ''} diperbarui.", "success")

    def _delete_account_clicked(self) -> None:
        account = self._selected_account()
        if account is None:
            return
        alias = str(account.get("alias") or "akun ini")
        answer = QMessageBox.question(
            self,
            "Hapus akun AI",
            f"Hapus akun “{alias}” beserta kunci API dan katalog modelnya?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        account_id = int(account["id"])

        def on_deleted(_result: Any) -> None:
            self.refresh_accounts()
            self._set_activity(f"Akun {alias} dihapus.", "success")

        self._run_task(lambda: ai_manager.delete_account(account_id), on_deleted)

    def _test_account_clicked(self) -> None:
        account = self._selected_account()
        if account is None:
            return
        account_id = int(account["id"])

        def on_tested(result: Dict[str, Any]) -> None:
            self.refresh_accounts(select_id=account_id)
            if result.get("ok"):
                latency = result.get("latency_ms")
                latency_text = f" ({latency} ms)" if latency is not None else ""
                message = (
                    f"Koneksi berhasil dengan {result.get('model')}{latency_text}."
                )
                self._set_activity(message, "success")
                QMessageBox.information(self, "Tes koneksi", message)
            else:
                message = (
                    f"Tes koneksi gagal: {result.get('message') or 'tanpa keterangan'}"
                )
                self._set_activity(message, "danger")
                QMessageBox.warning(self, "Tes koneksi", message)

        self._run_task(lambda: ai_manager.test_account(account_id), on_tested)

    def _discover_clicked(self) -> None:
        account = self._selected_account()
        if account is None:
            return
        account_id = int(account["id"])

        def on_discovered(result: Dict[str, Any]) -> None:
            self.refresh_accounts(select_id=account_id)
            error = str(result.get("error") or "")
            if result.get("source") == "live" and not error:
                message = (
                    f"Katalog model diperbarui: {int(result.get('discovered') or 0)} model ditemukan, "
                    f"{int(result.get('eligible') or 0)} siap generate."
                )
                self._set_activity(message, "success")
            elif error:
                self._set_activity(f"Pencarian model gagal: {error}", "danger")
                QMessageBox.warning(
                    self, "Cari model", f"Pencarian model gagal: {error}"
                )
            else:
                self._set_activity(
                    "Pencarian model selesai memakai katalog tersimpan.", "warn"
                )

        self._run_task(
            lambda: ai_manager.discover_account(account_id, force=True), on_discovered
        )

    # ---------- Routing ----------
    @staticmethod
    def _set_combo_data(combo: QComboBox, value: Any) -> None:
        index = combo.findData(value)
        combo.setCurrentIndex(index if index >= 0 else 0)

    def _populate_routing(self, routing: Dict[str, Any]) -> None:
        self._set_combo_data(self.routing_mode_combo, routing.get("mode", "auto"))
        self._set_combo_data(
            self.routing_policy_combo, routing.get("free_policy", "free_first")
        )
        self.routing_allow_paid_check.setChecked(
            bool(routing.get("allow_paid_fallback", False))
        )
        self.routing_max_candidates_spin.setValue(
            max(1, min(12, int(routing.get("max_candidates") or 12)))
        )
        self.routing_max_attempts_spin.setValue(
            max(1, min(12, int(routing.get("max_attempts") or 12)))
        )
        self._set_combo_data(
            self.routing_primary_provider_combo,
            routing.get("primary_provider", "") or "",
        )
        self.routing_primary_model_edit.setText(str(routing.get("primary_model") or ""))
        fallback = routing.get("fallback_models") or []
        if isinstance(fallback, str):
            fallback = [item.strip() for item in fallback.split(",") if item.strip()]
        self.routing_fallback_edit.setText(", ".join(str(item) for item in fallback))

    def load_routing(self) -> None:
        try:
            routing = ai_manager.get_routing()
        except Exception as exc:  # noqa: BLE001
            self.routing_status_label.setText(f"Gagal memuat routing: {exc}")
            _set_tone(self.routing_status_label, "danger")
            return
        self._populate_routing(routing)
        self.routing_status_label.setText(
            "Routing mengatur urutan percobaan akun dan model saat AI dipanggil."
        )
        _set_tone(self.routing_status_label, "muted")
        self.refresh_routing_candidates()

    def refresh_routing_candidates(self) -> None:
        try:
            resolved = routing_resolve()
        except Exception as exc:  # noqa: BLE001
            self.routing_candidates.clear()
            self.routing_skipped_label.setText(
                f"Gagal menghitung kandidat aktif: {exc}"
            )
            _set_tone(self.routing_skipped_label, "danger")
            return
        candidates = list(resolved.get("candidates") or [])
        self.routing_candidates.clear()
        for cand in candidates:
            alias = str(cand.get("alias") or "-")
            provider = str(cand.get("provider") or "-")
            model = str(cand.get("model_id") or "-")
            tier = str(cand.get("free_tier") or "unknown")
            tier_label = {"free": "gratis", "paid": "berbayar"}.get(
                tier, "belum diketahui"
            )
            self.routing_candidates.addItem(
                f"{alias} • {provider} • {model} ({tier_label})"
            )
        skipped = list(resolved.get("skipped") or [])
        if skipped:
            parts = [
                f"{s.get('provider', '*')}/{s.get('model', '*')} — {s.get('reason', '')}".strip()
                for s in skipped
            ]
            self.routing_skipped_label.setText("Dilewati: " + "; ".join(parts))
            _set_tone(self.routing_skipped_label, "warn")
        else:
            self.routing_skipped_label.setText(
                f"{len(candidates)} kandidat aktif, tidak ada yang dilewati."
            )
            _set_tone(self.routing_skipped_label, "muted")

    def _save_routing(self) -> None:
        payload = {
            "mode": self.routing_mode_combo.currentData(),
            "free_policy": self.routing_policy_combo.currentData(),
            "allow_paid_fallback": self.routing_allow_paid_check.isChecked(),
            "max_candidates": self.routing_max_candidates_spin.value(),
            "max_attempts": self.routing_max_attempts_spin.value(),
            "primary_provider": self.routing_primary_provider_combo.currentData() or "",
            "primary_model": self.routing_primary_model_edit.text().strip(),
            "fallback_models": self.routing_fallback_edit.text(),
        }

        def on_error(message: str) -> None:
            self.routing_status_label.setText(f"Gagal menyimpan routing: {message}")
            _set_tone(self.routing_status_label, "danger")
            self._show_error(message)

        self._run_task(
            lambda: ai_manager.update_routing(payload), self._on_routing_saved, on_error
        )

    def _on_routing_saved(self, routing: Dict[str, Any]) -> None:
        self._populate_routing(routing)
        self.routing_status_label.setText("Routing berhasil disimpan.")
        _set_tone(self.routing_status_label, "success")
        self._set_activity("Routing AI berhasil disimpan.", "success")
        self.refresh_routing_candidates()

    # ---------- Telegram ----------
    def _build_telegram_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 16, 0, 0)
        layout.setSpacing(16)

        card = QFrame()
        card.setProperty("card", True)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 16, 16, 16)
        card_layout.setSpacing(8)

        title = QLabel("Notifikasi Telegram")
        title.setProperty("sectionTitle", True)
        card_layout.addWidget(title)

        self.telegram_enabled_check = QCheckBox("Aktifkan notifikasi Telegram")
        card_layout.addWidget(self.telegram_enabled_check)

        token_row = QHBoxLayout()
        token_row.setSpacing(8)
        self.telegram_token_edit = QLineEdit()
        self.telegram_token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.telegram_token_edit.setPlaceholderText("Bot Token (contoh 123456789:AA…)")
        token_row.addWidget(self.telegram_token_edit, 1)
        self.telegram_token_suffix = QLabel("")
        self.telegram_token_suffix.setProperty("helper", True)
        token_row.addWidget(self.telegram_token_suffix)
        card_layout.addLayout(token_row)

        self.telegram_chat_edit = QLineEdit()
        card_layout.addWidget(
            _form_field(
                "Chat ID",
                self.telegram_chat_edit,
                "Chat ID grup/personal, contoh: -1001234567890 atau @nama_grup.",
            )
        )

        checks_row = QHBoxLayout()
        self.telegram_finished_check = QCheckBox("Kabari saat job selesai")
        self.telegram_failed_check = QCheckBox("Kabari saat job gagal")
        checks_row.addWidget(self.telegram_finished_check)
        checks_row.addWidget(self.telegram_failed_check)
        checks_row.addStretch(1)
        card_layout.addLayout(checks_row)

        actions = QHBoxLayout()
        self.telegram_save_btn = QPushButton("Simpan")
        self.telegram_save_btn.setProperty("role", "primary")
        self.telegram_save_btn.clicked.connect(self.save_telegram)
        self.telegram_test_btn = QPushButton("Tes kirim")
        self.telegram_test_btn.setProperty("role", "secondary")
        self.telegram_test_btn.clicked.connect(self._telegram_test_clicked)
        actions.addWidget(self.telegram_save_btn)
        actions.addWidget(self.telegram_test_btn)
        actions.addStretch(1)
        card_layout.addLayout(actions)

        self.telegram_status_label = QLabel("")
        self.telegram_status_label.setProperty("helper", True)
        self.telegram_status_label.setWordWrap(True)
        card_layout.addWidget(self.telegram_status_label)

        layout.addWidget(card)
        layout.addStretch(1)
        return page

    def refresh_telegram(self) -> None:
        try:
            data = telegram_get_public_settings()
        except Exception as exc:  # noqa: BLE001
            self.telegram_status_label.setText(f"Gagal memuat notifikasi: {exc}")
            _set_tone(self.telegram_status_label, "danger")
            return
        self.telegram_enabled_check.setChecked(bool(data.get("enabled")))
        self.telegram_chat_edit.setText(str(data.get("chat_id") or ""))
        self.telegram_finished_check.setChecked(bool(data.get("notify_finished", True)))
        self.telegram_failed_check.setChecked(bool(data.get("notify_failed", True)))
        if data.get("token_configured"):
            suffix = str(data.get("token_suffix") or "")
            self.telegram_token_suffix.setText(
                f"Tersimpan •••• {suffix}" if suffix else "Tersimpan"
            )
        else:
            self.telegram_token_suffix.setText("")

    def _telegram_payload(self) -> Dict[str, Any]:
        return {
            "enabled": self.telegram_enabled_check.isChecked(),
            "bot_token": self.telegram_token_edit.text().strip(),
            "chat_id": self.telegram_chat_edit.text().strip(),
            "notify_finished": self.telegram_finished_check.isChecked(),
            "notify_failed": self.telegram_failed_check.isChecked(),
        }

    def save_telegram(self) -> None:
        try:
            result = telegram_save_settings(self._telegram_payload())
        except Exception as exc:  # noqa: BLE001
            self.telegram_status_label.setText(f"Gagal menyimpan notifikasi: {exc}")
            _set_tone(self.telegram_status_label, "danger")
            return
        if result.get("token_configured"):
            suffix = str(result.get("token_suffix") or "")
            self.telegram_token_suffix.setText(
                f"Tersimpan •••• {suffix}" if suffix else "Tersimpan"
            )
            self.telegram_token_edit.clear()
        self.telegram_status_label.setText("Notifikasi Telegram disimpan.")
        _set_tone(self.telegram_status_label, "success")

    def _telegram_test_clicked(self) -> None:
        def on_success(_result: Dict[str, Any]) -> None:
            self.telegram_status_label.setText("Pesan tes terkirim ke Telegram.")
            _set_tone(self.telegram_status_label, "success")
            self._set_activity("Tes notifikasi Telegram berhasil.", "success")

        def on_error(message: str) -> None:
            self.telegram_status_label.setText(f"Gagal tes kirim: {message}")
            _set_tone(self.telegram_status_label, "danger")

        self._run_task(
            lambda: telegram_test_connection(self._telegram_payload()),
            on_success,
            on_error,
        )

    # ---------- Tampilan, OCR & Data ----------
    def _build_theme_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 16, 0, 0)
        layout.setSpacing(16)

        # Koneksi Google (OAuth + Sheets API) milik aplikasi: satu koneksi
        # dipakai lintas modul, jadi dikelola di Pengaturan Global.
        self.google_card = GoogleConnectionCard()
        layout.addWidget(self.google_card)

        theme_card = QFrame()
        theme_card.setProperty("card", True)
        theme_layout = QVBoxLayout(theme_card)
        theme_layout.setContentsMargins(16, 16, 16, 16)
        theme_layout.setSpacing(8)
        theme_title = QLabel("Tampilan")
        theme_title.setProperty("sectionTitle", True)
        theme_layout.addWidget(theme_title)
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Terang", "light")
        self.theme_combo.addItem("Gelap", "dark")
        self.theme_combo.currentIndexChanged.connect(self._apply_theme_changed)
        theme_layout.addWidget(_form_field("Tema aplikasi", self.theme_combo))
        layout.addWidget(theme_card)

        ocr_card = QFrame()
        ocr_card.setProperty("card", True)
        ocr_layout = QVBoxLayout(ocr_card)
        ocr_layout.setContentsMargins(16, 16, 16, 16)
        ocr_layout.setSpacing(8)
        ocr_title = QLabel("Mesin OCR")
        ocr_title.setProperty("sectionTitle", True)
        ocr_layout.addWidget(ocr_title)
        self.ocr_status_label = QLabel("Belum diuji.")
        self.ocr_status_label.setProperty("helper", True)
        self.ocr_status_label.setWordWrap(True)
        ocr_layout.addWidget(self.ocr_status_label)
        self.ocr_test_btn = QPushButton("Uji Mesin OCR")
        self.ocr_test_btn.setProperty("role", "secondary")
        self.ocr_test_btn.clicked.connect(self._ocr_test_clicked)
        ocr_row = QHBoxLayout()
        ocr_row.addWidget(self.ocr_test_btn)
        ocr_row.addStretch(1)
        ocr_layout.addLayout(ocr_row)
        layout.addWidget(ocr_card)

        data_card = QFrame()
        data_card.setProperty("card", True)
        data_layout = QVBoxLayout(data_card)
        data_layout.setContentsMargins(16, 16, 16, 16)
        data_layout.setSpacing(8)
        data_title = QLabel("Data & Backup")
        data_title.setProperty("sectionTitle", True)
        data_layout.addWidget(data_title)
        self.paths_label = QLabel("")
        self.paths_label.setProperty("helper", True)
        self.paths_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        data_layout.addWidget(self.paths_label)
        backup_row = QHBoxLayout()
        self.backup_create_btn = QPushButton("Buat Backup (.zip)")
        self.backup_create_btn.setProperty("role", "secondary")
        self.backup_create_btn.clicked.connect(self._backup_create_clicked)
        self.backup_restore_btn = QPushButton("Pulihkan dari Backup (.zip)")
        self.backup_restore_btn.setProperty("role", "secondary")
        self.backup_restore_btn.clicked.connect(self._backup_restore_clicked)
        backup_row.addWidget(self.backup_create_btn)
        backup_row.addWidget(self.backup_restore_btn)
        backup_row.addStretch(1)
        data_layout.addLayout(backup_row)
        self.backup_status_label = QLabel("")
        self.backup_status_label.setProperty("helper", True)
        self.backup_status_label.setWordWrap(True)
        data_layout.addWidget(self.backup_status_label)

        # Pembaruan aplikasi (Velopack)
        update_sep = QFrame()
        update_sep.setProperty("divider", True)
        data_layout.addWidget(update_sep)
        update_title = QLabel("Pembaruan aplikasi")
        update_title.setProperty("sectionTitle", True)
        data_layout.addWidget(update_title)
        self.update_version_label = QLabel("")
        self.update_version_label.setProperty("helper", True)
        self.update_version_label.setWordWrap(True)
        data_layout.addWidget(self.update_version_label)
        update_btn_row = QHBoxLayout()
        self.update_check_btn = QPushButton("Cek pembaruan")
        self.update_check_btn.setProperty("role", "secondary")
        self.update_check_btn.clicked.connect(self._update_check_clicked)
        update_btn_row.addWidget(self.update_check_btn)
        update_btn_row.addStretch(1)
        data_layout.addLayout(update_btn_row)
        self.update_status_label = QLabel("")
        self.update_status_label.setProperty("helper", True)
        self.update_status_label.setWordWrap(True)
        data_layout.addWidget(self.update_status_label)
        layout.addWidget(data_card)
        layout.addStretch(1)
        return page

    def refresh_theme_tab(self) -> None:
        mode = str(load_public_settings().get("theme", "light"))
        index = self.theme_combo.findData(mode)
        self.theme_combo.blockSignals(True)
        self.theme_combo.setCurrentIndex(index if index >= 0 else 0)
        self.theme_combo.blockSignals(False)
        self.paths_label.setText(f"Data: {DATA_DIR}\nKonfigurasi: {CONFIG_DIR}")
        self._refresh_update_version_label()

    def _refresh_update_version_label(self) -> None:
        try:
            from core.updater import app_version, is_frozen

            version_text = f"Versi {app_version()}"
            if not is_frozen():
                version_text += (
                    " (dijalankan dari source — pembaruan otomatis nonaktif)"
                )
            self.update_version_label.setText(version_text)
        except Exception:  # noqa: BLE001
            self.update_version_label.setText("Versi tidak diketahui.")

    def _update_check_clicked(self) -> None:
        self.update_status_label.setText("Memeriksa pembaruan…")
        _set_tone(self.update_status_label, "muted")

        def on_success(result: Any) -> None:
            if not result.supported:
                self.update_status_label.setText(
                    "Dijalankan dari source; pengecekan pembaruan tidak berlaku."
                )
                _set_tone(self.update_status_label, "muted")
                return
            if result.has_update:
                self.update_status_label.setText(
                    f"Versi {result.latest_version or 'terbaru'} tersedia. "
                    "Klik banner di atas jendela untuk mengunduh."
                )
                _set_tone(self.update_status_label, "warn")
            elif result.error:
                self.update_status_label.setText(f"Pengecekan gagal: {result.error}")
                _set_tone(self.update_status_label, "danger")
            else:
                self.update_status_label.setText("Sudah versi terbaru.")
                _set_tone(self.update_status_label, "success")

        def on_error(message: str) -> None:
            self.update_status_label.setText(f"Gagal memeriksa pembaruan: {message}")
            _set_tone(self.update_status_label, "danger")

        from core.updater import check_for_updates

        self._run_task(check_for_updates, on_success, on_error)

    def _apply_theme_changed(self) -> None:
        mode = str(self.theme_combo.currentData() or "light")
        app = QApplication.instance()
        if app is not None:
            apply_theme(app, mode=mode)
        save_core_settings({"theme": mode})
        self._set_activity(f"Tema {mode} diterapkan dan disimpan.", "success")

    def ocr_probe_and_apply(self) -> Dict[str, Any]:
        """Jalankan probe OCR sinkron dan tampilkan hasilnya (dipakai tombol & test)."""
        result = probe_ocr_engine()
        self._on_ocr_probe_result(result)
        return result

    def _ocr_test_clicked(self) -> None:
        self._run_task(probe_ocr_engine, self._on_ocr_probe_result)

    def _on_ocr_probe_result(self, result: Dict[str, Any]) -> None:
        if result.get("ok"):
            self.ocr_status_label.setText(
                f"Mesin OCR {result.get('api')} siap dipakai untuk halaman pindai."
            )
            _set_tone(self.ocr_status_label, "success")
            self._set_activity("Mesin OCR siap dipakai.", "success")
        else:
            self.ocr_status_label.setText(
                f"Mesin OCR tidak siap: {result.get('detail')}"
            )
            _set_tone(self.ocr_status_label, "danger")
            self._set_activity(
                "Mesin OCR tidak siap. Periksa pemasangan onnxruntime/RapidOCR.",
                "danger",
            )

    def create_backup(self) -> Path:
        """Buat arsip backup sinkron (dipakai thread pool oleh tombol)."""
        return create_backup_archive()

    def restore_backup(self, archive_path: Path) -> Dict[str, Any]:
        """Pulihkan arsip backup sinkron (dipakai thread pool oleh tombol)."""
        return restore_backup_archive(archive_path)

    def _on_backup_created(self, path: Path) -> None:
        self.backup_status_label.setText(f"Backup dibuat: {path}")
        _set_tone(self.backup_status_label, "success")
        self._set_activity(f"Backup dibuat di {path}.", "success")

    def _on_restored(self, result: Dict[str, Any]) -> None:
        count = int(result.get("count") or 0)
        self.backup_status_label.setText(f"Backup dipulihkan: {count} file.")
        _set_tone(self.backup_status_label, "success")
        self._set_activity(f"{count} file dipulihkan dari backup.", "success")

    def _backup_create_clicked(self) -> None:
        self._run_task(lambda: self.create_backup(), self._on_backup_created)

    def _backup_restore_clicked(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getOpenFileName(
            self, "Pilih file backup", str(DATA_DIR), "Backup zip (*.zip)"
        )
        if not path:
            return
        answer = QMessageBox.question(
            self,
            "Pulihkan backup",
            "Pulihkan akan menimpa data lokal (database, konfigurasi, kunci rahasia). Lanjutkan?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._run_task(lambda: self.restore_backup(Path(path)), self._on_restored)
