"""Test UI sub-halaman TU (Fase redesign Task 5) secara headless dan terisolasi."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

from PySide6.QtWidgets import QApplication  # noqa: E402

from modules.tu import service as tu_service  # noqa: E402
from ui.pages.tu.new_job_dialog import NewJobDialog  # noqa: E402
from ui.pages.tu.saved_rows_tab import TuSavedRowsTab  # noqa: E402
from ui.pages.tu.tasks_tab import TuTasksTab  # noqa: E402
from ui.pages.tu.tsv_dialog import TsvExportDialog  # noqa: E402


def _cleanup_tmp(root: Path) -> None:
    import shutil

    shutil.rmtree(str(root), ignore_errors=True)


JOBS = [
    {
        "id": "job-1",
        "name": "Disposisi 1898",
        "label": "",
        "status": "review",
        "stage": "review",
        "progress": 95,
        "error": "",
        "file_id": "abc123DEF45ghij",
        "drive_url": "https://drive.google.com/file/d/abc123DEF45ghij/view",
        "no_berkas_override": "",
        "created_at": 1000.0,
        "updated_at": 1001.0,
        "events": [{"stage": "review", "status": "review", "detail": "siap"}],
        "routing": {
            "status": "success",
            "selected_account": "Akun",
            "selected_model": "m",
        },
    },
    {
        "id": "job-2",
        "name": "Nota 1900",
        "label": "",
        "status": "completed",
        "stage": "completed",
        "progress": 100,
        "error": "",
        "file_id": "xyz987XYZ65ghij",
        "drive_url": "https://drive.google.com/file/d/xyz987XYZ65ghij/view",
        "no_berkas_override": "",
        "created_at": 900.0,
        "updated_at": 901.0,
        "events": [],
        "routing": {},
    },
]

STATE = {
    "total_rows": 2,
    "last_row": 12,
    "output_path": "/tmp/hasil.xlsx",
    "next_row": 13,
}

SAVED_ROWS = [
    {
        "id": 1,
        "row_number": 10,
        "no_berkas": "1",
        "kode": "KP.04.02",
        "uraian": "Sosialisasi",
        "tanggal": "2026-12-19",
    },
    {
        "id": 2,
        "row_number": 11,
        "no_berkas": "2",
        "kode": "TU.02.01",
        "uraian": "Permohonan",
        "tanggal": "2026-12-18",
    },
]

REVIEW_JOB = {
    "id": "job-1",
    "name": "Disposisi 1898",
    "label": "",
    "status": "review",
    "stage": "review",
    "progress": 95,
    "error": "",
    "file_id": "rev-file-1",
    "drive_url": "https://drive.google.com/file/d/rev-file-1/view",
    "created_at": 1000.0,
    "updated_at": 1001.0,
    "events": [],
    "result": {
        "no_berkas": "1",
        "kode_klasifikasi": "KP.04.02",
        "indeks_2": "TU",
        "suggested_indeks_1": "",
        "items": [
            {
                "jenis_dokumen": "DISPOSISI",
                "nama_jenis_surat": "Disposisi",
                "nomor_dokumen": "001",
                "tanggal_iso": "2026-12-19",
                "page_start": 1,
                "page_end": 2,
                "jumlah": 2,
                "dari": "Direktur Umum",
                "kepada": "Kepala Stasiun",
                "perihal": "Sosialisasi",
                "uraian_informasi": "Disposisi awal",
            },
            {
                "jenis_dokumen": "NOTA_DINAS",
                "nama_jenis_surat": "Nota Dinas",
                "nomor_dokumen": "002",
                "tanggal_iso": "2026-12-20",
                "page_start": 3,
                "page_end": 4,
                "jumlah": 2,
                "dari": "Kantor A",
                "kepada": "Kantor B",
                "perihal": "Permohonan",
                "uraian_informasi": "Nota dinas awal",
            },
        ],
        "review_flags": [],
    },
    "ocr_meta": {"total_pages": 4, "full_text": ""},
    "review_payload": None,
    "routing": {},
}


def _fake_service_patches():
    return (
        patch.object(tu_service, "get_state", return_value=dict(STATE)),
        patch.object(tu_service, "list_jobs", return_value=[dict(j) for j in JOBS]),
        patch.object(
            tu_service,
            "get_job",
            side_effect=lambda jid: next(
                (dict(j) for j in JOBS if j["id"] == jid), None
            ),
        ),
        patch.object(tu_service, "file_index", return_value={}),
        patch.object(tu_service, "update_label", return_value=dict(JOBS[0])),
        patch.object(tu_service, "cancel_job", return_value=dict(JOBS[0])),
        patch.object(tu_service, "retry_job", return_value=dict(JOBS[0])),
        patch.object(tu_service, "delete_job", return_value=True),
        patch.object(
            tu_service,
            "cleanup_jobs",
            return_value={
                "deleted_jobs": 1,
                "deleted_files": [],
                "statuses": ["completed"],
            },
        ),
        patch.object(
            tu_service,
            "list_saved_rows",
            return_value={
                "rows": [dict(r) for r in SAVED_ROWS],
                "total": 2,
                "page": 1,
                "per_page": 50,
                "total_pages": 1,
            },
        ),
        patch.object(
            tu_service, "build_tsv", return_value={"tsv": "A\tB\n1\t2", "row_count": 1}
        ),
        patch.object(tu_service, "export_workbook", return_value="/tmp/hasil.xlsx"),
        patch.object(tu_service, "reset_output", return_value=dict(STATE)),
    )


class TuUiHeadlessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _start_patches(self):
        patches = _fake_service_patches()
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        return patches

    def test_new_job_dialog_flags_duplicate_drive_id_and_accepts_local_pdfs(
        self,
    ) -> None:
        self._start_patches()
        dialog = NewJobDialog()
        self.addCleanup(dialog.deleteLater)

        dialog.add_drive_row()
        dialog.add_drive_row()
        self.assertEqual(dialog.drive_rows_count(), 2)

        # duplikat file_id harus terdeteksi
        dialog._rows[0].url_edit.setText(
            "https://drive.google.com/file/d/abc123DEF45ghij/view"
        )
        dialog._rows[1].url_edit.setText(
            "https://drive.google.com/file/d/abc123DEF45ghij/view?usp=sharing"
        )
        dialog._validate_entries()
        self.assertTrue(dialog.has_duplicate_warning())
        self.assertIn("DILEWATI", dialog.duplicate_warning.text())
        self.assertTrue(dialog._next_btn.isEnabled())

        # ubah baris kedua ke ID berbeda -> peringatan hilang
        dialog._rows[1].url_edit.setText(
            "https://drive.google.com/file/d/xyz987XYZ65ghij/view"
        )
        dialog._validate_entries()
        self.assertFalse(dialog.has_duplicate_warning())

        # tambah PDF lokal
        with tempfile.TemporaryDirectory() as td:
            pdf = Path(td) / "lokal.pdf"
            pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
            dialog.add_local_files([str(pdf)])
        self.assertEqual(dialog.local_files_count(), 1)
        self.assertIn("lokal.pdf", dialog.local_files_summary())

        # batas 10 Drive
        while dialog.drive_rows_count() < 10:
            dialog.add_drive_row()
        dialog.add_drive_row()
        self.assertEqual(dialog.drive_rows_count(), 10)

        # buat job: 2 drive unik + 1 lokal
        created_calls: list[dict] = []
        with patch.object(
            tu_service,
            "create_jobs_batch",
            side_effect=lambda entries: created_calls.extend(entries)
            or [dict(JOBS[0]) for _ in entries],
        ):
            ok = dialog._create_jobs()
        self.assertTrue(ok)
        self.assertEqual(len(created_calls), 3)
        payload = dialog.created_jobs()
        self.assertEqual(len(payload), 3)

    def test_tasks_tab_filters_jobs_cleans_up_and_edits_label(self) -> None:
        self._start_patches()
        tab = TuTasksTab()
        self.addCleanup(tab.deleteLater)

        self.assertEqual(tab.jobs_table.rowCount(), 2)
        tab.filter_edit.setText("nota")
        tab.apply_filters()
        self.assertEqual(tab.jobs_table.rowCount(), 1)
        tab.filter_edit.setText("")
        tab.status_filter.setCurrentText("Selesai")
        tab.apply_filters()
        self.assertEqual(tab.jobs_table.rowCount(), 1)
        tab.status_filter.setCurrentText("Semua")
        tab.apply_filters()
        self.assertEqual(tab.jobs_table.rowCount(), 2)

        # pilih baris -> detail terisi + tombol aksi aktif
        tab.jobs_table.selectRow(0)
        self.assertEqual(tab.detail_label.text(), "Disposisi 1898")

        label_calls: list[str] = []
        with patch.object(
            tu_service,
            "update_label",
            side_effect=lambda jid, label: label_calls.append((jid, label))
            or dict(JOBS[0]),
        ):
            tab.label_edit.setText("Label baru")
            tab.save_label()
        self.assertEqual(label_calls, [("job-1", "Label baru")])

        # cleanup panel
        cleanup_calls: list[dict] = []
        with patch.object(
            tu_service,
            "cleanup_jobs",
            side_effect=lambda statuses=None, remove_cache=True: cleanup_calls.append(
                {"statuses": statuses, "remove_cache": remove_cache}
            )
            or {"deleted_jobs": 2, "deleted_files": [], "statuses": statuses},
        ):
            tab.cleanup_check.setChecked(True)
            tab.run_cleanup()
        self.assertEqual(
            cleanup_calls, [{"statuses": ["completed"], "remove_cache": True}]
        )

        # sinyal review
        review_requests: list[tuple[str, bool]] = []
        tab.open_review_requested.connect(
            lambda jid, preview: review_requests.append((jid, preview))
        )
        tab.jobs_table.selectRow(0)
        tab.request_review(preview=False)
        tab.request_review(preview=True)
        self.assertEqual(review_requests, [("job-1", False), ("job-1", True)])

    def test_tasks_tab_drawer_chips_and_status_highlights(self) -> None:
        jobs_all = [
            {**JOBS[0], "status": "review", "stage": "review", "progress": 95},
            {**JOBS[1], "status": "completed", "stage": "saved", "progress": 100},
            {
                "id": "job-3",
                "name": "Surat Gagal",
                "label": "",
                "status": "failed",
                "stage": "extract",
                "progress": 40,
                "error": "Timeout AI",
                "file_id": "err1",
                "drive_url": "",
                "updated_at": 1002.0,
                "events": [],
                "routing": {},
            },
            {
                "id": "job-4",
                "name": "Surat Proses",
                "label": "",
                "status": "running",
                "stage": "ocr",
                "progress": 50,
                "error": "",
                "file_id": "run1",
                "drive_url": "",
                "updated_at": 1003.0,
                "events": [],
                "routing": {},
            },
        ]
        self._start_patches()
        with patch.object(tu_service, "list_jobs", return_value=jobs_all):
            tab = TuTasksTab()
            self.addCleanup(tab.deleteLater)

        # Default: drawer tertutup, chip menampilkan hitungan status.
        self.assertFalse(tab.is_drawer_open())
        self.assertEqual(tab._filter_chips["Semua"].text(), "Semua 4")
        self.assertEqual(tab._filter_chips["Perlu review"].text(), "Perlu review 1")
        self.assertEqual(tab._filter_chips["Gagal"].text(), "Gagal 1")

        # Klik chip Gagal -> filter tersinkron & 1 baris tampil + error banner + tombol Ulangi solid danger.
        tab._filter_chips["Gagal"].click()
        self.assertEqual(tab.status_filter.currentText(), "Gagal")
        self.assertEqual(tab.jobs_table.rowCount(), 1)
        tab.jobs_table.selectRow(0)
        self.assertTrue(tab.is_drawer_open())
        self.assertEqual(tab.drawer_status_pill.property("tone"), "danger")
        self.assertFalse(tab.error_banner.isHidden())
        self.assertEqual(tab.retry_btn.property("role"), "dangerSolid")

        # Review -> Buka Review warnSolid; Completed -> Preview successSolid; Running -> Batalkan dangerSoft.
        tab._filter_chips["Semua"].click()
        tab.jobs_table.selectRow(0)
        self.assertEqual(tab.review_btn.property("role"), "warnSolid")
        tab.jobs_table.selectRow(1)
        self.assertEqual(tab.preview_btn.property("role"), "successSolid")
        tab.jobs_table.selectRow(3)
        self.assertEqual(tab.cancel_btn.property("role"), "dangerSoft")

        tab.close_drawer()
        self.assertFalse(tab.is_drawer_open())

    def test_saved_rows_tab_paginates_filters_and_builds_tsv_with_range_and_separator(
        self,
    ) -> None:
        self._start_patches()
        tab = TuSavedRowsTab()
        self.addCleanup(tab.deleteLater)

        self.assertEqual(tab.rows_table.rowCount(), 2)
        self.assertIn("2", tab.total_label.text())

        # filter teks
        tab.search_edit.setText("permohonan")
        tab.apply_filters()
        self.assertEqual(tab.rows_table.rowCount(), 1)
        tab.search_edit.setText("")
        tab.apply_filters()
        self.assertEqual(tab.rows_table.rowCount(), 2)

        # filter tanggal
        tab.date_edit.setText("2026-12-19")
        tab.apply_filters()
        self.assertEqual(tab.rows_table.rowCount(), 1)
        tab.date_edit.setText("")
        tab.apply_filters()
        self.assertEqual(tab.rows_table.rowCount(), 2)

        # dialog TSV dengan rentang + pemisah
        tsv_calls: list[dict] = []
        with patch.object(
            tu_service,
            "build_tsv",
            side_effect=lambda separator="semicolon",
            row_from=None,
            row_to=None: tsv_calls.append(
                {"separator": separator, "row_from": row_from, "row_to": row_to}
            )
            or {"tsv": "A\tB\n1\t2", "row_count": 1},
        ):
            dialog = TsvExportDialog(parent=tab)
            self.addCleanup(dialog.deleteLater)
            dialog.separator_combo.setCurrentText("Koma ( , )")
            dialog.row_from_spin.setValue(10)
            dialog.row_to_spin.setValue(25)
            dialog.build_and_copy()
        self.assertEqual(
            tsv_calls, [{"separator": "comma", "row_from": 10, "row_to": 25}]
        )

        # ekspor & reset lewat tombol tab
        from unittest.mock import MagicMock

        from PySide6.QtWidgets import QMessageBox

        import ui.pages.tu.saved_rows_tab as saved_tab_mod

        export_calls: list[bool] = []
        reset_calls: list[bool] = []
        mock_box = MagicMock()
        mock_box.question.return_value = QMessageBox.StandardButton.Yes

        def fake_submit(fn, **kwargs):
            """Jalankan fn sinkron untuk determinisme test; panggil callback success."""
            result = fn()
            if kwargs.get("on_success") is not None:
                kwargs["on_success"](result)
            return None

        with (
            patch.object(saved_tab_mod, "QMessageBox", mock_box),
            patch.object(saved_tab_mod, "submit_task", side_effect=fake_submit),
            patch.object(
                tu_service,
                "export_workbook",
                side_effect=lambda: export_calls.append(True) or "/tmp/hasil.xlsx",
            ),
        ):
            tab.export_xlsx()
        with (
            patch.object(saved_tab_mod, "QMessageBox", mock_box),
            patch.object(
                tu_service,
                "reset_output",
                side_effect=lambda: reset_calls.append(True) or dict(STATE),
            ),
        ):
            tab.reset_output()
        self.assertEqual(export_calls, [True])
        self.assertEqual(reset_calls, [True])

    # ------------------------------------------------------------------
    # Task 6: Review tab
    # ------------------------------------------------------------------
    def _make_review_env(self, extra_patches=()):
        import tempfile
        from pathlib import Path

        import pymupdf

        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: _cleanup_tmp(root))
        pdf = root / "rev-file-1.pdf"
        doc = pymupdf.open()
        try:
            for _ in range(4):
                doc.new_page()
            doc.save(pdf)
        finally:
            doc.close()

        patches = [
            patch("core.engine.drive_fetcher.CACHE_DIR", root),
            patch.object(tu_service, "get_job", return_value=dict(REVIEW_JOB)),
            patch(
                "core.engine.dib_export.load_master_data",
                return_value={"classifications": []},
            ),
            patch(
                "ui.pages.tu.review_tab.load_settings",
                return_value={
                    "default_disposition_from": "Kepala Stasiun",
                    "default_disposition_to": "Subbag TU",
                },
            ),
        ] + list(extra_patches)
        for p in patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in reversed(patches)])
        return root

    def test_review_tab_loads_pdf_jumps_on_item_switch_and_preserves_manual_uraian(
        self,
    ) -> None:
        from ui.pages.tu.review_tab import TuReviewTab

        self._make_review_env()
        tab = TuReviewTab()
        self.addCleanup(tab.deleteLater)
        tab.load_job("job-1")
        self.assertEqual(tab.item_count(), 2)
        self.assertEqual(tab.viewer.page_count(), 4)
        self.assertEqual(tab.viewer.current_page(), 1)

        tab.select_item(1)
        self.assertEqual(tab.viewer.current_page(), 3)
        tab.item_selector.setCurrentIndex(0)
        self.assertEqual(tab.viewer.current_page(), 1)

        before = tab.item_field("uraian_informasi")
        tab.set_item_field("perihal", "Perubahan Jadwal")
        after = tab.item_field("uraian_informasi")
        self.assertIn("Perubahan Jadwal", after)
        self.assertNotEqual(before, after)
        self.assertIn("Perubahan Jadwal", tab.item_selector.currentText())

        tab.set_item_field("uraian_informasi", "uraian manual")
        tab.set_item_field("perihal", "Hal Baru")
        self.assertEqual(tab.item_field("uraian_informasi"), "uraian manual")

        tab.rebuild_uraian()
        self.assertIn("Hal Baru", tab.item_field("uraian_informasi"))

    def test_review_tab_supports_split_merge_preview_readonly_and_post_save_tsv(
        self,
    ) -> None:
        from ui.pages.tu.review_tab import TuReviewTab

        save_calls: list[str] = []
        self._make_review_env(
            (
                patch.object(
                    tu_service,
                    "save_job",
                    side_effect=lambda jid, payload: save_calls.append(jid)
                    or {
                        "no_berkas": payload.get("no_berkas"),
                        "item_count": len(payload.get("items") or []),
                    },
                ),
            )
        )
        tab = TuReviewTab()
        self.addCleanup(tab.deleteLater)
        tab.load_job("job-1")

        tab.load_job("job-1", preview=True)
        self.assertTrue(tab.preview_mode())
        self.assertFalse(tab.save_button().isEnabled())
        self.assertFalse(tab.field_widget("perihal").isEnabled())

        tab.load_job("job-1")
        self.assertFalse(tab.preview_mode())

        self.assertEqual(tab.item_count(), 2)
        tab.select_item(1)
        tab.split_item()
        self.assertEqual(tab.item_count(), 3)
        tab.select_item(2)
        tab.merge_item()
        self.assertEqual(tab.item_count(), 2)

        tsv = tab.preview_tsv()
        self.assertIn("Nota dinas awal", tsv)

        saved_calls: list[str] = []
        tab.saved.connect(lambda jid: saved_calls.append(jid))
        tab.save()
        self.assertEqual(save_calls, ["job-1"])
        self.assertEqual(saved_calls, ["job-1"])
        self.assertIn("Disposisi awal", tab.post_save_tsv_edit.toPlainText())

    def test_review_tab_renders_and_applies_suggested_code_chips(self) -> None:
        from ui.pages.tu.review_tab import TuReviewTab

        job_with_suggestions = dict(REVIEW_JOB)
        job_with_suggestions["result"] = dict(REVIEW_JOB["result"])
        job_with_suggestions["result"]["suggested_codes"] = [
            {"code": "KP.04.02", "uraian": "Sosialisasi"},
            {"code": "TU.02.01", "uraian": "Tata Usaha"},
        ]
        self._make_review_env(
            (patch.object(tu_service, "get_job", return_value=job_with_suggestions),)
        )
        tab = TuReviewTab()
        self.addCleanup(tab.deleteLater)
        tab.load_job("job-1")
        self.assertEqual(len(tab._suggested_chip_buttons), 2)
        self.assertFalse(tab.suggested_codes_row.isHidden())
        tab._suggested_chip_buttons[1].click()
        self.assertEqual(tab.kode_edit.text(), "TU.02.01")
        tab.set_preview_mode(True)
        self.assertFalse(tab._suggested_chip_buttons[0].isEnabled())

    # ------------------------------------------------------------------
    # Task 6: Settings tab
    # ------------------------------------------------------------------
    def test_tu_settings_tab_saves_defaults_and_resets_skill(self) -> None:
        import tempfile
        from pathlib import Path

        from core.settings import DEFAULT_SETTINGS
        from ui.pages.tu.settings_tab import TuSettingsTab

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            skill = root / "skill.md"
            default_skill = root / "default-skill.md"
            content = "---\ndescription: skill uji\n---\nPrompt bawaan."
            skill.write_text(content, encoding="utf-8")
            default_skill.write_text(content, encoding="utf-8")

            saved: list[dict] = []
            patches = [
                patch("core.engine.skills_store.SKILL_FILE", skill),
                patch("core.engine.skills_store.DEFAULT_SKILL_FILE", default_skill),
                patch(
                    "ui.pages.tu.settings_tab.load_public_settings",
                    return_value=dict(DEFAULT_SETTINGS),
                ),
                patch(
                    "ui.pages.tu.settings_tab.save_settings",
                    side_effect=lambda s: saved.append(dict(s)) or s,
                ),
            ]
            for p in patches:
                p.start()
            self.addCleanup(lambda: [p.stop() for p in reversed(patches)])

            tab = TuSettingsTab()
            self.addCleanup(tab.deleteLater)
            self.assertEqual(tab.skill_edit.toPlainText(), content)

            tab.default_unit_edit.setText("Bag TU")
            tab.confidence_spin.setValue(0.7)
            tab.save_defaults()
            self.assertEqual(saved[-1]["default_unit"], "Bag TU")
            self.assertEqual(saved[-1]["confidence_threshold"], 0.7)

            tab.skill_edit.setPlainText("Prompt baru")
            tab.save_skill()
            self.assertEqual(skill.read_text(encoding="utf-8"), "Prompt baru")

            tab.reset_skill()
            self.assertEqual(skill.read_text(encoding="utf-8"), content)

    def test_tu_settings_master_card_saves_source_and_refresh(self) -> None:
        import tempfile
        from pathlib import Path

        from core.settings import DEFAULT_SETTINGS
        from ui.pages.tu.settings_tab import TuSettingsTab

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            skill = root / "skill.md"
            default_skill = root / "default-skill.md"
            content = "---\ndescription: skill uji\n---\nPrompt bawaan."
            skill.write_text(content, encoding="utf-8")
            default_skill.write_text(content, encoding="utf-8")
            master_file = root / "master.xlsx"

            saved: list[dict] = []
            patches = [
                patch("core.engine.skills_store.SKILL_FILE", skill),
                patch("core.engine.skills_store.DEFAULT_SKILL_FILE", default_skill),
                patch(
                    "ui.pages.tu.settings_tab.load_public_settings",
                    return_value=dict(DEFAULT_SETTINGS),
                ),
                patch(
                    "ui.pages.tu.settings_tab.save_settings",
                    side_effect=lambda s: saved.append(dict(s)) or s,
                ),
                patch("ui.pages.tu.settings_tab.MASTER_XLSX_FILE", master_file),
            ]
            for p in patches:
                p.start()
            self.addCleanup(lambda: [p.stop() for p in reversed(patches)])

            tab = TuSettingsTab()
            self.addCleanup(tab.deleteLater)
            self.assertEqual(tab.master_updated_edit.text(), "Belum ada")

            # Kartu master: pilih sumber, unit, dan lokasi lalu simpan.
            tab.master_source_combo.setCurrentIndex(1)
            tab.default_unit_edit.setText("Tata Usaha")
            tab.default_location_edit.setText("Drive Kesekretariatan")
            tab.save_master_card()
            self.assertEqual(saved[-1]["tu_master_source"], "sheets")
            self.assertEqual(saved[-1]["default_unit"], "Tata Usaha")
            self.assertEqual(saved[-1]["default_location"], "Drive Kesekretariatan")
            self.assertIn("tersimpan", tab.status_label.text())

            # Perbarui master saat sumber Google: integrasi belum tersedia.
            tab.refresh_master_source()
            self.assertIn("belum tersedia", tab.status_label.text())

            # Perbarui master xlsx tanpa file: pesan kegagalan.
            tab.master_source_combo.setCurrentIndex(0)
            with patch(
                "ui.pages.tu.settings_tab.load_master_data",
                side_effect=FileNotFoundError("master hilang"),
            ):
                tab.refresh_master_source()
            self.assertIn("Gagal memuat ulang master", tab.status_label.text())

    # ------------------------------------------------------------------
    # Task 6: TuPage shell
    # ------------------------------------------------------------------
    def test_tu_page_shell_hosts_tabs_and_opens_job(self) -> None:
        from ui.pages.tu_page import TuPage
        from ui.widgets.module_shell import ModuleWorkspaceShell

        self._start_patches()
        self._make_review_env()
        page = TuPage()
        self.addCleanup(page.deleteLater)
        self.assertIsInstance(page, ModuleWorkspaceShell)
        self.assertEqual(page.tab_keys(), ["tasks", "review", "data", "settings"])

        page.open_job_by_id("job-1")
        self.assertEqual(page.current_tab_key(), "review")
        self.assertEqual(page.review_tab.current_job_id(), "job-1")
        self.assertFalse(page.review_tab.preview_mode())

        page.tasks_tab.open_review_requested.emit("job-1", True)
        self.assertEqual(page.current_tab_key(), "review")
        self.assertTrue(page.review_tab.preview_mode())

        page.review_tab.back_requested.emit()
        self.assertEqual(page.current_tab_key(), "tasks")

    def test_tu_page_header_actions_and_settings_h1(self) -> None:
        from ui.pages.tu_page import TuPage

        self._start_patches()
        self._make_review_env()
        page = TuPage()
        self.addCleanup(page.deleteLater)
        page.set_sidebar_hosted(True)

        self.assertEqual(page.current_tab_key(), "tasks")
        self.assertEqual(page._title_label.text(), "Tugas")
        self.assertEqual(page.new_task_btn.text(), "＋ Tugas baru")
        self.assertFalse(page.new_task_btn.isHidden())

        page.set_current_tab("settings")
        self.assertEqual(page._title_label.text(), "Pengaturan Tata Usaha")
        self.assertTrue(page.new_task_btn.isHidden())

        page.set_current_tab("data")
        self.assertEqual(page._title_label.text(), "Data")
        self.assertTrue(page.new_task_btn.isHidden())

    # ------------------------------------------------------------------
    # Baris Tersimpan: pilih baris & salin TSV terpilih
    # ------------------------------------------------------------------
    def test_saved_rows_tab_copies_tsv_for_selected_rows_only(self) -> None:
        from PySide6.QtGui import QGuiApplication

        self._start_patches()
        tab = TuSavedRowsTab()
        self.addCleanup(tab.deleteLater)

        self.assertFalse(tab.copy_selected_btn.isEnabled())
        with patch.object(tab, "open_tsv_dialog") as mock_dialog:
            self.assertEqual(tab.copy_selected_tsv(), "")
        mock_dialog.assert_called_once()

        calls: list[dict] = []
        with patch.object(
            tu_service,
            "build_tsv_for_rows",
            side_effect=lambda rows, separator="semicolon": calls.append(
                {"rows": rows, "separator": separator}
            )
            or {
                "tsv": "\t".join(str(r["no_berkas"]) for r in rows),
                "row_count": len(rows),
            },
        ):
            tab.rows_table.selectRow(1)
            self.assertTrue(tab.copy_selected_btn.isEnabled())
            text = tab.copy_selected_tsv()
        self.assertEqual(text, "2")
        self.assertEqual(calls[-1]["rows"][0]["no_berkas"], "2")
        self.assertEqual(calls[-1]["separator"], "semicolon")
        self.assertEqual(QGuiApplication.clipboard().text(), "2")
        self.assertIn("1 baris", tab.selection_label.text())

        with patch.object(
            tu_service,
            "build_tsv_for_rows",
            return_value={"tsv": "1\n2", "row_count": 2},
        ) as mock_build:
            tab.rows_table.selectAll()
            text_all = tab.copy_selected_tsv(separator="comma")
        self.assertEqual(len(mock_build.call_args.kwargs["rows"]), 2)
        self.assertEqual(mock_build.call_args.kwargs["separator"], "comma")
        self.assertEqual(text_all, "1\n2")

    # ------------------------------------------------------------------
    # Tugas TU: antrean, log peristiwa, ulangi, hapus
    # ------------------------------------------------------------------
    def test_tasks_tab_shows_queue_logs_and_runs_retry_and_delete(self) -> None:
        jobs = [
            {
                "id": "q-1",
                "name": "Antrean Pertama",
                "label": "",
                "status": "queued",
                "stage": "queued",
                "progress": 0,
                "error": "",
                "file_id": "q1",
                "drive_url": "",
                "created_at": 100.0,
                "updated_at": 100.0,
                "events": [],
                "routing": {},
            },
            {
                "id": "q-2",
                "name": "Antrean Kedua",
                "label": "",
                "status": "queued",
                "stage": "queued",
                "progress": 0,
                "error": "",
                "file_id": "q2",
                "drive_url": "",
                "created_at": 200.0,
                "updated_at": 200.0,
                "events": [],
                "routing": {},
            },
            {
                "id": "f-1",
                "name": "Gagal Ekstrak",
                "label": "",
                "status": "failed",
                "stage": "extracting",
                "progress": 0,
                "error": "Timeout AI",
                "file_id": "f1",
                "drive_url": "",
                "created_at": 300.0,
                "updated_at": 300.0,
                "events": [
                    {
                        "id": 1,
                        "stage": "extracting",
                        "status": "failed",
                        "detail": "Timeout AI",
                        "created_at": 1700000000.0,
                    }
                ],
                "routing": {},
            },
        ]
        self._start_patches()
        list_patch = patch.object(tu_service, "list_jobs", return_value=jobs)
        list_patch.start()
        self.addCleanup(list_patch.stop)
        tab = TuTasksTab()
        self.addCleanup(tab.deleteLater)

        self.assertIn("2 menunggu", tab.queue_label.text())
        self.assertIn("Antrean Pertama", tab.queue_label.text())

        # Job antre pertama punya posisi 1 dari 2.
        tab.jobs_table.selectRow(0)
        self.assertFalse(tab.queue_position_label.isHidden())
        self.assertEqual(tab.queue_position_label.text(), "Posisi antrean: 1 dari 2")

        # Job gagal menampilkan log peristiwa dan error.
        tab.jobs_table.selectRow(2)
        self.assertIn("Timeout AI", tab.events_box.toPlainText())
        self.assertEqual(tab.score_label.property("tone"), "neutral")

        retried: list[str] = []
        with patch.object(
            tu_service,
            "retry_job",
            side_effect=lambda jid: retried.append(jid) or dict(jobs[2]),
        ):
            tab.retry_selected()
        self.assertEqual(retried, ["f-1"])

        from PySide6.QtWidgets import QMessageBox

        import ui.pages.tu.tasks_tab as tasks_mod

        deleted: list[str] = []
        mock_box = MagicMock()
        mock_box.question.return_value = QMessageBox.StandardButton.Yes
        with (
            patch.object(tasks_mod, "QMessageBox", mock_box),
            patch.object(
                tu_service,
                "delete_job",
                side_effect=lambda jid: deleted.append(jid) or True,
            ),
        ):
            tab.jobs_table.selectRow(2)
            tab.delete_selected()
        self.assertEqual(deleted, ["f-1"])
        self.assertFalse(tab.is_drawer_open())

    # ------------------------------------------------------------------
    # Review: pewarnaan skor AI
    # ------------------------------------------------------------------
    def test_review_tab_colors_confidence_score_by_band(self) -> None:
        import copy as _copy

        from ui.pages.tu.review_tab import TuReviewTab

        cases = ((0.9, "success", "90%"), (0.75, "warn", "75%"), (0.5, "danger", "50%"))
        for score, tone, value in cases:
            job = _copy.deepcopy(REVIEW_JOB)
            job["result"]["confidence_score"] = score
            job["ocr_meta"]["ocr_quality_score"] = 0.98
            self._make_review_env(
                (patch.object(tu_service, "get_job", return_value=job),)
            )
            tab = TuReviewTab()
            self.addCleanup(tab.deleteLater)
            tab.load_job("job-1")
            self.assertEqual(tab.confidence_value_label.text(), value)
            self.assertEqual(tab.confidence_badge.property("tone"), tone)
            self.assertEqual(tab.confidence_bar.property("tone"), tone)
            self.assertEqual(tab.confidence_bar.value(), int(round(score * 100)))
            self.assertIn("Kualitas OCR 98%", tab.confidence_label.text())


if __name__ == "__main__":
    unittest.main()
