"""Test PR 2: antrean/worker bersama TU+Sekre dan dialog Tugas Baru bersama."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import pymupdf
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from core.db import Base, _migrate_jobs_columns  # noqa: E402
from modules import job_service  # noqa: E402
from modules.sekre.service import SekreService, service as sekre_service  # noqa: E402
from modules.tu.service import TuService  # noqa: E402
from core.engine.jobs import (  # noqa: E402
    MODULE_SEKRE,
    MODULE_TU,
    cleanup_jobs,
    create_job,
    get_job,
    list_jobs,
    recover_orphaned_running_jobs,
    update_job,
)


def _pdf_bytes(label: str = "Dokumen") -> bytes:
    doc = pymupdf.open()
    try:
        page = doc.new_page()
        page.insert_text((72, 72), label)
        return doc.tobytes()
    finally:
        doc.close()


def _make_temp_env(testcase: unittest.TestCase):
    tmp = tempfile.TemporaryDirectory()
    testcase.addCleanup(tmp.cleanup)
    root = Path(tmp.name)
    cache = root / "cache"
    cache.mkdir()
    docs_dir = root / "documents"
    docs_dir.mkdir()
    engine = create_engine(
        f"sqlite:///{root / 'test.db'}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    Base.metadata.create_all(engine)
    testcase.addCleanup(engine.dispose)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    patches = [
        patch("core.db.SessionLocal", factory),
        patch("core.db.engine", engine),
        patch("core.engine.jobs.SessionLocal", factory),
        patch("modules.sekre.service.SessionLocal", factory),
        patch("modules.sekre.service.init_db", lambda: None),
        patch("core.documents.DOCUMENTS_DIR", docs_dir),
        patch("core.engine.drive_fetcher.CACHE_DIR", cache),
        patch("core.engine.config.CACHE_DIR", cache),
        patch("core.engine.jobs.CACHE_DIR", cache),
    ]
    for p in patches:
        p.start()
        testcase.addCleanup(p.stop)
    return factory, root, cache, docs_dir, engine


class JobModuleSchemaTests(unittest.TestCase):
    def test_migration_adds_module_default_tu_for_legacy_jobs(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        engine = create_engine(f"sqlite:///{Path(tmp.name) / 'legacy.db'}", future=True)
        self.addCleanup(engine.dispose)
        with engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE TABLE jobs (id VARCHAR(64) PRIMARY KEY, name VARCHAR(255))"
                )
            )
            conn.execute(
                text("INSERT INTO jobs (id, name) VALUES ('legacy-1', 'Lama')")
            )
        _migrate_jobs_columns(engine)
        cols = {col["name"] for col in inspect(engine).get_columns("jobs")}
        self.assertTrue({"module", "routing", "document_id"}.issubset(cols))
        with engine.connect() as conn:
            module_value = conn.execute(
                text("SELECT module FROM jobs WHERE id='legacy-1'")
            ).scalar()
        self.assertEqual(module_value, "tu")

    def test_module_filtering_and_crash_recovery_for_both_modules(self) -> None:
        _factory, _root, _cache, _docs, _engine = _make_temp_env(self)
        tu_job = create_job(
            "https://drive.google.com/file/d/aaaaaaaaaaaaaaa/view", "TU"
        )
        sekre_job = create_job(
            "https://drive.google.com/file/d/bbbbbbbbbbbbbbb/view",
            "Sekre",
            module=MODULE_SEKRE,
        )
        self.assertEqual(tu_job["module"], MODULE_TU)
        self.assertEqual(sekre_job["module"], MODULE_SEKRE)

        self.assertEqual([j["id"] for j in list_jobs(module=MODULE_TU)], [tu_job["id"]])
        self.assertEqual(
            [j["id"] for j in list_jobs(module=MODULE_SEKRE)], [sekre_job["id"]]
        )
        self.assertEqual(len(list_jobs()), 2)

        # Crash recovery berlaku global untuk kedua modul.
        update_job(tu_job["id"], status="running")
        update_job(sekre_job["id"], status="running")
        recovered = recover_orphaned_running_jobs(session_factory=_factory)
        self.assertEqual(recovered, 2)
        self.assertEqual(get_job(tu_job["id"])["status"], "queued")
        self.assertEqual(get_job(sekre_job["id"])["status"], "queued")

        # Cleanup terfilter per modul.
        update_job(tu_job["id"], status="completed")
        update_job(sekre_job["id"], status="completed")
        result = cleanup_jobs(["completed"], remove_cache=False, module=MODULE_SEKRE)
        self.assertEqual(result["deleted_jobs"], 1)
        self.assertIsNone(get_job(sekre_job["id"]))
        self.assertIsNotNone(get_job(tu_job["id"]))


class SharedBatchValidationTests(unittest.TestCase):
    def test_mixed_batch_validates_each_row_and_keeps_partial_success(self) -> None:
        _factory, root, _cache, _docs, _engine = _make_temp_env(self)
        good_pdf = root / "baik.pdf"
        good_pdf.write_bytes(_pdf_bytes("Baik"))
        same_content = root / "salinan.pdf"
        same_content.write_bytes(good_pdf.read_bytes())
        not_pdf = root / "bukan.txt"
        not_pdf.write_text("halo", encoding="utf-8")
        missing = root / "hilang.pdf"
        drive_url = "https://drive.google.com/file/d/abc123DEF45ghij/view"
        drive_dup = "https://drive.google.com/file/d/abc123DEF45ghij/view?usp=sharing"
        bad_link = "https://contoh.test/bukan-tautan-drive"
        entries = [
            {"source": str(good_pdf), "name": "Lokal Baik"},
            {"source": str(not_pdf)},
            {"source": str(missing)},
            {"source": drive_url, "name": "Drive Baik"},
            {"source": drive_dup},
            {"source": str(same_content)},
            {"source": bad_link},
        ]
        result = job_service.create_jobs_batch_detailed(entries, module=MODULE_SEKRE)
        self.assertEqual(result["total"], 7)
        self.assertEqual(len(result["jobs"]), 2)
        self.assertEqual(len(result["failed"]), 5)
        self.assertFalse(result["ok"])
        for job in result["jobs"]:
            self.assertEqual(job["module"], MODULE_SEKRE)
        by_index = {item["index"]: item for item in result["results"]}
        self.assertTrue(by_index[0]["ok"])
        self.assertTrue(by_index[3]["ok"])
        self.assertFalse(by_index[1]["ok"])
        self.assertIn("pdf", by_index[1]["error"].lower())
        self.assertFalse(by_index[2]["ok"])
        self.assertIn("tidak ditemukan", by_index[2]["error"].lower())
        self.assertFalse(by_index[4]["ok"])
        self.assertTrue(by_index[4]["duplicate"])
        self.assertFalse(by_index[5]["ok"])
        self.assertTrue(by_index[5]["duplicate"])
        self.assertIn("duplikat isi", by_index[5]["error"].lower())
        self.assertFalse(by_index[6]["ok"])

        local_job = next(j for j in result["jobs"] if j["name"] == "Lokal Baik")
        self.assertTrue(local_job["file_id"].startswith("local-"))
        self.assertTrue(local_job["document_id"])
        stored = get_job(local_job["id"])
        self.assertEqual(stored["module"], MODULE_SEKRE)
        self.assertEqual(stored["document_id"], local_job["document_id"])

    def test_batch_limit_and_service_wrappers(self) -> None:
        _factory, root, _cache, _docs, _engine = _make_temp_env(self)
        pdf = root / "satu.pdf"
        pdf.write_bytes(_pdf_bytes("Satu"))
        too_many = [{"source": str(pdf)} for _ in range(11)]
        with self.assertRaises(job_service.BatchValidationError):
            job_service.create_jobs_batch_detailed(too_many, module=MODULE_TU)

        tu = TuService()
        with self.assertRaises(ValueError) as ctx:
            tu.create_jobs_batch([{"source": str(root / "hilang.pdf")}])
        self.assertIn("tidak ditemukan", str(ctx.exception).lower())

        # Partial success lewat wrapper layanan tetap mengembalikan job valid.
        jobs = tu.create_jobs_batch(
            [
                {"source": str(root / "hilang.pdf")},
                {"source": str(pdf), "name": "Valid"},
            ]
        )
        self.assertEqual(len(jobs), 1)
        self.assertTrue(tu.last_batch_errors)
        self.assertEqual(jobs[0]["module"], MODULE_TU)

        sekre = SekreService()
        sekre_jobs = sekre.create_jobs_batch(
            [
                {"source": str(root / "hilang.pdf")},
                {
                    "source": "https://drive.google.com/file/d/abc123DEF45ghij/view",
                    "name": "Sekre Drive",
                },
            ]
        )
        self.assertEqual(len(sekre_jobs), 1)
        self.assertEqual(sekre_jobs[0]["module"], MODULE_SEKRE)
        self.assertEqual(len(sekre.last_batch_errors), 1)


class SharedWorkerDispatchTests(unittest.TestCase):
    def test_worker_processes_sekre_job_and_persists_review_bundle(self) -> None:
        _factory, root, cache, _docs, _engine = _make_temp_env(self)
        pdf = cache / "local-sekre.pdf"
        pdf.write_bytes(_pdf_bytes("Sekre Worker"))
        job = create_job(
            f"local://{pdf.stem}",
            name="Sekre Lokal",
            module=MODULE_SEKRE,
        )
        fake_result = {
            "ok": True,
            "document_id": 41,
            "ocr_meta": {"total_pages": 2, "scan_pages": 1},
            "result": {"review_flags": ["agenda samar"], "items": []},
            "bundle": {
                "agenda_number": 77,
                "no_berkas": 2,
                "hal": "Uji Sekre",
                "link_url": "",
                "document_id": 41,
                "items": [{"uraian": "Isi"}],
            },
        }
        progress_stages: list[str] = []

        def fake_process(
            pdf_path, source_name="", drive_url="", progress=None, no_berkas_override=""
        ):
            if progress:
                progress("ocr", 30, "OCR")
                progress_stages.append("ocr")
            return fake_result

        saved_payloads: list[dict] = []

        def fake_auto_save(bundle, pdf_path=""):
            saved_payloads.append(dict(bundle))
            return {"ok": True, "bundle_id": 9, "state": "review"}

        with (
            patch.object(sekre_service, "process_pdf", side_effect=fake_process),
            patch.object(sekre_service, "auto_save_bundle", side_effect=fake_auto_save),
            patch("core.engine.notifications.notify_finished") as notify_ok,
            patch("core.engine.notifications.notify_failed") as notify_fail,
        ):
            from core.worker import process_job

            process_job(job)

        stored = get_job(job["id"])
        assert stored is not None
        self.assertEqual(stored["status"], "review")
        self.assertEqual(stored["stage"], "review")
        self.assertEqual(stored["module"], MODULE_SEKRE)
        self.assertEqual(stored["document_id"], 41)
        self.assertEqual(stored["result"]["bundle_id"], 9)
        self.assertEqual(stored["review_payload"]["agenda_number"], 77)
        self.assertEqual(saved_payloads[0]["document_id"], 41)
        self.assertTrue(notify_ok.called)
        self.assertFalse(notify_fail.called)
        events = [e["stage"] for e in stored["events"]]
        self.assertIn("download", events)
        self.assertIn("ocr", events)
        self.assertIn("review", events)

        # Review tersimpan -> job Sekre selesai.
        completed = sekre_service.complete_job_for_bundle(9)
        self.assertIsNotNone(completed)
        self.assertEqual(get_job(job["id"])["status"], "completed")

    def test_worker_honors_cancelled_sekre_job_without_running_pipeline(self) -> None:
        _factory, root, cache, _docs, _engine = _make_temp_env(self)
        pdf = cache / "cancel-sekre.pdf"
        pdf.write_bytes(_pdf_bytes("Batal"))
        job = create_job(f"local://{pdf.stem}", name="Batal", module=MODULE_SEKRE)
        update_job(job["id"], status="cancelled")
        called = MagicMock()
        with (
            patch.object(sekre_service, "process_pdf", called),
            patch("core.engine.notifications.notify_finished"),
            patch("core.engine.notifications.notify_failed"),
        ):
            from core.worker import process_job

            process_job(get_job(job["id"]))
        self.assertFalse(called.called)
        self.assertEqual(get_job(job["id"])["status"], "cancelled")

    def test_worker_keeps_tu_pipeline_dispatch(self) -> None:
        _factory, root, _cache, _docs, _engine = _make_temp_env(self)
        job = create_job(
            "https://drive.google.com/file/d/abc123DEF45ghij/view",
            "TU Pipeline",
            module=MODULE_TU,
        )
        with (
            patch(
                "core.engine.pipeline.run_pipeline",
                return_value=({"items": []}, {"total_pages": 1}),
            ) as run,
            patch("core.worker._run_sekre_pipeline") as sekre_run,
            patch("core.engine.notifications.notify_finished"),
            patch("core.engine.notifications.notify_failed"),
        ):
            from core.worker import process_job

            process_job(job)
        self.assertTrue(run.called)
        self.assertFalse(sekre_run.called)
        stored = get_job(job["id"])
        self.assertEqual(stored["status"], "review")
        self.assertEqual(stored["module"], MODULE_TU)


class SharedDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_shared_dialog_configured_for_sekre_paste_and_mixed_batch(self) -> None:
        from ui.widgets.new_job_dialog import NewJobDialog

        dialog = NewJobDialog(module="sekre")
        self.addCleanup(dialog.deleteLater)
        self.assertIn("Sekretariat", dialog.windowTitle())
        self.assertEqual(dialog.module, "sekre")

        good_url = "https://drive.google.com/file/d/abc123DEF45ghij/view"
        bad_url = "https://contoh.test/bukan-drive"
        other_url = "https://drive.google.com/file/d/xyz987XYZ65ghij/view"
        added = dialog.paste_links("\n".join([good_url, bad_url, other_url]))
        self.assertEqual(added, 3)
        self.assertEqual(dialog.drive_rows_count(), 3)
        self.assertEqual(dialog._rows[0].url_edit.text(), good_url)
        self.assertEqual(dialog._rows[1].url_edit.text(), bad_url)
        self.assertEqual(dialog._rows[2].url_edit.text(), other_url)
        dialog._validate_entries()
        # Baris rusak ditandai, tetapi baris valid lain tetap bisa dibuat.
        self.assertIn("tidak", dialog._rows[1].error_label.text().lower())
        self.assertTrue(dialog._next_btn.isEnabled())

        # Duplikat tautan terdeteksi pada baris lain; peringatan tampil, tombol
        # tetap aktif karena baris duplikat dilewati dan sisanya dibuat.
        dialog.paste_links(good_url)
        dialog._validate_entries()
        self.assertTrue(dialog.has_duplicate_warning())
        self.assertTrue(dialog._next_btn.isEnabled())

        # Dialog Sekre memanggil layanan Sekre; campuran Drive + lokal.
        with tempfile.TemporaryDirectory() as td:
            pdf = Path(td) / "sekre-lokal.pdf"
            pdf.write_bytes(_pdf_bytes("Sekre Lokal"))
            txt = Path(td) / "bukan.txt"
            txt.write_text("x", encoding="utf-8")
            dialog = NewJobDialog(module="sekre")
            self.addCleanup(dialog.deleteLater)
            dialog.add_local_files([str(pdf), str(txt)])
            self.assertEqual(dialog.local_files_count(), 1)
            dialog.paste_links(good_url)
            captured: list[dict] = []

            def fake_batch(entries):
                captured.extend(entries)
                return [
                    {"id": "j1", "module": "sekre"},
                    {"id": "j2", "module": "sekre"},
                ]

            with patch.object(
                sekre_service, "create_jobs_batch", side_effect=fake_batch
            ):
                ok = dialog._create_jobs()
            self.assertTrue(ok)
            self.assertEqual(len(captured), 2)
            self.assertEqual(
                {item["source"] for item in captured}, {good_url, str(pdf)}
            )
            self.assertEqual(len(dialog.created_jobs()), 2)

    def test_shared_dialog_flags_bad_local_and_non_pdf_drive_links(self) -> None:
        from ui.widgets.new_job_dialog import NewJobDialog

        with tempfile.TemporaryDirectory() as td:
            txt = Path(td) / "salah.txt"
            txt.write_text("x", encoding="utf-8")
            dialog = NewJobDialog(module="sekre")
            self.addCleanup(dialog.deleteLater)
            dialog.add_local_files([str(txt)])
            self.assertEqual(dialog.local_files_count(), 0)
            self.assertIn("pdf", dialog.error_label.text().lower())
            self.assertFalse(dialog._next_btn.isEnabled())

        dialog = NewJobDialog(module="sekre")
        self.addCleanup(dialog.deleteLater)
        dialog.add_drive_row()
        dialog._rows[0].url_edit.setText(
            "https://drive.google.com/file/d/abc123DEF45ghij/laporan.docx/view"
        )
        dialog._validate_entries()
        self.assertIn("pdf", dialog._rows[0].error_label.text().lower())
        self.assertFalse(dialog._next_btn.isEnabled())

        # Tempel dua tautan langsung di QLineEdit -> disebar ke baris berikutnya.
        dialog = NewJobDialog(module="sekre")
        self.addCleanup(dialog.deleteLater)
        dialog.add_drive_row()
        first = "https://drive.google.com/file/d/abc123DEF45ghij/view"
        second = "https://drive.google.com/file/d/xyz987XYZ65ghij/view"
        dialog._rows[0].url_edit.setText(first + "\n" + second)
        self.assertEqual(dialog.drive_rows_count(), 2)
        self.assertEqual(dialog._rows[0].url_edit.text(), first)
        self.assertEqual(dialog._rows[1].url_edit.text(), second)
        self.assertTrue(dialog._next_btn.isEnabled())

    def test_shared_dialog_reports_partial_row_failure_without_cancelling_valid(
        self,
    ) -> None:
        from ui.widgets.new_job_dialog import NewJobDialog

        dialog = NewJobDialog(module="sekre")
        self.addCleanup(dialog.deleteLater)
        good_url = "https://drive.google.com/file/d/abc123DEF45ghij/view"
        dialog.paste_links(good_url)
        captured: list[dict] = []

        def fake_batch(entries):
            captured.extend(entries)
            sekre_service.last_batch_errors = [
                {"index": 1, "source": "rusak", "error": "Tautan tidak valid"}
            ]
            sekre_service.last_batch_results = []
            return [{"id": "valid-1", "module": "sekre"}]

        with patch.object(sekre_service, "create_jobs_batch", side_effect=fake_batch):
            ok = dialog._create_jobs()
        self.assertTrue(ok)
        self.assertEqual(len(dialog.created_jobs()), 1)
        self.assertIn("1 tugas dibuat", dialog.error_label.text())
        self.assertIn("Tautan tidak valid", dialog.error_label.text())
        if hasattr(sekre_service, "last_batch_errors"):
            delattr(sekre_service, "last_batch_errors")
        if hasattr(sekre_service, "last_batch_results"):
            delattr(sekre_service, "last_batch_results")


class SekreQueueUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_sekre_tasks_tab_shows_queue_jobs_and_actions(self) -> None:
        from PySide6.QtWidgets import QLabel
        from ui.pages.sekre.tasks_tab import SekreTasksTab

        jobs = [
            {
                "id": "job-run",
                "module": "sekre",
                "name": "Berjalan",
                "status": "running",
                "stage": "ocr",
                "progress": 42,
                "created_at": 3.0,
            },
            {
                "id": "job-review",
                "module": "sekre",
                "name": "Siap Review",
                "status": "review",
                "stage": "review",
                "progress": 95,
                "created_at": 2.0,
                "document_id": 7,
                "result": {
                    "bundle_id": 5,
                    "agenda_number": "77",
                    "review_flags": ["cek"],
                },
                "review_payload": {
                    "id": 5,
                    "agenda_number": 77,
                    "hal": "Perihal",
                    "items": [{"uraian": "x"}],
                },
            },
            {
                "id": "job-fail",
                "module": "sekre",
                "name": "Gagal",
                "status": "failed",
                "stage": "ocr",
                "progress": 0,
                "error": "OCR error",
                "created_at": 1.0,
            },
        ]
        patches = [
            patch.object(sekre_service, "list_bundles", return_value=[]),
            patch.object(
                sekre_service,
                "list_jobs",
                side_effect=lambda limit=100, include_events=False: [
                    dict(j) for j in jobs
                ],
            ),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

        tab = SekreTasksTab()
        self.addCleanup(tab.deleteLater)
        self.assertTrue(tab.has_active_jobs())
        self.assertEqual(tab.tasks_table.rowCount(), 3)
        self.assertEqual(tab.tasks_table.item(0, 0).text(), "Berjalan")
        status_labels = [
            lbl.text() for lbl in tab.tasks_table.cellWidget(0, 3).findChildren(QLabel)
        ]
        self.assertTrue(any("42%" in text for text in status_labels))
        # Tahap berjalan memakai label pipeline bersama (OCR), bukan
        # identifier mentah dari database.
        self.assertTrue(any("OCR" in text for text in status_labels))

        emitted: list[dict] = []
        tab.open_bundle_requested.connect(lambda payload: emitted.append(payload))
        with patch.object(sekre_service, "get_job", return_value=dict(jobs[1])):
            tab._on_entry_action(
                {"kind": "job", "job_id": "job-review", "job_status": "review"}
            )
        self.assertEqual(len(emitted), 1)
        self.assertEqual(emitted[0]["bundle"]["id"], 5)
        self.assertEqual(emitted[0]["bundle"]["document_id"], 7)
        self.assertEqual(emitted[0]["flags"], ["cek"])

        with patch.object(
            sekre_service, "cancel_job", return_value=dict(jobs[0])
        ) as cancel:
            tab._on_entry_action(
                {"kind": "job", "job_id": "job-run", "job_status": "running"}
            )
        cancel.assert_called_once_with("job-run")
        self.assertIn("dibatalkan", tab.status_label.text().lower())

        with patch.object(
            sekre_service, "retry_job", return_value=dict(jobs[2])
        ) as retry:
            tab._on_entry_action(
                {"kind": "job", "job_id": "job-fail", "job_status": "failed"}
            )
        retry.assert_called_once_with("job-fail")
        self.assertIn("diantrekan ulang", tab.status_label.text().lower())

    def test_sekre_tasks_tab_new_job_button_uses_shared_dialog(self) -> None:
        from ui.pages.sekre.tasks_tab import SekreTasksTab

        with (
            patch.object(sekre_service, "list_bundles", return_value=[]),
            patch.object(sekre_service, "list_jobs", return_value=[]),
        ):
            tab = SekreTasksTab()
        self.addCleanup(tab.deleteLater)

        fake_dialog = MagicMock()
        fake_dialog.exec.return_value = True
        fake_dialog.created_jobs.return_value = [{"id": "baru", "module": "sekre"}]
        with patch(
            "ui.widgets.new_job_dialog.NewJobDialog", return_value=fake_dialog
        ) as ctor:
            tab.open_new_job_dialog()
        ctor.assert_called_once()
        self.assertEqual(ctor.call_args.kwargs.get("module"), "sekre")
        self.assertIn("1 tugas", tab.status_label.text())


if __name__ == "__main__":
    unittest.main()
