"""Uji penerimaan modul Sekre (sampel 1898/1900/1901) secara terisolasi."""

from __future__ import annotations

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
            "kode_klasifikasi": "KP.04.02",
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
            patch("modules.sekre.service.save_settings", lambda s: settings.update(s) or True),
        ]
        # ensure_tables uses core.db.engine to create tables; patch it to temp engine
        from sqlalchemy import create_engine as _ce
        eng = factory.kw["bind"]
        patches.append(patch("core.db.engine", eng))

        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        # create tables on temp engine
        from modules.sekre.models import SekreBundle, SekreItem
        SekreBundle.__table__.create(bind=eng, checkfirst=True)
        SekreItem.__table__.create(bind=eng, checkfirst=True)

        for sample in SAMPLES:
            export = service.build_export({"common": sample["common"], "items": sample["items"]}, separator="semicolon")
            kk = export["kk_tsv"]
            dib = export["dib_tsv"]
            bundle = export["bundle"]

            # agenda/nomor surat
            self.assertIn(str(sample["common"]["agenda_number"]), kk.split("\t")[1])  # kolom B
            self.assertIn(sample["common"]["kode_klasifikasi"], dib)

            # nomor surat normalized (sample 1900 has spaces)
            if sample["name"] == "1900":
                self.assertEqual(bundle["nomor_surat"], "1233/TU.02.01/II.3.1/XII/2026")
                self.assertIn("1233/TU.02.01/II.3.1/XII/2026", kk)

            # KK formula kolom J ada
            self.assertIn("=IF(E2", kk)
            # DIB formulas ada
            self.assertIn("=IF(B2", dib)
            self.assertIn("VLOOKUP($C2", dib)
            self.assertIn("VLOOKUP($B2", dib)

            res = service.save_bundle({"common": sample["common"], "items": sample["items"]})
            self.assertTrue(res["ok"])
            self.assertEqual(res["agenda_number"], int(sample["common"]["agenda_number"]))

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
            patch("modules.sekre.service.save_settings", lambda s: settings.update(s) or True),
            patch("core.db.engine", eng),
        ]
        for p in patches:
            p.start(); self.addCleanup(p.stop)
        from modules.sekre.models import SekreBundle, SekreItem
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
            page.draw_rect(pymupdf.Rect(x, y, x + size, y + size), color=(0, 0, 0), width=0.8)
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
            pdf = self._make_checkbox_pdf(Path(td), "sifat-penting.pdf", {"Penting"}, {"Kasubag TU", "PPK 1"})
            out = detect_disposition_checkboxes(pdf)
            self.assertEqual(out["sifat"], "Penting")
            self.assertFalse(out["sifat_ambiguous"])
            self.assertEqual(out["penerima"], ["Kasubag TU", "PPK 1"])
            self.assertFalse(out["penerima_ambiguous"])
            self.assertFalse(out["is_scan"])

    def test_detect_disposition_checkboxes_ambiguous_sifat(self) -> None:
        from modules.sekre.checkboxes import detect_disposition_checkboxes

        with tempfile.TemporaryDirectory() as td:
            pdf = self._make_checkbox_pdf(Path(td), "dua-sifat.pdf", {"Biasa", "Segera"}, set())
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

            eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False}, future=True)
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
                cols = {row[1] for row in conn.execute(text("PRAGMA table_info(sekre_bundles)"))}
            self.assertIn("penerima", cols)
            with eng.connect() as conn:
                rows = conn.execute(text("SELECT agenda_number, sifat, penerima FROM sekre_bundles")).fetchall()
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
            patch("modules.sekre.service.save_settings", lambda s: settings.update(s) or True),
            patch("core.db.engine", eng),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        from modules.sekre.models import SekreBundle, SekreItem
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

        # Tanpa checkbox: uraian disposisi tetap terbentuk, sifat kembali bawaan
        bundle_plain = sekre_service.map_extraction_to_bundle(extraction, settings={}, source_name="1898.pdf")
        uraian_plain = " | ".join(str(item["uraian"]) for item in bundle_plain["items"])
        self.assertIn("Disposisi dari Direktur Umum LPP TVRI", uraian_plain)
        self.assertNotIn("Kepada", uraian_plain)
        self.assertEqual(bundle_plain["sifat"], "Biasa")
        self.assertEqual(bundle_plain["penerima"], "")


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

        patches = [
            patch.object(
                sekre_service,
                "get_next_numbers",
                return_value={"next_agenda": 1, "next_no_berkas": 1, "last_no_berkas": 0},
            ),
            patch.object(sekre_service, "list_bundles", return_value=[]),
            patch("ui.pages.sekre.settings_tab.load_settings", return_value={"sekre_uraian_disposisi_nomor": "nomor_surat"}),
            patch("ui.pages.sekre.settings_tab.save_settings", lambda s: s),
        ] + list(extra)
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        return sekre_service

    # ------------------------------------------------------------------
    def test_sekre_page_has_four_tabs_and_runs_process_pdf_async(self) -> None:
        import pymupdf

        from ui.pages.sekre_page import SekrePage
        from ui.widgets.module_shell import ModuleWorkspaceShell

        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(str(root), ignore_errors=True))
        pdf = root / "sekre-test.pdf"
        doc = pymupdf.open()
        try:
            for _ in range(2):
                doc.new_page()
            doc.save(pdf)
        finally:
            doc.close()

        process_result = {
            "ok": True,
            "ocr_meta": {"total_pages": 2, "scan_pages": 1},
            "result": {"review_flags": ["nomor agenda samar"]},
            "bundle": dict(self.BUNDLE_1898),
        }
        from modules.sekre.service import service as sekre_service
        process_patch = patch.object(sekre_service, "process_pdf", return_value=process_result)
        self._start_service_patches((process_patch,))
        captured: dict = {}

        def fake_submit(fn, **kwargs):
            captured["fn"] = fn
            captured["kwargs"] = kwargs
            return MagicMock()

        patcher = patch("ui.pages.sekre.tasks_tab.submit_task", fake_submit)
        patcher.start()
        self.addCleanup(patcher.stop)

        page = SekrePage()
        self.addCleanup(page.deleteLater)
        self.assertIsInstance(page, ModuleWorkspaceShell)
        self.assertEqual(page.tab_keys(), ["tasks", "review", "data", "settings"])
        self.assertEqual(page.current_tab_key(), "tasks")

        page.tasks_tab.source_edit.setText(str(pdf))
        page.tasks_tab.process()
        self.assertTrue(page.tasks_tab.is_busy())
        self.assertIn("fn", captured)

        result = captured["fn"]()
        self.assertEqual(result["ocr_meta"]["total_pages"], 2)
        captured["kwargs"]["on_success"](result)
        captured["kwargs"]["on_finished"]()
        self.assertFalse(page.tasks_tab.is_busy())
        self.assertEqual(page.current_tab_key(), "review")
        self.assertEqual(page.review_tab.agenda_edit.text(), "1898")
        self.assertEqual(page.review_tab.viewer.page_count(), 2)
        self.assertIn("nomor agenda samar", page.review_tab.flags_text())
        self.assertEqual(page.tasks_tab.session_count(), 1)
        self.assertIn("Agenda 1898", page.tasks_tab.session_list.item(0).text())

        page.tasks_tab.process()
        self.assertTrue(page.tasks_tab.is_busy())
        captured["fn"]()
        captured["kwargs"]["on_error"]("gagal OCR")
        captured["kwargs"]["on_finished"]()
        self.assertFalse(page.tasks_tab.is_busy())
        self.assertIn("gagal OCR", page.tasks_tab.status_text())

    # ------------------------------------------------------------------
    def test_sekre_data_tab_exports_kk_and_dib_tsv_with_separator(self) -> None:
        from modules.sekre.models import SekreBundle, SekreItem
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
            patch("modules.sekre.service.save_settings", lambda s: settings.update(s) or True),
            patch("core.db.engine", eng),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        SekreBundle.__table__.create(bind=eng, checkfirst=True)
        SekreItem.__table__.create(bind=eng, checkfirst=True)

        from modules.sekre.service import service as sekre_service

        res = sekre_service.save_bundle(
            {"common": dict(SAMPLES[0]["common"]), "items": [dict(i) for i in SAMPLES[0]["items"]]}
        )
        self.assertTrue(res["ok"])

        tab = SekreDataTab()
        self.addCleanup(tab.deleteLater)
        tab.refresh()
        self.assertEqual(tab.row_count(), 1)
        self.assertEqual(tab.table().item(0, 5).text(), "Belum terkirim (lokal)")

        tab.select_row(0)
        bundle = tab.selected_bundle()
        self.assertEqual(str(bundle.get("agenda_number")), "1898")

        kk_comma = tab.copy_tsv("kk", ",")
        dib_comma = tab.copy_tsv("dib", ",")
        kk_semi = tab.copy_tsv("kk", ";")
        dib_semi = tab.copy_tsv("dib", ";")

        self.assertIn('","', kk_comma)
        self.assertIn("","", kk_comma)
        self.assertIn("\";\"", kk_semi)
        self.assertIn("VLOOKUP($C2,", dib_comma)
        self.assertIn("VLOOKUP($C2;", dib_semi)
        self.assertEqual(QGuiApplication.clipboard().text(), dib_semi)

        tab.sep_combo.setCurrentText(",")
        self.assertIn("VLOOKUP($C2,", tab.copy_tsv("dib"))


if __name__ == "__main__":
    unittest.main()
