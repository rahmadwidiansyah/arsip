"""Uji penyimpanan dokumen permanen PR 1 (storage, migrasi, cleanup, backup, UI preview)."""

from __future__ import annotations

import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pymupdf
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from core import documents as docs
from core.backup import create_backup_archive, restore_backup_archive
from core.db import Base


def _pdf_bytes(label: str = "Dokumen") -> bytes:
    doc = pymupdf.open()
    try:
        page = doc.new_page()
        page.insert_text((72, 72), label)
        return doc.tobytes()
    finally:
        doc.close()


def _make_temp_env(testcase: unittest.TestCase):
    tmp = tempfile.TemporaryDirectory()
    testcase.addCleanup(tmp.cleanup)
    root = Path(tmp.name)
    cache = root / "cache"
    cache.mkdir()
    docs_dir = root / "documents"
    docs_dir.mkdir()
    engine = create_engine(
        f"sqlite:///{root / 'test.db'}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _record):  # type: ignore[no-untyped-def]
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    testcase.addCleanup(engine.dispose)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    patches = [
        patch("core.db.SessionLocal", factory),
        patch("core.db.engine", engine),
        patch("core.engine.jobs.SessionLocal", factory),
        patch("modules.sekre.service.SessionLocal", factory),
        patch("modules.sekre.service.init_db", lambda: None),
        patch("core.documents.DOCUMENTS_DIR", docs_dir),
        patch("core.engine.drive_fetcher.CACHE_DIR", cache),
        patch("core.engine.config.CACHE_DIR", cache),
        patch("core.engine.jobs.CACHE_DIR", cache),
    ]
    for p in patches:
        p.start()
        testcase.addCleanup(p.stop)
    return factory, root, cache, docs_dir


class DocumentStorageTests(unittest.TestCase):
    def test_store_local_copies_then_survives_original_removed_and_relink(self) -> None:
        factory, root, _cache, docs_dir = _make_temp_env(self)
        original = root / "asli.pdf"
        original.write_bytes(_pdf_bytes("Halo"))
        doc = docs.store_document_from_file(
            original,
            original_name="asli.pdf",
            source_type=docs.SOURCE_LOCAL,
            source_url="local://local-abc",
        )
        self.assertEqual(doc["sha256"], docs._sha256_file(original))
        self.assertTrue(doc["relative_path"].startswith("documents/"))
        self.assertNotIn(str(root), doc["relative_path"])
        self.assertTrue((docs_dir / f"{doc['sha256']}.pdf").exists())
        self.assertEqual(doc["pages"], 1)

        original.unlink()
        res = docs.resolve_document(doc["id"])
        self.assertTrue(res["ok"])
        self.assertTrue(res["exists"])
        self.assertFalse(res["missing"])
        self.assertEqual(Path(res["path"]).name, f"{doc['sha256']}.pdf")

        stored = docs_dir / f"{doc['sha256']}.pdf"
        stored.unlink()
        missing = docs.resolve_document(doc["id"])
        self.assertFalse(missing["ok"])
        self.assertTrue(missing["missing"])
        self.assertTrue(missing["can_relink"])
        self.assertFalse(missing["can_redownload"])
        self.assertIn("tidak ditemukan", missing["message"].lower())
        self.assertIn("tautkan ulang", missing["message"].lower())

        replacement = root / "pengganti.pdf"
        replacement.write_bytes(_pdf_bytes("Pengganti"))
        relinked = docs.relink_document(doc["id"], replacement)
        self.assertTrue(relinked["ok"])
        self.assertEqual(relinked["id"], doc["id"])
        self.assertEqual(Path(relinked["path"]).read_bytes(), replacement.read_bytes())

    def test_store_bytes_dedup_and_redownload_drive_only(self) -> None:
        factory, root, _cache, docs_dir = _make_temp_env(self)
        content = _pdf_bytes("Drive")
        first = docs.store_document_bytes(
            content,
            original_name="drive.pdf",
            source_type=docs.SOURCE_DRIVE,
            source_url="https://drive.google.com/file/d/abc123DEF45/view",
        )
        second = docs.store_document_bytes(
            content,
            original_name="drive-lagi.pdf",
            source_type=docs.SOURCE_DRIVE,
            source_url="https://drive.google.com/file/d/abc123DEF45/view",
        )
        self.assertEqual(first["id"], second["id"])

        stored = docs_dir / f"{first['sha256']}.pdf"
        stored.unlink()
        miss = docs.resolve_document(first["id"])
        self.assertTrue(miss["can_redownload"])
        self.assertTrue(miss["can_relink"])

        fresh = root / "fresh.pdf"
        fresh.write_bytes(_pdf_bytes("Unduhan Baru"))
        with (
            patch(
                "core.engine.drive_fetcher.download_pdf_from_drive",
                return_value=(
                    fresh,
                    "abc123DEF45",
                    "https://drive.google.com/file/d/abc123DEF45/view",
                ),
            ),
            patch(
                "core.engine.drive_fetcher.resolve_pdf_name", return_value="drive.pdf"
            ),
        ):
            res = docs.redownload_document(first["id"])
        self.assertTrue(res["ok"])
        self.assertTrue(Path(res["path"]).exists())
        self.assertEqual(Path(res["path"]).read_bytes(), fresh.read_bytes())

        local = docs.store_document_bytes(
            _pdf_bytes("Lokal"),
            original_name="lokal.pdf",
            source_type=docs.SOURCE_LOCAL,
            source_url="local://lokal-1",
        )
        (docs_dir / f"{local['sha256']}.pdf").unlink()
        local_miss = docs.resolve_document(local["id"])
        self.assertTrue(local_miss["can_relink"])
        self.assertFalse(local_miss["can_redownload"])
        with self.assertRaises(ValueError):
            docs.redownload_document(local["id"])

    def test_legacy_migration_finds_cache_and_marks_missing_local_sekre(self) -> None:
        from core.sekre_models import SekreBundle
        from core.engine.jobs import DibRow, Job, ReviewCorrection

        factory, root, cache, docs_dir = _make_temp_env(self)
        cached_bytes = _pdf_bytes("Legacy TU")
        (cache / "drive-legacy.pdf").write_bytes(cached_bytes)
        (cache / "drive-legacy.name").write_text("arsip-lama.pdf", encoding="utf-8")
        now = time.time()
        with factory.begin() as session:
            session.add(
                Job(
                    id="legacy-job",
                    name="Arsip Lama",
                    drive_url="https://drive.google.com/file/d/drive-legacy/view",
                    file_id="drive-legacy",
                    status="completed",
                    stage="completed",
                    progress=100,
                    created_at=now,
                    updated_at=now,
                )
            )
            session.add(
                Job(
                    id="missing-job",
                    name="Hilang",
                    drive_url="local://local-zzz",
                    file_id="local-zzz",
                    status="completed",
                    stage="completed",
                    progress=100,
                    created_at=now,
                    updated_at=now,
                )
            )
            session.add(
                ReviewCorrection(
                    job_id="legacy-job",
                    name="Arsip Lama",
                    file_id="drive-legacy",
                    created_at=now,
                    updated_at=now,
                )
            )
            session.add(
                DibRow(
                    job_id="legacy-job",
                    row_index=0,
                    drive_url="https://drive.google.com/file/d/drive-legacy/view",
                    created_at=now,
                )
            )
            session.add(
                SekreBundle(
                    agenda_number=99,
                    no_berkas=1,
                    source_name="Lokal Lama",
                    link_url="",
                    state="completed",
                    created_at=now,
                )
            )

        stats = docs.migrate_legacy_documents(
            session_factory=factory, cache_dir=cache, documents_dir=docs_dir
        )
        self.assertEqual(stats["missing"], 2)  # missing-job + local Sekre
        self.assertGreaterEqual(
            stats["migrated"], 1
        )  # satu berkas cache di-dedup per sha

        with factory() as session:
            job = session.get(Job, "legacy-job")
            missing_job = session.get(Job, "missing-job")
            corr = session.scalar(select(ReviewCorrection))
            row = session.scalar(select(DibRow))
            bundle = session.scalar(select(SekreBundle))
            self.assertIsNotNone(job.document_id)
            self.assertEqual(corr.document_id, job.document_id)
            self.assertEqual(row.document_id, job.document_id)
            self.assertIsNotNone(missing_job.document_id)
            self.assertIsNotNone(bundle.document_id)
            self.assertEqual(bundle.document_id, bundle.document_id)

        migrated = docs.resolve_document(job.document_id)
        self.assertTrue(migrated["ok"])
        self.assertEqual(migrated["original_name"], "arsip-lama.pdf")
        missing_local = docs.resolve_document(bundle.document_id)
        self.assertFalse(missing_local["ok"])
        self.assertTrue(missing_local["can_relink"])
        self.assertFalse(missing_local["can_redownload"])
        self.assertIn("tautkan ulang", missing_local["message"].lower())

    def test_cleanup_keeps_referenced_documents_and_removes_unreferenced(self) -> None:
        from core.sekre_models import SekreBundle
        from core.engine.jobs import Job, cleanup_jobs

        factory, root, cache, docs_dir = _make_temp_env(self)
        kept = docs.store_document_bytes(_pdf_bytes("Kept"), original_name="kept.pdf")
        unused = docs.store_document_bytes(
            _pdf_bytes("Unused"), original_name="unused.pdf"
        )
        orphan = docs_dir / "orphan-file.pdf"
        orphan.write_bytes(_pdf_bytes("Orphan"))
        cache_keep = cache / "local-keep.pdf"
        cache_keep.write_bytes(_pdf_bytes("Cache Keep"))
        cache_drop = cache / "local-drop.pdf"
        cache_drop.write_bytes(_pdf_bytes("Cache Drop"))
        now = time.time()
        with factory.begin() as session:
            session.add(
                Job(
                    id="done-job",
                    name="Selesai",
                    drive_url="local://local-drop",
                    file_id="local-drop",
                    document_id=unused["id"],
                    status="completed",
                    stage="completed",
                    progress=100,
                    created_at=now,
                    updated_at=now,
                )
            )
            session.add(
                SekreBundle(
                    agenda_number=1,
                    no_berkas=1,
                    source_name="Tetap",
                    link_url="local://local-keep",
                    document_id=kept["id"],
                    state="completed",
                    created_at=now,
                )
            )

        result = cleanup_jobs(["completed"], remove_cache=True)
        self.assertEqual(result["deleted_jobs"], 1)
        self.assertTrue((docs_dir / f"{kept['sha256']}.pdf").exists())
        self.assertFalse((docs_dir / f"{unused['sha256']}.pdf").exists())
        self.assertFalse(orphan.exists())
        self.assertTrue(cache_keep.exists())  # still referenced by saved bundle
        self.assertFalse(cache_drop.exists())
        self.assertIn(f"documents/{unused['sha256']}.pdf", result["deleted_documents"])

    def test_backup_and_restore_include_documents_recursively(self) -> None:
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(root, ignore_errors=True))
        docs_dir = root / "documents"
        nested = docs_dir / "nested"
        nested.mkdir(parents=True)
        (docs_dir / "a.pdf").write_bytes(_pdf_bytes("A"))
        (nested / "b.pdf").write_bytes(_pdf_bytes("B"))
        archive = root / "backup.zip"
        with patch("core.backup.resolve_runtime_root", return_value=root):
            out = create_backup_archive(destination=archive)
        self.assertTrue(out.exists())
        target = root / "restored"
        target.mkdir()
        res = restore_backup_archive(out, target_root=target)
        self.assertTrue(res["ok"])
        self.assertTrue((target / "documents" / "a.pdf").exists())
        self.assertTrue((target / "documents" / "nested" / "b.pdf").exists())


class DocumentAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_tu_local_file_preview_survives_original_removal_cleanup_and_ui(
        self,
    ) -> None:
        from modules.tu.service import TuService
        from ui.pages.tu.review_tab import TuReviewTab

        factory, root, cache, docs_dir = _make_temp_env(self)
        pdf = root / "berkas-tu.pdf"
        pdf.write_bytes(_pdf_bytes("TU"))

        from core.engine import drive_fetcher

        service = TuService()
        with patch(
            "core.engine.drive_fetcher.ingest_local_pdf",
            wraps=drive_fetcher.ingest_local_pdf,
        ):
            job = service.create_job(str(pdf), name="Berkas TU")
        self.assertIsNotNone(job.get("document_id"))
        doc_id = job["document_id"]
        pdf.unlink()

        # simulasi buka ulang aplikasi: pakai service baru + resolver
        reopened = TuService()
        job2 = reopened.get_job(job["id"])
        self.assertEqual(job2["document_id"], doc_id)
        resolved = docs.resolve_document(doc_id)
        self.assertTrue(resolved["ok"])
        self.assertTrue(Path(resolved["path"]).exists())

        # cleanup job selesai tidak menghapus dokumen yang masih dirujuk job review
        from core.engine.jobs import cleanup_jobs

        cleanup_jobs(["completed"], remove_cache=True)
        self.assertTrue((Path(resolved["path"])).exists())

        # preview dari tab Review (dipakai Beranda/riwayat)
        tab = TuReviewTab()
        self.addCleanup(tab.deleteLater)
        # Lepaskan handle PDF sebelum folder sementara dihapus (Windows).
        self.addCleanup(tab.viewer.clear)
        tab.load_job(job["id"])
        self.assertEqual(tab.viewer.page_count(), 1)

        # buka dari Beranda: recent job -> open_job_by_id
        from ui.pages.tu_page import TuPage

        page = TuPage()
        self.addCleanup(page.deleteLater)
        self.addCleanup(page.review_tab.viewer.clear)
        page.open_job_by_id(job["id"])
        self.assertEqual(page.current_tab_key(), "review")
        self.assertEqual(page.review_tab.viewer.page_count(), 1)

    def test_sekre_local_file_preview_survives_and_data_tab_opens_it(self) -> None:
        from modules.sekre.service import SekreService
        from ui.pages.sekre.review_tab import SekreReviewTab
        from ui.pages.sekre_page import SekrePage

        factory, root, cache, docs_dir = _make_temp_env(self)
        pdf = root / "berkas-sekre.pdf"
        pdf.write_bytes(_pdf_bytes("Sekre"))

        svc = SekreService()
        settings = {
            "sekre_no_berkas_terakhir": "0",
            "sekre_uraian_disposisi_nomor": "nomor_surat",
            "sekre_default_unit": "Tata Usaha",
            "sekre_default_lokasi": "Drive Kesekretariatan",
            "sekre_tsv_separator": ";",
        }
        patches = [
            patch("modules.sekre.service.load_settings", lambda: dict(settings)),
            patch(
                "modules.sekre.service.save_settings",
                lambda s: settings.update(s) or True,
            ),
            patch(
                "core.engine.ocr_processor.extract_pdf_pages",
                return_value={
                    "total_pages": 1,
                    "scan_pages": 0,
                    "low_text_pages": 0,
                    "ocr_quality_score": 1.0,
                    "full_text": "Sekre",
                    "pages_meta": [],
                },
            ),
            patch(
                "core.engine.archive_agent.run_extraction_agent",
                return_value={
                    "items": [
                        {
                            "jenis_dokumen": "SURAT",
                            "nomor_surat": "123/X/2026",
                            "tanggal_iso": "2026-12-01",
                            "perihal": "Uji",
                            "dari": "Bagian Umum",
                            "uraian_informasi": "Uji dokumen",
                        }
                    ],
                    "no_berkas": "AG-77",
                },
            ),
            patch(
                "core.engine.validator.validate_extraction",
                return_value={
                    "items": [
                        {
                            "jenis_dokumen": "SURAT",
                            "nomor_surat": "123/X/2026",
                            "tanggal_iso": "2026-12-01",
                            "perihal": "Uji",
                            "dari": "Bagian Umum",
                            "uraian_informasi": "Uji dokumen",
                        }
                    ],
                    "no_berkas": "AG-77",
                    "review_flags": [],
                },
            ),
            patch(
                "modules.sekre.checkboxes.detect_disposition_checkboxes",
                return_value={"is_scan": False},
            ),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        result = svc.process_pdf(str(pdf), source_name=pdf.name)
        self.assertTrue(result["ok"])
        doc_id = result["document_id"]
        self.assertIsNotNone(doc_id)
        pdf.unlink()

        # auto_save_bundle dengan bundle datar harus menyimpan document_id
        saved = svc.auto_save_bundle(result["bundle"])
        self.assertEqual(saved["document_id"], doc_id)
        stored_bundle = svc.get_bundle(int(saved["bundle_id"]))
        self.assertEqual(stored_bundle["document_id"], doc_id)

        # cleanup TU jobs tidak menghapus bundle/dokumen Sekre
        from core.engine.jobs import cleanup_jobs

        cleanup_jobs(["completed"], remove_cache=True)
        resolved = docs.resolve_document(doc_id)
        self.assertTrue(resolved["ok"])

        # Review langsung via tab (dipakai Beranda/riwayat)
        tab = SekreReviewTab()
        self.addCleanup(tab.deleteLater)
        self.addCleanup(tab.viewer.clear)
        tab.load_bundle(stored_bundle)
        self.assertEqual(tab.viewer.page_count(), 1)

        # Buka dari Data tab / Beranda Sekre
        page = SekrePage()
        self.addCleanup(page.deleteLater)
        self.addCleanup(page.review_tab.viewer.clear)
        page.open_bundle(stored_bundle)
        self.assertEqual(page.current_tab_key(), "review")
        self.assertEqual(page.review_tab.viewer.page_count(), 1)

    def test_missing_preview_explains_and_offers_relink_and_redownload(self) -> None:
        from ui.widgets.pdf_viewer import PdfViewerWidget
        from ui.document_preview import load_document_into_viewer

        factory, root, cache, docs_dir = _make_temp_env(self)
        local = docs.store_document_bytes(
            _pdf_bytes("Lokal"),
            original_name="lokal.pdf",
            source_type=docs.SOURCE_LOCAL,
            source_url="local://lokal-1",
        )
        drive = docs.store_document_bytes(
            _pdf_bytes("Drive"),
            original_name="drive.pdf",
            source_type=docs.SOURCE_DRIVE,
            source_url="https://drive.google.com/file/d/abc123DEF45/view",
        )
        (docs_dir / f"{local['sha256']}.pdf").unlink()
        (docs_dir / f"{drive['sha256']}.pdf").unlink()

        viewer = PdfViewerWidget()
        self.addCleanup(viewer.deleteLater)
        res = load_document_into_viewer(
            viewer, local["id"], on_relink=lambda: None, on_redownload=lambda: None
        )
        self.assertFalse(res["ok"])
        self.assertIn("tautkan ulang", viewer.missing_message().lower())
        self.assertTrue(viewer.relink_button().isEnabled())
        self.assertFalse(viewer.redownload_button().isVisible())

        res2 = load_document_into_viewer(
            viewer, drive["id"], on_relink=lambda: None, on_redownload=lambda: None
        )
        self.assertFalse(res2["ok"])
        self.assertTrue(viewer.redownload_button().isEnabled())
        self.assertTrue(viewer.relink_button().isEnabled())
        self.assertIn("tidak ditemukan", viewer.missing_message().lower())


if __name__ == "__main__":
    unittest.main()
