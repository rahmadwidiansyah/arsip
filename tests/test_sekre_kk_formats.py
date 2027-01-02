"""Uji format KK data-driven 2026/2027: urutan kolom, resolusi tahun, validasi header."""

from __future__ import annotations

import os
import unittest
from typing import Any, Dict, List
from unittest.mock import patch

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

from modules.sekre.kk_formats import (
    KK_2026_FORMAT,
    KK_2027_FORMAT,
    KK_YEAR_HEADERS,
    LATEST_KK_YEAR,
    get_kk_format,
    resolve_format_year,
    tujuan_from_penerima,
    tujuan_suggestions,
)
from modules.sekre.service import SekreService
from modules.sekre.sheets_writer import (
    KK_HEADER_SIGNATURE,
    SheetsWriteError,
    _validate_kk_header,
)

EXPECTED_2027_HEADERS = (
    "Tanggal",
    "Nomor Agenda",
    "Tanggal Surat",
    "Asal Surat",
    "Nomor Surat",
    "Hal",
    "Lampiran",
    "Jenis Surat",
    "Sifat",
    "Klasifikasi Surat",
    "Tingkat Perkembangan",
    "Kategori",
    "Tanggal Disposisi",
    "Tujuan",
    "Nomor Surat Tugas",
    "Digitalisai",
    "Link Arsip",
    "Tamu",
    "Tanggal Pelaksanaan",
    "Waktu",
    "Tempat",
    "Status",
    "Metode",
    "Bentuk Surat",
)

EXPECTED_2026_HEADERS = (
    "Tanggal",
    "Nomor Agenda",
    "Tanggal Surat",
    "Asal Surat",
    "Nomor Surat",
    "Hal",
    "Lampiran",
    "Jenis Surat",
    "Sifat",
    "Klasifikasi Surat",
    "Tingkat Perkembangan",
    "Kategori",
    "Tanggal Disposisi",
    "Nomor Surat Tugas",
    "Digitalisai",
    "Link Digitalisai",
    "Arsip",
    "Link Arsip",
    "Tamu",
    "Tanggal Pelaksanaan",
    "Waktu",
    "Tempat",
    "Bentuk Surat",
)


def _common(**overrides: Any) -> Dict[str, Any]:
    common: Dict[str, Any] = {
        "agenda_number": 7,
        "no_berkas": 3,
        "tanggal_agenda": "2026-03-01",
        "tanggal_surat": "2026-02-27",
        "asal_surat": "Kepala Sub Bagian Tata Usaha",
        "nomor_surat": "12/TU.02.01/II/2026",
        "hal": "Undangan rapat",
        "lampiran": "-",
        "jenis_surat": "Surat",
        "sifat": "Biasa",
        "kategori": "Intern",
        "tingkat_perkembangan": "Asli",
        "link_url": "https://drive.example/dokumen",
        "bentuk_surat": "Pdf",
        "year_fields": {},
    }
    common.update(overrides)
    return common


