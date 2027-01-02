"""Uji konfigurasi server Fase 7: wajib aman secara default."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from server import config
from server.config import ServerConfigError


class ServerConfigTests(unittest.TestCase):
    def test_database_url_wajib_postgresql(self) -> None:
        with patch.dict(
            "os.environ", {"OCR_ARSIP_SERVER_DATABASE_URL": ""}, clear=False
        ):
            with self.assertRaises(ServerConfigError):
                config.database_url()

        with patch.dict(
            "os.environ",
            {"OCR_ARSIP_SERVER_DATABASE_URL": "postgresql+psycopg://u:p@db:5432/arsip"},
        ):
            self.assertTrue(config.database_url().startswith("postgresql"))

        # SQLite hanya untuk pengujian (opt-in).
        with patch.dict(
            "os.environ",
            {
                "OCR_ARSIP_SERVER_DATABASE_URL": "sqlite:///tmp/x.db",
                "OCR_ARSIP_SERVER_ALLOW_SQLITE": "",
            },
        ):
            with self.assertRaises(ServerConfigError):
                config.database_url()
        with patch.dict(
            "os.environ",
            {
                "OCR_ARSIP_SERVER_DATABASE_URL": "sqlite:///tmp/x.db",
                "OCR_ARSIP_SERVER_ALLOW_SQLITE": "1",
            },
        ):
            self.assertTrue(config.database_url().startswith("sqlite"))

    def test_secret_key_minimal_32_karakter(self) -> None:
        with patch.dict(
            "os.environ", {"OCR_ARSIP_SERVER_SECRET_KEY": "terlalu-pendek"}
        ):
            with self.assertRaises(ServerConfigError):
                config.secret_key()
        with patch.dict("os.environ", {"OCR_ARSIP_SERVER_SECRET_KEY": "k" * 32}):
            self.assertEqual(config.secret_key(), "k" * 32)

    def test_generate_secret_key_cukup_panjang(self) -> None:
        key = config.generate_secret_key()
        self.assertGreaterEqual(len(key), 32)
        self.assertNotEqual(key, config.generate_secret_key())


if __name__ == "__main__":
    unittest.main()
