"""Wizard persiapan pertama: akun AI, tes koneksi, dan impor master XLSX."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Set

from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.references import check_master_reference
from ui.async_utils import FunctionTask, submit_task

STEP_ACCOUNT = 0
STEP_TEST = 1
STEP_MASTER = 2
STEP_COUNT = 3


class FirstRunWizard(QDialog):
    """Dialog 3 langkah yang bisa dilewati (skip) kapan saja."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Persiapan Awal OCR Arsip")
        self.setModal(True)
        self.setMinimumSize(520, 360)
        self._created_account_id: Optional[int] = None
        self._saved_api_key: str = ""
        self._tasks: Set[FunctionTask] = set()
        self._build_ui()
        self._show_step(STEP_ACCOUNT)

    # ------------------------------------------------------------------
    # Konstruksi
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_account_step())
        self.stack.addWidget(self._build_test_step())
        self.stack.addWidget(self._build_master_step())
        layout.addWidget(self.stack, 1)

        nav = QWidget()
        nav.setObjectName("wizardNav")
        row = QHBoxLayout(nav)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(8)

        self._skip_btn = QPushButton("Lewati")
        self._skip_btn.setProperty("role", "ghost")
        self._skip_btn.clicked.connect(self._skip_clicked)

        self._back_btn = QPushButton("Kembali")
        self._back_btn.setProperty("role", "secondary")
        self._back_btn.clicked.connect(self._prev_step)

        self._next_btn = QPushButton("Lanjut")
        self._next_btn.setProperty("role", "primary")
        self._next_btn.clicked.connect(self._next_step)

        row.addWidget(self._skip_btn)
        row.addStretch(1)
        row.addWidget(self._back_btn)
        row.addWidget(self._next_btn)
        layout.addWidget(nav)

    def _build_account_step(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(12)
        title = QLabel("1. Akun AI (Gemini)")
        title.setProperty("sectionTitle", True)
        desc = QLabel(
            "Tambahkan akun Gemini untuk memproses ekstraksi arsip. "
            "Provider OpenAI-compatible atau akun tambahan dapat diatur nanti di Pengaturan Global."
        )
        desc.setWordWrap(True)
        desc.setProperty("helper", True)
        alias_label = QLabel("Nama akun")
        alias_label.setProperty("fieldLabel", True)
        self.alias_edit = QLineEdit()
        self.alias_edit.setPlaceholderText("mis. Akun Utama")
        key_label = QLabel("API key")
        key_label.setProperty("fieldLabel", True)
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setPlaceholderText("API key Gemini (kosongkan untuk lewati)")
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.account_status = QLabel("")
        self.account_status.setProperty("tone", "danger")
        self.account_status.setWordWrap(True)
        self.account_status.setVisible(False)
        layout.addWidget(title)
        layout.addWidget(desc)
        layout.addWidget(alias_label)
        layout.addWidget(self.alias_edit)
        layout.addWidget(key_label)
        layout.addWidget(self.api_key_edit)
        layout.addWidget(self.account_status)
        layout.addStretch(1)
        return page

    def _build_test_step(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(12)
        title = QLabel("2. Tes koneksi AI")
        title.setProperty("sectionTitle", True)
        desc = QLabel(
            "Tes koneksi memastikan akun AI dapat dihubungi. Jika ingin menunda, "
            "pilih Lewati; Anda bisa mengetesnya nanti di Pengaturan Global."
        )
        desc.setWordWrap(True)
        desc.setProperty("helper", True)
        self.test_status = QLabel("Belum dites")
        self.test_status.setProperty("helper", True)
        self.test_status.setWordWrap(True)
        self.test_btn = QPushButton("Tes koneksi sekarang")
        self.test_btn.setProperty("role", "secondary")
        self.test_btn.clicked.connect(self._run_connection_test)
        layout.addWidget(title)
        layout.addWidget(desc)
        layout.addWidget(self.test_btn)
        layout.addWidget(self.test_status)
        layout.addStretch(1)
        return page

    def _build_master_step(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(12)
        title = QLabel("3. Impor master referensi")
        title.setProperty("sectionTitle", True)
        desc = QLabel(
            "Pilih workbook master (config/master_reference.xlsx) berisi sheet "
            "Master Klas JRA SKKAAD, Master UP, Master Indeks 2, dan Master DIB."
        )
        desc.setWordWrap(True)
        desc.setProperty("helper", True)
        self.master_status = QLabel("Belum dipilih")
        self.master_status.setProperty("helper", True)
        self.master_status.setWordWrap(True)
        pick_btn = QPushButton("Pilih file master XLSX")
        pick_btn.setProperty("role", "secondary")
        pick_btn.clicked.connect(self._pick_master)
        layout.addWidget(title)
        layout.addWidget(desc)
        layout.addWidget(pick_btn)
        layout.addWidget(self.master_status)
        layout.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # API publik
    # ------------------------------------------------------------------
    def skip_button(self) -> QPushButton:
        return self._skip_btn

    def next_button(self) -> QPushButton:
        return self._next_btn

    def back_button(self) -> QPushButton:
        return self._back_btn

    def current_step(self) -> int:
        return self.stack.currentIndex()

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _show_step(self, index: int) -> None:
        self.stack.setCurrentIndex(max(0, min(index, STEP_COUNT - 1)))
        step = self.stack.currentIndex()
        self._back_btn.setVisible(step > 0)
        self._next_btn.setText("Selesai" if step == STEP_MASTER else "Lanjut")

    def _save_account_if_filled(self) -> bool:
        api_key = self.api_key_edit.text().strip()
        if not api_key:
            self.account_status.setVisible(False)
            return True
        if self._created_account_id is not None and api_key == self._saved_api_key:
            return True
        alias = self.alias_edit.text().strip() or "Akun Utama"
        from core.engine.llm.pool import manager as ai_manager

        try:
            if self._created_account_id is None:
                account = ai_manager.create_account(
                    provider="gemini",
                    alias=alias,
                    api_key=api_key,
                    priority=1,
                )
            else:
                account = ai_manager.update_account(
                    self._created_account_id,
                    alias=alias,
                    api_key=api_key,
                )
        except Exception as exc:  # noqa: BLE001
            self.account_status.setText(f"Gagal menyimpan akun: {exc}")
            self.account_status.setVisible(True)
            return False

        self._created_account_id = int(account["id"])
        self._saved_api_key = api_key
        self.account_status.setVisible(False)
        return True

    def _next_step(self) -> None:
        if self.stack.currentIndex() == STEP_ACCOUNT:
            if not self._save_account_if_filled():
                return
        if self.stack.currentIndex() >= STEP_MASTER:
            self._finish()
            return
        self._show_step(self.stack.currentIndex() + 1)

    def _prev_step(self) -> None:
        self._show_step(self.stack.currentIndex() - 1)

    def _skip_clicked(self) -> None:
        if self.stack.currentIndex() >= STEP_MASTER:
            self.reject()
            return
        self._show_step(self.stack.currentIndex() + 1)

    def _finish(self) -> None:
        from core.settings import load_public_settings, save_settings

        settings = load_public_settings()
        settings["first_run_completed"] = True
        save_settings(settings)
        self.accept()

    def _run_connection_test(self) -> None:
        from core.engine.llm.pool import manager as ai_manager

        try:
            target_id = self._created_account_id
            if target_id is None:
                accounts = ai_manager.list_accounts()
                active = [a for a in accounts if a.get("is_active")]
                if not active:
                    self.test_status.setText(
                        "Belum ada akun aktif. Tambahkan akun di langkah 1 atau di Pengaturan Global"
                    )
                    return
                target_id = int(active[0]["id"])
        except Exception as exc:  # noqa: BLE001
            self.test_status.setText(f"Tes koneksi gagal: {exc}")
            return

        self.test_btn.setEnabled(False)
        self.test_status.setText("Menghubungi provider AI")

        def on_success(result: Dict[str, Any]) -> None:
            result = result or {}
            if result.get("ok"):
                latency = result.get("latency_ms")
                latency_text = f" ({latency} ms)" if latency is not None else ""
                model = result.get("model") or "-"
                self.test_status.setText(
                    f"Koneksi berhasil dengan {model}{latency_text}"
                )
            else:
                reason = result.get("message") or "tanpa keterangan"
                self.test_status.setText(f"Tes koneksi gagal: {reason}")

        def on_error(message: str) -> None:
            self.test_status.setText(f"Tes koneksi gagal: {message}")

        def on_finished() -> None:
            self.test_btn.setEnabled(True)

        submit_task(
            lambda: ai_manager.test_account(target_id),
            on_success=on_success,
            on_error=on_error,
            on_finished=on_finished,
            keep_alive=self._tasks,
        )

    def _pick_master(self) -> None:
        start = str(Path("config"))
        path, _ = QFileDialog.getOpenFileName(
            self, "Pilih workbook master", start, "Excel (*.xlsx)"
        )
        if not path:
            return
        from shutil import copy2

        from core.paths import MASTER_XLSX_FILE

        try:
            MASTER_XLSX_FILE.parent.mkdir(parents=True, exist_ok=True)
            copy2(path, MASTER_XLSX_FILE)
            status = check_master_reference(MASTER_XLSX_FILE)
            self.master_status.setText(
                "Master siap"
                if status.exists
                else f"Master belum valid: {status.message}"
            )
        except Exception as exc:  # noqa: BLE001
            self.master_status.setText(f"Gagal menyalin master: {exc}")
