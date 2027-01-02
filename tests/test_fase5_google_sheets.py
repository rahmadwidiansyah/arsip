"""Test Fase 5: Google OAuth Desktop (PKCE), Sheets API, dan sanitasi rumus.

Pengujian nyata terhadap Google tidak dilakukan (kredensial pengguna belum
tersedia): semua HTTP memakai transport palsu, token hanya di SecretStore uji.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

import httpx  # noqa: E402


def _fake_transport(handler):
    return httpx.MockTransport(handler)


class PkceAndUrlTests(unittest.TestCase):
    def test_pkce_s256_dan_url_otorisasi_tanpa_trigger_onepick(self) -> None:
        from core.engine.google_sheets import (
            DEFAULT_SCOPES,
            build_authorization_url,
            create_pkce_pair,
        )

        verifier, challenge = create_pkce_pair()
        self.assertTrue(verifier)
        self.assertNotEqual(verifier, challenge)
        import base64
        import hashlib

        expected = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
            .rstrip(b"=")
            .decode("ascii")
        )
        self.assertEqual(challenge, expected)

        url = build_authorization_url(
            "client-1.apps.googleusercontent.com",
            "http://127.0.0.1:8677/oauth/callback",
            "state-xyz",
            challenge,
        )
        self.assertIn("code_challenge_method=S256", url)
        # trigger_onepick bukan parameter OAuth resmi dan tidak boleh digabung
        # dengan scope spreadsheets; parameter sudah dihapus.
        self.assertNotIn("trigger_onepick", url)
        self.assertNotIn("client_secret", url)
        from urllib.parse import urlparse, parse_qs

        query = parse_qs(urlparse(url).query)
        scopes_sent = query["scope"][0].split(" ")
        self.assertEqual(set(scopes_sent), set(DEFAULT_SCOPES))
        self.assertNotIn("trigger_onepick", query)
        # Parameter resmi OAuth 2.0 Desktop tetap lengkap.
        self.assertEqual(query["response_type"], ["code"])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(query["access_type"], ["offline"])


class TokenExchangeTests(unittest.TestCase):
    def test_tukar_kode_dan_refresh_mengirim_client_secret(self) -> None:
        from core.engine.google_sheets import (
            exchange_authorization_code,
            refresh_access_token,
        )

        def handler(request: httpx.Request) -> httpx.Response:
            body = dict(
                pair.split("=", 1) for pair in request.content.decode().split("&")
            )
            assert body.get("client_secret") == "secret-rahasia-1"
            if body.get("grant_type") == "authorization_code":
                assert body.get("code_verifier") == "verifier-1"
                return httpx.Response(
                    200, json={"access_token": "at-1", "expires_in": 3600}
                )
            assert body.get("refresh_token") == "rt-1"
            return httpx.Response(
                200, json={"access_token": "at-2", "expires_in": 3600}
            )

        transport = _fake_transport(handler)
        tokens = exchange_authorization_code(
            "client-1",
            "kode-1",
            "verifier-1",
            "http://127.0.0.1:8677/oauth/callback",
            client_secret="secret-rahasia-1",
            transport=transport,
        )
        self.assertEqual(tokens["access_token"], "at-1")
        refreshed = refresh_access_token(
            "client-1",
            "rt-1",
            client_secret="secret-rahasia-1",
            transport=transport,
        )
        self.assertEqual(refreshed["access_token"], "at-2")


class LoopbackServerTests(unittest.TestCase):
    def test_loopback_menangkap_kode_dan_menolak_state_salah(self) -> None:
        import threading
        import urllib.request

        from core.engine.google_sheets import GoogleAuthError, LoopbackServer

        server = LoopbackServer(ports=(0,)) if False else None
        # Port 0 tidak didukung tuple bawaan; pakai port bebas dari tuple default.
        try:
            server = LoopbackServer()
        except Exception as exc:  # noqa: BLE001 - lingkungan CI tanpa port bebas
            self.skipTest(f"port loopback tidak tersedia: {exc}")
        server.expected_state = "st-123"
        server.start()
        try:
            url = f"{server.redirect_uri()}?code=kode-abc&state=st-123"

            def _call():
                urllib.request.urlopen(url, timeout=5).read()

            threading.Thread(target=_call, daemon=True).start()
            result = server.wait_result(timeout=5)
            self.assertEqual(result["code"], "kode-abc")
        finally:
            server.stop()

        # State tidak cocok harus ditolak.
        server2 = LoopbackServer()
        server2.expected_state = "benar"
        server2.start()
        try:
            bad = f"{server2.redirect_uri()}?code=x&state=salah"

            def _call2():
                try:
                    urllib.request.urlopen(bad, timeout=5).read()
                except Exception:  # noqa: BLE001
                    pass

            threading.Thread(target=_call2, daemon=True).start()
            with self.assertRaises(GoogleAuthError):
                server2.wait_result(timeout=5)
        finally:
            server2.stop()


class CredentialsStoreTests(unittest.TestCase):
    def test_token_hanya_di_secretstore_dan_bukan_settings_json(self) -> None:
        from core.secrets import SecretStore
        from core.engine import google_credentials as gc

        with tempfile.TemporaryDirectory() as td:
            store = SecretStore(
                key_path=Path(td) / "secret.key",
                vault_path=Path(td) / "secrets.vault",
                keyring_enabled=False,
            )
            settings_file = Path(td) / "settings.json"

            with (
                patch("core.settings.SETTINGS_FILE", settings_file),
                patch.object(gc, "load_public_settings", return_value={}),
                patch.object(gc, "save_settings", lambda s: None),
            ):
                gc.save_tokens(
                    {
                        "access_token": "at-1",
                        "refresh_token": "rt-1",
                        "expires_in": 3600,
                    },
                    email="arsip@tvri.go.id",
                    store=store,
                )
                self.assertEqual(gc.refresh_token(store=store), "rt-1")
                token = gc.get_access_token(store=store)
                self.assertEqual(token, "at-1")

                # Tidak ada token di settings.json atau berkas lain di folder uji.
                for path in Path(td).iterdir():
                    if path.name in {"secret.key", "secrets.vault"}:
                        continue
                    self.assertNotIn("rt-1", path.read_text(encoding="utf-8"))

                gc.disconnect(store=store)
                self.assertEqual(gc.refresh_token(store=store), "")

    def test_client_secret_di_secretstore_dan_dikirim_saat_refresh_token(self) -> None:
        from core.secrets import SecretStore
        from core.engine import google_credentials as gc

        with tempfile.TemporaryDirectory() as td:
            store = SecretStore(
                key_path=Path(td) / "secret.key",
                vault_path=Path(td) / "secrets.vault",
                keyring_enabled=False,
            )
            seen: dict[str, str] = {}

            def handler(request: httpx.Request) -> httpx.Response:
                seen.update(
                    dict(
                        pair.split("=", 1)
                        for pair in request.content.decode().split("&")
                    )
                )
                return httpx.Response(
                    200, json={"access_token": "at-baru", "expires_in": 3600}
                )

            with (
                patch.object(gc, "_build_cfg", None),
                patch.object(gc, "load_public_settings", return_value={}),
            ):
                gc.save_client_id("client-1.apps.googleusercontent.com", store=store)
                gc.save_client_secret("secret-rahasia-1", store=store)
                gc.save_tokens(
                    {
                        "access_token": "at-lama",
                        "refresh_token": "rt-1",
                        "expires_in": -10,
                    },
                    store=store,
                )
                cfg = gc.load_config(store=store)
                self.assertTrue(cfg["has_client_secret"])
                self.assertTrue(cfg["has_client_secret_override"])
                self.assertNotIn("secret-rahasia-1", json.dumps(cfg))

                token = gc.get_access_token(
                    store=store, transport=_fake_transport(handler)
                )

            self.assertEqual(token, "at-baru")
            self.assertEqual(seen.get("client_secret"), "secret-rahasia-1")
            self.assertEqual(
                seen.get("client_id"), "client-1.apps.googleusercontent.com"
            )
            self.assertEqual(seen.get("refresh_token"), "rt-1")
            # Secret tidak pernah ditulis ke settings.json (hanya SecretStore).
            self.assertFalse((Path(td) / "settings.json").exists())

    def test_kredensial_bawaan_build_dipakai_dan_isian_menimpanya(self) -> None:
        from types import SimpleNamespace

        from core.secrets import SecretStore
        from core.engine import google_credentials as gc

        build_cfg = SimpleNamespace(
            GOOGLE_CLIENT_ID="build-id.apps.googleusercontent.com",
            GOOGLE_CLIENT_SECRET="build-secret",
        )
        with tempfile.TemporaryDirectory() as td:
            store = SecretStore(
                key_path=Path(td) / "secret.key",
                vault_path=Path(td) / "secrets.vault",
                keyring_enabled=False,
            )
            with (
                patch.object(gc, "_build_cfg", build_cfg),
                patch.object(
                    gc,
                    "load_public_settings",
                    return_value={gc.SETTING_SPREADSHEET: ""},
                ),
            ):
                self.assertEqual(
                    gc.resolve_client_credentials(store=store),
                    ("build-id.apps.googleusercontent.com", "build-secret"),
                )
                cfg = gc.load_config(store=store)
                self.assertTrue(cfg["has_oauth_client"])
                self.assertTrue(cfg["has_builtin_client_id"])
                self.assertTrue(cfg["has_builtin_client_secret"])
                self.assertEqual(cfg["client_id"], "")  # bukan nilai build
                self.assertNotIn("build-secret", json.dumps(cfg))

                # Isian pengaturan (SecretStore) menimpa bawaan build.
                gc.save_client_id("override-id.apps.googleusercontent.com", store=store)
                gc.save_client_secret("override-secret", store=store)
                self.assertEqual(
                    gc.resolve_client_credentials(store=store),
                    ("override-id.apps.googleusercontent.com", "override-secret"),
                )
                # Isian UI yang belum disimpan juga menimpa.
                self.assertEqual(
                    gc.resolve_client_credentials(
                        store=store,
                        client_id="ui-id",
                        client_secret="ui-secret",
                    ),
                    ("ui-id", "ui-secret"),
                )

    def test_tanpa_kredensial_build_dan_isian_google_nonaktif(self) -> None:
        from core.secrets import SecretStore
        from core.engine import google_credentials as gc

        with tempfile.TemporaryDirectory() as td:
            store = SecretStore(
                key_path=Path(td) / "secret.key",
                vault_path=Path(td) / "secrets.vault",
                keyring_enabled=False,
            )
            with (
                patch.object(gc, "_build_cfg", None),
                patch.object(gc, "load_public_settings", return_value={}),
            ):
                self.assertEqual(gc.resolve_client_credentials(store=store), ("", ""))
                cfg = gc.load_config(store=store)
                self.assertFalse(cfg["has_client_id"])
                self.assertFalse(cfg["has_client_secret"])
                self.assertFalse(cfg["has_oauth_client"])
                self.assertFalse(cfg["configured"])


class BuildConfigScriptTests(unittest.TestCase):
    def test_skrip_build_menanam_kredensial_tanpa_mencetak_ke_log(self) -> None:
        import subprocess
        import sys

        script = (
            Path(__file__).resolve().parent.parent
            / "packaging"
            / "embed_google_credentials.py"
        )
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "_google_build_config.py"
            env = dict(os.environ)
            env["GOOGLE_CLIENT_ID"] = "build-client-id-123"
            env["GOOGLE_CLIENT_SECRET"] = "build-client-secret-456"
            proc = subprocess.run(
                [sys.executable, str(script), "--output", str(output)],
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            text = output.read_text(encoding="utf-8")
            self.assertIn("build-client-id-123", text)
            self.assertIn("build-client-secret-456", text)
            logs = proc.stdout + proc.stderr
            self.assertNotIn("build-client-id-123", logs)
            self.assertNotIn("build-client-secret-456", logs)
            namespace: dict[str, str] = {}
            exec(compile(text, str(output), "exec"), namespace)
            self.assertEqual(namespace["GOOGLE_CLIENT_ID"], "build-client-id-123")
            self.assertEqual(
                namespace["GOOGLE_CLIENT_SECRET"], "build-client-secret-456"
            )

            # Tanpa env: nilai kosong -> fitur Google nonaktif.
            empty_env = dict(os.environ)
            empty_env.pop("GOOGLE_CLIENT_ID", None)
            empty_env.pop("GOOGLE_CLIENT_SECRET", None)
            subprocess.run(
                [sys.executable, str(script), "--output", str(output)],
                env=empty_env,
                capture_output=True,
                text=True,
                check=True,
            )
            empty_ns: dict[str, str] = {}
            exec(
                compile(output.read_text(encoding="utf-8"), str(output), "exec"),
                empty_ns,
            )
            self.assertEqual(empty_ns["GOOGLE_CLIENT_ID"], "")
            self.assertEqual(empty_ns["GOOGLE_CLIENT_SECRET"], "")

    def test_berkas_build_tidak_di_commit(self) -> None:
        import subprocess

        root = Path(__file__).resolve().parent.parent
        gitignore = (root / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("core/engine/_google_build_config.py", gitignore)
        proc = subprocess.run(
            [
                "git",
                "ls-files",
                "--error-unmatch",
                "core/engine/_google_build_config.py",
            ],
            cwd=root,
            capture_output=True,
        )
        self.assertNotEqual(proc.returncode, 0)


class SheetsApiTests(unittest.TestCase):
    def test_klien_baca_metadata_append_dan_update(self) -> None:
        from core.engine.google_sheets import SheetsApiClient

        seen: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request.url.path + "?" + request.url.params.__str__())
            if request.method == "GET" and request.url.path.endswith(
                "/spreadsheets/ss-1"
            ):
                return httpx.Response(
                    200,
                    json={
                        "properties": {"title": "KK 2026"},
                        "sheets": [{"properties": {"title": "DISPOSISI"}}],
                    },
                )
            if request.method == "POST" and ":append" in str(request.url):
                return httpx.Response(200, json={"updates": {"updatedRows": 1}})
            if request.method == "PUT":
                return httpx.Response(200, json={"updatedCells": 3})
            return httpx.Response(404, json={})

        client = SheetsApiClient("token-abc")
        meta = client.get_spreadsheet("ss-1", transport=_fake_transport(handler))
        self.assertEqual(meta["properties"]["title"], "KK 2026")
        self.assertEqual(client.sheet_title(meta, 0), "DISPOSISI")
        appended = client.append_rows(
            "ss-1",
            "'DISPOSISI'!A5:W5",
            [["a", "b"]],
            transport=_fake_transport(handler),
        )
        self.assertEqual(appended["updates"]["updatedRows"], 1)

    def test_klien_batch_update_dan_cari_metadata(self) -> None:
        from core.engine.google_sheets import SheetsApiClient

        seen: list[tuple[str, dict]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode()) if request.content else {}
            seen.append((request.url.path, body))
            if request.url.path.endswith(":batchUpdate"):
                return httpx.Response(200, json={"replies": [{}]})
            if request.url.path.endswith("/developerMetadata:search"):
                return httpx.Response(
                    200,
                    json={
                        "matchedDeveloperMetadata": [
                            {
                                "developerMetadata": {
                                    "metadataKey": "k",
                                    "metadataValue": "v",
                                }
                            }
                        ]
                    },
                )
            return httpx.Response(404, json={})

        client = SheetsApiClient("token-abc")
        transport = _fake_transport(handler)
        batched = client.batch_update(
            "ss-1", [{"updateCells": {"range": {"sheetId": 11}}}], transport=transport
        )
        self.assertEqual(batched, {"replies": [{}]})
        self.assertTrue(seen[0][0].endswith("/spreadsheets/ss-1:batchUpdate"))
        self.assertEqual(
            seen[0][1]["requests"][0]["updateCells"]["range"]["sheetId"], 11
        )
        found = client.search_developer_metadata(
            "ss-1", "ocr_arsip_request_id", transport=transport
        )
        self.assertEqual(found[0]["developerMetadata"]["metadataValue"], "v")
        self.assertTrue(
            seen[1][0].endswith("/spreadsheets/ss-1/developerMetadata:search")
        )
        self.assertEqual(
            seen[1][1]["dataFilters"][0]["developerMetadataLookup"]["metadataKey"],
            "ocr_arsip_request_id",
        )

    def test_extract_spreadsheet_id_menerima_url_dan_id(self) -> None:
        from core.engine.google_sheets import SheetsApiError, extract_spreadsheet_id

        url_id = "1AbCdefGHIjklMNOpqrS"
        self.assertGreaterEqual(len(url_id), 20)
        self.assertEqual(
            extract_spreadsheet_id(
                f"https://docs.google.com/spreadsheets/d/{url_id}/edit#gid=0"
            ),
            url_id,
        )
        self.assertEqual(extract_spreadsheet_id(url_id), url_id)
        with self.assertRaises(SheetsApiError):
            extract_spreadsheet_id("bukan-tautan")


class SanitizeTests(unittest.TestCase):
    def test_teks_pdf_ai_tidak_pernah_jadi_rumus(self) -> None:
        from core.engine.sheet_sanitize import sanitize_sheet_rows, sanitize_sheet_value

        self.assertEqual(
            sanitize_sheet_value('=IMPORTXML("x","y")'), '\'=IMPORTXML("x","y")'
        )
        self.assertEqual(sanitize_sheet_value("+1+1"), "'+1+1")
        self.assertEqual(sanitize_sheet_value("-2"), "'-2")
        self.assertEqual(sanitize_sheet_value("-"), "-")
        self.assertEqual(sanitize_sheet_value("@x"), "'@x")
        self.assertEqual(sanitize_sheet_value(312), 312)
        self.assertEqual(sanitize_sheet_value("312"), "312")
        self.assertEqual(sanitize_sheet_value("Biasa"), "Biasa")
        cleaned = sanitize_sheet_rows([["=A1", 5, "amp;"], ["+cmd", "halo", None]])
        self.assertEqual(
            cleaned,
            [["'=A1", 5, "amp;"], ["'+cmd", "halo", [None]]][0][:2] + ["amp;"]
            if False
            else [["'=A1", 5, "amp;"], ["'+cmd", "halo", None]],
        )


class SheetsWriterTests(unittest.TestCase):
    BUNDLE = {
        "common": {
            "agenda_number": 1898,
            "no_berkas": 312,
            "kode_klasifikasi": "PB.01.01",
            "tanggal_agenda": "2026-12-19",
            "tanggal_surat": "2026-12-18",
            "asal_surat": "Setjen Kemenkominfo",
            "nomor_surat": "1233/TU.02.01/II/2026",
            "hal": "Undangan rapat",
            "lampiran": "-",
            "jenis_surat": "Disposisi",
            "sifat": "Biasa",
            "kategori": "Intern",
            "tingkat_perkembangan": "Asli",
            "nomor_surat_tugas": "ST-1",
            "digitalisasi": True,
            "link_display": "1898",
            "link_url": "https://drive.google.com/file/d/abc/view",
            "bentuk_surat": "Pdf",
            "unit_pengolah": "Tata Usaha",
            "lokasi_simpan": "Drive Kesekretariatan",
            "rak": "1",
            "box": "2",
            "folder": "3",
            "keterangan": "",
        },
        "items": [
            {
                "no_item": 1,
                "uraian": "=SUM(A1:A9)",
                "tanggal_surat": "2026-12-18",
                "tingkat": "Asli",
                "jumlah": 2,
            },
            {
                "no_item": 2,
                "uraian": "Nota dinas",
                "tanggal_surat": "2026-12-18",
                "tingkat": "Copy",
                "jumlah": 1,
            },
        ],
    }

    SPREADSHEET_URL = (
        "https://docs.google.com/spreadsheets/d/ss-1ABCDEFGHIJKLMNOPQRSTU/edit"
    )
    KK_SHEET_ID = 11
    DIB_SHEET_ID = 22

    KK_HEADER = [
        "Tanggal",
        "Nomor Agenda",
        "Tanggal Surat",
        "Asal Surat",
        "Nomor Surat",
        "Hal",
        "Lampiran",
        "Jenis Surat",
        "Sifat",
        "Klasifikasi Surat",
        "Tingkat Perkembangan",
        "Kategori",
        "Tanggal Disposisi",
        "Nomor Surat Tugas",
        "Digitalisasi",
        "Link Digitalisasi",
        "Arsip",
        "Link Arsip",
        "Tamu",
        "Tanggal Pelaksanaan",
        "Waktu",
        "Tempat",
        "Bentuk Surat",
    ]
    DIB_HEADER = [
        "No. Berkas",
        "Kode Klasifikasi Master",
        "Kode Klasifikasi",
        "Indeks 1",
        "Indeks 2",
        "No. Item Arsip",
        "Uraian Informasi",
        "Tanggal",
        "Tingkat Perkembangan",
        "Jumlah",
        "Unit Pengolah Arsip",
        "Lokasi Simpan",
        "Retensi Arsip",
        "",
        "Status Akhir Arsip",
        "Sistem Klasifikasi",
        "Keterangan Lokasi Simpan",
        "",
        "",
        "Keterangan",
    ]

    def _values(self):
        kk = [list(self.KK_HEADER)]
        for i in range(1, 6):
            row = [""] * 23
            row[0] = "2026-01-0%d" % i
            row[1] = i
            kk.append(row)
        dib = [list(self.DIB_HEADER)]
        for i in range(300, 306):
            row = [""] * 20
            row[0] = i
            row[6] = "Data %d" % i
            dib.append(row)
        return {"kk": kk, "dib": dib}

    def _fake_google(self, values=None, meta_entries=None):
        values = values if values is not None else self._values()
        state = {
            "batch": [],
            "metadata": list(meta_entries or []),
            "searches": [],
            "appends": [],
            "sheets_meta": {"rows": values["kk"], "dib": values["dib"]},
        }
        spreadsheet_id = "ss-1ABCDEFGHIJKLMNOPQRSTU"
        kk_id = self.KK_SHEET_ID
        dib_id = self.DIB_SHEET_ID

        def handler(request: httpx.Request) -> httpx.Response:
            path = str(request.url.path)
            method = request.method
            if method == "GET" and "/values/" in path:
                target = httpx.URL(str(request.url)).raw_path.decode() + str(
                    request.url
                )
                if "DISPOSISI" in target:
                    return httpx.Response(
                        200, json={"values": state["sheets_meta"]["rows"]}
                    )
                if "Master DIB" in target or "Master%20DIB" in target:
                    return httpx.Response(
                        200, json={"values": state["sheets_meta"]["dib"]}
                    )
                return httpx.Response(200, json={"values": []})
            if method == "GET" and path.endswith(f"/spreadsheets/{spreadsheet_id}"):
                return httpx.Response(
                    200,
                    json={
                        "properties": {"title": "Buku Kerja"},
                        "sheets": [
                            {"properties": {"sheetId": kk_id, "title": "DISPOSISI"}},
                            {"properties": {"sheetId": dib_id, "title": "Master DIB"}},
                        ],
                    },
                )
            if method == "POST" and path.endswith(":batchUpdate"):
                body = json.loads(request.content.decode())
                state["batch"].append(body)
                for req in body.get("requests") or []:
                    create = req.get("createDeveloperMetadata")
                    if create:
                        state["metadata"].append(
                            {"developerMetadata": create["developerMetadata"]}
                        )
                return httpx.Response(
                    200, json={"replies": [], "spreadsheetId": spreadsheet_id}
                )
            if method == "POST" and path.endswith("/developerMetadata:search"):
                body = json.loads(request.content.decode())
                state["searches"].append(body)
                key = (
                    (body.get("dataFilters") or [{}])[0].get("developerMetadataLookup")
                    or {}
                ).get("metadataKey")
                matched = [
                    entry
                    for entry in state["metadata"]
                    if entry["developerMetadata"].get("metadataKey") == key
                ]
                return httpx.Response(200, json={"matchedDeveloperMetadata": matched})
            if ":append" in path:
                state["appends"].append(path)
                return httpx.Response(200, json={"updates": {"updatedRows": 1}})
            return httpx.Response(404, json={})

        return state, _fake_transport(handler)

    @staticmethod
    def _cell(cell: dict):
        values = cell.get("userEnteredValue") or {}
        for key, value in values.items():
            return key, value
        return None, None

    def test_build_kk_row_uses_year_specific_disposisi_columns(self) -> None:
        from modules.sekre.sheets_writer import build_kk_row

        common = dict(self.BUNDLE["common"])
        common.update(
            {
                "format_year": 2027,
                "year_fields": {
                    "tanggal_disposisi": "2027-01-05",
                    "tujuan": "KPP Umum",
                    "link_arsip": "https://example.test/arsip",
                    "tamu": "Tamu",
                    "status": "Hadir",
                    "metode": "Daring",
                },
            }
        )
        row_2027 = build_kk_row(common, 10)
        self.assertEqual(len(row_2027), 24)
        self.assertEqual(row_2027[13], "KPP Umum")
        self.assertEqual(row_2027[14], "ST-1")
        self.assertEqual(row_2027[16], "https://example.test/arsip")
        self.assertEqual(row_2027[21], "Hadir")
        self.assertEqual(row_2027[22], "Daring")
        common["format_year"] = None
        # Format otomatis mengikuti tahun agenda; tanggal surat 2027 dengan
        # agenda 2026 tetap format 2026 (23 kolom).
        common["tanggal_surat"] = "2027-01-04"
        self.assertEqual(len(build_kk_row(common, 10)), 23)
        common["tanggal_agenda"] = "2027-01-05"
        self.assertEqual(len(build_kk_row(common, 10)), 24)

        common["format_year"] = 2026
        common["year_fields"] = {
            "link_digitalisasi": "https://example.test/digital",
            "arsip": True,
            "link_arsip": "https://example.test/arsip-2026",
        }
        row_2026 = build_kk_row(common, 10)
        self.assertEqual(len(row_2026), 23)
        self.assertEqual(row_2026[13], "ST-1")
        self.assertTrue(row_2026[14])
        self.assertEqual(row_2026[15], "https://example.test/digital")
        self.assertTrue(row_2026[16])
        self.assertEqual(row_2026[17], "https://example.test/arsip-2026")

    def test_tulis_bundle_satu_batch_update_dengan_id_dan_dropdown_tersalin(
        self,
    ) -> None:
        from datetime import date

        from modules.sekre.sheets_writer import METADATA_KEY, write_bundle

        state, transport = self._fake_google()
        result = write_bundle(
            "token-abc",
            self.SPREADSHEET_URL,
            self.BUNDLE,
            separator=",",
            transport=transport,
            request_id="req-satu",
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["requestId"], "req-satu")
        self.assertFalse(result["deduplicated"])
        self.assertEqual(result["kkRow"], 7)
        self.assertEqual(result["dibRows"], [8, 9])

        # KK + DIB ditulis dalam SATU batchUpdate atomik, bukan dua append.
        self.assertEqual(len(state["batch"]), 1)
        self.assertEqual(state["appends"], [])
        requests = state["batch"][0]["requests"]
        updates = [r["updateCells"] for r in requests if "updateCells" in r]
        self.assertEqual(len(updates), 2)
        kk_update = next(
            u for u in updates if u["range"]["sheetId"] == self.KK_SHEET_ID
        )
        dib_update = next(
            u for u in updates if u["range"]["sheetId"] == self.DIB_SHEET_ID
        )
        self.assertEqual(kk_update["range"]["startRowIndex"], 6)
        self.assertEqual(kk_update["range"]["endRowIndex"], 7)
        self.assertEqual(dib_update["range"]["startRowIndex"], 7)
        self.assertEqual(dib_update["range"]["endRowIndex"], 9)

        kk_values = kk_update["rows"][0]["values"]
        self.assertEqual(len(kk_values), 23)
        date_kind, date_value = self._cell(kk_values[0])
        self.assertEqual(date_kind, "numberValue")
        self.assertEqual(date_value, (date(2026, 12, 19) - date(1899, 12, 30)).days)
        self.assertEqual(self._cell(kk_values[1]), ("numberValue", 1898))
        # Rumus klasifikasi KK kolom J menunjuk baris tujuan (E7).
        self.assertEqual(self._cell(kk_values[9])[0], "formulaValue")
        self.assertIn("E7", self._cell(kk_values[9])[1])

        dib_rows = dib_update["rows"]
        self.assertEqual(len(dib_rows), 2)
        first_dib = dib_rows[0]["values"]
        second_dib = dib_rows[1]["values"]
        self.assertEqual(len(first_dib), 20)
        # Nilai "-" dan teks berawalan "=" tetap teks apa adanya (stringValue
        # tidak dianggap rumus, jadi tanpa apostrof pengaman).
        self.assertEqual(self._cell(kk_values[6]), ("stringValue", "-"))
        self.assertEqual(self._cell(first_dib[6]), ("stringValue", "=SUM(A1:A9)"))
        self.assertEqual(self._cell(second_dib[6]), ("stringValue", "Nota dinas"))
        for cell in kk_values + first_dib + second_dib:
            kind, value = self._cell(cell)
            if kind == "stringValue":
                self.assertFalse(str(value).startswith("'"))
        # Rumus DIB menunjuk baris masing-masing.
        self.assertEqual(self._cell(first_dib[2])[0], "formulaValue")
        self.assertIn("B8", self._cell(first_dib[2])[1])
        self.assertIn("B9", self._cell(second_dib[2])[1])

        # Dropdown + format disalin dari baris contoh (baris data terakhir).
        validation_copies = [
            r["copyPaste"]
            for r in requests
            if "copyPaste" in r
            and r["copyPaste"]["pasteType"] == "PASTE_DATA_VALIDATION"
        ]
        self.assertEqual(len(validation_copies), 3)  # 1 KK + 2 baris DIB
        kk_copy = next(
            c for c in validation_copies if c["source"]["sheetId"] == self.KK_SHEET_ID
        )
        self.assertEqual(kk_copy["source"]["startRowIndex"], 1)  # baris contoh tetap 2
        self.assertEqual(kk_copy["destination"]["startRowIndex"], 6)  # baris baru 7
        dib_copies = [
            c for c in validation_copies if c["source"]["sheetId"] == self.DIB_SHEET_ID
        ]
        self.assertEqual(
            [c["destination"]["startRowIndex"] for c in dib_copies], [7, 8]
        )
        self.assertTrue(
            all(c["source"]["startRowIndex"] == 16 for c in dib_copies)
        )  # contoh baris 17
        format_copies = [
            r["copyPaste"]
            for r in requests
            if "copyPaste" in r and r["copyPaste"]["pasteType"] == "PASTE_FORMAT"
        ]
        self.assertEqual(len(format_copies), 3)

        # ID unik tersimpan di metadata tiap baris yang ditulis.
        metadata = [
            r["createDeveloperMetadata"]["developerMetadata"]
            for r in requests
            if "createDeveloperMetadata" in r
        ]
        self.assertEqual(len(metadata), 2)
        self.assertTrue(all(m["metadataKey"] == METADATA_KEY for m in metadata))
        self.assertTrue(all(m["metadataValue"] == "req-satu" for m in metadata))
        kk_meta = next(
            m
            for m in metadata
            if m["location"]["dimensionRange"]["sheetId"] == self.KK_SHEET_ID
        )
        self.assertEqual(kk_meta["location"]["dimensionRange"]["startIndex"], 6)
        dib_meta = next(
            m
            for m in metadata
            if m["location"]["dimensionRange"]["sheetId"] == self.DIB_SHEET_ID
        )
        self.assertEqual(dib_meta["location"]["dimensionRange"]["startIndex"], 7)
        self.assertEqual(dib_meta["location"]["dimensionRange"]["endIndex"], 9)

    def test_baris_contoh_dropdown_bisa_diubah_dan_default_2_dan_17(self) -> None:
        from modules.sekre.sheets_writer import write_bundle

        state, transport = self._fake_google()
        write_bundle(
            "token-abc",
            self.SPREADSHEET_URL,
            self.BUNDLE,
            transport=transport,
            request_id="req-contoh-custom",
            kk_example_row=4,
            dib_example_row=20,
        )
        requests = state["batch"][0]["requests"]
        copies = [
            r["copyPaste"]
            for r in requests
            if "copyPaste" in r
            and r["copyPaste"]["pasteType"] == "PASTE_DATA_VALIDATION"
        ]
        kk_copy = next(c for c in copies if c["source"]["sheetId"] == self.KK_SHEET_ID)
        self.assertEqual(kk_copy["source"]["startRowIndex"], 3)  # baris 4
        dib_copy = next(
            c for c in copies if c["source"]["sheetId"] == self.DIB_SHEET_ID
        )
        self.assertEqual(dib_copy["source"]["startRowIndex"], 19)  # baris 20

        # Nilai pengaturan tidak valid/kosong kembali ke bawaan 2 dan 17.
        from modules.sekre.sheets_writer import example_rows_from_settings

        self.assertEqual(example_rows_from_settings({}), (2, 17))
        self.assertEqual(
            example_rows_from_settings(
                {
                    "sekre_sheet_kk_example_row": 4,
                    "sekre_sheet_dib_example_row": 20,
                }
            ),
            (4, 20),
        )
        self.assertEqual(
            example_rows_from_settings(
                {
                    "sekre_sheet_kk_example_row": "rusak",
                    "sekre_sheet_dib_example_row": 0,
                }
            ),
            (2, 17),
        )

    def test_retry_id_sama_dideduplikasi_tanpa_tulis_ulang(self) -> None:
        from modules.sekre.sheets_writer import write_bundle

        state, transport = self._fake_google()
        first = write_bundle(
            "token-abc",
            self.SPREADSHEET_URL,
            self.BUNDLE,
            transport=transport,
            request_id="req-retry",
        )
        second = write_bundle(
            "token-abc",
            self.SPREADSHEET_URL,
            self.BUNDLE,
            transport=transport,
            request_id="req-retry",
        )
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(second["kkRow"], first["kkRow"])
        self.assertEqual(second["dibRows"], first["dibRows"])
        self.assertEqual(second["requestId"], "req-retry")
        self.assertEqual(len(state["batch"]), 1)  # tidak ada tulis kedua
        self.assertEqual(len(state["appends"]), 0)
        self.assertGreaterEqual(len(state["searches"]), 2)

    def test_agenda_duplikat_dengan_id_berbeda_ditolak(self) -> None:
        from modules.sekre.sheets_writer import SheetsWriteError, write_bundle

        values = self._values()
        dup = list(values["kk"][0])
        dup[0] = "2026-01-01"
        dup[1] = 1898  # agenda yang sama sudah ada di baris 2
        values["kk"].insert(2, dup)
        state, transport = self._fake_google(values=values)
        with self.assertRaises(SheetsWriteError) as ctx:
            write_bundle(
                "token-abc",
                self.SPREADSHEET_URL,
                self.BUNDLE,
                transport=transport,
                request_id="req-berbeda",
            )
        self.assertIn("1898", str(ctx.exception))
        self.assertIn("sudah ada", str(ctx.exception))
        self.assertEqual(state["batch"], [])

    def test_bundle_tanpa_item_ditolak(self) -> None:
        from modules.sekre.sheets_writer import SheetsWriteError, write_bundle

        with self.assertRaises(SheetsWriteError):
            write_bundle("token", "ss-1", {"common": {}, "items": []})


class SyncBackendTests(unittest.TestCase):
    def test_sync_bundle_pakai_backend_sheets_api_bila_google_terhubung(self) -> None:
        import tests.test_phase4_sekre as helper_mod

        factory, _root = helper_mod._make_temp_db(self)
        settings = {
            "sekre_no_berkas_terakhir": "0",
            "sekre_tsv_separator": ";",
            "sekre_sheet_kk_example_row": 4,
            "sekre_sheet_dib_example_row": 20,
        }
        with (
            patch("modules.sekre.service.SessionLocal", factory),
            patch("modules.sekre.service.init_db", lambda: None),
            patch("modules.sekre.service.load_settings", lambda: dict(settings)),
            patch(
                "modules.sekre.service.save_settings",
                lambda s: settings.update(s) or True,
            ),
        ):
            from modules.sekre.service import service as sekre_service

            bundle = (
                dict(helper_mod.SekreUiTests.BUNDLE_1898)
                if hasattr(helper_mod.SekreUiTests, "BUNDLE_1898")
                else {
                    "agenda_number": 1898,
                    "no_berkas": 312,
                    "kode_klasifikasi": "PB.01.01",
                    "hal": "Undangan",
                    "items": [
                        {
                            "no_item": 1,
                            "uraian": "Uraian",
                            "jumlah": 1,
                            "tingkat": "Asli",
                        }
                    ],
                }
            )
            saved = sekre_service.save_bundle(bundle, state="completed")
            bundle_id = saved["bundle_id"]

            written = {"called": False, "count": 0}

            def _FakeCreds_config():
                return {
                    "client_id": "cid",
                    "has_client_id": True,
                    "has_refresh_token": True,
                    "spreadsheet_url": "https://docs.google.com/spreadsheets/d/ss-1ABCDEFGHIJKLMNOPQRSTU/edit",
                    "configured": True,
                    "account_email": "a@b.c",
                }

            class _FakeWriter:
                @staticmethod
                def write_bundle(access_token, spreadsheet_url, data, **kwargs):
                    written["called"] = True
                    written["count"] += 1
                    written["access"] = access_token
                    written["url"] = spreadsheet_url
                    written["kwargs"] = kwargs
                    return {"ok": True, "kkRow": 7, "dibRows": [8]}

            class _FakeCreds:
                @staticmethod
                def load_config():
                    return {
                        "client_id": "cid",
                        "has_client_id": True,
                        "has_refresh_token": True,
                        "spreadsheet_url": "https://docs.google.com/spreadsheets/d/ss-1/edit",
                        "configured": True,
                        "account_email": "a@b.c",
                    }

                @staticmethod
                def get_access_token():
                    return "token-langsung"

            with (
                patch(
                    "core.engine.google_credentials.load_config",
                    return_value=_FakeCreds_config(),
                    create=True,
                ),
                patch(
                    "core.engine.google_credentials.get_access_token",
                    return_value="token-langsung",
                    create=True,
                ),
                patch(
                    "modules.sekre.sheets_writer.write_bundle",
                    staticmethod(_FakeWriter.write_bundle),
                ),
            ):
                res = sekre_service.sync_bundle_to_sheets(bundle_id)
            self.assertTrue(written["called"])
            self.assertEqual(res["backend"], "google_sheets_api")
            self.assertEqual(res["kkRow"], 7)
            # request_id unik bundle diteruskan ke penulis untuk anti-dobel.
            self.assertTrue(written["kwargs"].get("request_id"))
            self.assertEqual(res["requestId"], written["kwargs"]["request_id"])
            # Baris contoh dropdown dari pengaturan ikut diteruskan.
            self.assertEqual(written["kwargs"].get("kk_example_row"), 4)
            self.assertEqual(written["kwargs"].get("dib_example_row"), 20)
            updated = sekre_service.get_bundle(bundle_id)
            self.assertEqual(updated["sync_status"], "sent")

            # Klik ganda/retry setelah sukses tidak memanggil penulis lagi.
            again = sekre_service.sync_bundle_to_sheets(bundle_id)
            self.assertTrue(again.get("already_sent"))
            self.assertEqual(written["count"], 1)

    def test_sync_bundle_fallback_ke_apps_script_bila_google_belum_ada(self) -> None:
        import tests.test_phase4_sekre as helper_mod

        factory, _root = helper_mod._make_temp_db(self)
        settings = {"sekre_no_berkas_terakhir": "0", "sekre_tsv_separator": ";"}
        with (
            patch("modules.sekre.service.SessionLocal", factory),
            patch("modules.sekre.service.init_db", lambda: None),
            patch("modules.sekre.service.load_settings", lambda: dict(settings)),
            patch(
                "modules.sekre.service.save_settings",
                lambda s: settings.update(s) or True,
            ),
        ):
            from modules.sekre.service import service as sekre_service

            bundle = {
                "agenda_number": 42,
                "no_berkas": 7,
                "kode_klasifikasi": "PB.02",
                "hal": "Surat",
                "tanggal_agenda": "2026-03-02",
                "tanggal_surat": "2026-03-01",
                "asal_surat": "Sekretariat",
                "nomor_surat": "42/PB.02/III/2026",
                "jenis_surat": "Surat",
                "sifat": "Biasa",
                "kategori": "Intern",
                "items": [
                    {"no_item": 1, "uraian": "Uraian", "jumlah": 1, "tingkat": "Asli"}
                ],
            }
            saved = sekre_service.save_bundle(bundle, state="completed")
            bundle_id = saved["bundle_id"]

            class _FakeCreds:
                @staticmethod
                def load_config():
                    return {
                        "configured": False,
                        "has_client_id": False,
                        "has_refresh_token": False,
                        "spreadsheet_url": "",
                    }

            with (
                patch(
                    "core.engine.google_credentials.load_config",
                    _FakeCreds.load_config,
                    create=True,
                ),
                patch(
                    "modules.sekre.sheets_client.send_bundle",
                    return_value={"ok": True, "kkRow": 3, "dibRows": [4]},
                ),
            ):
                res = sekre_service.sync_bundle_to_sheets(bundle_id)
            self.assertTrue(res["ok"])
            self.assertNotIn("backend", res)  # jalur lama: tanpa kunci backend
            updated = sekre_service.get_bundle(bundle_id)
            self.assertEqual(updated["sync_status"], "sent")


if __name__ == "__main__":
    unittest.main()
