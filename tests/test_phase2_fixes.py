"""Test perbaikan Fase 2: normalisasi, validasi, OCR, formula injection, prompt guard."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fitz
import openpyxl
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

from core.db import Base
from src.archive_agent import build_uraian_informasi, validate_extraction_schema
from src.dib_export import build_rows, build_tsv_from_db, save_payload_to_db, write_rows_to_workbook
from src.normalization import normalize_nomor_surat, sanitize_spreadsheet_cell
from src.ocr_processor import OcrEngineError, _reset_ocr_engine_state, extract_pdf_pages
from src.validator import validate_extraction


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


def _make_pdf(path: Path, pages: list[str]) -> None:
    doc = fitz.open()
    try:
        for text in pages:
            page = doc.new_page()
            if text:
                page.insert_text((72, 72), text)
        doc.save(path)
    finally:
        doc.close()


class NormalizationTests(unittest.TestCase):
    def test_normalize_nomor_surat_removes_internal_spaces(self) -> None:
        self.assertEqual(
            normalize_nomor_surat("1233/TU.02 .01/II.3 .1/X II/202 6"),
            "1233/TU.02.01/II.3.1/XII/2026",
        )
        self.assertEqual(normalize_nomor_surat("312 A"), "312A")


class ValidatorTests(unittest.TestCase):
    def test_zero_confidence_is_not_replaced_by_default(self) -> None:
        extraction = {
            "no_berkas": "312A",
            "kode_klasifikasi": "KU.01.02",
            "kode_klasifikasi_disposisi": "KU.01.02",
            "indeks_2": "Tagihan Listrik",
            "is_new_index2": False,
            "suggested_indeks_1": "Keuangan",
            "confidence_score": 0.0,
            "review_flags": [],
            "items": [
                {
                    "no_item": 1,
                    "jenis_dokumen": "DISPOSISI",
                    "jumlah": 1,
                    "nomor_dokumen": "312 A",
                    "tanggal_iso": "2026-01-02",
                    "dari": "A",
                    "kepada": "B",
                    "perihal": "Tes",
                    "uraian_informasi": "Tes",
                }
            ],
        }
        ocr = {"ocr_quality_score": 0.98, "total_pages": 1, "low_text_pages": 0}
        with patch("src.validator.send_desktop_notification"):
            result = validate_extraction(extraction, ocr, {"confidence_threshold": 0.85})

        # 0.0 tidak boleh berubah menjadi default 0.85; floor skor gabungan tetap 0.10.
        self.assertEqual(result["confidence_score"], 0.1)
        self.assertTrue(result["needs_review"])
        self.assertEqual(result["items"][0]["nomor_dokumen"], "312A")
        self.assertEqual(result["no_berkas"], "312A")


class ArchiveAgentTests(unittest.TestCase):
    def test_disposition_uraian_uses_nomor_surat_by_default(self) -> None:
        parent = {
            "jenis_dokumen": "NOTA_DINAS",
            "nomor_dokumen": "16119/KP.16.04/I.5/XII/2026",
            "tanggal_iso": "2026-12-29",
            "dari": "Pejabat A",
            "kepada": "Pejabat B",
            "perihal": "Permohonan",
        }
        disposisi = {
            "jenis_dokumen": "DISPOSISI",
            "nomor_dokumen": "1898",
            "nomor_agenda": "1898",
            "nomor_surat": "16119/KP.16.04/I.5/XII/2026",
            "tanggal_iso": "2026-12-29",
            "perihal": "Permohonan",
        }
        uraian = build_uraian_informasi(disposisi, parent, {"sekre_uraian_disposisi_nomor": "nomor_surat"})
        self.assertIn("Nomor Surat 16119/KP.16.04/I.5/XII/2026", uraian)
        self.assertNotIn("Nomor Agenda 1898", uraian)

    def test_disposition_uraian_can_use_nomor_agenda(self) -> None:
        disposisi = {
            "jenis_dokumen": "DISPOSISI",
            "nomor_dokumen": "1898",
            "nomor_agenda": "1898",
            "nomor_surat": "16119/KP.16.04/I.5/XII/2026",
            "tanggal_iso": "2026-12-29",
            "perihal": "Permohonan",
        }
        uraian = build_uraian_informasi(disposisi, None, {"sekre_uraian_disposisi_nomor": "nomor_agenda"})
        self.assertIn("Nomor Agenda 1898", uraian)

    def test_schema_validation_normalizes_disposisi_numbers(self) -> None:
        raw = {
            "no_berkas": "1898",
            "total_pages": 1,
            "kode_klasifikasi": "KP.04.02",
            "kode_klasifikasi_disposisi": "KP.04.02",
            "indeks_2": "Pengembangan",
            "is_new_index2": False,
            "suggested_indeks_1": "Kepegawaian",
            "confidence_score": 0.9,
            "review_flags": [],
            "reasoning_singkat": "ok",
            "items": [
                {
                    "no_item": 1,
                    "jenis_dokumen": "DISPOSISI",
                    "nama_jenis_surat": "Disposisi",
                    "page_start": 1,
                    "page_end": 1,
                    "jumlah": 1,
                    "nomor_dokumen": "1898",
                    "nomor_surat": "16119/KP.16.04 /I.5 /XII/2026 ",
                    "tanggal_iso": "2026-12-29",
                    "dari": "",
                    "kepada": "",
                    "perihal": "Permohonan",
                    "uraian_informasi": "x",
                }
            ],
        }
        result = validate_extraction_schema(raw)
        item = result["items"][0]
        self.assertEqual(item["nomor_surat"], "16119/KP.16.04/I.5/XII/2026")
        self.assertEqual(item["nomor_agenda"], "1898")


class OcrTests(unittest.TestCase):
    def tearDown(self) -> None:
        _reset_ocr_engine_state()

    def test_text_layer_pdf_skips_ocr_engine(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            pdf = Path(td) / "digital.pdf"
            _make_pdf(pdf, ["Ini halaman digital dengan teks cukup panjang untuk dibaca."])
            with patch("src.ocr_processor._get_ocr_engine", side_effect=AssertionError("OCR tidak boleh dipanggil")):
                result = extract_pdf_pages(pdf)
        self.assertEqual(result["total_pages"], 1)
        self.assertEqual(result["scan_pages"], 0)
        self.assertEqual(result["pages_meta"][0]["mode"], "digital")

    def test_scan_page_raises_clear_error_when_ocr_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            pdf = Path(td) / "scan.pdf"
            _make_pdf(pdf, [""])  # halaman kosong memicu jalur scan
            with patch("src.ocr_processor._get_ocr_engine", side_effect=OcrEngineError("mesin OCR belum siap")):
                with self.assertRaises(OcrEngineError) as ctx:
                    extract_pdf_pages(pdf)
        self.assertIn("mesin OCR", str(ctx.exception))


class FormulaInjectionTests(unittest.TestCase):
    def test_sanitize_spreadsheet_cell_prefixes_formula(self) -> None:
        self.assertEqual(sanitize_spreadsheet_cell("=HYPERLINK(\"x\")"), "'=HYPERLINK(\"x\")")
        self.assertEqual(sanitize_spreadsheet_cell("+SUM(A1:A2)"), "'+SUM(A1:A2)")
        self.assertEqual(sanitize_spreadsheet_cell("Normal"), "Normal")

    def test_build_rows_and_tsv_keep_internal_formulas_but_sanitize_user_text(self) -> None:
        payload = {
            "job_id": "job-1",
            "no_berkas": "1",
            "kode_klasifikasi": "KP.04.02",
            "indeks_2": "=BAD()",
            "suggested_indeks_1": "Kepegawaian",
            "save_new_index2": False,
            "tingkat_perkembangan": "Copy",
            "unit_pengolah": "Kasubbag TU",
            "lokasi_simpan": "Ruang Subbag TU",
            "no_rak": "1",
            "no_box": "",
            "no_folder": "",
            "drive_url": "=HYPERLINK(\"http://evil\")",
            "items": [
                {
                    "no_item": 1,
                    "tanggal_iso": "2026-01-02",
                    "jumlah": 1,
                    "uraian_informasi": "=2+2",
                }
            ],
        }
        rows, tsv, _entry = build_rows(payload)
        self.assertEqual(rows[0]["uraian"], "=2+2")  # DB keeps original text
        self.assertIn("'=2+2", tsv)
        self.assertIn("'=BAD()", tsv)
        self.assertIn("'=HYPERLINK", tsv)
        # formula kolom TSV tidak ada di build_rows TSV (plain values), jadi cukup cek sanitasi user text

    def test_write_rows_to_workbook_sanitizes_user_cells(self) -> None:
        factory, root = _make_temp_db(self)
        master = root / "master.xlsx"
        output = root / "output.xlsx"
        # buat workbook master minimal
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Master DIB"
        for i in range(1, 10):
            ws.cell(i, 1).value = None
        wb.create_sheet("Master Indeks 2")
        wb.create_sheet("Master Klas JRA SKKAAD")
        wb.save(master)

        payload = {
            "job_id": "job-1",
            "no_berkas": "1",
            "kode_klasifikasi": "KP.04.02",
            "indeks_2": "=BAD()",
            "suggested_indeks_1": "Kepegawaian",
            "save_new_index2": False,
            "tingkat_perkembangan": "Copy",
            "unit_pengolah": "Kasubbag TU",
            "lokasi_simpan": "Ruang Subbag TU",
            "no_rak": "1",
            "no_box": "",
            "no_folder": "",
            "drive_url": "=HYPERLINK(\"http://evil\")",
            "items": [
                {
                    "no_item": 1,
                    "tanggal_iso": "2026-01-02",
                    "jumlah": 1,
                    "uraian_informasi": "=2+2",
                }
            ],
        }
        # bangun rows tanpa DB save (cukup build_rows)
        rows, _tsv, _entry = build_rows(payload)

        with patch("src.dib_export.MASTER_XLSX_FILE", master), patch("src.dib_export.OUTPUT_XLSX_FILE", output), \
             patch("src.xlsx_exporter.MASTER_XLSX_FILE", master), patch("src.xlsx_exporter.OUTPUT_XLSX_FILE", output), \
             patch("src.xlsx_exporter.ensure_master_exists", return_value=None):
            # init_output_workbook menyalin master; kita pakai master minimal yang sama.
            # pastikan style row source ada
            wb2 = openpyxl.load_workbook(master)
            ws2 = wb2["Master DIB"]
            for col in range(1, 21):
                ws2.cell(10, col).value = ws2.cell(10, col).value
            wb2.save(master)
            write_rows_to_workbook(rows)

        out = openpyxl.load_workbook(output)
        ws_out = out["Master DIB"]
        # kolom uraian (7) harus teks, bukan formula
        uraian_cell = ws_out.cell(10, 7)
        self.assertEqual(uraian_cell.data_type, "s")
        self.assertEqual(uraian_cell.value, "'=2+2")
        # indeks 2 (5) juga teks aman
        self.assertEqual(ws_out.cell(10, 5).data_type, "s")
        self.assertEqual(ws_out.cell(10, 5).value, "'=BAD()")
        # rumus internal tetap formula
        self.assertEqual(ws_out.cell(10, 3).data_type, "f")
        self.assertEqual(ws_out.cell(10, 3).value, "=MID(B10,1,8)")


if __name__ == "__main__":
    unittest.main()
