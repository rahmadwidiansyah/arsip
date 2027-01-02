"""Test karakterisasi layanan TU Fase 2 (isolated, tanpa DB asli)."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import openpyxl
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

from core.db import Base
from modules.tu.service import TuService
from core.engine.jobs import (
    STATUS_COMPLETED,
    STATUS_QUEUED,
    STATUS_REVIEW,
    STATUS_RUNNING,
    get_job,
    recover_orphaned_running_jobs,
    update_job,
)


def _make_temp_db(testcase: unittest.TestCase):
    tmp = tempfile.TemporaryDirectory()
    testcase.addCleanup(tmp.cleanup)
    root = Path(tmp.name)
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
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False), root


def _minimal_master(path: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Master DIB"
    # header rows dummy; row 10 dipakai sebagai sumber style oleh exporter
    for c in range(1, 21):
        ws.cell(10, c).value = None
    wb.create_sheet("Master Indeks 2")
    wb.create_sheet("Master Klas JRA SKKAAD")
    # minimal rows agar load_master_data tidak error keras pada struktur? load reads real file usually.
    wb.save(path)


class TuLocalPdfAndBatchTests(unittest.TestCase):
    def test_create_job_accepts_local_pdf_and_skips_drive_download(self) -> None:
        factory, root = _make_temp_db(self)
        cache_dir = root / "cache"
        cache_dir.mkdir()
        pdf_path = root / "sample.pdf"
        pdf_path.write_bytes(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n")

        service = TuService()
        patches = [
            patch("core.engine.jobs.SessionLocal", factory),
            patch("core.engine.drive_fetcher.CACHE_DIR", cache_dir),
            patch("core.engine.config.CACHE_DIR", cache_dir),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        job = service.create_job(str(pdf_path), name="Lokal")
        self.assertTrue(job["file_id"].startswith("local-"))
        self.assertTrue(job["drive_url"].startswith("local://"))
        cached = cache_dir / f"{job['file_id']}.pdf"
        self.assertTrue(cached.exists())
        self.assertEqual(cached.read_bytes()[:4], b"%PDF")

        # run_pipeline harus melewati download drive untuk sumber lokal
        from core.engine.pipeline import run_pipeline

        def fake_progress(stage, pct, detail):
            return None

        with patch(
            "core.engine.pipeline.download_pdf_from_drive",
            side_effect=AssertionError("download tidak boleh dipanggil"),
        ):
            with patch(
                "core.engine.pipeline.resolve_pdf_name", return_value="sample.pdf"
            ):
                with patch("core.engine.pipeline.load_settings", return_value={}):
                    with patch(
                        "core.engine.pipeline.extract_pdf_pages",
                        return_value={
                            "total_pages": 1,
                            "scan_pages": 0,
                            "low_text_pages": 0,
                            "ocr_quality_score": 0.98,
                            "full_text": "x",
                            "pages_meta": [],
                        },
                    ):
                        with patch(
                            "core.engine.pipeline.run_extraction_agent",
                            return_value={"items": [], "no_berkas": "1"},
                        ):
                            with patch(
                                "core.engine.pipeline.validate_extraction",
                                return_value={
                                    "items": [],
                                    "no_berkas": "1",
                                    "review_flags": [],
                                },
                            ):
                                result, meta = run_pipeline(job, fake_progress)
        self.assertEqual(meta["file_id"], job["file_id"])
        self.assertTrue(meta["drive_url"].startswith("local://"))

    def test_create_jobs_batch_rejects_non_pdf_or_missing_local_file(self) -> None:
        factory, root = _make_temp_db(self)
        cache_dir = root / "cache"
        cache_dir.mkdir()
        service = TuService()
        patches = [
            patch("core.engine.jobs.SessionLocal", factory),
            patch("core.engine.drive_fetcher.CACHE_DIR", cache_dir),
            patch("core.engine.config.CACHE_DIR", cache_dir),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        missing = root / "tidak-ada.pdf"
        with self.assertRaises(ValueError) as ctx:
            service.create_jobs_batch([{"source": str(missing)}])
        self.assertIn("tidak ditemukan", str(ctx.exception).lower())

        txt = root / "bukan-pdf.txt"
        txt.write_text("halo", encoding="utf-8")
        with self.assertRaises(ValueError) as ctx:
            service.create_jobs_batch([{"source": str(txt)}])
        self.assertIn("pdf", str(ctx.exception).lower())

        # >10 entries
        pdf = root / "ok.pdf"
        pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
        with self.assertRaises(ValueError) as ctx:
            service.create_jobs_batch([{"source": str(pdf)} for _ in range(11)])
        self.assertIn("10", str(ctx.exception))


class TuServiceCharacterizationTests(unittest.TestCase):
    def test_create_claim_recover_and_save_review_keeps_permanent_data(self) -> None:
        factory, root = _make_temp_db(self)
        master = root / "master.xlsx"
        output = root / "output.xlsx"
        _minimal_master(master)
        # gunakan master asli untuk lookup klasifikasi agar build_rows valid
        real_master = Path(__file__).parent.parent / "config" / "master_reference.xlsx"
        if not real_master.exists():
            self.skipTest("master_reference.xlsx tidak ada di CI")

        service = TuService()
        payload = {
            "no_berkas": "312 A",
            "kode_klasifikasi": "KU.01.02",
            "indeks_2": "Tagihan Listrik",
            "suggested_indeks_1": "Keuangan",
            "save_new_index2": False,
            "tingkat_perkembangan": "Copy",
            "unit_pengolah": "Kasubbag TU",
            "lokasi_simpan": "Ruang Subbag TU",
            "no_rak": "1",
            "no_box": "",
            "no_folder": "",
            "drive_url": "https://drive.google.com/file/d/abc123DEF45/view",
            "items": [
                {
                    "no_item": 1,
                    "jenis_dokumen": "NOTA_DINAS",
                    "nama_jenis_surat": "Nota Dinas",
                    "page_start": 1,
                    "page_end": 1,
                    "jumlah": 1,
                    "nomor_dokumen": "ND-1",
                    "tanggal_iso": "2026-01-02",
                    "dari": "A",
                    "kepada": "B",
                    "perihal": "Tes",
                    "uraian_informasi": "Uraian tes",
                }
            ],
        }

        patches = [
            patch("core.engine.jobs.SessionLocal", factory),
            patch("core.engine.dib_export.MASTER_XLSX_FILE", real_master),
            patch("core.engine.dib_export.OUTPUT_XLSX_FILE", output),
            patch("core.engine.xlsx_exporter.MASTER_XLSX_FILE", real_master),
            patch("core.engine.xlsx_exporter.OUTPUT_XLSX_FILE", output),
            patch("core.engine.xlsx_exporter.ensure_master_exists", return_value=None),
            patch("core.engine.master_loader.MASTER_XLSX_FILE", real_master),
            patch("core.engine.config.OUTPUT_XLSX_FILE", output),
            patch(
                "core.engine.dib_export.load_master_data",
                wraps=__import__(
                    "core.engine.master_loader", fromlist=["load_master_data"]
                ).load_master_data,
            ),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        job = service.create_job(
            "https://drive.google.com/file/d/abc123DEF45ghij/view", name="Tes TU"
        )
        self.assertEqual(job["status"], STATUS_QUEUED)

        claimed = service.claim_next_job()
        self.assertIsNotNone(claimed)
        assert claimed is not None
        self.assertEqual(claimed["id"], job["id"])
        self.assertEqual(claimed["status"], STATUS_RUNNING)

        # simulasikan crash: job masih running
        recovered = recover_orphaned_running_jobs(session_factory=factory)
        self.assertEqual(recovered, 1)
        after = get_job(job["id"])
        assert after is not None
        self.assertEqual(after["status"], STATUS_QUEUED)

        # kembalikan ke review lalu simpan
        update_job(job["id"], status=STATUS_REVIEW, stage=STATUS_REVIEW, progress=95)
        result = service.save_job(job["id"], payload)
        self.assertTrue(result["ok"])
        self.assertEqual(result["item_count"], 1)

        saved_job = get_job(job["id"])
        assert saved_job is not None
        self.assertEqual(saved_job["status"], STATUS_COMPLETED)

        rows = service.list_saved_rows()
        self.assertEqual(rows["total"], 1)
        self.assertEqual(rows["rows"][0]["no_berkas"], "312A")

        tsv = service.build_tsv(separator="semicolon")
        self.assertEqual(tsv["row_count"], 1)
        self.assertIn("KU.01.02", tsv["tsv"])
        # rumus internal tetap ada
        self.assertIn("=MID(", tsv["tsv"])

        # cleanup jobs tidak boleh menghapus DIB rows permanen
        cleanup = service.cleanup_jobs(statuses=["completed"], remove_cache=False)
        self.assertGreaterEqual(cleanup["deleted_jobs"], 1)
        rows_after = service.list_saved_rows()
        self.assertEqual(rows_after["total"], 1)

    def test_export_xlsx_dan_tsv_mempertahankan_placeholder_min(self) -> None:
        factory, root = _make_temp_db(self)
        real_master = Path(__file__).parent.parent / "config" / "master_reference.xlsx"
        if not real_master.exists():
            self.skipTest("master_reference.xlsx tidak ada di CI")
        output = root / "output.xlsx"
        service = TuService()

        patches = [
            patch("core.engine.jobs.SessionLocal", factory),
            patch("core.engine.dib_export.MASTER_XLSX_FILE", real_master),
            patch("core.engine.dib_export.OUTPUT_XLSX_FILE", output),
            patch("core.engine.xlsx_exporter.MASTER_XLSX_FILE", real_master),
            patch("core.engine.xlsx_exporter.OUTPUT_XLSX_FILE", output),
            patch("core.engine.xlsx_exporter.ensure_master_exists", return_value=None),
            patch("core.engine.master_loader.MASTER_XLSX_FILE", real_master),
            patch("core.engine.config.OUTPUT_XLSX_FILE", output),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        payload = {
            "no_berkas": "2",
            "kode_klasifikasi": "KU.01.02",
            "indeks_2": "-",
            "suggested_indeks_1": "Keuangan",
            "save_new_index2": False,
            "tingkat_perkembangan": "Copy",
            "unit_pengolah": "-",
            "lokasi_simpan": "-",
            "no_rak": "1",
            "no_box": "-",
            "no_folder": "-",
            "drive_url": "-",
            "items": [
                {
                    "no_item": 1,
                    "tanggal_iso": "2026-01-02",
                    "jumlah": 1,
                    "uraian_informasi": "-",
                }
            ],
        }
        res = service.save_record(payload)
        self.assertTrue(res["ok"])

        tsv = service.build_tsv(separator="semicolon")["tsv"]
        cells = tsv.split("\t")
        for index in (4, 6, 10, 11, 17, 18, 19):
            self.assertEqual(cells[index], "-", f"kolom TSV {index + 1}")
        self.assertNotIn("'-", tsv)

        path = service.export_workbook()
        wb = openpyxl.load_workbook(path)
        try:
            ws = wb["Master DIB"]
            for column in (5, 7, 11, 12, 18, 19, 20):
                self.assertEqual(ws.cell(10, column).value, "-", f"kolom XLSX {column}")
            for column in range(1, 21):
                value = ws.cell(10, column).value
                if isinstance(value, str):
                    self.assertFalse(
                        value.startswith("'-"), f"kolom XLSX {column}: {value!r}"
                    )
        finally:
            wb.close()

    def test_build_tsv_respects_formula_separator_and_sanitizes(self) -> None:
        factory, root = _make_temp_db(self)
        real_master = Path(__file__).parent.parent / "config" / "master_reference.xlsx"
        if not real_master.exists():
            self.skipTest("master_reference.xlsx tidak ada di CI")
        output = root / "output.xlsx"
        service = TuService()

        patches = [
            patch("core.engine.jobs.SessionLocal", factory),
            patch("core.engine.dib_export.MASTER_XLSX_FILE", real_master),
            patch("core.engine.dib_export.OUTPUT_XLSX_FILE", output),
            patch("core.engine.xlsx_exporter.MASTER_XLSX_FILE", real_master),
            patch("core.engine.xlsx_exporter.OUTPUT_XLSX_FILE", output),
            patch("core.engine.xlsx_exporter.ensure_master_exists", return_value=None),
            patch("core.engine.master_loader.MASTER_XLSX_FILE", real_master),
            patch("core.engine.config.OUTPUT_XLSX_FILE", output),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        payload = {
            "no_berkas": "1",
            "kode_klasifikasi": "KU.01.02",
            "indeks_2": "Tagihan Listrik",
            "suggested_indeks_1": "Keuangan",
            "save_new_index2": False,
            "tingkat_perkembangan": "Copy",
            "unit_pengolah": "Kasubbag TU",
            "lokasi_simpan": "Ruang Subbag TU",
            "no_rak": "1",
            "no_box": "",
            "no_folder": "",
            "drive_url": "",
            "items": [
                {
                    "no_item": 1,
                    "tanggal_iso": "2026-01-02",
                    "jumlah": 1,
                    "uraian_informasi": "=2+2",
                }
            ],
        }
        res = service.save_record(payload)
        self.assertTrue(res["ok"])

        tsv = service.build_tsv(separator="semicolon")["tsv"]
        self.assertIn("'=2+2", tsv)
        # formula internal tetap formula (ada =MID dan =IFERROR/VLOOKUP)
        self.assertIn("=MID(", tsv)
        self.assertIn(";1;8)", tsv)


if __name__ == "__main__":
    unittest.main()
