"""Uji penerimaan modul Sekre (sampel 1898/1900/1901) secara terisolasi."""

from __future__ import annotations
from typing import Any, Dict, List

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from core.db import Base
from modules.sekre.service import SekreService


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


SAMPLES = [
    {
        "name": "1898",
        "common": {
            "agenda_number": "1898",
            "no_berkas": "1",
            "tanggal_agenda": "2026-12-19",
            "tanggal_surat": "2026-12-19",
            "asal_surat": "Direktur Umum LPP TVRI",
            "nomor_surat": "16119/KP.16.04/I.5/XII/2026",
            "hal": "Sosialisasi Layanan Pengelolaan Jabatan Fungsional di Lingkungan LPP TVRI",
            "lampiran": "-",
            "jenis_surat": "Surat",
            "sifat": "Biasa",
            "kategori": "Ekstern",
            "tingkat_perkembangan": "Asli",
            "kode_klasifikasi": "KP.16.04",
            "unit_pengolah": "Tata Usaha",
            "lokasi_simpan": "Drive Kesekretariatan",
            "link_url": "",
        },
        "items": [
            {
                "no_item": 1,
                "uraian": "Sosialisasi Layanan Pengelolaan Jabatan Fungsional di Lingkungan LPP TVRI",
                "tanggal_surat": "2026-12-19",
                "jumlah": 2,
                "tingkat": "Asli",
            }
        ],
        "expect_kk_classification": "KP.16.04",
    },
    {
        "name": "1900",
        "common": {
            "agenda_number": "1900",
            "no_berkas": "2",
            "tanggal_agenda": "2026-12-18",
            "tanggal_surat": "2026-12-18",
            "asal_surat": "Kepala Sub Bagian Tata Usaha",
            "nomor_surat": "1233/TU.02 .01/II.3 .1/X II/202 6",
            "hal": "Permohonan Produksi dan Penyiaran Dialog Publik PNBP",
            "lampiran": "-",
            "jenis_surat": "Surat",
            "sifat": "Biasa",
            "kategori": "Intern",
            "tingkat_perkembangan": "Asli",
            "kode_klasifikasi": "TU.02.01",
            "unit_pengolah": "Tata Usaha",
            "lokasi_simpan": "Drive Kesekretariatan",
            "link_url": "",
        },
        "items": [
            {
                "no_item": 1,
                "uraian": "Permohonan Produksi dan Penyiaran Dialog Publik PNBP",
                "tanggal_surat": "2026-12-18",
                "jumlah": 3,
                "tingkat": "Asli",
            }
        ],
        "expect_kk_classification": "TU.02.01",
    },
    {
        "name": "1901",
        "common": {
            "agenda_number": "1901",
            "no_berkas": "3",
            "tanggal_agenda": "2026-12-21",
            "tanggal_surat": "2026-12-21",
            "asal_surat": "Kepala Sub Bagian Tata Usaha",
            "nomor_surat": "1237/KP.16.04/II.3.1/XII/2026",
            "hal": "Tindak Lanjut Hasil Monitoring dan Evaluasi Kesesuaian Penugasan Jabatan Fungsional Analis Pengelolaan Keuangan APBN dan Pranata Keuangan APBN",
            "lampiran": "-",
            "jenis_surat": "Surat",
            "sifat": "Biasa",
            "kategori": "Intern",
            "tingkat_perkembangan": "Asli",
            "kode_klasifikasi": "KP.16.04",
            "unit_pengolah": "Tata Usaha",
            "lokasi_simpan": "Drive Kesekretariatan",
            "link_url": "",
        },
        "items": [
            {
                "no_item": 1,
                "uraian": "Tindak Lanjut Hasil Monitoring dan Evaluasi Kesesuaian Penugasan Jabatan Fungsional",
                "tanggal_surat": "2026-12-21",
                "jumlah": 2,
                "tingkat": "Asli",
            }
        ],
        "expect_kk_classification": "KP.16.04",
    },
]


