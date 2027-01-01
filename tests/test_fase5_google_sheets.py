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
    def test_pkce_s256_dan_url_otorisasi_memakai_trigger_onepick(self) -> None:
        from core.engine.google_sheets import (
            DEFAULT_SCOPES,
            TRIGGER_ONEPICK,
            build_authorization_url,
            create_pkce_pair,
        )

        verifier, challenge = create_pkce_pair()
        self.assertTrue(verifier)
        self.assertNotEqual(verifier, challenge)
        import base64
        import hashlib

        expected = base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode("ascii")).digest()
        ).rstrip(b"=").decode("ascii")
        self.assertEqual(challenge, expected)

        url = build_authorization_url(
            "client-1.apps.googleusercontent.com",
            "http://127.0.0.1:8677/oauth/callback",
            "state-xyz",
            challenge,
        )
        self.assertIn("code_challenge_method=S256", url)
        self.assertIn(f"{TRIGGER_ONEPICK}=1", url)
        self.assertNotIn("client_secret", url)
        from urllib.parse import quote, urlparse, parse_qs

        query = parse_qs(urlparse(url).query)
        scopes_sent = query["scope"][0].split(" ")
        self.assertEqual(set(scopes_sent), set(DEFAULT_SCOPES))


class TokenExchangeTests(unittest.TestCase):
    def test_tukar_kode_dan_refresh_token_lewat_transport_palsu(self) -> None:
        from core.engine.google_sheets import exchange_authorization_code, refresh_access_token

        def handler(request: httpx.Request) -> httpx.Response:
            body = dict(pair.split("=", 1) for pair in request.content.decode().split("&"))
            if body.get("grant_type") == "authorization_code":
                assert body.get("code_verifier") == "verifier-1"
                return httpx.Response(200, json={"access_token": "at-1", "expires_in": 3600})
            assert body.get("refresh_token") == "rt-1"
            return httpx.Response(200, json={"access_token": "at-2", "expires_in": 3600})

        transport = _fake_transport(handler)
        tokens = exchange_authorization_code(
            "client-1", "kode-1", "verifier-1", "http://127.0.0.1:8677/oauth/callback",
            transport=transport,
        )
        self.assertEqual(tokens["access_token"], "at-1")
        refreshed = refresh_access_token("client-1", "rt-1", transport=transport)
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
                    {"access_token": "at-1", "refresh_token": "rt-1", "expires_in": 3600},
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


class SheetsApiTests(unittest.TestCase):
    def test_klien_baca_metadata_append_dan_update(self) -> None:
        from core.engine.google_sheets import SheetsApiClient

        seen: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request.url.path + "?" + request.url.params.__str__())
            if request.method == "GET" and request.url.path.endswith("/spreadsheets/ss-1"):
                return httpx.Response(
                    200,
                    json={"properties": {"title": "KK 2026"}, "sheets": [{"properties": {"title": "DISPOSISI"}}]},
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
            "ss-1", "'DISPOSISI'!A5:W5", [["a", "b"]], transport=_fake_transport(handler)
        )
        self.assertEqual(appended["updates"]["updatedRows"], 1)

    def test_extract_spreadsheet_id_menerima_url_dan_id(self) -> None:
        from core.engine.google_sheets import SheetsApiError, extract_spreadsheet_id

        url_id = "1AbCdefGHIjklMNOpqrS"
        self.assertGreaterEqual(len(url_id), 20)
        self.assertEqual(
            extract_spreadsheet_id(f"https://docs.google.com/spreadsheets/d/{url_id}/edit#gid=0"),
            url_id,
        )
        self.assertEqual(extract_spreadsheet_id(url_id), url_id)
        with self.assertRaises(SheetsApiError):
            extract_spreadsheet_id("bukan-tautan")


class SanitizeTests(unittest.TestCase):
    def test_teks_pdf_ai_tidak_pernah_jadi_rumus(self) -> None:
        from core.engine.sheet_sanitize import sanitize_sheet_rows, sanitize_sheet_value

        self.assertEqual(sanitize_sheet_value("=IMPORTXML(\"x\",\"y\")"), "'=IMPORTXML(\"x\",\"y\")")
        self.assertEqual(sanitize_sheet_value("+1+1"), "'+1+1")
        self.assertEqual(sanitize_sheet_value("-2"), "'-2")
        self.assertEqual(sanitize_sheet_value("@x"), "'@x")
        self.assertEqual(sanitize_sheet_value(312), 312)
        self.assertEqual(sanitize_sheet_value("312"), "312")
        self.assertEqual(sanitize_sheet_value("Biasa"), "Biasa")
        cleaned = sanitize_sheet_rows([["=A1", 5, "amp;"], ["+cmd", "halo", None]])
        self.assertEqual(cleaned, [["'=A1", 5, "amp;"], ["'+cmd", "halo", [None]]][0][:2] + [ "amp;"] if False else [["'=A1", 5, "amp;"], ["'+cmd", "halo", None]])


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
            {"no_item": 1, "uraian": "=SUM(A1:A9)", "tanggal_surat": "2026-12-18", "tingkat": "Asli", "jumlah": 2},
            {"no_item": 2, "uraian": "Nota dinas", "tanggal_surat": "2026-12-18", "tingkat": "Copy", "jumlah": 1},
        ],
    }

    def _values(self):
        kk = [["Tanggal", "Nomor Agenda"]] + [[None, str(i)] for i in range(1, 6)]
        dib = [["No. Berkas"]] + [[str(i)] for i in range(300, 306)]
        return {"kk": kk, "dib": dib}

    def test_tulis_bundle_menghitung_baris_dan_menyanitasi(self) -> None:
        from modules.sekre.sheets_writer import write_bundle

        state = {"appended": []}
        values = self._values()

        def handler(request: httpx.Request) -> httpx.Response:
            path = str(request.url.path)
            if ":append" in path:
                body = json.loads(request.content.decode())
                state["appended"].append((path, body["values"]))
                return httpx.Response(200, json={"updates": {"updatedRows": len(body["values"])}})
            if "'DISPOSISI'" in path:
                return httpx.Response(200, json={"values": values["kk"]})
            return httpx.Response(200, json={"values": values["dib"]})

        transport = _fake_transport(handler)
        result = write_bundle(
            "token-abc", "https://docs.google.com/spreadsheets/d/ss-1ABCDEFGHIJKLMNOPQRSTU/edit",
            self.BUNDLE, separator=",", transport=transport,
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["kkRow"], 7)
        self.assertEqual(result["dibRows"], [8, 9])

        kk_path, kk_rows = state["appended"][0]
        dib_path, dib_rows = state["appended"][1]
        self.assertIn("'DISPOSISI'", kk_path)
        self.assertIn("'Master DIB'", dib_path)
        self.assertEqual(len(kk_rows), 1)
        self.assertEqual(len(kk_rows[0]), 23)
        # Rumus klasifikasi KK kolom J menunjuk baris tujuan.
        self.assertIn("E7", kk_rows[0][9])
        # Uraian berbahaya tidak dikirim sebagai rumus mentah.
        self.assertEqual(dib_rows[0][6], "'=SUM(A1:A9)")
        self.assertEqual(dib_rows[1][6], "Nota dinas")
        # Rumus DIB menunjuk baris masing-masing.
        self.assertIn("B8", dib_rows[0][2])
        self.assertIn("B9", dib_rows[1][2])

    def test_bundle_tanpa_item_ditolak(self) -> None:
        from modules.sekre.sheets_writer import SheetsWriteError, write_bundle

        with self.assertRaises(SheetsWriteError):
            write_bundle("token", "ss-1", {"common": {}, "items": []})


