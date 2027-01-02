"""Uji penulisan Sheets dari server via service account (transport palsu).

Google sungguhan BELUM TERVERIFIKASI: tidak ada kredensial service account
pengguna, jadi yang diuji adalah kontrak HTTP (URL, metode, isi) dan bahwa
kredensial tidak bocor ke luar proses.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

import httpx  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402

from server import service_account, sheets_sync  # noqa: E402
from server.sheets_sync import ServerSheetsError  # noqa: E402

SHEET_URL = (
    "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWx/edit#gid=0"
)


def _service_account_file(directory: Path) -> Path:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()
    path = directory / "sa.json"
    path.write_text(
        json.dumps(
            {
                "client_email": "server@proyek.iam.gserviceaccount.com",
                "private_key": pem,
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        ),
        encoding="utf-8",
    )
    return path


BUNDLE = {
    "common": {
        "nomor_surat": "800/123",
        "tanggal_surat": "2026-01-05",
        "hal": "Undangan",
        "kode_klasifikasi": "005",
        "indeks_1": "Rapat",
        "indeks_2": "Internal",
        "jumlah_halaman": "2",
        "penerima": "Kepala",
        "uraian": "Undangan rapat koordinasi",
        "agenda_number": 4,
    },
    "items": [
        {"uraian": "Undangan rapat", "jumlah_halaman": "2", "kode": "005"},
    ],
}


class SheetsSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        service_account.reset_token_cache()
        self.addCleanup(service_account.reset_token_cache)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.sa_path = _service_account_file(Path(tmp.name))
        self.account = service_account.load_service_account(self.sa_path)

    def _transport(self):
        self.calls: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            self.calls.append(request)
            url = str(request.url)
            path = str(request.url.path)
            if "oauth2.googleapis.com" in url:
                return httpx.Response(
                    200, json={"access_token": "sa-token", "expires_in": 3600}
                )
            if request.method == "GET" and "/values/" in path:
                # Spreadsheet kosong: baris pertama setelah header.
                return httpx.Response(200, json={"values": [["No"]]})
            if request.method == "GET":
                return httpx.Response(
                    200,
                    json={
                        "properties": {"title": "Uji"},
                        "sheets": [
                            {"properties": {"sheetId": 0, "title": "DISPOSISI"}},
                            {"properties": {"sheetId": 1, "title": "Master DIB"}},
                        ],
                    },
                )
            if request.method == "POST" and path.endswith("/developerMetadata:search"):
                return httpx.Response(200, json={"matchedDeveloperMetadata": []})
            if request.method == "POST" and path.endswith(":batchUpdate"):
                return httpx.Response(200, json={"replies": [], "spreadsheetId": "x"})
            if "append" in url or ":append" in url:
                return httpx.Response(200, json={"updates": {"updatedRows": 1}})
            return httpx.Response(200, json={})

        return httpx.MockTransport(handler)

    def _settings(self):
        return patch(
            "core.engine.google_credentials.load_config",
            return_value={"spreadsheet_url": SHEET_URL},
        )

    def test_write_bundle_memakai_token_service_account(self) -> None:
        transport = self._transport()
        with self._settings():
            result = sheets_sync.write_bundle(
                BUNDLE, transport=transport, account=self.account
            )
        self.assertTrue(result.get("ok"))
        auth_headers = [
            call.headers.get("authorization")
            for call in self.calls
            if ":batchUpdate" in str(call.url)
        ]
        self.assertEqual(len(auth_headers), 1)
        self.assertEqual(auth_headers[0], "Bearer sa-token")

        # Penukaran token memakai grant JWT, bukan client secret pengguna.
        exchange = [
            call for call in self.calls if "oauth2.googleapis.com" in str(call.url)
        ][0]
        body = parse_qs(exchange.content.decode())
        self.assertEqual(
            body["grant_type"], ["urn:ietf:params:oauth:grant-type:jwt-bearer"]
        )
        self.assertIn("assertion", body)

    def test_isi_baris_tidak_membocorkan_kredensial(self) -> None:
        transport = self._transport()
        with self._settings():
            sheets_sync.write_bundle(BUNDLE, transport=transport, account=self.account)
        payloads = " ".join(call.content.decode(errors="ignore") for call in self.calls)
        self.assertNotIn("PRIVATE KEY", payloads)
        self.assertNotIn(self.account.private_key[:40], payloads)

    def test_url_spreadsheet_belum_diatur_ditolak(self) -> None:
        with patch(
            "core.engine.google_credentials.load_config",
            return_value={"spreadsheet_url": ""},
        ):
            with self.assertRaises(ServerSheetsError):
                sheets_sync.write_bundle(
                    {}, transport=self._transport(), account=self.account
                )

    def test_galat_api_dibungkus_jadi_server_sheets_error(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if "oauth2.googleapis.com" in str(request.url):
                return httpx.Response(
                    200, json={"access_token": "sa-token", "expires_in": 3600}
                )
            return httpx.Response(403, json={"error": {"message": "denied"}})

        with self._settings():
            with self.assertRaises(ServerSheetsError):
                sheets_sync.write_bundle(
                    BUNDLE, transport=httpx.MockTransport(handler), account=self.account
                )


if __name__ == "__main__":
    unittest.main()
