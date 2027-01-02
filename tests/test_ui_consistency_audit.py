"""Regression test audit konsistensi visual UI (tema, state hover, label ID)."""

from __future__ import annotations

import os
import re
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)

from modules.sekre.service import service as sekre_service  # noqa: E402
from modules.tu import service as tu_service  # noqa: E402
from ui.pages.humas_page import HumasPage  # noqa: E402
from ui.pages.sekre.tasks_tab import SekreTasksTab  # noqa: E402
from core.engine import stages as stage_map  # noqa: E402
from ui.pages.tu.tasks_tab import (  # noqa: E402
    TuTasksTab,
    _stage_text,
    _status_text,
)
from ui.theme import (  # noqa: E402
    PALETTES,
    _STYLESHEET,
    active_palette,
    apply_theme,
    build_stylesheet,
    log_level_color,
)
from ui.widgets.new_job_dialog import NewJobDialog  # noqa: E402
from ui.widgets.row_hover import install_table_row_hover  # noqa: E402


def _hex_luminance(value: str) -> float:
    raw = value.lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    channels = []
    for i in (0, 2, 4):
        c = int(raw[i : i + 2], 16) / 255.0
        channels.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def _contrast(fg: str, bg: str) -> float:
    a, b = _hex_luminance(fg), _hex_luminance(bg)
    if a < b:
        a, b = b, a
    return (a + 0.05) / (b + 0.05)


class UiConsistencyAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        apply_theme(cls.app, "light")

    # ------------------------------------------------------------------
    # Token & QSS
    # ------------------------------------------------------------------
    def test_palettes_expose_same_tokens_and_readable_contrast(self) -> None:
        self.assertEqual(set(PALETTES["light"]), set(PALETTES["dark"]))

        solid_pairs = [
            ("warn_solid", "on_warn_solid"),
            ("warn_solid_hover", "on_warn_solid"),
            ("success_solid", "on_success_solid"),
            ("success_solid_hover", "on_success_solid"),
            ("danger_solid", "on_danger_solid"),
            ("danger_solid_hover", "on_danger_solid"),
        ]
        text_pairs = [
            ("ink", "card"),
            ("muted", "card"),
            ("subtle", "card"),
            ("accent", "on_primary"),
            ("table_header", "table_header_text"),
            ("accent_soft", "accent_soft_text"),
            ("success_soft", "success_text"),
            ("warn_bg", "warn_text"),
            ("danger_soft", "danger"),
            ("sidebar_text", "sidebar"),
            ("sidebar_muted", "sidebar"),
            ("action_green", "action_icon"),
            ("action_teal", "action_icon"),
            ("action_red", "action_icon"),
            ("warn_border", "warn_text"),
        ]
        for mode, palette in PALETTES.items():
            for fg, bg in solid_pairs + text_pairs:
                ratio = _contrast(palette[fg], palette[bg])
                self.assertGreaterEqual(
                    ratio,
                    4.5,
                    f"Kontras {mode} {fg}/{bg} hanya {ratio:.2f}",
                )

    def test_stylesheet_uses_tokens_only_and_audit_rules(self) -> None:
        # Warna wajib lewat token palet, bukan hex/rgba literal di QSS.
        self.assertEqual(re.findall(r"#[0-9A-Fa-f]{3,8}\b", _STYLESHEET), [])
        self.assertEqual(re.findall(r"rgba?\([^)]*\)", _STYLESHEET), [])

        for mode in ("light", "dark"):
            css = build_stylesheet(mode)
            # Chip/pil memakai radius penuh dari token; kontrol lain tetap 10px.
            self.assertRegex(
                css,
                r'QPushButton\[chip="true"\]\s*\{[^}]*border-radius:\s*999px;',
            )
            self.assertIn('QLineEdit[invalid="true"]', css)
            self.assertIn('QPushButton[tableAction="true"]', css)
            self.assertIn('QFrame[card="true"] QTableWidget', css)
            self.assertIn("QComboBox QAbstractItemView::item", css)
            self.assertRegex(
                css,
                r'QPushButton\[nav="true"\]\s*\{[^}]*border-radius:\s*17px;',
            )
            self.assertRegex(
                css,
                r'QPushButton\[tableAction="true"\]\s*\{[^}]*border-radius:\s*8px;',
            )
            self.assertNotIn("@warn_solid", css)

    def test_tu_stage_and_status_display_mapping_is_indonesian(self) -> None:
        # Pemetaan tahap resmi: Unduh → OCR → AI → Validasi.
        self.assertEqual(_stage_text("downloading"), "Unduh")
        self.assertEqual(_stage_text("extracting"), "OCR")
        self.assertEqual(_stage_text("analyzing"), "AI")
        self.assertEqual(_stage_text("validating"), "Validasi")
        self.assertEqual(_stage_text("queued"), "Antre")
        self.assertEqual(_stage_text("review"), "Perlu review")
        self.assertEqual(_stage_text("completed"), "Selesai")
        self.assertEqual(_stage_text(""), "-")
        # Tahap tak dikenal tidak lagi menampilkan identifier mentah.
        self.assertEqual(_stage_text("tahap_baru"), stage_map.LABEL_UNKNOWN_STAGE)
        self.assertEqual(_status_text("running"), "Diproses")
        self.assertEqual(_status_text("completed"), "Selesai")
        # Identifier internal tidak boleh berubah.
        self.assertEqual(
            set(stage_map.STAGE_LABELS)
            >= {"queued", "downloading", "extracting", "validating"},
            True,
        )

    def test_stage_map_covers_all_constants_and_unknown_is_not_download(self) -> None:
        """Semua STAGE_* terpetakan; tahap tak dikenal tidak jatuh ke 'Unduh'."""
        from core.engine import jobs as jobs_mod

        constants = {
            value
            for name, value in vars(jobs_mod).items()
            if name.startswith("STAGE_") and isinstance(value, str)
        }
        self.assertTrue(constants)
        missing = constants - set(stage_map.STAGE_LABELS)
        self.assertEqual(missing, set())
        self.assertEqual(stage_map.stage_index("tahap_aneh"), stage_map.STAGE_NONE)
        self.assertEqual(
            stage_map.stage_label("tahap_aneh"), stage_map.LABEL_UNKNOWN_STAGE
        )
        # Semua nilai STAGE_* punya indeks langkah yang valid.
        for value in constants:
            index = stage_map.stage_index(value)
            self.assertTrue(
                index == stage_map.STAGE_NONE or 0 <= index <= stage_map.STAGE_ALL_DONE,
                f"{value} -> {index}",
            )
        self.assertEqual(stage_map.stage_label(jobs_mod.STAGE_SAVING), "Validasi")
        self.assertEqual(stage_map.stage_index(jobs_mod.STAGE_SAVING), 3)
        self.assertEqual(
            stage_map.stage_index(jobs_mod.STAGE_REVIEW), stage_map.STAGE_ALL_DONE
        )
        self.assertEqual(
            stage_map.stage_index(jobs_mod.STAGE_COMPLETED), stage_map.STAGE_ALL_DONE
        )
        self.assertEqual(stage_map.stage_states("running", "analyzing")[2], "active")
        self.assertEqual(stage_map.stage_states("failed", "ocr")[1], "failed")
        self.assertEqual(
            stage_map.stage_states("completed", "completed"),
            ("done", "done", "done", "done"),
        )

    # ------------------------------------------------------------------
    # TU tasks tab: label tahap, aksi, hover baris
    # ------------------------------------------------------------------
    def _jobs_fixture(self):
        return [
            {
                "id": "job-run",
                "name": "Dokumen Proses",
                "label": "",
                "status": "running",
                "stage": "extracting",
                "progress": 45,
                "error": "",
                "file_id": "f1",
                "drive_url": "",
                "created_at": 300.0,
                "updated_at": 301.0,
                "events": [
                    {
                        "stage": "extracting",
                        "status": "running",
                        "detail": "Data uji",
                        "created_at": 300.0,
                    }
                ],
                "routing": {},
            },
            {
                "id": "job-review",
                "name": "Dokumen Review",
                "label": "",
                "status": "review",
                "stage": "review",
                "progress": 50,
                "error": "",
                "file_id": "f2",
                "drive_url": "",
                "created_at": 200.0,
                "updated_at": 201.0,
                "events": [
                    {
                        "stage": "review",
                        "status": "review",
                        "detail": "Data uji",
                        "created_at": 200.0,
                    }
                ],
                "routing": {},
            },
            {
                "id": "job-done",
                "name": "Dokumen Selesai",
                "label": "",
                "status": "completed",
                "stage": "completed",
                "progress": 100,
                "error": "",
                "file_id": "f3",
                "drive_url": "",
                "created_at": 100.0,
                "updated_at": 101.0,
                "events": [
                    {
                        "stage": "completed",
                        "status": "completed",
                        "detail": "Data uji",
                        "created_at": 100.0,
                    }
                ],
                "routing": {},
            },
        ]

    def test_tu_tasks_shows_indonesian_stage_labels_actions_and_log(self) -> None:
        jobs = self._jobs_fixture()
        with (
            patch.object(tu_service, "list_jobs", return_value=jobs),
            patch.object(
                tu_service,
                "get_job",
                side_effect=lambda jid: next((j for j in jobs if j["id"] == jid), None),
            ),
        ):
            tab = TuTasksTab()
            self.addCleanup(tab.deleteLater)
            tab._timer.stop()

            rows = {}
            for row in range(tab.jobs_table.rowCount()):
                name_item = tab.jobs_table.item(row, 0)
                rows[str(name_item.data(Qt.ItemDataRole.UserRole))] = row

            self.assertEqual(
                tab.jobs_table.item(rows["job-run"], 2).text(),
                "OCR",
            )
            self.assertEqual(
                tab.jobs_table.item(rows["job-review"], 2).text(),
                "Perlu review",
            )
            self.assertEqual(
                tab.jobs_table.item(rows["job-done"], 2).text(),
                "Selesai",
            )

            action_texts = {}
            for jid, row in rows.items():
                cell = tab.jobs_table.cellWidget(row, 5)
                buttons = cell.findChildren(QPushButton)
                action_texts[jid] = buttons[0].text()
                self.assertTrue(buttons[0].property("tableAction"))
            self.assertEqual(action_texts["job-review"], "Tinjau")
            self.assertEqual(action_texts["job-done"], "Pratinjau")

            tab.jobs_table.selectRow(rows["job-run"])
            self.assertEqual(tab.stage_label.text(), "Tahap: OCR (45%)")
            log_text = tab.events_box.toPlainText()
            self.assertIn("[Info] OCR Data uji", log_text)
            self.assertNotIn("extracting", log_text)

            tab.jobs_table.selectRow(rows["job-review"])
            self.assertEqual(tab.review_btn.text(), "Tinjau")
            self.assertIn("[Peringatan] Data uji", tab.events_box.toPlainText())
            self.assertNotIn(
                "Perlu review Perlu review",
                tab.events_box.toPlainText(),
            )

            tab.jobs_table.selectRow(rows["job-done"])
            self.assertEqual(tab.preview_btn.text(), "Pratinjau")
            self.assertIn("[Info] Data uji", tab.events_box.toPlainText())
            self.assertNotIn("Selesai Selesai", tab.events_box.toPlainText())

    def test_tu_tasks_action_row_shows_only_relevant_buttons(self) -> None:
        """Satu baris aksi: Hapus di kiri, aksi utama di kanan, sisanya disembunyikan."""
        jobs = [
            {**self._jobs_fixture()[0], "status": "running"},
            {
                **self._jobs_fixture()[0],
                "id": "job-queued",
                "status": "queued",
                "stage": "queued",
            },
            {**self._jobs_fixture()[1]},
            {**self._jobs_fixture()[2]},
            {
                **self._jobs_fixture()[0],
                "id": "job-fail",
                "status": "failed",
                "stage": "extracting",
                "error": "Timeout",
            },
            {
                **self._jobs_fixture()[0],
                "id": "job-cancel",
                "status": "cancelled",
                "stage": "queued",
            },
        ]
        with patch.object(tu_service, "list_jobs", return_value=jobs):
            tab = TuTasksTab()
            self.addCleanup(tab.deleteLater)
            tab._timer.stop()
            tab.resize(1200, 800)
            tab.show()
            self.app.processEvents()

            expected = {
                "job-run": (["Batalkan"], "Batalkan"),
                "job-queued": (["Batalkan"], "Batalkan"),
                "job-review": (["Ulangi", "Simpan Langsung", "Tinjau"], "Tinjau"),
                "job-done": (["Ulangi", "Pratinjau"], "Pratinjau"),
                "job-fail": (["Ulangi"], "Ulangi"),
                "job-cancel": (["Ulangi"], "Ulangi"),
            }
            rows = {}
            for row in range(tab.jobs_table.rowCount()):
                item = tab.jobs_table.item(row, 0)
                rows[str(item.data(Qt.ItemDataRole.UserRole))] = row

            for job_id, (visible, primary) in expected.items():
                tab.jobs_table.selectRow(rows[job_id])
                self.app.processEvents()
                # Urutan tombol dibaca dari layout, bukan urutan dict.
                texts = []
                for index in range(tab.action_row.count()):
                    widget = tab.action_row.itemAt(index).widget()
                    if widget is None or widget.isHidden():
                        continue
                    if widget is tab.delete_btn:
                        continue
                    texts.append(widget.text())
                self.assertEqual(texts, visible, job_id)
                # Hapus selalu ada, terpisah di kiri baris.
                self.assertFalse(tab.delete_btn.isHidden())
                self.assertIs(tab.action_row.itemAt(0).widget(), tab.delete_btn, job_id)
                # Aksi utama menempati posisi paling kanan.
                last = tab.action_row.itemAt(tab.action_row.count() - 1).widget()
                self.assertIsNotNone(last, job_id)
                self.assertEqual(last.text(), primary, job_id)
            tab.hide()

    def test_tu_stage_strip_uses_semantic_tokens(self) -> None:
        """Selesai=sukses, berjalan=proses, gagal=gagal pada badge tahap."""
        jobs = [
            {**self._jobs_fixture()[0]},
            {**self._jobs_fixture()[2]},
            {
                **self._jobs_fixture()[0],
                "id": "job-fail",
                "status": "failed",
                "stage": "analyzing",
                "error": "Timeout",
            },
        ]
        with patch.object(tu_service, "list_jobs", return_value=jobs):
            tab = TuTasksTab()
            self.addCleanup(tab.deleteLater)
            tab._timer.stop()
            rows = {}
            for row in range(tab.jobs_table.rowCount()):
                item = tab.jobs_table.item(row, 0)
                rows[str(item.data(Qt.ItemDataRole.UserRole))] = row

            tab.jobs_table.selectRow(rows["job-run"])
            states = [b.property("state") for b in tab._stage_badges]
            self.assertEqual(states, ["done", "active", "pending", "pending"])
            self.assertEqual(tab._stage_badges[0].property("tone"), "success")
            self.assertEqual(tab._stage_badges[1].property("tone"), "accent")

            tab.jobs_table.selectRow(rows["job-fail"])
            states = [b.property("state") for b in tab._stage_badges]
            self.assertEqual(states, ["done", "done", "failed", "pending"])
            self.assertEqual(tab._stage_badges[2].property("tone"), "danger")

            tab.jobs_table.selectRow(rows["job-done"])
            self.assertEqual(
                [b.property("state") for b in tab._stage_badges],
                ["done", "done", "done", "done"],
            )

    def test_tu_event_log_labels_levels_and_colors(self) -> None:
        """Baris log memakai label + warna info/peringatan/gagal."""
        jobs = [
            {
                **self._jobs_fixture()[0],
                "id": "job-mix",
                "status": "failed",
                "error": "Timeout AI",
                "events": [
                    {
                        "stage": "extracting",
                        "status": "running",
                        "detail": "Mulai",
                        "created_at": 1.0,
                    },
                    {
                        "stage": "extracting",
                        "status": "review",
                        "detail": "Perlu dicek",
                        "created_at": 2.0,
                    },
                    {
                        "stage": "extracting",
                        "status": "failed",
                        "detail": "Timeout AI",
                        "created_at": 3.0,
                    },
                ],
            }
        ]
        with patch.object(tu_service, "list_jobs", return_value=jobs):
            tab = TuTasksTab()
            self.addCleanup(tab.deleteLater)
            tab._timer.stop()
            tab.jobs_table.selectRow(0)
            text = tab.events_box.toPlainText()
            self.assertIn("[Info] OCR Mulai", text)
            self.assertIn("[Peringatan] OCR Perlu dicek", text)
            self.assertIn("[Gagal] OCR Timeout AI", text)
            html = tab.events_box.document().toHtml().lower()
            self.assertIn(log_level_color("info").lower(), html)
            self.assertIn(log_level_color("peringatan").lower(), html)
            self.assertIn(log_level_color("gagal").lower(), html)

    def test_tu_score_below_threshold_is_warning(self) -> None:
        job = {**self._jobs_fixture()[1], "result": {"confidence_score": 0.55}}
        with patch.object(tu_service, "list_jobs", return_value=[job]):
            tab = TuTasksTab()
            self.addCleanup(tab.deleteLater)
            tab._timer.stop()
            tab.jobs_table.selectRow(0)
            self.assertEqual(tab.score_label.property("tone"), "warn")
            self.assertIn("keyakinan rendah", tab.score_label.text().lower())

    def test_table_row_hover_controller_highlights_and_clears_row(self) -> None:
        table = QTableWidget(2, 2)
        self.addCleanup(table.deleteLater)
        for row in range(2):
            for col in range(2):
                table.setItem(row, col, QTableWidgetItem(f"{row},{col}"))
        table.resize(320, 160)
        table.show()
        self.app.processEvents()
        install_table_row_hover(table)

        target = table.visualItemRect(table.item(1, 0)).center()
        viewport = table.viewport()
        move = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(target),
            QPointF(viewport.mapToGlobal(target)),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        QApplication.sendEvent(viewport, move)
        self.app.processEvents()
        color = table.item(1, 0).background().color().name().lower()
        self.assertEqual(color, active_palette()["row_hover"].lower())
        self.assertEqual(
            table.item(0, 0).background().style(),
            Qt.BrushStyle.NoBrush,
        )

        # Hover pindah saat baris lama terseleksi: background hover lama
        # wajib dibersihkan agar tidak tersisa setelah seleksi dilepas.
        table.selectRow(1)
        target0 = table.visualItemRect(table.item(0, 0)).center()
        move0 = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(target0),
            QPointF(viewport.mapToGlobal(target0)),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        QApplication.sendEvent(viewport, move0)
        self.app.processEvents()
        self.assertEqual(
            table.item(1, 0).background().style(),
            Qt.BrushStyle.NoBrush,
        )
        self.assertEqual(
            table.item(0, 0).background().color().name().lower(),
            active_palette()["row_hover"].lower(),
        )

        table.clearSelection()
        QApplication.sendEvent(viewport, QEvent(QEvent.Type.Leave))
        self.app.processEvents()
        self.assertEqual(
            table.item(0, 0).background().style(),
            Qt.BrushStyle.NoBrush,
        )
        table.close()

    # ------------------------------------------------------------------
    # Sekre tasks: kolom Aksi, tombol aksi ganda, label Indonesia
    # ------------------------------------------------------------------
    def test_sekre_tasks_action_column_fits_labels_and_has_no_duplicate_cta(
        self,
    ) -> None:
        jobs = [
            {
                "id": "sekre-job-1",
                "name": "Surat Review",
                "status": "review",
                "progress": 50,
                "result": {},
                "created_at": 300.0,
                "updated_at": 301.0,
            }
        ]
        saved = [
            {
                "id": 1,
                "agenda_number": 1898,
                "no_berkas": 1,
                "source_name": "surat_agenda_1898.pdf",
                "hal": "Pemberkasan naskah program",
                "sync_status": "sent",
                "state": "completed",
            }
        ]
        with (
            patch.object(sekre_service, "list_jobs", return_value=jobs),
            patch.object(sekre_service, "list_bundles", return_value=saved),
        ):
            tab = SekreTasksTab()
            self.addCleanup(tab.deleteLater)
            tab._timer.stop()

            self.assertFalse(hasattr(tab, "new_job_btn"))
            self.assertGreaterEqual(tab.tasks_table.columnWidth(4), 200)

            review_buttons = tab.tasks_table.cellWidget(0, 4).findChildren(QPushButton)
            self.assertTrue(review_buttons)
            self.assertEqual(review_buttons[0].text(), "Tinjau")
            self.assertTrue(review_buttons[0].property("tableAction"))

            saved_buttons = tab.tasks_table.cellWidget(1, 4).findChildren(QPushButton)
            labels = [b.text() for b in saved_buttons]
            self.assertEqual(labels, ["Kirim ulang", "Hapus"])
            for button in saved_buttons:
                self.assertTrue(button.property("tableAction"))

    # ------------------------------------------------------------------
    # Dialog Tugas Baru: empty state + field invalid
    # ------------------------------------------------------------------
    def test_new_job_dialog_empty_state_and_invalid_row_styling(self) -> None:
        dialog = NewJobDialog(parent=None, module="tu")
        self.addCleanup(dialog.deleteLater)
        dialog.show()
        self.app.processEvents()

        self.assertFalse(dialog._empty_rows_label.isHidden())
        dialog.add_drive_row()
        self.assertTrue(dialog._empty_rows_label.isHidden())

        row = dialog._rows[0]
        row.set_error("Tautan Google Drive wajib diisi.")
        self.assertTrue(row.url_edit.property("invalid"))
        self.assertFalse(row.error_label.isHidden())
        row.set_error("")
        self.assertFalse(row.url_edit.property("invalid"))
        dialog.close()

    # ------------------------------------------------------------------
    # Humas & dead code
    # ------------------------------------------------------------------
    def test_humas_helper_text_fits_inside_card_when_wrapped(self) -> None:
        page = HumasPage()
        self.addCleanup(page.deleteLater)
        page.resize(420, 300)
        page.show()
        self.app.processEvents()

        helper = next(
            label
            for label in page.findChildren(QLabel)
            if "Modul Humas" in label.text()
        )
        card = helper.parentWidget()
        self.assertTrue(helper.wordWrap())
        self.assertGreaterEqual(helper.height(), helper.heightForWidth(helper.width()))
        self.assertLessEqual(
            helper.geometry().bottom(),
            card.contentsRect().bottom(),
        )
        page.close()

    def test_unused_placeholder_module_removed(self) -> None:
        repo = Path(__file__).resolve().parents[1]
        self.assertFalse((repo / "ui" / "pages" / "placeholder.py").exists())
        from ui import icons

        self.assertNotIn("dashboard", icons._ICON_PATHS)


if __name__ == "__main__":
    unittest.main()
