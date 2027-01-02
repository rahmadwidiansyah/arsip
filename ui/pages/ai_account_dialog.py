"""Dialog tambah/ubah akun AI di Pengaturan Global."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


class AccountDialog(QDialog):
    def __init__(
        self, account: Optional[Dict[str, Any]] = None, parent: Optional[QWidget] = None
    ) -> None:
        super().__init__(parent)
        self._account = dict(account or {})
        self._mode = "edit" if account else "create"
        self._payload: Dict[str, Any] = {}
        self.setWindowTitle("Ubah akun AI" if account else "Tambah akun AI")
        self.setModal(True)
        self.setMinimumWidth(470)
        # Ukuran mengikuti isi (sizeHint) agar tidak ada baris yang dipampatkan
        # saat skala tampilan 125%/150%.
        self.setSizeGripEnabled(True)

        self._build_ui()
        self._apply_initial_values()
        self._sync_provider_fields()

    def _make_field(
        self, label: str, widget: QWidget, helper: str = ""
    ) -> Tuple[QWidget, QLabel]:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        label_widget = QLabel(label)
        label_widget.setProperty("fieldLabel", True)
        layout.addWidget(label_widget)
        layout.addWidget(widget)
        helper_label = QLabel(helper)
        helper_label.setProperty("helper", True)
        helper_label.setWordWrap(True)
        helper_label.setVisible(bool(helper))
        layout.addWidget(helper_label)
        return container, helper_label

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 20)
        layout.setSpacing(16)

        heading = QLabel("Tambah akun AI" if self._mode == "create" else "Ubah akun AI")
        heading.setProperty("cardTitle", True)
        layout.addWidget(heading)

        intro = QLabel(
            "Kunci API disimpan di keyring sistem operasi atau vault Fernet lokal, "
            "tidak ditulis ke config/settings.json."
        )
        intro.setProperty("helper", True)
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.provider_combo = QComboBox()
        self.provider_combo.addItem("Gemini", "gemini")
        self.provider_combo.addItem(
            "OpenAI-compatible (OpenRouter, Ollama, proxy)", "openai_compatible"
        )
        self.provider_combo.currentIndexChanged.connect(self._sync_provider_fields)
        provider_field, _ = self._make_field(
            "Provider",
            self.provider_combo,
            "Provider menentukan format kunci dan pencarian model.",
        )
        layout.addWidget(provider_field)

        self.alias_edit = QLineEdit()
        self.alias_edit.setPlaceholderText("mis. Gemini Utama atau 9router")
        alias_field, _ = self._make_field(
            "Nama akun", self.alias_edit, "Nama yang tampil di daftar akun."
        )
        layout.addWidget(alias_field)

        # Kolom API key memakai baris yang sama dengan kolom lain: QLineEdit di
        # kiri (mengisi sisa lebar) dan checkbox sejajar di kanan. Dulu checkbox
        # ditumpuk di bawah tanpa stretch sehingga pada skala 125%/150% Qt
        # memampatkan QLineEdit-nya sampai lebih pendek dari kolom lain.
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("Masukkan API key")
        self.show_key_check = QCheckBox("Tampilkan kunci")
        self.show_key_check.toggled.connect(self._toggle_key_visibility)
        self.api_key_helper = QLabel("")
        self.api_key_helper.setProperty("helper", True)
        self.api_key_helper.setWordWrap(True)
        key_row = QWidget()
        key_row_layout = QHBoxLayout(key_row)
        key_row_layout.setContentsMargins(0, 0, 0, 0)
        key_row_layout.setSpacing(8)
        key_row_layout.addWidget(self.api_key_edit, 1)
        key_row_layout.addWidget(self.show_key_check, 0)
        self.api_key_field, _ = self._make_field("API key", key_row, "")
        # Helper khusus API key digabung ke field yang sama.
        self.api_key_field.layout().addWidget(self.api_key_helper)
        layout.addWidget(self.api_key_field)

        self.base_url_edit = QLineEdit()
        self.base_url_edit.setPlaceholderText("https://openrouter.ai/api/v1")
        self.base_url_field, _ = self._make_field(
            "Base URL",
            self.base_url_edit,
            "Alamat endpoint OpenAI-compatible, mis. server lokal http://localhost:11434/v1.",
        )
        layout.addWidget(self.base_url_field)

        self.model_edit = QLineEdit()
        self.model_edit.setPlaceholderText("mis. Coding atau llama3.2")
        self.model_field, _ = self._make_field(
            "Nama model awal",
            self.model_edit,
            "Model dapat ditambah atau diubah melalui pencarian model setelah akun tersimpan.",
        )
        layout.addWidget(self.model_field)

        self.priority_spin = QSpinBox()
        self.priority_spin.setRange(1, 99)
        self.priority_spin.setValue(1)
        priority_field, _ = self._make_field(
            "Prioritas", self.priority_spin, "Angka lebih kecil dicoba lebih dahulu."
        )
        layout.addWidget(priority_field)

        self.active_check = QCheckBox("Akun aktif digunakan untuk routing")
        self.active_field, _ = self._make_field("Status akun", self.active_check, "")
        self.active_field.setVisible(False)
        layout.addWidget(self.active_field)

        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        self.error_label.setProperty("tone", "danger")
        self.error_label.setVisible(False)
        layout.addWidget(self.error_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        save_button = buttons.button(QDialogButtonBox.StandardButton.Save)
        save_button.setText("Simpan")
        save_button.setProperty("role", "primary")
        cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        cancel_button.setText("Batal")
        cancel_button.setProperty("role", "secondary")
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _apply_initial_values(self) -> None:
        if self._mode == "edit":
            provider = str(self._account.get("provider") or "gemini")
            index = self.provider_combo.findData(provider)
            if index >= 0:
                self.provider_combo.setCurrentIndex(index)
            self.provider_combo.setEnabled(False)
            self.alias_edit.setText(str(self._account.get("alias") or ""))
            self.base_url_edit.setText(str(self._account.get("base_url") or ""))
            self.priority_spin.setValue(
                max(1, min(99, int(self._account.get("priority") or 1)))
            )
            self.active_check.setChecked(bool(self._account.get("is_active", True)))
            self.active_field.setVisible(True)
            suffix = str(self._account.get("key_suffix") or "")
            if self._account.get("key_configured"):
                hint = f" (berakhiran {suffix})" if suffix else ""
                self.api_key_edit.setPlaceholderText(
                    f"Biarkan kosong untuk mempertahankan kunci{hint}"
                )
            else:
                self.api_key_edit.setPlaceholderText("Belum ada kunci tersimpan")
            self.api_key_helper.setText(
                "Kosongkan bila tidak ingin mengganti kunci. Kunci lama tetap aman di penyimpanan rahasia."
            )
            self.model_field.setVisible(False)
        else:
            self.provider_combo.setCurrentIndex(0)
            self.alias_edit.setText("Utama")
            self.active_field.setVisible(False)

    def _sync_provider_fields(self, *_args: Any) -> None:
        provider = self.provider_combo.currentData() or "gemini"
        is_compatible = provider == "openai_compatible"
        self.base_url_field.setVisible(is_compatible)
        self.model_field.setVisible(self._mode == "create" and is_compatible)
        if self._mode == "create":
            if is_compatible:
                self.api_key_edit.setPlaceholderText("Opsional untuk server lokal")
                self.api_key_helper.setText(
                    "Boleh kosong untuk server lokal tanpa autentikasi. Kunci disimpan di penyimpanan rahasia."
                )
            else:
                self.api_key_edit.setPlaceholderText("Masukkan API key Gemini")
                self.api_key_helper.setText(
                    "Wajib diisi. Kunci disimpan di keyring OS atau vault Fernet lokal."
                )

    def _toggle_key_visibility(self, visible: bool) -> None:
        self.api_key_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )

    def _show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.setVisible(bool(message))

    def _validate_and_accept(self) -> None:
        provider = str(self.provider_combo.currentData() or "gemini")
        alias = self.alias_edit.text().strip()
        api_key = self.api_key_edit.text().strip()
        base_url = self.base_url_edit.text().strip()
        model = self.model_edit.text().strip()
        priority = int(self.priority_spin.value())

        if not alias:
            self._show_error("Nama akun wajib diisi.")
            return
        if self._mode == "create":
            if provider == "gemini" and not api_key:
                self._show_error("API key Gemini wajib diisi.")
                return
            if provider == "openai_compatible":
                if not base_url:
                    self._show_error("Base URL wajib diisi untuk OpenAI-compatible.")
                    return
                if not model:
                    self._show_error("Nama model wajib diisi untuk OpenAI-compatible.")
                    return
            self._payload = {
                "provider": provider,
                "alias": alias,
                "api_key": api_key,
                "base_url": base_url,
                "priority": priority,
                "model": model,
            }
        else:
            if provider == "openai_compatible" and not base_url:
                self._show_error("Base URL wajib diisi untuk OpenAI-compatible.")
                return
            payload: Dict[str, Any] = {
                "alias": alias,
                "priority": priority,
                "is_active": bool(self.active_check.isChecked()),
            }
            if api_key:
                payload["api_key"] = api_key
            if provider == "openai_compatible":
                payload["base_url"] = base_url
            self._payload = payload

        self._show_error("")
        self.accept()

    def payload(self) -> Dict[str, Any]:
        return dict(self._payload)