class KKFormatSpecTests(unittest.TestCase):
    def test_header_order_matches_workbook_templates(self) -> None:
        self.assertEqual(KK_YEAR_HEADERS[2026], EXPECTED_2026_HEADERS)
        self.assertEqual(KK_YEAR_HEADERS[2027], EXPECTED_2027_HEADERS)
        self.assertEqual(len(KK_2026_FORMAT.columns), 23)
        self.assertEqual(len(KK_2027_FORMAT.columns), 24)

    def test_agenda_2026_memakai_23_kolom(self) -> None:
        row = SekreService().build_kk_row(
            {
                "tanggal_agenda": "2026-05-04",
                "tanggal_surat": "2026-05-02",
                "format_year": 2026,
            }
        )
        self.assertEqual(len(row) - 3, 23)  # minus J_formula/link_url/format_year
        self.assertEqual(row["format_year"], 2026)
        self.assertEqual(row["H"], "Disposisi")
        self.assertEqual(row["N"], "")
        self.assertFalse(row["O"])
        self.assertFalse(row["Q"])
        self.assertEqual(row["W"], "Pdf")

    def test_agenda_2027_memakai_24_kolom_urutan_benar(self) -> None:
        service = SekreService()
        bundle = {
            "tanggal_agenda": "2027-05-04",
            "tanggal_surat": "2027-05-02",
            "agenda_number": 3,
            "hal": "Rapat koordinasi",
            "year_fields": {
                "tujuan": "KPP Umum",
                "status": "Hadir",
                "metode": "Luring",
                "tamu": "Budi",
                "tanggal_pelaksanaan": "2027-05-06",
                "waktu": "09.00",
                "tempat": "Aula",
            },
        }
        row = service.build_kk_row(bundle)
        self.assertEqual(row["format_year"], 2027)
        self.assertEqual(len(row) - 3, 24)
        order = [
            (get_kk_format(2027).column_letters[i], column.header)
            for i, column in enumerate(get_kk_format(2027).columns)
        ]
        self.assertEqual(order[13], ("N", "Tujuan"))
        self.assertEqual(order[14], ("O", "Nomor Surat Tugas"))
        self.assertEqual(order[16], ("Q", "Link Arsip"))
        self.assertEqual(order[21], ("V", "Status"))
        self.assertEqual(order[22], ("W", "Metode"))
        self.assertEqual(order[23], ("X", "Bentuk Surat"))
        self.assertEqual(row["N"], "KPP Umum")
        self.assertEqual(row["Q"], "")
        self.assertEqual(row["R"], "Budi")
        self.assertEqual(row["V"], "Hadir")
        self.assertEqual(row["W"], "Luring")

    def test_tanggal_surat_2026_dengan_agenda_2027_memakai_format_2027(self) -> None:
        service = SekreService()
        resolution = resolve_format_year(
            agenda_date="2027-01-05", tanggal_surat="2026-12-30"
        )
        self.assertEqual(resolution.year, 2027)
        bundle = service.normalize_bundle(
            {
                "common": {
                    "tanggal_agenda": "2027-01-05",
                    "tanggal_surat": "2026-12-30",
                    "link_url": "https://drive.example/x",
                },
                "items": [{"uraian": "Rapat"}],
            }
        )
        self.assertEqual(bundle["format_year"], 2027)
        self.assertEqual(len(service.build_kk_tsv(bundle).split("\t")), 24)

    def test_field_manual_kosong_tetap_mengisi_kolom_pada_posisi_benar(self) -> None:
        from modules.sekre.sheets_writer import build_kk_row as writer_row

        row = writer_row(_common(format_year=2027), 4)
        self.assertEqual(len(row), 24)
        # Kolom Tujuan (N/13), Status (V/21), Metode (W/22) kosong, bukan bergeser.
        self.assertEqual(row[13], "")
        self.assertEqual(row[21], "")
        self.assertEqual(row[22], "")
        self.assertEqual(row[17], "")  # Tamu
        self.assertEqual(row[18], "")  # Tanggal pelaksanaan
        self.assertEqual(row[23], "Pdf")  # Bentuk Surat tetap di X

    def test_tahun_di_atas_format_terbaru_memakai_format_terbaru_dengan_peringatan(
        self,
    ) -> None:
        resolution = resolve_format_year(agenda_date="2030-02-02")
        self.assertEqual(resolution.year, LATEST_KK_YEAR)
        self.assertIn("2030", resolution.warning)
        self.assertEqual(resolution.agenda_year, 2030)

    def test_jenis_surat_2027_membuang_disposisi(self) -> None:
        service = SekreService()
        bundle = service.normalize_bundle(
            {
                "common": {
                    "tanggal_agenda": "2027-01-05",
                    "jenis_surat": "Disposisi",
                },
                "items": [{"uraian": "x"}],
            }
        )
        self.assertEqual(bundle["format_year"], 2027)
        self.assertEqual(bundle["jenis_surat"], "")

    def test_tujuan_saran_dari_penerima_tanpa_memilih_otomatis(self) -> None:
        self.assertEqual(tujuan_from_penerima("Ketua Tim PP Keuangan"), "KPP Keuangan")
        self.assertEqual(
            tujuan_from_penerima("Kepala Sub Bagian Tata Usaha"), "Kasubag TU"
        )
        self.assertEqual(tujuan_from_penerima("Nama Tak Dikenal"), "")
        self.assertEqual(
            tujuan_suggestions(
                ["Katim PP Umum", "PPK 2", "Ketua Tim PP Umum", "Entah"]
            ),
            ["KPP Umum", "PPK 2"],
        )
        # Saran tidak mengubah nilai Tujuan yang sudah diisi.
        from modules.sekre.kk_formats import build_kk_values

        values = build_kk_values(
            {"tanggal_agenda": "2027-01-05", "penerima": "Katim PP Umum"}, 2027
        )
        self.assertEqual(values["tujuan"], "")


class KKHeaderValidationTests(unittest.TestCase):
    @staticmethod
    def _row(headers: List[str]) -> List[List[Any]]:
        return [list(headers)]

    def test_header_2026_ditolak_untuk_data_2027(self) -> None:
        values = self._row(list(EXPECTED_2026_HEADERS))
        with self.assertRaises(SheetsWriteError) as ctx:
            _validate_kk_header(values, 2027, 1)
        self.assertIn("2027", str(ctx.exception))

    def test_header_2027_ditolak_untuk_data_2026(self) -> None:
        values = self._row(list(EXPECTED_2027_HEADERS))
        with self.assertRaises(SheetsWriteError) as ctx:
            _validate_kk_header(values, 2026, 1)
        self.assertIn("2026", str(ctx.exception))

    def test_header_cocok_dengan_format_tahunnya_diterima(self) -> None:
        _validate_kk_header(self._row(list(EXPECTED_2026_HEADERS)), 2026, 1)
        _validate_kk_header(self._row(list(EXPECTED_2027_HEADERS)), 2027, 1)

    def test_typo_digitalisai_dianggap_sama(self) -> None:
        headers = [
            "Digitalisasi" if value == "Digitalisai" else value
            for value in EXPECTED_2027_HEADERS
        ]
        _validate_kk_header(self._row(headers), 2027, 1)

    def test_sheet_tanpa_header_kk_dilewati(self) -> None:
        _validate_kk_header([["No"]], 2027, 1)
        self.assertIn("tanggal", KK_HEADER_SIGNATURE)


