"""Test karakterisasi layanan TU Fase 2 (isolated, tanpa DB asli)."""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import openpyxl
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

from core.db import Base
from modules.tu.service import TuService
from src.jobs import (
    DibRow,
    Job,
    STATUS_COMPLETED,
    STATUS_QUEUED,
    STATUS_REVIEW,
    STATUS_RUNNING,
    append_event,
    create_job,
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
    ws2 = wb.create_sheet("Master Klas JRA SKKAAD")
    # minimal rows agar load_master_data tidak error keras pada struktur? load reads real file usually.
    wb.save(path)


class TuServiceCharacterizationTests(unittest.TestCase):
    def test_create_claim_recover_and_save_review_keeps_permanent_data(self) -> None:
        factory, root = _make_temp_db(self)
        master = root / "master.xlsx"
        output = root / "output.xlsx"
        _minimal_master(master)
        # gunakan master asli untuk lookup klasifikasi agar build_rows valid
        real_master = Path("/home/widi/Belajar/project/ocr-arsip/config/master_reference.xlsx")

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
            patch("src.jobs.SessionLocal", factory),
            patch("src.dib_export.MASTER_XLSX_FILE", real_master),
            patch("src.dib_export.OUTPUT_XLSX_FILE", output),
            patch("src.xlsx_exporter.MASTER_XLSX_FILE", real_master),
            patch("src.xlsx_exporter.OUTPUT_XLSX_FILE", output),
            patch("src.xlsx_exporter.ensure_master_exists", return_value=None),
            patch("src.master_loader.MASTER_XLSX_FILE", real_master),
            patch("src.config.OUTPUT_XLSX_FILE", output),
            patch("src.dib_export.load_master_data", wraps=__import__("src.master_loader", fromlist=["load_master_data"]).load_master_data),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        job = service.create_job("https://drive.google.com/file/d/abc123DEF45ghij/view", name="Tes TU")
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

    def test_build_tsv_respects_formula_separator_and_sanitizes(self) -> None:
        factory, root = _make_temp_db(self)
        real_master = Path("/home/widi/Belajar/project/ocr-arsip/config/master_reference.xlsx")
        output = root / "output.xlsx"
        service = TuService()

        patches = [
            patch("src.jobs.SessionLocal", factory),
            patch("src.dib_export.MASTER_XLSX_FILE", real_master),
            patch("src.dib_export.OUTPUT_XLSX_FILE", output),
            patch("src.xlsx_exporter.MASTER_XLSX_FILE", real_master),
            patch("src.xlsx_exporter.OUTPUT_XLSX_FILE", output),
            patch("src.xlsx_exporter.ensure_master_exists", return_value=None),
            patch("src.master_loader.MASTER_XLSX_FILE", real_master),
            patch("src.config.OUTPUT_XLSX_FILE", output),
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
