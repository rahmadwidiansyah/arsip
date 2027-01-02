"""Uji antrean Sekre server (Fase 8): model, review, batas divisi, sinkron."""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")
# Nilai env server dipasang per-test (``SekreServerTestCase.setUp``) agar tidak
# bocor ke test lain yang mengharapkan SQLite ditolak di produksi.

import pymupdf  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from server import sekre_models as sekre  # noqa: E402
from server import sheets_sync, uploads  # noqa: E402
from server.app import create_app  # noqa: E402
from server.db import get_session_factory, init_server_db, reset_server_state_for_tests  # noqa: E402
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


class SekreServerTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.url = _temp_url(self)
        self.doc_dir = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: None)  # direktori uji; dibersihkan sistem
        env = {
            "OCR_ARSIP_SERVER_DATABASE_URL": self.url,
            "OCR_ARSIP_SERVER_ALLOW_SQLITE": "1",
            "OCR_ARSIP_SERVER_SECRET_KEY": "k" * 32,
            "OCR_ARSIP_SERVER_COOKIE_SECURE": "0",
            "OCR_ARSIP_SERVER_DOCUMENTS_DIR": str(self.doc_dir),
        }
        patcher = patch.dict("os.environ", env)
        patcher.start()
        self.addCleanup(patcher.stop)
        reset_server_state_for_tests()
        self.addCleanup(reset_server_state_for_tests)
        init_server_db(self.url)
        self.client = TestClient(create_app(init_db=False))
        self._ids = {}

        specs = (
            ("admin@kantor.id", "admin", None),
            ("sekre@kantor.id", "uploader", 2),
            ("sekre2@kantor.id", "uploader", 3),
            ("lihat@kantor.id", "viewer", 2),
        )
        with get_session_factory(self.url)() as session:
            for email, role, division in specs:
                session.add(
                    User(
                        email=email,
                        password_hash=hash_password(PASS),
                        role=role,
                        division_id=division,
                        created_at=time.time(),
                    )
                )
            session.commit()

    def _login(self, email: str, password: str = PASS):
        response = self.client.post(
            "/login",
            data={"email": email, "password": password},
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 303, f"gagal login {email}")
        return response

    def _csrf(self, path: str = "/sekre") -> str:
        import re

        page = self.client.get(path)
        match = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
        self.assertIsNotNone(match, "halaman tidak memuat token CSRF")
        return match.group(1)

    def _upload(self, email: str, division_id: str = "", filename: str = "uji.pdf"):
        self._login(email)
        data = {"csrf_token": self._csrf()}
        if division_id:
            data["division_id"] = division_id
        return self.client.post(
            "/sekre/jobs",
            files={"file": (filename, _make_pdf(2), "application/pdf")},
            data=data,
            follow_redirects=False,
        )


class UploadQueueTests(SekreServerTestCase):
    def test_upload_membuat_job_queued_dan_berkas_tersimpan(self) -> None:
        response = self._upload("sekre@kantor.id")
        self.assertEqual(response.status_code, 303, response.text)
        with get_session_factory(self.url)() as session:
            jobs = sekre.list_jobs(session)
            self.assertEqual(len(jobs), 1)
            job = jobs[0]
            self.assertEqual(job.state, "queued")
            self.assertEqual(job.division_id, 2)
            self.assertEqual(job.original_name, "uji.pdf")
            self.assertTrue((self.doc_dir / job.stored_name).exists())
            self.assertEqual(
                job.size_bytes, (self.doc_dir / job.stored_name).stat().st_size
            )

    def test_admin_memilih_divisi_tujuan(self) -> None:
        response = self._upload("admin@kantor.id", division_id="3")
        self.assertEqual(response.status_code, 303)
        with get_session_factory(self.url)() as session:
            job = sekre.list_jobs(session)[0]
            self.assertEqual(job.division_id, 3)

    def test_viewer_ditolak(self) -> None:
        self._login("lihat@kantor.id")
        response = self.client.post(
            "/sekre/jobs",
            files={"file": ("uji.pdf", _make_pdf(), "application/pdf")},
            data={"csrf_token": self._csrf()},
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 403)

    def test_bukan_pdf_ditolak_dan_tidak_membuat_job(self) -> None:
        self._login("sekre@kantor.id")
        response = self.client.post(
            "/sekre/jobs",
            files={"file": ("rusak.pdf", b"teks biasa", "application/pdf")},
            data={"csrf_token": self._csrf()},
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 400)
        with get_session_factory(self.url)() as session:
            self.assertEqual(sekre.list_jobs(session), [])

    def test_csrf_salah_ditolak(self) -> None:
        self._login("sekre@kantor.id")
        response = self.client.post(
            "/sekre/jobs",
            files={"file": ("uji.pdf", _make_pdf(), "application/pdf")},
            data={"csrf_token": "salah"},
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 400)


class DivisionBoundaryTests(SekreServerTestCase):
    def test_pengguna_hanya_melihat_divisinya(self) -> None:
        self._upload("sekre@kantor.id")
        self._upload("sekre2@kantor.id")
        self._login("sekre@kantor.id")
        page = self.client.get("/sekre")
        self.assertIn("uji.pdf", page.text)
        # Hanya 1 job terlihat (divisi 2), bukan job divisi 3.
        self.assertEqual(page.text.count("Buka"), 1)

    def test_admin_melihat_semua_divisi(self) -> None:
        self._upload("sekre@kantor.id")
        self._upload("sekre2@kantor.id")
        self._login("admin@kantor.id")
        page = self.client.get("/sekre")
        self.assertEqual(page.text.count("Buka"), 2)

    def test_detail_divisi_lain_404(self) -> None:
        self._upload("sekre2@kantor.id")
        with get_session_factory(self.url)() as session:
            job_id = sekre.list_jobs(session)[0].id
        self._login("sekre@kantor.id")
        response = self.client.get(f"/sekre/jobs/{job_id}")
        self.assertEqual(response.status_code, 404)