class KKAgendaNumberingTests(unittest.TestCase):
    def test_nomor_agenda_unik_per_tahun(self) -> None:
        from tests.test_phase4_sekre import _make_temp_db
        from core.db import Base

        factory, _root = _make_temp_db(self)
        service = SekreService()
        settings: Dict[str, Any] = {"sekre_no_berkas_terakhir": "0"}
        patches = [
            patch("modules.sekre.service.SessionLocal", factory),
            patch("modules.sekre.service.init_db", lambda: None),
            patch("modules.sekre.service.load_settings", lambda: dict(settings)),
            patch(
                "modules.sekre.service.save_settings",
                lambda value: settings.update(value) or True,
            ),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        Base.metadata.create_all(factory.kw["bind"])

        first = service.save_bundle(
            {
                "common": {
                    "tanggal_agenda": "2026-12-30",
                    "tanggal_surat": "2026-12-30",
                    "asal_surat": "Sekretariat",
                    "nomor_surat": "N/2026",
                    "hal": "Agenda 2026",
                    "jenis_surat": "Surat",
                    "sifat": "Biasa",
                    "kategori": "Intern",
                    "kode_klasifikasi": "KP.1",
                },
                "items": [{"uraian": "A"}],
            }
        )
        self.assertEqual(first["agenda_number"], 1)
        self.assertEqual(first["format_year"], 2026)

        second = service.save_bundle(
            {
                "common": {
                    "tanggal_agenda": "2027-01-02",
                    "tanggal_surat": "2027-01-02",
                    "asal_surat": "Sekretariat",
                    "nomor_surat": "N/2027",
                    "hal": "Agenda 2027",
                    "jenis_surat": "Surat",
                    "sifat": "Biasa",
                    "kategori": "Intern",
                    "kode_klasifikasi": "KP.1",
                },
                "items": [{"uraian": "B"}],
            }
        )
        self.assertEqual(second["agenda_number"], 1)
        self.assertEqual(second["format_year"], 2027)

        third = service.save_bundle(
            {
                "common": {
                    "tanggal_agenda": "2027-02-01",
                    "tanggal_surat": "2027-02-01",
                    "asal_surat": "Sekretariat",
                    "nomor_surat": "N/2027b",
                    "hal": "Agenda 2027b",
                    "jenis_surat": "Surat",
                    "sifat": "Biasa",
                    "kategori": "Intern",
                    "kode_klasifikasi": "KP.1",
                },
                "items": [{"uraian": "C"}],
            }
        )
        self.assertEqual(third["agenda_number"], 2)

    def test_nomor_agenda_dobel_pada_tahun_sama_ditolak(self) -> None:
        from tests.test_phase4_sekre import _make_temp_db
        from core.db import Base
        from modules.sekre.service import SekreServiceError

        factory, _root = _make_temp_db(self)
        service = SekreService()
        settings: Dict[str, Any] = {"sekre_no_berkas_terakhir": "0"}
        patches = [
            patch("modules.sekre.service.SessionLocal", factory),
            patch("modules.sekre.service.init_db", lambda: None),
            patch("modules.sekre.service.load_settings", lambda: dict(settings)),
            patch(
                "modules.sekre.service.save_settings",
                lambda value: settings.update(value) or True,
            ),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        Base.metadata.create_all(factory.kw["bind"])

        service.save_bundle(
            {
                "common": {
                    "agenda_number": 9,
                    "tanggal_agenda": "2027-03-01",
                    "tanggal_surat": "2027-03-01",
                    "asal_surat": "Sekretariat",
                    "nomor_surat": "N/9",
                    "hal": "Agenda 9",
                    "jenis_surat": "Surat",
                    "sifat": "Biasa",
                    "kategori": "Intern",
                    "kode_klasifikasi": "KP.1",
                },
                "items": [{"uraian": "A"}],
            }
        )
        with self.assertRaises(SekreServiceError):
            service.save_bundle(
                {
                    "common": {
                        "agenda_number": 9,
                        "tanggal_agenda": "2027-04-01",
                        "tanggal_surat": "2027-04-01",
                        "asal_surat": "Sekretariat",
                        "nomor_surat": "N/9b",
                        "hal": "Agenda 9b",
                        "jenis_surat": "Surat",
                        "sifat": "Biasa",
                        "kategori": "Intern",
                        "kode_klasifikasi": "KP.1",
                    },
                    "items": [{"uraian": "B"}],
                }
            )


if __name__ == "__main__":
    unittest.main()
