"""Uji Fase 1: keandalan migrasi dokumen lama dan pelaporan kegagalan simpan."""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sqlalchemy import create_engine, text

from core import documents as docs
from core import schema as core_schema


def _pdf_bytes(label: str = "Fase 1") -> bytes:
    import pymupdf

    doc = pymupdf.open()
    try:
        page = doc.new_page()
        page.insert_text((72, 72), label)
        return doc.tobytes()
    finally:
        doc.close()


class _LegacyDb:
    """DB sementara dengan skema v0.2.0 (tanpa tabel documents)."""

    def __init__(self, testcase: unittest.TestCase, schema_version: int = 3):
        tmp = tempfile.TemporaryDirectory()
        testcase.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db_path = self.root / "ocr_arsip.db"
        self.engine = create_engine(f"sqlite:///{self.db_path}", future=True)
        testcase.addCleanup(self.engine.dispose)
        self._create_legacy_schema(schema_version)

    def _create_legacy_schema(self, schema_version: int) -> None:
        # Tabel inti v0.2.0 (subset yang relevan untuk migrasi dokumen).
        stmts = [
            """CREATE TABLE jobs (
                id VARCHAR(64) PRIMARY KEY, name VARCHAR(512) NOT NULL DEFAULT '',
                label VARCHAR(512), drive_url TEXT NOT NULL DEFAULT '',
                file_id VARCHAR(128), status VARCHAR(24) NOT NULL DEFAULT 'queued',
                stage VARCHAR(24) NOT NULL DEFAULT 'queued', progress INTEGER NOT NULL DEFAULT 0,
                stage_detail TEXT, error TEXT, result TEXT, ocr_meta TEXT,
                review_payload TEXT, routing TEXT, no_berkas_override VARCHAR(64) NOT NULL DEFAULT '',
                force_redownload INTEGER NOT NULL DEFAULT 0,
                created_at FLOAT NOT NULL, started_at FLOAT, updated_at FLOAT NOT NULL, finished_at FLOAT
            )""",
            """CREATE TABLE job_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, job_id VARCHAR(64) NOT NULL,
                stage VARCHAR(24) NOT NULL, status VARCHAR(24) NOT NULL,
                detail TEXT, created_at FLOAT NOT NULL
            )""",
            """CREATE TABLE review_corrections (
                id INTEGER PRIMARY KEY AUTOINCREMENT, job_id VARCHAR(64) NOT NULL UNIQUE,
                name VARCHAR(512) NOT NULL DEFAULT '', file_id VARCHAR(128),
                ai_result TEXT, review_payload TEXT,
                created_at FLOAT NOT NULL, updated_at FLOAT NOT NULL
            )""",
            """CREATE TABLE dib_rows (
                id INTEGER PRIMARY KEY AUTOINCREMENT, job_id VARCHAR(64) NOT NULL,
                row_index INTEGER NOT NULL, no_berkas VARCHAR(64) NOT NULL DEFAULT '',
                kode VARCHAR(64) NOT NULL DEFAULT '', mid_code VARCHAR(32) NOT NULL DEFAULT '',
                indeks_1 VARCHAR(200) NOT NULL DEFAULT '', indeks_2 VARCHAR(200) NOT NULL DEFAULT '',
                no_item INTEGER NOT NULL DEFAULT 1, uraian TEXT NOT NULL DEFAULT '',
                tanggal VARCHAR(20) NOT NULL DEFAULT '', development VARCHAR(64) NOT NULL DEFAULT 'Copy',
                jumlah INTEGER NOT NULL DEFAULT 1, unit TEXT NOT NULL DEFAULT '',
                location TEXT NOT NULL DEFAULT '', retensi_aktif VARCHAR(64) NOT NULL DEFAULT '',
                retensi_inaktif VARCHAR(64) NOT NULL DEFAULT '', status_akhir TEXT NOT NULL DEFAULT '',
                skkaad VARCHAR(64) NOT NULL DEFAULT '', rack VARCHAR(32) NOT NULL DEFAULT '',
                box VARCHAR(64) NOT NULL DEFAULT '', folder VARCHAR(64) NOT NULL DEFAULT '',
                drive_url TEXT NOT NULL DEFAULT '', created_at FLOAT NOT NULL
            )""",
            """CREATE TABLE sekre_bundles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                agenda_number INTEGER NOT NULL DEFAULT 0,
                no_berkas INTEGER NOT NULL DEFAULT 0,
                kode_klasifikasi VARCHAR(64) NOT NULL DEFAULT '',
                tanggal_agenda VARCHAR(20) NOT NULL DEFAULT '',
                tanggal_surat VARCHAR(20) NOT NULL DEFAULT '',
                asal_surat TEXT NOT NULL DEFAULT '',
                nomor_surat VARCHAR(255) NOT NULL DEFAULT '',
                hal TEXT NOT NULL DEFAULT '',
                lampiran VARCHAR(255) NOT NULL DEFAULT '-',
                jenis_surat VARCHAR(128) NOT NULL DEFAULT '',
                sifat VARCHAR(64) NOT NULL DEFAULT 'Biasa',
                kategori VARCHAR(64) NOT NULL DEFAULT 'Intern',
                tingkat_kk VARCHAR(32) NOT NULL DEFAULT 'Asli',
                nomor_surat_tugas VARCHAR(255) NOT NULL DEFAULT '',
                digitalisasi INTEGER NOT NULL DEFAULT 0,
                link_display VARCHAR(255) NOT NULL DEFAULT '',
                link_url TEXT NOT NULL DEFAULT '',
                bentuk_surat VARCHAR(32) NOT NULL DEFAULT 'Pdf',
                unit_pengolah TEXT NOT NULL DEFAULT '',
                lokasi_simpan TEXT NOT NULL DEFAULT '',
                rak VARCHAR(64) NOT NULL DEFAULT '',
                box VARCHAR(64) NOT NULL DEFAULT '',
                folder VARCHAR(64) NOT NULL DEFAULT '',
                keterangan TEXT NOT NULL DEFAULT '',
                source_name TEXT NOT NULL DEFAULT '',
                penerima TEXT NOT NULL DEFAULT '',
                tipe_dokumen VARCHAR(64) NOT NULL DEFAULT 'Disposisi',
                sync_status VARCHAR(24) NOT NULL DEFAULT 'local',
                state VARCHAR(24) NOT NULL DEFAULT 'completed',
                sync_request_id VARCHAR(64) NOT NULL DEFAULT '',
                sync_error TEXT NOT NULL DEFAULT '',
                synced_at FLOAT,
                kk_row INTEGER,
                dib_rows VARCHAR(255) NOT NULL DEFAULT '',
                created_at FLOAT NOT NULL
            )""",
        ]
        with self.engine.begin() as conn:
            for stmt in stmts:
                conn.execute(text(stmt))
            conn.execute(text(f"PRAGMA user_version = {int(schema_version)}"))
            now = time.time()
            cache = self.root / "cache"
            cache.mkdir()
            (cache / "drive-f1.pdf").write_bytes(_pdf_bytes("Dokumen lama"))
            conn.execute(
                text(
                    "INSERT INTO jobs (id,name,drive_url,file_id,status,stage,progress,created_at,updated_at) "
                    "VALUES ('job-lama','Arsip Lama','https://drive.google.com/file/d/drive-f1/view',"
                    "'drive-f1','completed','completed',100,:now,:now)"
                ),
                {"now": now},
            )
            conn.execute(
                text(
                    "INSERT INTO sekre_bundles (agenda_number,no_berkas,source_name,link_url,state,created_at) "
                    "VALUES (7,1,'Lokal Hilang','local://local-hilang','completed',:now)"
                ),
                {"now": now},
            )


