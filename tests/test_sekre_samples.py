"""Uji penerimaan modul Sekre terhadap sampel asli di referensi/ (1898/1900/1901).

Dijalankan skip bila folder referensi/ tidak tersedia (mis. CI tanpa sampel),
sehingga suite tetap hijau. Deteksi checkbox vektor memakai geometry form
asli; mapping deterministik memakai DB sementara terisolasi dari runtime.
"""

from __future__ import annotations

import glob
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from core.db import Base
from modules.sekre.service import service as sekre_service

REFERENSI_DIR = Path(__file__).resolve().parent.parent / "referensi"


def _sample_path(prefix: str) -> Path:
    matches = sorted(glob.glob(str(REFERENSI_DIR / f"{prefix}*.pdf")))
    return Path(matches[0]) if matches else Path("")


REFERENSI_AVAILABLE = REFERENSI_DIR.is_dir() and all(
    _sample_path(p).exists() for p in ("1898", "1900", "1901")
)


def _patched_sekre_service(testcase: unittest.TestCase):
    """SekreService terisolasi: DB sementara, setting in-memory."""
    tmp = tempfile.TemporaryDirectory()
    testcase.addCleanup(tmp.cleanup)
    eng = create_engine(
        f"sqlite:///{Path(tmp.name) / 'sekre.db'}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(eng, "connect")
    def _pragmas(dbapi_conn, _record):  # type: ignore[no-untyped-def]
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(eng)
    testcase.addCleanup(eng.dispose)
    factory = sessionmaker(bind=eng, autoflush=False, expire_on_commit=False)
    settings = {"sekre_no_berkas_terakhir": "0"}
    patches = [
        patch("modules.sekre.service.SessionLocal", factory),
        patch("modules.sekre.service.init_db", lambda: None),
        patch("modules.sekre.service.load_settings", lambda: dict(settings)),
        patch(
            "modules.sekre.service.save_settings", lambda s: settings.update(s) or True
        ),
        patch("core.db.engine", eng),
    ]
    for p in patches:
        p.start()
        testcase.addCleanup(p.stop)
    return sekre_service, settings


class SekreSample1898Tests(unittest.TestCase):
    @unittest.skipUnless(REFERENSI_AVAILABLE, "Folder referensi/ tidak tersedia")
    def test_sample_1898_checkboxes_and_page2_scan_detection(self) -> None:
        from modules.sekre.checkboxes import detect_disposition_checkboxes
        from core.engine.ocr_processor import extract_pdf_pages

        pdf = _sample_path("1898")
        out = detect_disposition_checkboxes(pdf)
        self.assertEqual(out["sifat"], "Biasa")
        self.assertFalse(out["sifat_ambiguous"])
        self.assertEqual(out["penerima"], ["Kasubag TU", "Katim PP Keuangan"])
        self.assertFalse(out["is_scan"])

        # Halaman 1 digital + halaman 2 scan; mesin OCR di-patch agar deterministik.
        with patch(
            "core.engine.ocr_processor._run_rapidocr_on_pixmap",
            return_value="Ditandatangani Kepala TVRI Stasiun Jawa Tengah",
        ):
            ocr = extract_pdf_pages(pdf)
        self.assertEqual(ocr["total_pages"], 2)
        self.assertEqual(ocr["scan_pages"], 1)
        self.assertEqual(ocr["pages_meta"][0]["mode"], "digital")
        self.assertEqual(ocr["pages_meta"][1]["mode"], "ocr_scan")


class SekreSample1901Tests(unittest.TestCase):
    @unittest.skipUnless(REFERENSI_AVAILABLE, "Folder referensi/ tidak tersedia")
    def test_sample_1901_checkboxes_pages_and_agenda_trap(self) -> None:
        from modules.sekre.checkboxes import detect_disposition_checkboxes

        pdf = _sample_path("1901")
        out = detect_disposition_checkboxes(pdf)
        self.assertEqual(out["sifat"], "Penting")
        self.assertFalse(out["sifat_ambiguous"])
        for label in ("Kasubag TU", "PPK 1", "PPK 2", "Katim PP Keuangan"):
            self.assertIn(label, out["penerima"])

        # Mapping deterministik: agenda wajib diambil dari Disposisi (1901),
        # angka "1899" di badan surat (nomor agenda disposisi yang ditindaklanjuti)
        # tidak boleh dipakai sebagai nomor.
        service, _ = _patched_sekre_service(self)
        extraction = {
            "no_berkas": "1901",
            "kode_klasifikasi": "KP.16.04",
            "items": [
                {
                    "jenis_dokumen": "DISPOSISI",
                    "nama_jenis_surat": "Disposisi",
                    "nomor_agenda": "1901",
                    "tanggal_iso": "2026-12-21",
                    "dari": "Kepala Sub Bagian Tata Usaha",
                    "perihal": "Tindak Lanjut Hasil Monitoring dan Evaluasi Kesesuaian Penugasan Jabatan Fungsional",
                    "uraian_informasi": "Disposisi 1901",
                },
                {
                    "jenis_dokumen": "NOTA_DINAS",
                    "nama_jenis_surat": "Nota Dinas",
                    "nomor_dokumen": "1237/KP.16.04/II.3.1/XII/2026",
                    "tanggal_iso": "2026-12-21",
                    "dari": "Direktur Umum LPP TVRI",
                    "perihal": "Tindak Lanjut Hasil Monitoring dan Evaluasi Kesesuaian Penugasan Jabatan Fungsional",
                    "uraian_informasi": "Menindaklanjuti disposisi Kepala TVRI Stasiun Jawa Tengah Nomor Agenda 1899 tanggal 21 Desember 2026 atas Nota Dinas Direktur Umum",
                },
            ],
        }
        bundle = service.map_extraction_to_bundle(
            extraction, source_name=pdf.name, checkboxes=out
        )
        self.assertEqual(bundle["agenda_number"], 1901)
        self.assertEqual(bundle["sifat"], "Penting")
        self.assertEqual(
            bundle["penerima"],
            "Kasubag TU, Katim PP Keuangan, PPK 1, dan PPK 2",
        )
        uraian_all = " | ".join(str(item["uraian"]) for item in bundle["items"])
        self.assertIn("1899", uraian_all)  # teks jebakan tetap di uraian
        self.assertNotIn("1899", f"{bundle['agenda_number']}{bundle['no_berkas']}")


class SekreSample1900Tests(unittest.TestCase):
    @unittest.skipUnless(REFERENSI_AVAILABLE, "Folder referensi/ tidak tersedia")
    def test_sample_1900_checkboxes_date_and_media_order_trap(self) -> None:
        from modules.sekre.checkboxes import detect_disposition_checkboxes

        pdf = _sample_path("1900")
        out = detect_disposition_checkboxes(pdf)
        self.assertEqual(out["sifat"], "Segera")
        self.assertFalse(out["sifat_ambiguous"])
        penerima = set(out["penerima"])
        self.assertEqual(
            penerima,
            {
                "Kasubag TU",
                "Katim PP Keuangan",
                "Katim PP Berita",
                "Katim PP Teknik",
                "PPK 1",
                "Katim PP PU",
                "PPK 2",
            },
        )

        service, _ = _patched_sekre_service(self)
        extraction = {
            "no_berkas": "1900",
            "kode_klasifikasi": "TU.02.01",
            "items": [
                {
                    "jenis_dokumen": "DISPOSISI",
                    "nama_jenis_surat": "Disposisi",
                    "nomor_agenda": "1900",
                    "tanggal_iso": "2026-12-18",
                    "dari": "Kepala TVRI Stasiun Jawa Tengah",
                    "perihal": "Permohonan Produksi dan Penyiaran Dialog Publik PNBP",
                    "uraian_informasi": "Disposisi 1900",
                },
                {
                    "jenis_dokumen": "NOTA_DINAS",
                    "nama_jenis_surat": "Nota Dinas",
                    "nomor_dokumen": "1233/TU.02.01/II.3.1/XII/2026",
                    "tanggal_iso": "2026-12-18",
                    "dari": "Kepala Sub Bagian Tata Usaha",
                    "perihal": "Permohonan Produksi dan Penyiaran Dialog Publik PNBP",
                    "uraian_informasi": "Permohonan produksi dialog publik",
                },
                {
                    "jenis_dokumen": "LAMPIRAN",
                    "nama_jenis_surat": "Lampiran",
                    "nomor_dokumen": "091/PU.01.01/MO/II.3/XII/2026",
                    "tanggal_iso": "2026-12-18",
                    "perihal": "Media Order",
                    "uraian_informasi": "1 (Satu) Media Order - PU.01.01",
                },
            ],
        }
        bundle = service.map_extraction_to_bundle(
            extraction, source_name=pdf.name, checkboxes=out
        )
        # Tanggal agenda dari Disposisi (18 Des), bukan 21 Des di blok tanda tangan.
        self.assertEqual(bundle["tanggal_agenda"], "2026-12-18")
        self.assertEqual(bundle["agenda_number"], 1900)
        # Media Order (PU.01.01) tetap item lampiran; kode klasifikasi induk tak tertimpa.
        self.assertEqual(bundle["kode_klasifikasi"], "TU.02.01")
        uraian_all = " | ".join(str(item["uraian"]) for item in bundle["items"])
        self.assertIn("PU.01.01", uraian_all)
        self.assertNotIn("PU.01.01", bundle["kode_klasifikasi"])


if __name__ == "__main__":
    unittest.main()