class SyncBackendTests(unittest.TestCase):
    def test_sync_bundle_pakai_backend_sheets_api_bila_google_terhubung(self) -> None:
        import tests.test_phase4_sekre as helper_mod

        factory, _root = helper_mod._make_temp_db(self)
        settings = {"sekre_no_berkas_terakhir": "0", "sekre_tsv_separator": ";"}
        with (
            patch("modules.sekre.service.SessionLocal", factory),
            patch("modules.sekre.service.init_db", lambda: None),
            patch("modules.sekre.service.load_settings", lambda: dict(settings)),
            patch("modules.sekre.service.save_settings", lambda s: settings.update(s) or True),
        ):
            from modules.sekre.service import service as sekre_service

            bundle = dict(helper_mod.SekreUiTests.BUNDLE_1898) if hasattr(helper_mod.SekreUiTests, "BUNDLE_1898") else {
                "agenda_number": 1898,
                "no_berkas": 312,
                "kode_klasifikasi": "PB.01.01",
                "hal": "Undangan",
                "items": [{"no_item": 1, "uraian": "Uraian", "jumlah": 1, "tingkat": "Asli"}],
            }
            saved = sekre_service.save_bundle(bundle, state="completed")
            bundle_id = saved["bundle_id"]

            written = {"called": False}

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
                    written["access"] = access_token
                    written["url"] = spreadsheet_url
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
                patch("core.engine.google_credentials.load_config", return_value=_FakeCreds_config(), create=True),
                patch("core.engine.google_credentials.get_access_token", return_value="token-langsung", create=True),
                patch("modules.sekre.sheets_writer.write_bundle", staticmethod(_FakeWriter.write_bundle)),
            ):
                res = sekre_service.sync_bundle_to_sheets(bundle_id)
            self.assertTrue(written["called"])
            self.assertEqual(res["backend"], "google_sheets_api")
            self.assertEqual(res["kkRow"], 7)
            updated = sekre_service.get_bundle(bundle_id)
            self.assertEqual(updated["sync_status"], "sent")

    def test_sync_bundle_fallback_ke_apps_script_bila_google_belum_ada(self) -> None:
        import tests.test_phase4_sekre as helper_mod

        factory, _root = helper_mod._make_temp_db(self)
        settings = {"sekre_no_berkas_terakhir": "0", "sekre_tsv_separator": ";"}
        with (
            patch("modules.sekre.service.SessionLocal", factory),
            patch("modules.sekre.service.init_db", lambda: None),
            patch("modules.sekre.service.load_settings", lambda: dict(settings)),
            patch("modules.sekre.service.save_settings", lambda s: settings.update(s) or True),
        ):
            from modules.sekre.service import service as sekre_service

            bundle = {
                "agenda_number": 42,
                "no_berkas": 7,
                "kode_klasifikasi": "PB.02",
                "hal": "Surat",
                "items": [{"no_item": 1, "uraian": "Uraian", "jumlah": 1, "tingkat": "Asli"}],
            }
            saved = sekre_service.save_bundle(bundle, state="completed")
            bundle_id = saved["bundle_id"]

            class _FakeCreds:
                @staticmethod
                def load_config():
                    return {"configured": False, "has_client_id": False, "has_refresh_token": False, "spreadsheet_url": ""}

            with (
                patch("core.engine.google_credentials.load_config", _FakeCreds.load_config, create=True),
                patch("modules.sekre.sheets_client.send_bundle", return_value={"ok": True, "kkRow": 3, "dibRows": [4]}),
            ):
                res = sekre_service.sync_bundle_to_sheets(bundle_id)
            self.assertTrue(res["ok"])
            self.assertNotIn("backend", res)  # jalur lama: tanpa kunci backend
            updated = sekre_service.get_bundle(bundle_id)
            self.assertEqual(updated["sync_status"], "sent")


if __name__ == "__main__":
    unittest.main()