class ReviewTests(SekreServerTestCase):
    def _job_id(self) -> int:
        with get_session_factory(self.url)() as session:
            return sekre.list_jobs(session)[0].id

    def test_review_menyimpan_field_dan_status(self) -> None:
        self._upload("sekre@kantor.id")
        job_id = self._job_id()
        response = self.client.post(
            f"/sekre/jobs/{job_id}/review",
            data={
                "csrf_token": self._csrf(f"/sekre/jobs/{job_id}"),
                "action": "save",
                "agenda_number": "7",
                "nomor_surat": "800/123",
                "uraian": "Undangan rapat",
            },
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 303)
        with get_session_factory(self.url)() as session:
            job = sekre.get_job(session, job_id)
            self.assertEqual(job.state, "reviewed")
            self.assertEqual(job.agenda_number, 7)
            bundle = sekre.bundle_of(job)
            self.assertEqual(bundle["nomor_surat"], "800/123")
            self.assertTrue(bundle["reviewed"])

    def test_field_di_luar_daftar_tidak_diubah(self) -> None:
        self._upload("sekre@kantor.id")
        job_id = self._job_id()
        self.client.post(
            f"/sekre/jobs/{job_id}/review",
            data={
                "csrf_token": self._csrf(f"/sekre/jobs/{job_id}"),
                "action": "save",
                "stored_name": "../etc/passwd",
                "state": "synced",
                "division_id": "3",
            },
            follow_redirects=False,
        )
        with get_session_factory(self.url)() as session:
            job = sekre.get_job(session, job_id)
            self.assertEqual(job.state, "reviewed")  # bukan "synced"
            self.assertNotIn("stored_name", sekre.bundle_of(job))
            self.assertEqual(job.division_id, 2)

    def test_viewer_tidak_boleh_review(self) -> None:
        self._upload("sekre@kantor.id")
        job_id = self._job_id()
        self.client.cookies.clear()
        self._login("lihat@kantor.id")
        response = self.client.post(
            f"/sekre/jobs/{job_id}/review",
            data={"csrf_token": self._csrf(f"/sekre/jobs/{job_id}"), "action": "save"},
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 403)


class SyncTests(SekreServerTestCase):
    def _job_id(self) -> int:
        with get_session_factory(self.url)() as session:
            return sekre.list_jobs(session)[0].id

    def _review(self, job_id: int) -> None:
        self.client.post(
            f"/sekre/jobs/{job_id}/review",
            data={
                "csrf_token": self._csrf(f"/sekre/jobs/{job_id}"),
                "action": "save",
                "agenda_number": "5",
            },
            follow_redirects=False,
        )

    def test_sync_gagal_tercatat_tanpa_menjatuhkan_server(self) -> None:
        self._upload("sekre@kantor.id")
        job_id = self._job_id()
        self._review(job_id)
        with patch.object(
            sheets_sync,
            "write_bundle",
            side_effect=sheets_sync.ServerSheetsError("gagal"),
        ):
            response = self.client.post(
                f"/sekre/jobs/{job_id}/review",
                data={
                    "csrf_token": self._csrf(f"/sekre/jobs/{job_id}"),
                    "action": "sync",
                },
                follow_redirects=False,
            )
        self.assertEqual(response.status_code, 303)
        with get_session_factory(self.url)() as session:
            job = sekre.get_job(session, job_id)
            self.assertEqual(job.sheets_state, "failed")
            self.assertIn("gagal", job.sheets_error)

    def test_sync_sukses_menandai_synced(self) -> None:
        self._upload("sekre@kantor.id")
        job_id = self._job_id()
        self._review(job_id)
        with patch.object(sheets_sync, "write_bundle", return_value={"ok": True}):
            response = self.client.post(
                f"/sekre/jobs/{job_id}/review",
                data={
                    "csrf_token": self._csrf(f"/sekre/jobs/{job_id}"),
                    "action": "sync",
                },
                follow_redirects=False,
            )
        self.assertEqual(response.status_code, 303)
        with get_session_factory(self.url)() as session:
            job = sekre.get_job(session, job_id)
            self.assertEqual(job.sheets_state, "synced")
            self.assertEqual(job.state, "synced")


class SekreModelUnitTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.url = _temp_url(self)
        reset_server_state_for_tests()
        self.addCleanup(reset_server_state_for_tests)
        init_server_db(self.url)

    def test_save_bundle_validasi_state(self) -> None:
        with get_session_factory(self.url)() as session:
            job = sekre.create_job(
                session,
                division_id=2,
                uploaded_by=None,
                original_name="a.pdf",
                stored_name="b.pdf",
                size_bytes=10,
                page_count=1,
            )
            with self.assertRaises(ValueError):
                sekre.save_bundle(session, job, {}, state="tidak-ada")

    def test_upload_validator_dipakai_model(self) -> None:
        self.assertEqual(uploads.safe_filename("../../etc/passwd.pdf"), "passwd.pdf")


if __name__ == "__main__":
    unittest.main()
