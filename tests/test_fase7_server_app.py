"""Uji aplikasi server Fase 7: login, cookie, CSRF, peran, dan unggah PDF."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")
os.environ.setdefault("OCR_ARSIP_SERVER_SECRET_KEY", "k" * 32)
# Jangan set variabel modul: akan bocor ke test lain (mis. test config yang
# mengharapkan SQLite ditolak). Nilai dipasang per-test di ``AppTestCase``.
_BASE_ENV = {
    "OCR_ARSIP_SERVER_SECRET_KEY": "k" * 32,
    "OCR_ARSIP_SERVER_COOKIE_SECURE": "0",
    "OCR_ARSIP_SERVER_ALLOW_SQLITE": "1",
}

import pymupdf  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from server import uploads  # noqa: E402
from server.app import create_app  # noqa: E402
from server.db import init_server_db, reset_server_state_for_tests  # noqa: E402
from server.models import User  # noqa: E402
from server.security import hash_password  # noqa: E402

PASS = "s3cret-password-9999"


def _temp_url(testcase: unittest.TestCase) -> str:
    tmp = tempfile.TemporaryDirectory()
    testcase.addCleanup(tmp.cleanup)
    return f"sqlite:///{Path(tmp.name) / 'server.db'}"


def _make_pdf(pages: int = 2) -> bytes:
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"Halaman {i + 1}")
    data = doc.tobytes()
    doc.close()
    return data


class AppTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.url = _temp_url(self)
        env = dict(_BASE_ENV)
        env["OCR_ARSIP_SERVER_DATABASE_URL"] = self.url
        self._patchers = [patch.dict("os.environ", env)]
        for p in self._patchers:
            p.start()
            self.addCleanup(p.stop)
        reset_server_state_for_tests()
        self.addCleanup(reset_server_state_for_tests)
        init_server_db(self.url)
        self.client = TestClient(create_app(init_db=False))

    def _create_user(
        self,
        email: str,
        role: str = "viewer",
        password: str = PASS,
        division_id=None,
    ) -> None:
        import time

        from server.db import get_session_factory

        with get_session_factory(self.url)() as session:
            session.add(
                User(
                    email=email,
                    password_hash=hash_password(password),
                    role=role,
                    division_id=division_id,
                    created_at=time.time(),
                )
            )
            session.commit()

    def _login(self, email: str, password: str = PASS):
        return self.client.post(
            "/login",
            data={"email": email, "password": password},
            follow_redirects=False,
        )


class LoginFlowTests(AppTestCase):
    def test_login_berhasil_set_cookie_httponly_dan_redirect(self) -> None:
        self._create_user("admin@kantor.id", role="admin")
        response = self._login("admin@kantor.id")
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/")
        cookie = response.headers["set-cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=lax", cookie)
        self.assertIn("ocr_session=", cookie)

    def test_login_gagal_401_tanpa_cookie(self) -> None:
        self._create_user("user@kantor.id")
        response = self._login("user@kantor.id", "salah-total-123")
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("set-cookie", response.headers)

    def test_home_tanpa_login_redirect_ke_login(self) -> None:
        response = self.client.get("/", follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/login")

    def test_logout_menghapus_sesi(self) -> None:
        self._create_user("admin@kantor.id", role="admin")
        self._login("admin@kantor.id")
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        import re

        match = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
        self.assertIsNotNone(match)
        csrf = match.group(1)
        response = self.client.post(
            "/logout", data={"csrf_token": csrf}, follow_redirects=False
        )
        self.assertEqual(response.status_code, 303)
        after = self.client.get("/", follow_redirects=False)
        self.assertEqual(after.headers["location"], "/login")


class CsrfTests(AppTestCase):
    def test_logout_tanpa_csrf_tidak_menghapus_sesi(self) -> None:
        self._create_user("admin@kantor.id", role="admin")
        self._login("admin@kantor.id")
        response = self.client.post(
            "/logout", data={"csrf_token": "salah"}, follow_redirects=False
        )
        self.assertEqual(response.status_code, 303)
        # Sesi masih berlaku: home tetap 200.
        self.assertEqual(self.client.get("/").status_code, 200)


class RoleTests(AppTestCase):
    def test_viewer_tidak_boleh_mengunggah(self) -> None:
        self._create_user("lihat@kantor.id", role="viewer")
        self._login("lihat@kantor.id")
        response = self.client.post(
            "/uploads",
            files={"file": ("uji.pdf", _make_pdf(), "application/pdf")},
            data={"csrf_token": self._csrf()},
        )
        self.assertEqual(response.status_code, 403)

    def test_home_viewer_tanpa_form_unggah(self) -> None:
        self._create_user("lihat@kantor.id", role="viewer")
        self._login("lihat@kantor.id")
        page = self.client.get("/")
        self.assertNotIn('name="file"', page.text)

    def _csrf(self) -> str:
        import re

        page = self.client.get("/")
        match = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
        return match.group(1) if match else ""


class UploadTests(AppTestCase):
    def setUp(self) -> None:
        super().setUp()
        self._create_user("admin@kantor.id", role="admin")
        self._login("admin@kantor.id")

    def _post(self, data: bytes, filename: str = "uji.pdf", csrf: str | None = None):
        return self.client.post(
            "/uploads",
            files={"file": (filename, data, "application/pdf")},
            data={"csrf_token": self._csrf() if csrf is None else csrf},
        )

    def _csrf(self) -> str:
        import re

        page = self.client.get("/")
        match = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
        return match.group(1) if match else ""

    def test_pdf_valid_diterima(self) -> None:
        response = self._post(_make_pdf(2))
        self.assertEqual(response.status_code, 200)
        self.assertIn("PDF valid", response.text)

    def test_bukan_pdf_ditolak(self) -> None:
        response = self._post(b"Bukan PDF, hanya teks biasa.")
        self.assertEqual(response.status_code, 400)
        self.assertIn("bukan PDF", response.text)

    def test_ukuran_berlebih_ditolak(self) -> None:
        data = _make_pdf(1)
        with patch.object(uploads.config, "MAX_UPLOAD_BYTES", 10):
            response = self._post(data)
        self.assertEqual(response.status_code, 400)

    def test_halaman_berlebih_ditolak(self) -> None:
        with patch.object(uploads.config, "MAX_PDF_PAGES", 2):
            response = self._post(_make_pdf(3))
        self.assertEqual(response.status_code, 400)

    def test_csrf_salah_ditolak(self) -> None:
        response = self._post(_make_pdf(1), csrf="token-salah")
        self.assertEqual(response.status_code, 400)
        self.assertIn("CSRF", response.text)


class HealthTests(AppTestCase):
    def test_healthz_tanpa_login(self) -> None:
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["ok"], True)


if __name__ == "__main__":
    unittest.main()