class SekreAcceptanceTests(unittest.TestCase):
    def test_existing_bundle_schema_is_extended_without_changing_saved_rows(
        self,
    ) -> None:
        _factory, _root = _make_temp_db(self)
        engine = _factory.kw["bind"]
        with engine.begin() as conn:
            conn.exec_driver_sql("DROP TABLE sekre_items")
            conn.exec_driver_sql("DROP TABLE sekre_bundles")
            conn.exec_driver_sql(
                "CREATE TABLE sekre_bundles (id INTEGER PRIMARY KEY, agenda_number INTEGER NOT NULL, "
                "no_berkas INTEGER NOT NULL, created_at REAL NOT NULL)"
            )
            conn.exec_driver_sql(
                "CREATE TABLE sekre_items (id INTEGER PRIMARY KEY, bundle_id INTEGER NOT NULL, "
                "row_index INTEGER DEFAULT 0, no_item INTEGER DEFAULT 1, uraian TEXT DEFAULT '', "
                "tanggal_surat TEXT DEFAULT '', tingkat TEXT DEFAULT 'Asli', jumlah INTEGER DEFAULT 1)"
            )
            conn.exec_driver_sql(
                "INSERT INTO sekre_bundles (id, agenda_number, no_berkas, created_at) "
                "VALUES (1, 18, 3, 1.0)"
            )

        from core.sekre_schema import ensure_sekre_tables
        from sqlalchemy import inspect

        ensure_sekre_tables(engine)
        inspector = inspect(engine)
        bundle_columns = {
            column["name"] for column in inspector.get_columns("sekre_bundles")
        }
        item_columns = {
            column["name"] for column in inspector.get_columns("sekre_items")
        }
        self.assertTrue(
            {"format_year", "year_fields", "extra_data", "tipe_dokumen_lainnya"}
            <= bundle_columns
        )
        self.assertIn("extra_data", item_columns)
        with engine.connect() as conn:
            row = conn.exec_driver_sql(
                "SELECT agenda_number, no_berkas FROM sekre_bundles WHERE id = 1"
            ).one()
        self.assertEqual(tuple(row), (18, 3))

    def test_year_specific_kk_mapping_and_unknown_data_round_trip(self) -> None:
        factory, _root = _make_temp_db(self)
        service = SekreService()
        settings = {"sekre_no_berkas_terakhir": "0"}
        engine = factory.kw["bind"]
        patches = [
            patch("modules.sekre.service.SessionLocal", factory),
            patch("modules.sekre.service.init_db", lambda: None),
            patch("modules.sekre.service.load_settings", lambda: dict(settings)),
            patch(
                "modules.sekre.service.save_settings",
                lambda value: settings.update(value) or True,
            ),
            patch("core.db.engine", engine),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        Base.metadata.create_all(engine)

        payload = {
            "common": {
                "tanggal_agenda": "2027-01-05",
                "tanggal_surat": "2027-01-04",
                "agenda_number": 10,
                "no_berkas": 20,
                "asal_surat": "Direktur Umum",
                "nomor_surat": "11/2027",
                "hal": "Permohonan",
                "jenis_surat": "Lainnya",
                "sifat": "Biasa",
                "kategori": "Intern",
                "kode_klasifikasi": "KP.1",
                "tipe_dokumen": "Lainnya",
                "tipe_dokumen_lainnya": "Nota Khusus",
                "link_url": "https://example.test/digital",
                "year_fields": {
                    "tujuan": "KPP Keuangan",
                    "nomor_surat_tugas": "ST-7",
                    "digitalisasi": True,
                    "link_arsip": "https://example.test/arsip",
                    "tamu": "Budi",
                    "tanggal_pelaksanaan": "2027-01-09",
                    "waktu": "10.00",
                    "tempat": "Studio",
                    "status": "Diwakilkan",
                    "metode": "Daring",
                },
                "ocr_unmapped": {"field": "retained"},
                "ocr_data": {"raw_text": "hasil OCR"},
            },
            "items": [
                {
                    "no_item": 1,
                    "uraian": "Permohonan",
                    "tanggal_surat": "2027-01-04",
                    "ocr_confidence": 0.91,
                }
            ],
        }
        saved = service.save_bundle(payload)
        bundle = service.get_bundle(saved["bundle_id"])
        self.assertEqual(bundle["format_year"], 2027)
        self.assertEqual(bundle["tipe_dokumen_lainnya"], "Nota Khusus")
        self.assertEqual(bundle["extra_data"]["ocr_unmapped"], {"field": "retained"})
        self.assertEqual(bundle["extra_data"]["ocr_data"]["raw_text"], "hasil OCR")
        self.assertEqual(bundle["items"][0]["extra_data"]["ocr_confidence"], 0.91)

        row = service.build_kk_row(bundle)
        self.assertEqual(len(service.build_kk_tsv(bundle).split("\t")), 24)
        self.assertEqual(row["N"], "KPP Keuangan")
        self.assertEqual(row["O"], "ST-7")
        self.assertTrue(row["P"])
        self.assertEqual(row["Q"], "https://example.test/arsip")
        self.assertEqual(row["V"], "Diwakilkan")
        self.assertEqual(row["W"], "Daring")
        self.assertEqual(row["X"], "Pdf")

        bundle_2026 = service.normalize_bundle(
            {
                "common": {
                    "tanggal_surat": "2026-12-30",
                    "link_url": "https://example.test/digital-2026",
                    "year_fields": {
                        "arsip": True,
                        "link_arsip": "https://example.test/archive-2026",
                    },
                },
                "items": [{"uraian": "Arsip"}],
            }
        )
        self.assertEqual(bundle_2026["format_year"], 2026)
        row_2026 = service.build_kk_row(bundle_2026)
        self.assertEqual(row_2026["P"], "https://example.test/digital-2026")
        self.assertTrue(row_2026["Q"])
        self.assertEqual(row_2026["R"], "https://example.test/archive-2026")
        self.assertEqual(row_2026["W"], "Pdf")

    def test_acceptance_1898_1900_1901_builds_tsv_and_saves_locally(self) -> None:
        factory, root = _make_temp_db(self)
        service = SekreService()
        settings = {
            "sekre_no_berkas_terakhir": "0",
            "sekre_uraian_disposisi_nomor": "nomor_surat",
            "sekre_default_unit": "Tata Usaha",
            "sekre_default_lokasi": "Drive Kesekretariatan",
        }

        patches = [
            patch("modules.sekre.service.SessionLocal", factory),
            patch("modules.sekre.service.init_db", lambda: None),
            patch("modules.sekre.service.load_settings", lambda: dict(settings)),
            patch(
                "modules.sekre.service.save_settings",
                lambda s: settings.update(s) or True,
            ),
        ]
        # ensure_tables uses core.db.engine to create tables; patch it to temp engine
        eng = factory.kw["bind"]
        patches.append(patch("core.db.engine", eng))

        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        # create tables on temp engine
        from core.sekre_models import SekreBundle, SekreItem

        SekreBundle.__table__.create(bind=eng, checkfirst=True)
        SekreItem.__table__.create(bind=eng, checkfirst=True)

        for sample in SAMPLES:
            export = service.build_export(
                {"common": sample["common"], "items": sample["items"]},
                separator="semicolon",
            )
            kk = export["kk_tsv"]
            dib = export["dib_tsv"]
            bundle = export["bundle"]

            # agenda/nomor surat
            self.assertIn(
                str(sample["common"]["agenda_number"]), kk.split("\t")[1]
            )  # kolom B
            self.assertIn(sample["common"]["kode_klasifikasi"], dib)
            # Placeholder "-" pada TSV tetap "-" (bukan "'-").
            self.assertEqual(kk.split("\t")[6], "-")  # kolom G lampiran
            self.assertNotIn("'-", kk)
            self.assertNotIn("'-", dib)

            # nomor surat normalized (sample 1900 has spaces)
            if sample["name"] == "1900":
                self.assertEqual(bundle["nomor_surat"], "1233/TU.02.01/II.3.1/XII/2026")
                self.assertIn("1233/TU.02.01/II.3.1/XII/2026", kk)

            # KK formula kolom J fleksibel (INDEX/ROW, bebas tanda kutip)
            self.assertIn("INDEX(E:E;ROW())", kk)
            self.assertNotIn("E2", kk)
            # DIB formulas fleksibel (INDEX/ROW, bebas tanda kutip seperti TU)
            self.assertIn("=MID(INDEX(B:B;ROW());1;8)", dib)
            self.assertIn("VLOOKUP(INDEX(C:C;ROW());", dib)
            self.assertIn("VLOOKUP(INDEX(B:B;ROW());", dib)
            self.assertNotIn("$C2", dib)
            self.assertNotIn("$B2", dib)

            res = service.save_bundle(
                {"common": sample["common"], "items": sample["items"]}
            )
            self.assertTrue(res["ok"])
            self.assertEqual(
                res["agenda_number"], int(sample["common"]["agenda_number"])
            )

        bundles = service.list_bundles()
        self.assertEqual(len(bundles), 3)
        # no_berkas terakhir auto-naik
        self.assertEqual(settings["sekre_no_berkas_terakhir"], "3")

    def test_last_no_berkas_can_be_set_and_next_increments(self) -> None:
        factory, root = _make_temp_db(self)
        service = SekreService()
        settings = {"sekre_no_berkas_terakhir": "10"}
        eng = factory.kw["bind"]
        patches = [
            patch("modules.sekre.service.SessionLocal", factory),
            patch("modules.sekre.service.init_db", lambda: None),
            patch("modules.sekre.service.load_settings", lambda: dict(settings)),
            patch(
                "modules.sekre.service.save_settings",
                lambda s: settings.update(s) or True,
            ),
            patch("core.db.engine", eng),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        from core.sekre_models import SekreBundle, SekreItem

        SekreBundle.__table__.create(bind=eng, checkfirst=True)
        SekreItem.__table__.create(bind=eng, checkfirst=True)

        nums = service.get_next_numbers()
        self.assertEqual(nums["last_no_berkas"], 10)
        self.assertEqual(nums["next_no_berkas"], 11)

        service.set_last_no_berkas(25)
        nums2 = service.get_next_numbers()
        self.assertEqual(nums2["last_no_berkas"], 25)
        self.assertEqual(nums2["next_no_berkas"], 26)


class SekreCheckboxTests(unittest.TestCase):
    """Task 9: deteksi checkbox vektor (sifat/penerima) + persistensi kolom penerima."""

    SIFAT_LABELS = ["Biasa", "Segera", "Penting", "Rahasia"]
    PENERIMA_LABELS = ["Kasubag TU", "PPK 1", "PPK 2"]

    def _make_checkbox_pdf(
        self,
        root: Path,
        name: str,
        checked_sifat: set,
        checked_penerima: set,
    ) -> Path:
        import pymupdf

        doc = pymupdf.open()
        page = doc.new_page()

        def box(x: float, y: float, checked: bool, size: float = 10.0) -> None:
            page.draw_rect(
                pymupdf.Rect(x, y, x + size, y + size), color=(0, 0, 0), width=0.8
            )
            if checked:
                page.draw_rect(
                    pymupdf.Rect(x + 2.5, y + 2.5, x + size - 2.5, y + size - 2.5),
                    color=(0, 0, 0),
                    fill=(0, 0, 0),
                )

        for i, label in enumerate(self.SIFAT_LABELS):
            y = 100 + i * 14
            box(40, y, label in checked_sifat)
            page.insert_text((58, y + 9), label, fontsize=10)
        for i, label in enumerate(self.PENERIMA_LABELS):
            y = 190 + i * 14
            box(40, y, label in checked_penerima)
            page.insert_text((58, y + 9), label, fontsize=10)

        path = root / name
        doc.save(path)
        doc.close()
        return path

    def test_detect_disposition_checkboxes_digital_pdf(self) -> None:
        from modules.sekre.checkboxes import detect_disposition_checkboxes

        with tempfile.TemporaryDirectory() as td:
            pdf = self._make_checkbox_pdf(
                Path(td), "sifat-penting.pdf", {"Penting"}, {"Kasubag TU", "PPK 1"}
            )
            out = detect_disposition_checkboxes(pdf)
            self.assertEqual(out["sifat"], "Penting")
            self.assertFalse(out["sifat_ambiguous"])
            self.assertEqual(out["penerima"], ["Kasubag TU", "PPK 1"])
            self.assertFalse(out["penerima_ambiguous"])
            self.assertFalse(out["is_scan"])

    def test_detect_disposition_checkboxes_ambiguous_sifat(self) -> None:
        from modules.sekre.checkboxes import detect_disposition_checkboxes

        with tempfile.TemporaryDirectory() as td:
            pdf = self._make_checkbox_pdf(
                Path(td), "dua-sifat.pdf", {"Biasa", "Segera"}, set()
            )
            out = detect_disposition_checkboxes(pdf)
            self.assertTrue(out["sifat_ambiguous"])
            self.assertEqual(out["sifat"], "")
            self.assertEqual(out["penerima"], [])

    def test_ensure_tables_migrates_penerima_column_without_dropping_rows(self) -> None:
        import sqlite3
        from sqlalchemy import create_engine, text

        from modules.sekre.service import service as sekre_service

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db_path = root / "legacy.db"
            con = sqlite3.connect(db_path)
            con.executescript(
                """
                CREATE TABLE sekre_bundles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    agenda_number INTEGER NOT NULL,
                    no_berkas INTEGER NOT NULL,
                    kode_klasifikasi VARCHAR(64) NOT NULL DEFAULT '',
                    tanggal_agenda VARCHAR(20) NOT NULL DEFAULT '',
                    tanggal_surat VARCHAR(20) NOT NULL DEFAULT '',
                    asal_surat TEXT NOT NULL DEFAULT '',
                    nomor_surat VARCHAR(255) NOT NULL DEFAULT '',
                    hal TEXT NOT NULL DEFAULT '',
                    lampiran VARCHAR(255) NOT NULL DEFAULT '',
                    jenis_surat VARCHAR(128) NOT NULL DEFAULT '',
                    sifat VARCHAR(64) NOT NULL DEFAULT '',
                    kategori VARCHAR(64) NOT NULL DEFAULT '',
                    tingkat_kk VARCHAR(32) NOT NULL DEFAULT '',
                    nomor_surat_tugas VARCHAR(255) NOT NULL DEFAULT '',
                    digitalisasi INTEGER NOT NULL DEFAULT 0,
                    link_display VARCHAR(255) NOT NULL DEFAULT '',
                    link_url TEXT NOT NULL DEFAULT '',
                    bentuk_surat VARCHAR(32) NOT NULL DEFAULT '',
                    unit_pengolah TEXT NOT NULL DEFAULT '',
                    lokasi_simpan TEXT NOT NULL DEFAULT '',
                    rak VARCHAR(64) NOT NULL DEFAULT '',
                    box VARCHAR(64) NOT NULL DEFAULT '',
                    folder VARCHAR(64) NOT NULL DEFAULT '',
                    keterangan TEXT NOT NULL DEFAULT '',
                    source_name TEXT NOT NULL DEFAULT '',
                    created_at FLOAT NOT NULL
                );
                INSERT INTO sekre_bundles
                    (agenda_number, no_berkas, sifat, created_at)
                    VALUES (1898, 1, 'Biasa', 0);
                """
            )
            con.commit()
            con.close()

            eng = create_engine(
                f"sqlite:///{db_path}",
                connect_args={"check_same_thread": False},
                future=True,
            )
            self.addCleanup(eng.dispose)
            patches = [
                patch("modules.sekre.service.init_db", lambda: None),
                patch("core.db.engine", eng),
            ]
            for p in patches:
                p.start()
                self.addCleanup(p.stop)

            sekre_service.ensure_tables()

            with eng.connect() as conn:
                cols = {
                    row[1]
                    for row in conn.execute(text("PRAGMA table_info(sekre_bundles)"))
                }
            self.assertIn("penerima", cols)
            with eng.connect() as conn:
                rows = conn.execute(
                    text("SELECT agenda_number, sifat, penerima FROM sekre_bundles")
                ).fetchall()
            self.assertEqual(rows[0][0], 1898)
            self.assertEqual(rows[0][1], "Biasa")
            self.assertEqual(rows[0][2], "")

    def test_map_extraction_builds_disposisi_uraian_with_penerima(self) -> None:
        from modules.sekre.service import service as sekre_service

        factory, _root = _make_temp_db(self)
        eng = factory.kw["bind"]
        settings = {"sekre_no_berkas_terakhir": "0"}
        patches = [
            patch("modules.sekre.service.SessionLocal", factory),
            patch("modules.sekre.service.init_db", lambda: None),
            patch("modules.sekre.service.load_settings", lambda: dict(settings)),
            patch(
                "modules.sekre.service.save_settings",
                lambda s: settings.update(s) or True,
            ),
            patch("core.db.engine", eng),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        from core.sekre_models import SekreBundle, SekreItem

        SekreBundle.__table__.create(bind=eng, checkfirst=True)
        SekreItem.__table__.create(bind=eng, checkfirst=True)

        extraction = {
            "no_berkas": "1898",
            "kode_klasifikasi": "KP.16.04",
            "items": [
                {
                    "jenis_dokumen": "DISPOSISI",
                    "nama_jenis_surat": "Disposisi",
                    "nomor_dokumen": "1898",
                    "tanggal_iso": "2026-12-19",
                    "dari": "Direktur Umum LPP TVRI",
                    "perihal": "Sosialisasi Layanan",
                    "uraian_informasi": "Disposisi awal",
                },
                {
                    "jenis_dokumen": "SURAT",
                    "nama_jenis_surat": "Surat",
                    "nomor_dokumen": "16119/X",
                    "tanggal_iso": "2026-12-19",
                    "dari": "Direktur Umum LPP TVRI",
                    "perihal": "Sosialisasi Layanan",
                    "uraian_informasi": "Surat asli",
                },
            ],
        }
        checkboxes = {
            "sifat": "Penting",
            "sifat_ambiguous": False,
            "penerima": ["Kasubag TU", "PPK 1"],
            "penerima_ambiguous": False,
            "is_scan": False,
        }
        bundle = sekre_service.map_extraction_to_bundle(
            extraction, settings={}, source_name="1898.pdf", checkboxes=checkboxes
        )
        uraian_all = " | ".join(str(item["uraian"]) for item in bundle["items"])
        self.assertIn("Kepada Kasubag TU dan PPK 1", uraian_all)
        self.assertEqual(bundle["penerima"], "Kasubag TU dan PPK 1")
        self.assertEqual(bundle["sifat"], "Penting")
        self.assertEqual(bundle["unit_pengolah"], "Tata Usaha")

        # Tanpa checkbox: uraian disposisi tetap terbentuk (format Master DIB asli), tanpa Kepada
        bundle_plain = sekre_service.map_extraction_to_bundle(
            extraction, settings={}, source_name="1898.pdf"
        )
        uraian_plain = " | ".join(str(item["uraian"]) for item in bundle_plain["items"])
        self.assertIn("Disposisi Kepala TVRI Stasiun Jawa Tengah", uraian_plain)
        self.assertIn("Dari Direktur Umum LPP TVRI", uraian_plain)
        self.assertIn("Perihal Sosialisasi Layanan", uraian_plain)
        self.assertNotIn("Kepada", uraian_plain)
        self.assertEqual(bundle_plain["sifat"], "Biasa")
        self.assertEqual(bundle_plain["penerima"], "")

        # Format daftar penerima 3+ nama memakai koma + 'dan' tanpa disingkat
        from modules.sekre.checkboxes import format_penerima_list, parse_penerima_list
        from modules.sekre.service import (
            build_sekre_disposisi_uraian,
            build_sekre_nota_dinas_uraian,
        )

        joined = format_penerima_list(
            ["Kasubag TU", "Katim PP Keuangan", "PPK 1", "PPK 2"]
        )
        self.assertEqual(joined, "Kasubag TU, Katim PP Keuangan, PPK 1, dan PPK 2")
        self.assertEqual(
            parse_penerima_list("Kasubag TU dan Katim PP Keuangan dan PPK 1"),
            ["Kasubag TU", "Katim PP Keuangan", "PPK 1"],
        )
        disp = build_sekre_disposisi_uraian(
            nomor_surat="1233/TU.02.01/II.3.1/XII/2026",
            agenda_number=1900,
            tanggal_iso="2026-12-18",
            dari="Kepala Sub Bagian Tata Usaha",
            kepada=joined,
            perihal="Dialog Publik",
        )
        self.assertEqual(
            disp,
            "Disposisi Kepala TVRI Stasiun Jawa Tengah Nomor 1233/TU.02.01/II.3.1/XII/2026 "
            "Tanggal 18 Desember 2026 Dari Kepala Sub Bagian Tata Usaha "
            "Kepada Kasubag TU, Katim PP Keuangan, PPK 1, dan PPK 2 Perihal Dialog Publik",
        )
        nd = build_sekre_nota_dinas_uraian(
            nomor_surat="1233/TU.02.01/II.3.1/XII/2026",
            tanggal_iso="2026-12-18",
            dari="Kasubag TU",
            kepada="Kepala TVRI Stasiun Jawa Tengah",
            perihal="Dialog Publik",
        )
        self.assertEqual(
            nd,
            "Nota Dinas Nomor 1233/TU.02.01/II.3.1/XII/2026 Tanggal 18 Desember 2026 "
            "Dari Kasubag TU Kepada Kepala TVRI Stasiun Jawa Tengah Perihal Dialog Publik",
        )


class SekreUiTests(unittest.TestCase):
    """UI Sekre 4-tab (redesign Task 7): proses PDF async, review, data, pengaturan."""

    BUNDLE_1898 = {
        "agenda_number": 1898,
        "no_berkas": 1,
        "kode_klasifikasi": "KP.16.04",
        "tanggal_agenda": "2026-12-19",
        "tanggal_surat": "2026-12-19",
        "asal_surat": "Direktur Umum LPP TVRI",
        "nomor_surat": "16119/KP.16.04/I.5/XII/2026",
        "hal": "Sosialisasi Layanan Pengelolaan Jabatan Fungsional",
        "lampiran": "-",
        "jenis_surat": "Surat",
        "sifat": "Biasa",
        "kategori": "Ekstern",
        "tingkat_kk": "Asli",
        "unit_pengolah": "Tata Usaha",
        "lokasi_simpan": "Drive Kesekretariatan",
        "items": [
            {
                "no_item": 1,
                "uraian": "Sosialisasi Layanan Pengelolaan Jabatan Fungsional",
                "tanggal_surat": "2026-12-19",
                "tingkat": "Asli",
                "jumlah": 2,
            },
        ],
    }

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _start_service_patches(self, extra=()):
        from modules.sekre.service import service as sekre_service

        # Simulasi DB lokal: baris bundle "tersimpan". auto_save_bundle
        # menambah baris; list_bundles mengembalikannya (mirip DB nyata).
        db_rows: List[Dict[str, Any]] = []

        def _fake_auto_save(bundle, pdf_path=""):
            bundle = dict(bundle or {})
            row = {
                "id": len(db_rows) + 1,
                "agenda_number": bundle.get("agenda_number"),
                "no_berkas": bundle.get("no_berkas"),
                "source_name": bundle.get("source_name"),
                "link_url": bundle.get("link_url", ""),
                "hal": bundle.get("hal"),
                "sync_status": "local",
                "state": "review",
            }
            db_rows.append(row)
            return {
                "ok": True,
                "updated": False,
                "bundle_id": row["id"],
                "agenda_number": row["agenda_number"],
                "no_berkas": row["no_berkas"],
                "kk_tsv": "",
                "dib_tsv": "",
                "auto_saved": True,
                "state": "review",
                "pdf_path": pdf_path,
            }

        def _fake_list_bundles(limit=100):
            return [dict(r) for r in db_rows[:limit]]

        patches = [
            patch.object(
                sekre_service,
                "get_next_numbers",
                return_value={
                    "next_agenda": 1,
                    "next_no_berkas": 1,
                    "last_no_berkas": 0,
                },
            ),
            patch.object(sekre_service, "list_bundles", side_effect=_fake_list_bundles),
            patch(
                "ui.pages.sekre.settings_tab.load_settings",
                return_value={"sekre_uraian_disposisi_nomor": "nomor_surat"},
            ),
            patch("ui.pages.sekre.settings_tab.save_settings", lambda s: s),
            # Mock auto-save agar tidak menulis DB nyata saat uji UI.
            patch.object(
                sekre_service, "auto_save_bundle", side_effect=_fake_auto_save
            ),
            patch.object(
                sekre_service,
                "save_bundle",
                side_effect=lambda payload, bundle_id=None, state="completed": {
                    "ok": True,
                    "updated": bundle_id is not None,
                    "bundle_id": bundle_id or 1,
                    "agenda_number": (payload.get("common") or {}).get("agenda_number"),
                    "no_berkas": (payload.get("common") or {}).get("no_berkas"),
                    "kk_tsv": "",
                    "dib_tsv": "",
                    "state": state,
                },
            ),
        ] + list(extra)
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        return sekre_service

    def test_review_format_follows_agenda_year_and_manual_fields_are_fixed_choices(
        self,
    ) -> None:
        from ui.pages.sekre.review_tab import SekreReviewTab

        tab = SekreReviewTab()
        self.addCleanup(tab.deleteLater)
        tab.load_bundle(dict(self.BUNDLE_1898))
        # Agenda 2026 -> Otomatis (2026), 23 kolom.
        self.assertEqual(tab.format_year_combo.currentText(), "Otomatis (2026)")
        self.assertEqual(tab.copy_kk_btn.text(), "Salin TSV KK (2026)")
        self.assertTrue(tab.jenis_edit.isEditable())
        self.assertFalse(tab.tujuan_edit.isVisible())
        self.assertFalse(tab.status_edit.isVisible())

        # Format mengikuti tanggal agenda, bukan tanggal surat.
        tab.tgl_surat_edit.setText("2027-01-06")
        self.assertEqual(tab.format_year_combo.currentText(), "Otomatis (2026)")
        tab.tgl_agenda_edit.setText("2027-01-06")
        self.assertEqual(tab.format_year_combo.currentText(), "Otomatis (2027)")
        self.assertEqual(tab.copy_kk_btn.text(), "Salin TSV KK (2027)")
        self.assertFalse(tab.jenis_edit.isEditable())
        self.assertFalse(tab.tujuan_edit.isHidden())
        self.assertIn(
            "Diwakilkan",
            [tab.status_edit.itemText(i) for i in range(tab.status_edit.count())],
        )
        self.assertNotEditableManualFields(tab)

        # Override manual dipertahankan walau tanggal agenda berubah.
        tab.format_year_combo.setCurrentText("2026")
        tab.tgl_agenda_edit.setText("2027-02-01")
        self.assertEqual(tab.format_year_combo.currentText(), "2026")
        self.assertEqual(tab._collect_payload()["common"]["format_year"], 2026)

    def assertNotEditableManualFields(self, tab) -> None:
        self.assertFalse(tab.tujuan_edit.isEditable())
        self.assertFalse(tab.status_edit.isEditable())
        self.assertFalse(tab.metode_edit.isEditable())
        self.assertEqual(
            [tab.tujuan_edit.itemText(i) for i in range(1, tab.tujuan_edit.count())],
            [
                "Kasubag TU",
                "KPP Umum",
                "KPP Keuangan",
                "KPP Teknik",
                "KPP PU",
                "KPP Promo",
                "KPP KMB",
                "KPP Program",
                "KPP Berita",
                "PPK 1",
                "PPK 2",
            ],
        )
        self.assertEqual(
            [tab.metode_edit.itemText(i) for i in range(1, tab.metode_edit.count())],
            ["Luring", "Daring"],
        )

    def test_review_manual_2027_fields_and_tujuan_suggestions(self) -> None:
        from ui.pages.sekre.review_tab import SekreReviewTab

        tab = SekreReviewTab()
        self.addCleanup(tab.deleteLater)
        bundle = dict(self.BUNDLE_1898)
        bundle["tanggal_agenda"] = "2027-01-05"
        bundle["tanggal_surat"] = "2027-01-04"
        bundle["penerima"] = "Kasubag TU, Ketua Tim PP Keuangan, PPK 1"
        tab.load_bundle(bundle)
        common = tab._collect_payload()["common"]
        self.assertEqual(common["format_year"], 2027)
        self.assertEqual(common["year_fields"]["tujuan"], "")
        self.assertEqual(common["year_fields"]["status"], "")
        self.assertEqual(common["year_fields"]["metode"], "")
        # Saran dari penerima tercentang, tetapi tidak dipilih otomatis.
        chip_labels = [
            tab.tujuan_chips.itemAt(i).widget().text()
            for i in range(tab.tujuan_chips.count())
        ]
        self.assertEqual(
            chip_labels,
            ["+ Kasubag TU", "+ KPP Keuangan", "+ PPK 1"],
        )
        tab.tujuan_edit.setCurrentText("KPP Keuangan")
        tab.status_edit.setCurrentText("Diwakilkan")
        tab.metode_edit.setCurrentText("Daring")
        common = tab._collect_payload()["common"]
        self.assertEqual(common["year_fields"]["tujuan"], "KPP Keuangan")
        self.assertEqual(common["year_fields"]["status"], "Diwakilkan")
        self.assertEqual(common["year_fields"]["metode"], "Daring")

    # ------------------------------------------------------------------
    def test_sekre_tasks_uses_new_job_dialog_and_queue_without_old_source_form(
        self,
    ) -> None:
        from PySide6.QtWidgets import QLabel, QPushButton

        from ui.pages.sekre_page import SekrePage
        from ui.widgets.module_shell import ModuleWorkspaceShell

        jobs = [
            {
                "id": "sekre-fail",
                "module": "sekre",
                "name": "Gagal diulang",
                "status": "failed",
                "stage": "ocr",
                "progress": 0,
                "error": "OCR error",
                "created_at": 1.0,
            }
        ]
        from modules.sekre.service import service as sekre_service

        self._start_service_patches(
            (patch.object(sekre_service, "list_jobs", return_value=jobs),)
        )
        page = SekrePage()
        self.addCleanup(page.deleteLater)
        try:
            page.tasks_tab._timer.stop()
        except Exception:  # noqa: BLE001
            pass
        self.assertIsInstance(page, ModuleWorkspaceShell)
        self.assertEqual(page.tab_keys(), ["tasks", "review", "data", "settings"])
        self.assertEqual(page.current_tab_key(), "tasks")

        # Form lama "Sumber dokumen PDF" sudah dihapus; CTA resmi ada di header.
        self.assertFalse(hasattr(page.tasks_tab, "source_edit"))
        self.assertFalse(hasattr(page.tasks_tab, "process_btn"))
        self.assertFalse(hasattr(page.tasks_tab, "pick_pdf"))
        texts = [label.text() for label in page.tasks_tab.findChildren(QLabel)]
        self.assertFalse(any("Sumber dokumen PDF" in text for text in texts))
        self.assertEqual(page.new_task_btn.text(), "＋ Tugas baru")
        self.assertFalse(page.new_task_btn.isHidden())
        self.assertIn("Tugas baru", page.tasks_tab.empty_label.text())

        # "+ Tugas baru" memakai dialog bersama modul Sekre dan menambah antrean.
        created: list[dict] = []
        page.tasks_tab.jobs_created.connect(lambda items: created.extend(items))
        fake_dialog = MagicMock()
        fake_dialog.exec.return_value = True
        fake_dialog.created_jobs.return_value = [{"id": "baru", "module": "sekre"}]
        with patch(
            "ui.widgets.new_job_dialog.NewJobDialog", return_value=fake_dialog
        ) as ctor:
            page.new_task_btn.click()
        ctor.assert_called_once()
        self.assertEqual(ctor.call_args.kwargs.get("module"), "sekre")
        self.assertEqual(created, [{"id": "baru", "module": "sekre"}])
        self.assertIn("1 tugas", page.tasks_tab.status_text())

        # Tugas gagal di antrean bisa diulang lewat aksi tabel.
        self.assertEqual(page.tasks_tab.tasks_table.rowCount(), 1)
        with patch.object(
            sekre_service, "retry_job", return_value=dict(jobs[0])
        ) as retry:
            page.tasks_tab._on_entry_action(
                {"kind": "job", "job_id": "sekre-fail", "job_status": "failed"}
            )
        retry.assert_called_once_with("sekre-fail")
        self.assertIn("diantrekan ulang", page.tasks_tab.status_text().lower())
        buttons = page.tasks_tab.tasks_table.cellWidget(0, 4).findChildren(QPushButton)
        self.assertEqual([b.text() for b in buttons], ["Ulangi"])

    def test_sekre_page_header_actions_and_settings_h1(self) -> None:
        from ui.pages.sekre.data_tab import SekreDataTab
        from ui.pages.sekre.settings_tab import SekreSettingsTab
        from ui.pages.sekre_page import SekrePage

        with (
            patch.object(SekreDataTab, "refresh"),
            patch.object(SekreSettingsTab, "refresh"),
        ):
            page = SekrePage()
            self.addCleanup(page.deleteLater)
        page.set_sidebar_hosted(True)

        self.assertEqual(page.current_tab_key(), "tasks")
        self.assertEqual(page._title_label.text(), "Tugas")
        self.assertFalse(page.new_task_btn.isHidden())

        page.set_current_tab("settings")
        self.assertEqual(page._title_label.text(), "Pengaturan Sekretariat")
        self.assertTrue(page.new_task_btn.isHidden())

        page.set_current_tab("tasks")
        self.assertEqual(page._title_label.text(), "Tugas")
        self.assertFalse(page.new_task_btn.isHidden())

    def test_sekre_review_exposes_persisted_metadata_and_deletes_selected_item(
        self,
    ) -> None:
        from ui.pages.sekre.review_tab import SekreReviewTab

        self._start_service_patches()
        tab = SekreReviewTab()
        self.addCleanup(tab.deleteLater)
        tab.load_bundle(
            {
                **self.BUNDLE_1898,
                "penerima": "Kasubag TU",
                "nomor_surat_tugas": "ST/12",
                "digitalisasi": True,
                "link_url": "https://drive.example/document",
                "bentuk_surat": "Pdf & Fisik",
                "rak": "A1",
                "box": "B2",
                "folder": "F3",
                "keterangan": "Perlu verifikasi",
            }
        )

        self.assertEqual(tab.penerima_edit.text(), "Kasubag TU")
        # Centang checkbox penerima langsung menyinkronkan penerima_edit & uraian Disposisi
        tab.add_item_row({"uraian": "Disposisi dari Direktur Umum"})
        tab._penerima_checks["PPK 1"].setChecked(True)
        tab._penerima_checks["Katim PP Keuangan"].setChecked(True)
        self.assertEqual(
            tab.penerima_edit.text(),
            "Kasubag TU, Katim PP Keuangan, dan PPK 1",
        )
        disp_row_text = tab.item_uraian_edit.toPlainText()
        self.assertIn("Kepada Kasubag TU, Katim PP Keuangan, dan PPK 1", disp_row_text)
        tab.remove_item_row()
        self.assertEqual(tab.nomor_surat_tugas_edit.text(), "ST/12")
        self.assertTrue(tab.digitalisasi_check.isChecked())
        payload = tab._collect_payload()["common"]
        self.assertEqual(payload["rak"], "A1")
        self.assertEqual(payload["box"], "B2")
        self.assertEqual(payload["folder"], "F3")
        self.assertEqual(payload["keterangan"], "Perlu verifikasi")
        self.assertEqual(payload["bentuk_surat"], "Pdf & Fisik")

        tab.add_item_row({"uraian": "Item tambahan"})
        tab.remove_item_row()
        self.assertEqual(tab.item_selector.count(), 1)

    def test_sekre_review_uses_kk_dib_tabs_and_spreadsheet_order(self) -> None:
        from ui.pages.sekre.review_tab import SekreReviewTab

        tab = SekreReviewTab()
        self.addCleanup(tab.deleteLater)
        tab.load_bundle(dict(self.BUNDLE_1898))

        self.assertEqual(
            [tab.form_tabs.tabText(index) for index in range(tab.form_tabs.count())],
            ["KK", "DIB"],
        )
        self.assertEqual(tab.dib_index_edit.text(), tab.hal_edit.text())
        self.assertIn("1.", tab.item_selector.currentText())
        self.assertFalse(hasattr(tab, "items_table"))
        tab.dib_index_edit.setText("Perihal DIB")
        self.assertEqual(tab.hal_edit.text(), "Perihal DIB")
        tab.dib_tingkat_combo.setCurrentText("Copy")
        self.assertEqual(tab.tingkat_combo.currentText(), "Copy")
        tab.add_item_row({"uraian": "Item OCR kedua"})
        tab.item_uraian_edit.setPlainText("Item OCR kedua diperiksa")
        tab.item_selector.setCurrentIndex(0)
        tab.item_selector.setCurrentIndex(1)
        self.assertEqual(tab.item_uraian_edit.toPlainText(), "Item OCR kedua diperiksa")
        self.assertEqual(
            tab._collect_payload()["items"][1]["uraian"], "Item OCR kedua diperiksa"
        )

        dib_host = tab.form_tabs.widget(1).widget()
        dib_layout = dib_host.layout()
        self.assertIs(
            dib_layout.itemAt(1).widget(),
            tab.item_uraian_edit.parentWidget().parentWidget(),
        )
        self.assertIs(
            dib_layout.itemAt(2).widget(),
            tab.unit_edit.parentWidget().parentWidget(),
        )

    # ------------------------------------------------------------------
    def test_sekre_data_tab_exports_kk_and_dib_tsv_with_separator(self) -> None:
        from core.sekre_models import SekreBundle, SekreItem
        from ui.pages.sekre.data_tab import SekreDataTab

        factory, root = _make_temp_db(self)
        eng = factory.kw["bind"]
        settings = {
            "sekre_no_berkas_terakhir": "0",
            "sekre_uraian_disposisi_nomor": "nomor_surat",
            "sekre_default_unit": "Tata Usaha",
            "sekre_default_lokasi": "Drive Kesekretariatan",
        }
        patches = [
            patch("modules.sekre.service.SessionLocal", factory),
            patch("modules.sekre.service.init_db", lambda: None),
            patch("modules.sekre.service.load_settings", lambda: dict(settings)),
            patch(
                "modules.sekre.service.save_settings",
                lambda s: settings.update(s) or True,
            ),
            patch("core.db.engine", eng),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        SekreBundle.__table__.create(bind=eng, checkfirst=True)
        SekreItem.__table__.create(bind=eng, checkfirst=True)

        from modules.sekre.service import service as sekre_service

        res = sekre_service.save_bundle(
            {
                "common": dict(SAMPLES[0]["common"]),
                "items": [dict(i) for i in SAMPLES[0]["items"]],
            }
        )
        self.assertTrue(res["ok"])

        tab = SekreDataTab()
        self.addCleanup(tab.deleteLater)
        tab.refresh()
        self.assertEqual(tab.row_count(), 1)
        self.assertEqual(tab.table().item(0, 1).text(), "2026")
        self.assertEqual(tab.table().item(0, 7).text(), "Belum terkirim (lokal)")

        tab.select_row(0)
        bundle = tab.selected_bundle()
        self.assertEqual(str(bundle.get("agenda_number")), "1898")

        kk_comma = tab.copy_tsv("kk", ",")
        dib_comma = tab.copy_tsv("dib", ",")
        kk_semi = tab.copy_tsv("kk", ";")
        dib_semi = tab.copy_tsv("dib", ";")

        self.assertIn("INDEX(E:E,ROW())", kk_comma)
        self.assertIn("INDEX(E:E;ROW())", kk_semi)
        self.assertIn("VLOOKUP(INDEX(C:C,ROW()),", dib_comma)
        self.assertIn("VLOOKUP(INDEX(C:C;ROW());", dib_semi)
        self.assertNotIn('"', kk_comma)
        self.assertNotIn('"', kk_semi)
        self.assertNotIn('"', dib_comma)
        self.assertNotIn('"', dib_semi)
        self.assertEqual(QGuiApplication.clipboard().text(), dib_semi)

        tab.sep_combo.setCurrentText(",")
        self.assertIn("VLOOKUP(INDEX(C:C,ROW()),", tab.copy_tsv("dib"))

        # Tanpa pilihan baris, tombol tidak melempar exception
        tab._selected_id = None
        tab.table().clearSelection()
        tab.table().setCurrentCell(-1, -1)
        self.assertEqual(tab.copy_tsv("kk"), "")
        self.assertIn("Pilih satu baris", tab.status_label.text())

        # Tombol field manual membuka dialog pengisian opsional lalu menyimpan.
        tab.select_row(0)
        bundle = sekre_service.get_bundle(tab._selected_id)
        self.assertEqual(bundle["format_year"], 2026)
        with (
            patch("ui.pages.sekre.data_tab.ManualFieldsDialog") as dialog_cls,
            patch.object(SekreDataTab, "refresh"),
        ):
            fake = MagicMock()
            fake.exec.return_value = True
            fake.year_fields.return_value = {"tamu": "Budi", "waktu": "10.00"}
            dialog_cls.return_value = fake
            tab._kk_view._emit_edit_manual()
        dialog_cls.assert_called_once()
        saved = sekre_service.get_bundle(bundle["id"])
        self.assertEqual(saved["year_fields"]["tamu"], "Budi")
        self.assertEqual(saved["year_fields"]["waktu"], "10.00")
        self.assertIn("Field manual disimpan", tab.status_label.text())

    def test_sekre_save_updates_existing_bundle_and_sheets_client(self) -> None:
        from modules.sekre import sheets_client
        from modules.sekre.formulas import (
            build_dib_formulas,
            build_kk_classification_formula,
        )
        from core.sekre_models import SekreBundle, SekreItem
        from ui.pages.sekre.review_tab import SekreReviewTab

        factory, _root = _make_temp_db(self)
        eng = factory.kw["bind"]
        settings = {"sekre_no_berkas_terakhir": "0", "sekre_tsv_separator": ";"}
        patches = [
            patch("modules.sekre.service.SessionLocal", factory),
            patch("modules.sekre.service.init_db", lambda: None),
            patch("modules.sekre.service.load_settings", lambda: dict(settings)),
            patch(
                "modules.sekre.service.save_settings",
                lambda s: settings.update(s) or True,
            ),
            patch("core.db.engine", eng),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        SekreBundle.__table__.create(bind=eng, checkfirst=True)
        SekreItem.__table__.create(bind=eng, checkfirst=True)

        tab = SekreReviewTab()
        self.addCleanup(tab.deleteLater)
        tab.load_bundle(dict(self.BUNDLE_1898))
        first = tab.save()
        self.assertIsNotNone(first)
        self.assertFalse(first["updated"])
        # Klik save lagi memperbarui bundle yang sama, tidak menduplikasi.
        tab.hal_edit.setText("Perihal Diperbarui")
        second = tab.save()
        self.assertIsNotNone(second)
        self.assertTrue(second["updated"])
        self.assertEqual(first["bundle_id"], second["bundle_id"])
        from modules.sekre.service import service as sekre_service

        bundles = sekre_service.list_bundles()
        self.assertEqual(len(bundles), 1)
        self.assertEqual(bundles[0]["hal"], "Perihal Diperbarui")

        # Explicit row masih didukung jika pemanggil meminta nomor baris tetap.
        self.assertIn("E5", build_kk_classification_formula(row=5, separator=";"))
        self.assertIn("VLOOKUP($C5;", build_dib_formulas(row=5, separator=";")["D"])

        # Template Apps Script tersedia & payload API valid.
        tpl = sheets_client.get_template_text()
        self.assertIn("function doPost(e)", tpl)
        self.assertIn("LockService.getScriptLock()", tpl)
        api_payload = sheets_client.bundle_to_api_payload(self.BUNDLE_1898)
        self.assertEqual(api_payload["common"]["agenda_number"], 1898)
        self.assertEqual(len(api_payload["items"]), 1)

        # Mock HTTP POST untuk sync_bundle_to_sheets menyimpan status sent & kk_row.
        with patch("modules.sekre.sheets_client.send_bundle") as mock_send:
            mock_send.return_value = {"ok": True, "kkRow": 42, "dibRows": [101]}
            sync_res = sekre_service.sync_bundle_to_sheets(first["bundle_id"])
            self.assertTrue(sync_res["ok"])
            self.assertEqual(sync_res["kkRow"], 42)
        updated = sekre_service.get_bundle(first["bundle_id"])
        self.assertEqual(updated["sync_status"], "sent")
        self.assertEqual(updated["kk_row"], 42)
        self.assertEqual(updated["dib_rows"], "101")

        # Hapus bundle berjalan bersih.
        self.assertTrue(sekre_service.delete_bundle(first["bundle_id"]))
        self.assertEqual(sekre_service.list_bundles(), [])

    def test_sekre_settings_tab_menyimpan_baris_contoh_dropdown(self) -> None:
        from ui.pages.sekre.settings_tab import SekreSettingsTab

        settings = {
            "sekre_uraian_disposisi_nomor": "nomor_surat",
            "sekre_sheet_kk_example_row": 4,
            "sekre_sheet_dib_example_row": 20,
        }
        saved: Dict[str, Any] = {}
        skill = {"name": "skill", "description": "uji", "content": "prompt"}
        self._start_service_patches(
            (
                patch(
                    "ui.pages.sekre.settings_tab.load_settings",
                    return_value=settings,
                ),
                patch(
                    "ui.pages.sekre.settings_tab.save_settings",
                    side_effect=lambda s: saved.update(s) or True,
                ),
                patch("ui.pages.sekre.settings_tab.read_skill", return_value=skill),
            )
        )
        tab = SekreSettingsTab()
        self.addCleanup(tab.deleteLater)
        self.assertEqual(tab.sheet_kk_example_spin.value(), 4)
        self.assertEqual(tab.sheet_dib_example_spin.value(), 20)
        tab.sheet_kk_example_spin.setValue(5)
        tab.sheet_dib_example_spin.setValue(22)
        tab.save_defaults()
        self.assertEqual(saved.get("sekre_sheet_kk_example_row"), 5)
        self.assertEqual(saved.get("sekre_sheet_dib_example_row"), 22)
        # Bawaan saat pengaturan lama belum punya kunci: baris 2 dan 17.
        settings.clear()
        settings["sekre_uraian_disposisi_nomor"] = "nomor_surat"
        tab.refresh()
        self.assertEqual(tab.sheet_kk_example_spin.value(), 2)
        self.assertEqual(tab.sheet_dib_example_spin.value(), 17)

    def test_sekre_settings_tab_shows_and_saves_skill_prompt(self) -> None:
        from ui.pages.sekre.settings_tab import SekreSettingsTab

        self._start_service_patches()
        content = "---\ndescription: skill uji\n---\nPrompt bawaan Sekre."
        skill = {"name": "skill", "description": "skill uji", "content": content}
        with (
            patch("ui.pages.sekre.settings_tab.read_skill", return_value=skill),
            patch(
                "ui.pages.sekre.settings_tab.write_skill",
                return_value={"size": len(content), **skill},
            ) as mock_write,
            patch("ui.pages.sekre.settings_tab.reset_skill", return_value=skill),
        ):
            tab = SekreSettingsTab()
            self.addCleanup(tab.deleteLater)
            self.assertEqual(tab.skill_edit.toPlainText(), content)
            # Kartu skill harus menjadi bagian paling depan (item pertama).
            host = tab.skill_card.parentWidget()
            self.assertIsNotNone(host)
            first_item = host.layout().itemAt(0).widget()
            self.assertIs(first_item, tab.skill_card)
            self.assertTrue(tab.skill_edit.toPlainText())
            tab.skill_edit.setPlainText("Prompt baru Sekre")
            tab.save_skill()
            mock_write.assert_called_once_with("Prompt baru Sekre")
            self.assertIn("Skill tersimpan", tab.status_label.text())

    def test_pdf_viewer_direct_controls(self) -> None:
        import pymupdf
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QWheelEvent

        from ui.widgets.pdf_viewer import PdfViewerWidget

        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(str(root), ignore_errors=True))
        pdf = root / "controls.pdf"
        doc = pymupdf.open()
        try:
            doc.new_page(width=400, height=600)
            doc.new_page(width=400, height=600)
            doc.save(pdf)
        finally:
            doc.close()

        viewer = PdfViewerWidget()
        self.addCleanup(viewer.deleteLater)
        viewer.resize(500, 700)
        viewer.load_pdf(pdf)
        self.assertEqual(viewer.current_page(), 1)
        self.assertEqual(viewer.page_count(), 2)

        # Putar 90 derajat.
        viewer.rotate_cw()
        self.assertEqual(viewer.rotation(), 90)

        # Ctrl+Wheel zoom in langsung pada viewport.
        zoom_before = viewer.zoom_factor()
        wheel_zoom = QWheelEvent(
            QPointF(100, 100),
            QPointF(100, 100),
            QPointF(0, 0).toPoint(),
            QPointF(0, 120).toPoint(),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.ControlModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        viewer.eventFilter(viewer._scroll.viewport(), wheel_zoom)
        self.assertGreater(viewer.zoom_factor(), zoom_before)

        # Double-click toggle kembali ke fit width.
        viewer._toggle_quick_zoom(QPointF(100, 100))
        self.assertTrue(viewer._fit_mode)
        self.assertEqual(viewer._fit_kind, "width")


if __name__ == "__main__":
    unittest.main()
