"""Uji service account server (JWT RS256, cache token, tanpa bocor rahasia)."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

import httpx  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402

from server import service_account  # noqa: E402
from server.service_account import ServiceAccountError  # noqa: E402


def _make_key() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")


def _make_file(directory: Path) -> Path:
    path = directory / "sa.json"
    path.write_text(
        json.dumps(
            {
                "type": "service_account",
                "client_email": "server@proyek.iam.gserviceaccount.com",
                "private_key": _make_key(),
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        ),
        encoding="utf-8",
    )
    return path


class LoadTests(unittest.TestCase):
    def setUp(self) -> None:
        service_account.reset_token_cache()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def test_berkas_hilang_ditolak_dengan_pesan_jelas(self) -> None:
        with self.assertRaises(ServiceAccountError) as ctx:
            service_account.load_service_account(self.dir / "tidak-ada.json")
        self.assertIn("tidak ditemukan", str(ctx.exception))

    def test_env_tidak_diatur_ditolak(self) -> None:
        os.environ.pop(service_account.ENV_SERVICE_ACCOUNT_FILE, None)
        with self.assertRaises(ServiceAccountError):
            service_account.load_service_account()

    def test_repr_tidak_memuat_private_key(self) -> None:
        account = service_account.load_service_account(_make_file(self.dir))
        self.assertNotIn("PRIVATE KEY", repr(account))
        self.assertIn("server@proyek", repr(account))

    def test_json_rusak_tidak_membocorkan_isi(self) -> None:
        path = self.dir / "rusak.json"
        path.write_text("{bukan json", encoding="utf-8")
        with self.assertRaises(ServiceAccountError) as ctx:
            service_account.load_service_account(path)
        self.assertNotIn("bukan json", str(ctx.exception))

    def test_tanpa_client_email_ditolak(self) -> None:
        path = self.dir / "kosong.json"
        path.write_text(json.dumps({"private_key": "x"}), encoding="utf-8")
        with self.assertRaises(ServiceAccountError):
            service_account.load_service_account(path)


class AssertionTests(unittest.TestCase):
    def setUp(self) -> None:
        service_account.reset_token_cache()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.account = service_account.load_service_account(_make_file(Path(tmp.name)))

    def test_jwt_punya_tiga_bagian_dan_klaim_sheets(self) -> None:
        import base64

        token = service_account.build_assertion(self.account, now=1000)
        self.assertEqual(token.count("."), 2)
        payload = token.split(".")[1]
        padded = payload + "=" * (-len(payload) % 4)
        claims = json.loads(base64.urlsafe_b64decode(padded))
        self.assertEqual(claims["iss"], "server@proyek.iam.gserviceaccount.com")
        self.assertIn("spreadsheets", claims["scope"])
        self.assertEqual(claims["exp"], 1000 + 3600)
        self.assertEqual(claims["iat"], 1000)

    def test_signature_dapat_diverifikasi_dengan_public_key(self) -> None:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding

        token = service_account.build_assertion(self.account, now=1000)
        signing_input, signature = token.rsplit(".", 1)
        import base64

        padded = signature + "=" * (-len(signature) % 4)
        signature_bytes = base64.urlsafe_b64decode(padded)
        private_key = serialization.load_pem_private_key(
            self.account.private_key.encode(), password=None
        )
        # Tidak melempar = tanda tangan sah.
        private_key.public_key().verify(
            signature_bytes, signing_input.encode(), padding.PKCS1v15(), hashes.SHA256()
        )


class TokenExchangeTests(unittest.TestCase):
    def setUp(self) -> None:
        service_account.reset_token_cache()
        self.addCleanup(service_account.reset_token_cache)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.account = service_account.load_service_account(_make_file(Path(tmp.name)))

    def test_token_ditukar_dan_di_cache(self) -> None:
        calls: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return httpx.Response(
                200, json={"access_token": "token-uji", "expires_in": 3600}
            )

        transport = httpx.MockTransport(handler)
        first = service_account.access_token(
            self.account, transport=transport, now=1000
        )
        second = service_account.access_token(
            self.account, transport=transport, now=1001
        )
        self.assertEqual(first, "token-uji")
        self.assertEqual(second, "token-uji")
        self.assertEqual(len(calls), 1, "token harus di-cache")

        # Setelah kedaluwarsa (kurangi masa aman) token diminta ulang.
        service_account.access_token(self.account, transport=transport, now=1000 + 3600)
        self.assertEqual(len(calls), 2)

    def test_galat_google_tidak_membocorkan_kredensial(self) -> None:
        transport = httpx.MockTransport(
            lambda request: httpx.Response(400, json={"error": "invalid_grant"})
        )
        with self.assertRaises(ServiceAccountError) as ctx:
            service_account.access_token(self.account, transport=transport, now=1000)
        self.assertNotIn("PRIVATE KEY", str(ctx.exception))

    def test_tanpa_access_token_ditolak(self) -> None:
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json={}))
        with self.assertRaises(ServiceAccountError):
            service_account.access_token(self.account, transport=transport, now=1000)


if __name__ == "__main__":
    unittest.main()