class MigrationReliabilityTests(unittest.TestCase):
    def _init_with_temp_runtime(self, db: _LegacyDb):
        import core.db as core_db

        patches = [
            patch.object(core_db, "engine", db.engine),
            patch("core.paths.RUNTIME_ROOT", db.root),
            patch("core.paths.DATA_DIR", db.root / "data"),
            patch("core.paths.DATABASE_PATH", db.db_path),
            patch("core.paths.DOCUMENTS_DIR", db.root / "documents"),
            patch("core.documents.DOCUMENTS_DIR", db.root / "documents"),
            patch("core.engine.drive_fetcher.CACHE_DIR", db.root / "cache"),
            patch("core.engine.config.CACHE_DIR", db.root / "cache"),
            patch("core.engine.jobs.CACHE_DIR", db.root / "cache"),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    def test_migrasi_dokumen_gagal_tidak_menaikkan_user_version(self) -> None:
        """Bug Fase 0 3.2: kegagalan migrasi tidak boleh ditelan."""
        db = _LegacyDb(self, schema_version=3)
        self._init_with_temp_runtime(db)

        def fail_migrate(**_kwargs):
            raise RuntimeError("cache rusak")

        with (
            patch.object(docs, "migrate_legacy_documents", side_effect=fail_migrate),
            patch(
                "core.backup.create_backup_archive", return_value=db.root / "backup.zip"
            ),
            patch(
                "core.backup.restore_backup_archive", return_value={"ok": True}
            ) as restore,
        ):
            import core.db as core_db

            with self.assertRaises(RuntimeError):
                core_db.init_db()
            restore.assert_called_once()

        self.assertEqual(core_schema.get_schema_version(db.engine), 3)
        # Backup dipulihkan; pemanggilan berikutnya akan mencoba migrasi lagi
        # karena user_version tidak pernah dinaikkan saat langkah gagal.

    def test_restart_berulang_tidak_menduplikasi_dokumen_dan_idempoten(self) -> None:
        db = _LegacyDb(self, schema_version=3)
        self._init_with_temp_runtime(db)

        with (
            patch(
                "core.backup.create_backup_archive", return_value=db.root / "backup.zip"
            ),
            patch("core.backup.restore_backup_archive", return_value={"ok": True}),
        ):
            import core.db as core_db

            core_db.init_db()
            core_db.init_db()
            core_db.init_db()

        self.assertEqual(
            core_schema.get_schema_version(db.engine), core_schema.SCHEMA_VERSION
        )

        with db.engine.connect() as conn:
            rows = conn.execute(
                text("SELECT id, sha256, relative_path FROM documents")
            ).all()
            job_doc = conn.execute(
                text("SELECT document_id FROM jobs WHERE id='job-lama'")
            ).scalar()
            bundle_doc = conn.execute(
                text("SELECT document_id FROM sekre_bundles WHERE agenda_number=7")
            ).scalar()
        self.assertEqual(len(rows), 2)  # satu dokumen cache + satu dokumen hilang
        self.assertEqual(len({row[0] for row in rows}), 2)
        self.assertIsNotNone(job_doc)
        self.assertIn(job_doc, {row[0] for row in rows})
        self.assertIsNotNone(bundle_doc)
        self.assertNotEqual(job_doc, bundle_doc)
        self.assertEqual(
            sum(1 for row in rows if row[1]),
            1,
            "Dokumen yang sama tidak boleh tercatat ganda setelah restart berulang",
        )
        self.assertTrue(any(row[2] for row in rows))
        self.assertTrue((db.root / "documents").exists())

    def test_migrasi_diediskip_bila_user_version_sudah_tujuan(self) -> None:
        """restart kedua tidak menjalankan migrasi ulang; data tetap."""
        db = _LegacyDb(self, schema_version=core_schema.SCHEMA_VERSION)
        self._init_with_temp_runtime(db)

        import core.db as core_db

        with patch.object(
            docs,
            "migrate_legacy_documents",
            side_effect=AssertionError("tidak boleh dipanggil"),
        ):
            core_db.init_db()

    def test_migrasi_dokumen_sukses_dari_db_lama(self) -> None:
        db = _LegacyDb(self, schema_version=3)
        self._init_with_temp_runtime(db)

        with patch(
            "core.backup.create_backup_archive", return_value=db.root / "backup.zip"
        ):
            import core.db as core_db

            core_db.init_db()

        with db.engine.connect() as conn:
            job_doc = conn.execute(
                text("SELECT document_id FROM jobs WHERE id='job-lama'")
            ).scalar()
            bundle_doc = conn.execute(
                text("SELECT document_id FROM sekre_bundles WHERE agenda_number=7")
            ).scalar()
        self.assertIsNotNone(job_doc)
        self.assertIsNotNone(bundle_doc)
        resolved = docs.resolve_document(job_doc)
        self.assertTrue(resolved["ok"])
        missing = docs.resolve_document(bundle_doc)
        self.assertFalse(missing["ok"])
        self.assertTrue(missing["can_relink"])


class DocumentStorageDedupTests(unittest.TestCase):
    def test_penulisan_ganda_tidak_menimpa_nama_asli(self) -> None:
        from tests.test_phase7_documents import _make_temp_env

        _factory, _root, _cache, docs_dir = _make_temp_env(self)
        content = _pdf_bytes("Ganda")
        first = docs.store_document_bytes(
            content,
            original_name="nama-asli.pdf",
            source_type=docs.SOURCE_LOCAL,
            source_url="local://local-ganda",
        )
        second = docs.store_document_bytes(
            content,
            original_name="nama-kerja.pdf",
            source_type=docs.SOURCE_DRIVE,
            source_url="https://drive.google.com/file/d/ganda/view",
        )
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(second["original_name"], "nama-asli.pdf")
        self.assertEqual(second["sha256"], first["sha256"])
        self.assertEqual(second["relative_path"], first["relative_path"])
        self.assertTrue((docs_dir / f"{first['sha256']}.pdf").exists())


class DocumentSaveFailureTests(unittest.TestCase):
    def test_pipeline_mencatat_kegagalan_simpan_dokumen(self) -> None:
        from core.engine import pipeline

        job = {
            "id": "job-f1",
            "drive_url": "local://local-f1",
            "document_id": None,
            "force_redownload": False,
            "no_berkas_override": "",
        }
        updates: list[dict] = []

        with (
            patch.object(pipeline, "load_settings", return_value={}),
            patch.object(
                pipeline,
                "resolve_pdf_source",
                return_value=(Path("/tmp/x.pdf"), "local-f1", "local://x.pdf"),
            ),
            patch.object(pipeline, "resolve_pdf_name", return_value="x.pdf"),
            patch(
                "core.documents.store_document_from_file",
                side_effect=RuntimeError("disk penuh"),
            ),
            patch.object(
                pipeline,
                "update_job",
                side_effect=lambda _jid, **kw: updates.append(kw),
            ),
            patch.object(
                pipeline,
                "extract_pdf_pages",
                return_value={
                    "total_pages": 1,
                    "scan_pages": 0,
                    "low_text_pages": 0,
                    "ocr_quality_score": 1.0,
                    "full_text": "x",
                    "pages_meta": [],
                },
            ),
            patch.object(pipeline, "run_extraction_agent", return_value={"items": []}),
            patch.object(pipeline, "validate_extraction", return_value={"items": []}),
            patch.object(pipeline, "get_last_routing", return_value={}),
            self.assertLogs("ocr-arsip.pipeline", level="ERROR"),
        ):
            pipeline.run_pipeline(job, lambda *_args: None)

        self.assertIsNone(updates[0]["document_id"])
        self.assertTrue(any(call.get("document_id") is None for call in updates))

    def test_sekre_mencatat_kegagalan_simpan_dokumen(self) -> None:
        from modules.sekre.service import SekreService

        svc = SekreService()
        with (
            patch("modules.sekre.service.load_settings", return_value={}),
            patch(
                "core.documents.store_document_from_file",
                side_effect=RuntimeError("disk penuh"),
            ),
            patch(
                "core.engine.ocr_processor.extract_pdf_pages",
                return_value={
                    "total_pages": 1,
                    "scan_pages": 0,
                    "low_text_pages": 0,
                    "ocr_quality_score": 1.0,
                    "full_text": "x",
                },
            ),
            patch(
                "core.engine.archive_agent.run_extraction_agent",
                return_value={"items": []},
            ),
            patch(
                "core.engine.validator.validate_extraction", return_value={"items": []}
            ),
            patch(
                "modules.sekre.checkboxes.detect_disposition_checkboxes",
                return_value={"is_scan": True},
            ),
            self.assertLogs("ocr-arsip.sekre.service", level="ERROR"),
        ):
            res = svc.process_pdf("/tmp/sekre-x.pdf", source_name="sekre-x.pdf")
        self.assertIsNone(res["document_id"])


if __name__ == "__main__":
    unittest.main()
