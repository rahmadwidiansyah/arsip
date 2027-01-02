"""Test Fase 2: nama tugas & no. berkas bertahan sampai hasil proses."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from modules.tu.service import TuService  # noqa: E402
from core.engine.jobs import get_job  # noqa: E402
from tests.test_phase8_shared_queue import _make_temp_env  # noqa: E402


def _pdf_bytes(label: str = "Fase 2") -> bytes:
    doc = pymupdf.open()
    try:
        page = doc.new_page()
        page.insert_text((72, 72), label)
        return doc.tobytes()
    finally:
        doc.close()


class NamaTugasOverrideTests(unittest.TestCase):
    """Gap 3.3 (1) dan (2): nama tugas & no. berkas override sampai ke hasil."""

    def test_pipeline_tu_mempertahankan_nama_dan_no_berkas(self) -> None:
        _factory, root, cache, _docs, _engine = _make_temp_env(self)
        pdf = cache / "local-tu.pdf"
        pdf.write_bytes(_pdf_bytes("TU Fase 2"))
        service = TuService()
        job = service.create_job(
            f"local://{pdf.stem}",
            name="Nama Tugas Pengguna",
            no_berkas_override="77",
        )
        self.assertEqual(job["name"], "Nama Tugas Pengguna")
        self.assertEqual(job["no_berkas_override"], "77")

        captured_override: list[str] = []

        def fake_agent(**kwargs):
            captured_override.append(str(kwargs.get("no_berkas_override") or ""))
            return {"items": [], "no_berkas": "77"}

        from core.engine import pipeline

        with (
            patch.object(pipeline, "resolve_pdf_name", return_value="berkas-asli.pdf"),
            patch.object(pipeline, "load_settings", return_value={}),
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
            patch.object(pipeline, "run_extraction_agent", side_effect=fake_agent),
            patch.object(
                pipeline,
                "validate_extraction",
                return_value={
                    "items": [],
                    "no_berkas": "77",
                    "review_flags": [],
                },
            ),
        ):
            result, meta = pipeline.run_pipeline(
                get_job(job["id"]), lambda *_args: None
            )

        stored = get_job(job["id"])
        self.assertEqual(stored["name"], "Nama Tugas Pengguna")
        self.assertEqual(stored["task_label"], "berkas-asli.pdf")
        self.assertEqual(meta["pdf_name"], "berkas-asli.pdf")
        self.assertEqual(captured_override, ["77"])
        self.assertEqual(result["no_berkas"], "77")

    def test_worker_sekre_meneruskan_no_berkas_override_ke_process_pdf(self) -> None:
        _factory, root, cache, _docs, _engine = _make_temp_env(self)
        pdf = cache / "local-sekre2.pdf"
        pdf.write_bytes(_pdf_bytes("Sekre Fase 2"))
        from core.engine.jobs import MODULE_SEKRE, create_job

        job = create_job(
            f"local://{pdf.stem}",
            name="Agenda Fase 2",
            module=MODULE_SEKRE,
            no_berkas_override="42",
        )
        captured: dict[str, str] = {}

        def fake_process(
            pdf_path, source_name="", drive_url="", progress=None, no_berkas_override=""
        ):
            captured["no_berkas_override"] = no_berkas_override
            captured["source_name"] = source_name
            return {
                "ok": True,
                "document_id": None,
                "ocr_meta": {"total_pages": 1, "scan_pages": 0},
                "result": {"items": []},
                "bundle": {
                    "agenda_number": 7,
                    "no_berkas": 42,
                    "hal": "Uji",
                    "link_url": "",
                    "items": [],
                },
            }

        with (
            patch(
                "modules.sekre.service.service.process_pdf", side_effect=fake_process
            ),
            patch(
                "modules.sekre.service.service.auto_save_bundle",
                side_effect=lambda bundle, pdf_path="": {
                    "ok": True,
                    "bundle_id": 3,
                    "state": "review",
                },
            ),
            patch("core.engine.notifications.notify_finished"),
            patch("core.engine.notifications.notify_failed"),
        ):
            from core.worker import process_job

            process_job(job)

        self.assertEqual(captured["no_berkas_override"], "42")
        stored = get_job(job["id"])
        self.assertEqual(stored["name"], "Agenda Fase 2")
        self.assertEqual(stored["review_payload"]["no_berkas"], 42)

    def test_process_pdf_sekre_menggunakan_override_di_extraction(self) -> None:
        """process_pdf tidak lagi hardcode no_berkas_override=""."""
        from modules.sekre.service import SekreService

        svc = SekreService()
        captured: dict[str, str] = {}

        def fake_agent(**kwargs):
            captured["no_berkas_override"] = str(kwargs.get("no_berkas_override") or "")
            return {"items": []}

        with tempfile.TemporaryDirectory() as td:
            pdf = Path(td) / "sekre-ovr.pdf"
            pdf.write_bytes(_pdf_bytes("Override"))
            with (
                patch("modules.sekre.service.load_settings", return_value={}),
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
                    side_effect=fake_agent,
                ),
                patch(
                    "core.engine.validator.validate_extraction",
                    return_value={"items": []},
                ),
                patch(
                    "modules.sekre.checkboxes.detect_disposition_checkboxes",
                    return_value={"is_scan": True},
                ),
            ):
                svc.process_pdf(
                    str(pdf), source_name="sekre-ovr.pdf", no_berkas_override="88"
                )
        self.assertEqual(captured["no_berkas_override"], "88")


class BarisLokalDialogTests(unittest.TestCase):
    """Gap 3.3 (3) dan (4): input nama/no. berkas baris lokal; duplikat per-baris."""

    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def _dialog(self, module: str = "tu"):
        from ui.widgets.new_job_dialog import NewJobDialog

        dialog = NewJobDialog(module=module)
        self.addCleanup(dialog.deleteLater)
        return dialog

    def test_baris_lokal_punya_input_nama_dan_no_berkas(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            pdf = Path(td) / "lokal-f2.pdf"
            pdf.write_bytes(_pdf_bytes("Lokal F2"))
            dialog = self._dialog()
            dialog.add_local_files([str(pdf)])
            row = dialog.local_file_row(0)
            self.assertIsNotNone(row)
            row.name_edit.setText("Nama Lokal F2")
            row.berkas_edit.setText("12")
            captured: list[dict] = []

            from modules.tu import service as tu_service

            def fake_batch(entries):
                captured.extend(entries)
                tu_service.last_batch_errors = []
                tu_service.last_batch_results = []
                return [{"id": "j-local", "module": "tu"}]

            with patch.object(tu_service, "create_jobs_batch", side_effect=fake_batch):
                self.assertTrue(dialog._create_jobs())
            self.assertEqual(len(captured), 1)
            self.assertEqual(captured[0]["name"], "Nama Lokal F2")
            self.assertEqual(captured[0]["no_berkas_override"], "12")

    def test_duplikat_ditandai_per_baris_dan_dilewati(self) -> None:
        """Perilaku baru (keputusan pengguna 2027-01-01): baris duplikat
        ditandai per baris dan dilewati; baris valid lain tetap dibuat."""
        dialog = self._dialog()
        url = "https://drive.google.com/file/d/abc123DEF45ghij/view"
        dialog.paste_links(f"{url}\n{url}")
        dialog._validate_entries()
        self.assertTrue(dialog.has_duplicate_warning())
        self.assertIn("DILEWATI", dialog.duplicate_warning.text())
        self.assertTrue(dialog._next_btn.isEnabled())


if __name__ == "__main__":
    unittest.main()
