"""Uji worker antrean Sekre server (Fase 8): ekstraksi dan kegagalan tercatat."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

from server import sekre_models as sekre  # noqa: E402
from server import sekre_worker  # noqa: E402
from server.db import get_session_factory, init_server_db, reset_server_state_for_tests  # noqa: E402

BUNDLE = {
    "nomor_surat": "800/123",
    "tanggal_surat": "2026-01-05",
    "agenda_number": 11,
    "items": [{"uraian": "Undangan"}],
}


class WorkerTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.url = f"sqlite:///{self.dir / 'server.db'}"
        reset_server_state_for_tests()
        self.addCleanup(reset_server_state_for_tests)
        patcher = patch.dict(
            "os.environ",
            {
                "OCR_ARSIP_SERVER_DATABASE_URL": self.url,
                "OCR_ARSIP_SERVER_ALLOW_SQLITE": "1",
                "OCR_ARSIP_SERVER_DOCUMENTS_DIR": str(self.dir / "docs"),
            },
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        init_server_db(self.url)

    def _make_job(self, stored: str = "a.pdf", write: bool = True) -> int:
        docs = self.dir / "docs"
        docs.mkdir(parents=True, exist_ok=True)
        if write:
            (docs / stored).write_bytes(b"%PDF-1.4 uji")
        with get_session_factory(self.url)() as session:
            job = sekre.create_job(
                session,
                division_id=2,
                uploaded_by=None,
                original_name="asli.pdf",
                stored_name=stored,
                size_bytes=10,
                page_count=1,
            )
            session.commit()
            return job.id

    def test_ekstraksi_sukses_menyimpan_bundle(self) -> None:
        job_id = self._make_job()
        with patch.object(
            sekre_worker, "extract_bundle", return_value=({"ok": True}, BUNDLE)
        ):
            with get_session_factory(self.url)() as session:
                stats = sekre_worker.process_pending_jobs(session)
                session.commit()
        self.assertEqual(stats, {"extracted": 1, "failed": 0, "skipped": 0})
        with get_session_factory(self.url)() as session:
            job = sekre.get_job(session, job_id)
            self.assertEqual(job.state, "extracted")
            self.assertEqual(job.agenda_number, 11)
            self.assertEqual(sekre.bundle_of(job)["nomor_surat"], "800/123")

    def test_berkas_hilang_jadi_failed(self) -> None:
        job_id = self._make_job(write=False)
        with get_session_factory(self.url)() as session:
            stats = sekre_worker.process_pending_jobs(session)
            session.commit()
        self.assertEqual(stats["failed"], 1)
        with get_session_factory(self.url)() as session:
            job = sekre.get_job(session, job_id)
            self.assertEqual(job.state, "failed")
            self.assertIn("tidak ditemukan", job.error)

    def test_galat_pipeline_tidak_ditelan(self) -> None:
        job_id = self._make_job()
        with patch.object(
            sekre_worker, "extract_bundle", side_effect=RuntimeError("OCR rusak")
        ):
            with get_session_factory(self.url)() as session:
                stats = sekre_worker.process_pending_jobs(session)
                session.commit()
        self.assertEqual(stats["failed"], 1)
        with get_session_factory(self.url)() as session:
            job = sekre.get_job(session, job_id)
            self.assertEqual(job.state, "failed")
            self.assertIn("OCR rusak", job.error)

    def test_hanya_job_queued_yang_diproses(self) -> None:
        job_id = self._make_job()
        with get_session_factory(self.url)() as session:
            job = sekre.get_job(session, job_id)
            sekre.save_bundle(session, job, {}, state="extracted")
            session.commit()
        with patch.object(sekre_worker, "extract_bundle") as extract:
            with get_session_factory(self.url)() as session:
                stats = sekre_worker.process_pending_jobs(session)
        self.assertEqual(stats["extracted"], 0)
        extract.assert_not_called()

    def test_limit_membatasi_jumlah_job(self) -> None:
        self._make_job("a.pdf")
        self._make_job("b.pdf")
        with patch.object(sekre_worker, "extract_bundle", return_value=({}, BUNDLE)):
            with get_session_factory(self.url)() as session:
                stats = sekre_worker.process_pending_jobs(session, limit=1)
                session.commit()
        self.assertEqual(stats["extracted"], 1)
        with get_session_factory(self.url)() as session:
            states = [job.state for job in sekre.list_jobs(session)]
        self.assertEqual(sorted(states), ["extracted", "queued"])

    def test_path_traversal_ditolak(self) -> None:
        job_id = self._make_job(stored="aman.pdf")
        with get_session_factory(self.url)() as session:
            job = sekre.get_job(session, job_id)
            job.stored_name = "../rahasia.pdf"
            session.commit()
        from server.storage import StorageError, resolve_stored

        # Nama disanitasi menjadi basename sehingga tidak keluar folder.
        resolved = resolve_stored(self.dir / "docs", "../rahasia.pdf")
        self.assertEqual(resolved.name, "rahasia.pdf")
        self.assertEqual(resolved.parent.name, "docs")
        _ = StorageError


if __name__ == "__main__":
    unittest.main()
