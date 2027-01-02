"""Penyimpanan rahasia: keyring OS, dengan fallback vault Fernet lokal."""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from pathlib import Path
from typing import Dict, Optional, Tuple

from cryptography.fernet import Fernet, InvalidToken

from .paths import SECRET_KEY_PATH, SECRET_VAULT_PATH

logger = logging.getLogger("ocr-arsip.secrets")

DEFAULT_SERVICE = "ocr-arsip"
SECRET_TELEGRAM_TOKEN = "telegram_bot_token"
SECRET_SEKRE_API_TOKEN = "sekre_apps_script_token"
SECRET_LEGACY_GEMINI = "settings_gemini_api_key"
SECRET_LEGACY_OPENAI = "settings_openai_api_key"
SECRET_AI_ACCOUNT_PREFIX = "ai_account"

_VAULT_LOCK = threading.RLock()


def account_secret_name(account_id: int) -> str:
    return f"{SECRET_AI_ACCOUNT_PREFIX}:{int(account_id)}"


class SecretStore:
    """Baca/tulis rahasia per nama.

    Keyring OS dicoba lebih dulu. Bila backend keyring tidak tersedia, nilai
    disimpan dalam vault JSON yang dienkripsi Fernet di ``data/secrets.vault``.
    Kunci Fernet berada di ``data/secret.key`` dan tidak pernah ditulis ke log.
    """

    def __init__(
        self,
        service: str = DEFAULT_SERVICE,
        key_path: Optional[Path] = None,
        vault_path: Optional[Path] = None,
        keyring_enabled: bool = True,
    ) -> None:
        self.service = service
        self.key_path = Path(key_path or SECRET_KEY_PATH)
        self.vault_path = Path(vault_path or SECRET_VAULT_PATH)
        disabled = os.environ.get("OCR_ARSIP_DISABLE_KEYRING", "").strip().lower()
        self.keyring_enabled = keyring_enabled and disabled not in {
            "1",
            "true",
            "yes",
            "on",
        }

    def _fernet(self) -> Fernet:
        self.key_path.parent.mkdir(parents=True, exist_ok=True)
        key = self.key_path.read_bytes().strip() if self.key_path.exists() else b""
        if not key:
            key = Fernet.generate_key()
            fd = os.open(self.key_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as handle:
                handle.write(key)
            key = key.strip()
        return Fernet(key)

    def _read_vault(self) -> Dict[str, str]:
        if not self.vault_path.exists():
            return {}
        try:
            raw = self.vault_path.read_bytes().strip()
            if not raw:
                return {}
            plain = self._fernet().decrypt(raw)
            data = json.loads(plain.decode("utf-8"))
            items = data.get("items") if isinstance(data, dict) else None
            if not isinstance(items, dict):
                return {}
            return {
                str(key): str(value)
                for key, value in items.items()
                if isinstance(value, str)
            }
        except (InvalidToken, OSError, ValueError, json.JSONDecodeError):
            logger.warning("Vault rahasia tidak dapat dibaca; dianggap kosong.")
            return {}

    def _write_vault(self, items: Dict[str, str]) -> None:
        self.vault_path.parent.mkdir(parents=True, exist_ok=True)
        plain = json.dumps({"version": 1, "items": items}, ensure_ascii=False).encode(
            "utf-8"
        )
        payload = self._fernet().encrypt(plain)
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{self.vault_path.name}.",
            suffix=".tmp",
            dir=str(self.vault_path.parent),
        )
        try:
            if hasattr(os, "fchmod"):
                os.fchmod(fd, 0o600)
            with os.fdopen(fd, "wb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, self.vault_path)
        finally:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)

    def _keyring_get(self, name: str) -> Tuple[bool, Optional[str]]:
        if not self.keyring_enabled:
            return False, None
        try:
            import keyring

            return True, keyring.get_password(self.service, name)
        except Exception:
            return False, None

    def _keyring_set(self, name: str, value: str) -> bool:
        if not self.keyring_enabled:
            return False
        try:
            import keyring

            keyring.set_password(self.service, name, value)
            return True
        except Exception:
            return False

    def _keyring_delete(self, name: str) -> None:
        if not self.keyring_enabled:
            return
        try:
            import keyring

            keyring.delete_password(self.service, name)
        except Exception as exc:
            logger.debug("Hapus password keyring %s gagal (abaikan): %s", name, exc)

    def get(self, name: str) -> str:
        available, value = self._keyring_get(name)
        if available and value is not None:
            return value
        with _VAULT_LOCK:
            return self._read_vault().get(name, "")

    def set(self, name: str, value: str) -> str:
        if not value:
            self.delete(name)
            return "fernet"
        if self._keyring_set(name, value):
            with _VAULT_LOCK:
                items = self._read_vault()
                if name in items:
                    items.pop(name, None)
                    self._write_vault(items)
            return "keyring"
        with _VAULT_LOCK:
            items = self._read_vault()
            items[name] = value
            self._write_vault(items)
        return "fernet"

    def delete(self, name: str) -> None:
        self._keyring_delete(name)
        with _VAULT_LOCK:
            items = self._read_vault()
            if name in items:
                items.pop(name, None)
                self._write_vault(items)

    def keyring_available(self) -> bool:
        available, _ = self._keyring_get("__probe__")
        return available

    def backend_status(self) -> Dict[str, str]:
        if self.keyring_available():
            return {
                "backend": "keyring",
                "label": "Keyring sistem operasi",
                "detail": "Kunci API disimpan di penyimpanan rahasia sistem operasi.",
            }
        return {
            "backend": "fernet",
            "label": "Fallback Fernet lokal",
            "detail": f"Keyring tidak tersedia. Rahasia disimpan terenkripsi di {self.vault_path}.",
        }


def get_secret(name: str, store: Optional[SecretStore] = None) -> str:
    return (store or SecretStore()).get(name)


def set_secret(name: str, value: str, store: Optional[SecretStore] = None) -> str:
    return (store or SecretStore()).set(name, value)


def delete_secret(name: str, store: Optional[SecretStore] = None) -> None:
    (store or SecretStore()).delete(name)


def secret_backend_status(store: Optional[SecretStore] = None) -> Dict[str, str]:
    return (store or SecretStore()).backend_status()
