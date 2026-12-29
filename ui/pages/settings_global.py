"""Halaman Pengaturan Global: akun AI, katalog model, dan routing."""

from __future__ import annotations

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
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.secrets import secret_backend_status
from src.llm.pool import manager as ai_manager
from ui.async_utils import FunctionTask, submit_task
from ui.pages.ai_account_dialog import AccountDialog

_INK = "#1F2A27"
_MUTED = "#5E6A63"
_SUCCESS = "#1E6B4E"
_DANGER = "#A33A2E"
_WARN = "#6A4B13"
_ACCENT = "#1F665C"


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
    title.setStyleSheet("font-size: 12px; font-weight: 600; color: #33413C;")
    layout.addWidget(title)
    layout.addWidget(widget)
    if helper:
        note = QLabel(helper)
        note.setProperty("helper", True)
        note.setWordWrap(True)
        layout.addWidget(note)
    return container


def _status_text(account: Dict[str, Any]) -> tuple[str, str]:
    if not account.get("is_active"):
        return "Nonaktif", _MUTED
    if not account.get("is_valid") or account.get("health_status") == "invalid":
        return "Perlu diperbaiki", _DANGER
    if account.get("in_cooldown"):
        return "Jeda sementara", _WARN
    health = str(account.get("health_status") or "unknown")
    if health == "healthy":
        return "Sehat", _SUCCESS
    if health in {"degraded", "unavailable"}:
        return "Terganggu", _WARN
    if health == "rate_limited":
        return "Dibatasi", _WARN
    return "Siap", _ACCENT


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
        layout.setContentsMargins(0, 0, 10, 12)
        layout.setSpacing(16)

        layout.addWidget(self._build_secret_card())

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_accounts_tab(), "Akun & Model")
        self.tabs.addTab(self._build_routing_tab(), "Routing AI")
        layout.addWidget(self.tabs)

        self.activity_label = QLabel("Siap.")
        self.activity_label.setProperty("tone", "muted")
        self.activity_label.setWordWrap(True)
        layout.addWidget(self.activity_label)
        layout.addStretch(1)

    def _build_secret_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("card", True)
        row = QHBoxLayout(card)
        row.setContentsMargins(18, 16, 18, 16)
        row.setSpacing(14)

        text_box = QVBoxLayout()
        text_box.setSpacing(3)
        title = QLabel("Penyimpanan kunci API")
        title.setProperty("sectionTitle", True)
        self.secret_detail_label = QLabel("")
        self.secret_detail_label.setProperty("helper", True)
        self.secret_detail_label.setWordWrap(True)
        text_box.addWidget(title)
        text_box.addWidget(self.secret_detail_label)
        row.addLayout(text_box, 1)

        self.secret_badge = QLabel("Memeriksa…")
        self.secret_badge.setObjectName("secretBadge")
        self.secret_badge.setProperty("tone", "warn")
        self.secret_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.secret_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        return card

    def _build_accounts_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 16, 0, 0)
        layout.setSpacing(14)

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
        self.discover_btn.setToolTip("Ambil katalog model terbaru dari provider akun terpilih.")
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
        accounts_layout.setContentsMargins(16, 14, 16, 16)
        accounts_layout.setSpacing(10)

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
        self.accounts_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.accounts_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.accounts_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.accounts_table.verticalHeader().setVisible(False)
        self.accounts_table.verticalHeader().setDefaultSectionSize(38)
        self.accounts_table.setShowGrid(False)
        self.accounts_table.setAlternatingRowColors(True)
        self.accounts_table.setMinimumHeight(170)
        header_view = self.accounts_table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in range(1, 6):
            header_view.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.accounts_table.itemSelectionChanged.connect(self._on_account_selected)
        accounts_layout.addWidget(self.accounts_table)
        layout.addWidget(accounts_card)

        models_card = QFrame()
        models_card.setProperty("card", True)
        models_layout = QVBoxLayout(models_card)
        models_layout.setContentsMargins(16, 14, 16, 16)
        models_layout.setSpacing(10)

        models_header = QHBoxLayout()
        models_title = QLabel("Model akun terpilih")
        models_title.setProperty("sectionTitle", True)
        self.models_filter = QLineEdit()
        self.models_filter.setPlaceholderText("Cari model…")
        self.models_filter.setMaximumWidth(230)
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
        self.models_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.models_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.models_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.models_table.verticalHeader().setVisible(False)
        self.models_table.verticalHeader().setDefaultSectionSize(34)
        self.models_table.setShowGrid(False)
        self.models_table.setAlternatingRowColors(True)
        self.models_table.setMinimumHeight(220)
        model_header = self.models_table.horizontalHeader()
        model_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in range(1, 5):
            model_header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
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
        layout.setSpacing(14)

        card = QFrame()
        card.setProperty("card", True)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 16, 18, 18)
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

        self.routing_allow_paid_check = QCheckBox("Izinkan model berbayar sebagai cadangan")
        card_layout.addWidget(self.routing_allow_paid_check)

        counts_row = QHBoxLayout()
        counts_row.setSpacing(14)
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
        self.routing_primary_provider_combo.addItem("OpenAI-compatible", "openai_compatible")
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
        for name in ("add_btn", "refresh_btn", "routing_save_btn", "routing_reload_btn"):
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
            self.secret_detail_label.setText(f"Status penyimpanan rahasia tidak dapat diperiksa: {exc}")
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
                "Gemini"
                if account.get("provider") == "gemini"
                else "OpenAI-compatible"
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
        row = self.accounts_table.currentRow() if hasattr(self, "accounts_table") else -1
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
                self.models_empty.setText("Tidak ada model yang cocok dengan pencarian.")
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
                status_text, status_color = "Tidak didukung", _MUTED
            elif int(model.get("failure_count") or 0) > 0:
                status_text = f"Gagal {int(model.get('failure_count') or 0)}×"
                status_color = _WARN
            else:
                status_text, status_color = "Siap", _SUCCESS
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
        item.setCheckState(Qt.CheckState.Unchecked if current else Qt.CheckState.Checked)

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
                Qt.CheckState.Checked if target.get("is_enabled", True) else Qt.CheckState.Unchecked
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
        if account.get("provider") == "gemini" and account.get("discovery_status") != "live":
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
                message = f"Koneksi berhasil dengan {result.get('model')}{latency_text}."
                self._set_activity(message, "success")
                QMessageBox.information(self, "Tes koneksi", message)
            else:
                message = f"Tes koneksi gagal: {result.get('message') or 'tanpa keterangan'}"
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
                QMessageBox.warning(self, "Cari model", f"Pencarian model gagal: {error}")
            else:
                self._set_activity("Pencarian model selesai memakai katalog tersimpan.", "warn")

        self._run_task(lambda: ai_manager.discover_account(account_id, force=True), on_discovered)

    # ---------- Routing ----------
    @staticmethod
    def _set_combo_data(combo: QComboBox, value: Any) -> None:
        index = combo.findData(value)
        combo.setCurrentIndex(index if index >= 0 else 0)

    def _populate_routing(self, routing: Dict[str, Any]) -> None:
        self._set_combo_data(self.routing_mode_combo, routing.get("mode", "auto"))
        self._set_combo_data(self.routing_policy_combo, routing.get("free_policy", "free_first"))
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
            self.routing_primary_provider_combo, routing.get("primary_provider", "") or ""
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

        self._run_task(lambda: ai_manager.update_routing(payload), self._on_routing_saved, on_error)

    def _on_routing_saved(self, routing: Dict[str, Any]) -> None:
        self._populate_routing(routing)
        self.routing_status_label.setText("Routing berhasil disimpan.")
        _set_tone(self.routing_status_label, "success")
        self._set_activity("Routing AI berhasil disimpan.", "success")
