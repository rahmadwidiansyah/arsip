"""Uji perilaku duplikat di dialog Tugas Baru: dilewati, sisanya tetap dibuat.

Keputusan pengguna (2027-01-01): baris duplikat tidak lagi memblokir batch.
Baris itu dilewati dengan peringatan, baris valid lain tetap menjadi tugas.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

from PySide6.QtWidgets import QApplication  # noqa: E402

from modules import job_service  # noqa: E402
from ui.widgets.new_job_dialog import NewJobDialog  # noqa: E402

GOOD = "https://drive.google.com/file/d/abc123DEF45ghij/view"
DUP = "https://drive.google.com/file/d/abc123DEF45ghij/view?usp=sharing"
OTHER = "https://drive.google.com/file/d/xyz987XYZ65ghij/view"


def _app() -> QApplication:
    return QApplication.instance() or QApplication([])


class DuplicateSkipTests(unittest.TestCase):
    def setUp(self) -> None:
        _app()

    def _dialog(self) -> NewJobDialog:
        dialog = NewJobDialog(module="sekre")
        self.addCleanup(dialog.deleteLater)
        return dialog

    def test_peringatan_menyebut_dilewati_dan_tombol_aktif(self) -> None:
        dialog = self._dialog()
        dialog.paste_links("\n".join([GOOD, DUP]))
        dialog._validate_entries()
        self.assertTrue(dialog.has_duplicate_warning())
        self.assertIn("DILEWATI", dialog.duplicate_warning.text())
        self.assertTrue(dialog._next_btn.isEnabled())

    def test_batch_hanya_membuat_baris_valid(self) -> None:
        result = job_service.validate_entries(
            [{"source": GOOD}, {"source": DUP}, {"source": OTHER}]
        )
        duplicates = [item for item in result if item.get("duplicate")]
        self.assertEqual(len(duplicates), 1)
        valid = [item for item in result if item.get("valid")]
        self.assertEqual(len(valid), 2)

    def test_create_mengirim_semua_entri_dan_layanan_melewati_duplikat(self) -> None:
        dialog = self._dialog()
        dialog.paste_links("\n".join([GOOD, DUP, OTHER]))
        captured: list[list] = []

        class FakeService:
            def __init__(self) -> None:
                self.last_batch_errors: list = []
                self.last_batch_results: list = []

            def create_jobs_batch(self, entries):
                captured.extend(entries)
                # Tiru layanan: entri duplikat gagal dengan tanda duplicate.
                self.last_batch_errors = [
                    {
                        "index": 1,
                        "error": "Duplikat tautan dengan baris 1.",
                        "duplicate": True,
                    }
                ]
                self.last_batch_results = []
                return [
                    {"id": "a", "module": "sekre"},
                    {"id": "b", "module": "sekre"},
                ]

        with patch(
            "ui.widgets.new_job_dialog._service_for_module", return_value=FakeService()
        ):
            ok = dialog._create_jobs()

        self.assertTrue(ok, "baris valid harus tetap dibuat")
        self.assertEqual(
            len(captured), 3, "semua entri dikirim; layanan yang memfilter"
        )
        self.assertIn("tugas dibuat", dialog.error_label.text())
        self.assertIn("duplikat dilewati", dialog.error_label.text())

    def test_duplikat_isi_pdf_lokal_ikut_dilewati(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            first = Path(td) / "a.pdf"
            second = Path(td) / "b.pdf"
            data = b"%PDF-1.4\n%%EOF\n"
            first.write_bytes(data)
            second.write_bytes(data)
            result = job_service.validate_entries(
                [{"source": str(first)}, {"source": str(second)}]
            )
        flagged = [item for item in result if item.get("duplicate")]
        self.assertEqual(len(flagged), 1)
        self.assertIn("duplikat isi", flagged[0]["error"].lower())


if __name__ == "__main__":
    unittest.main()
