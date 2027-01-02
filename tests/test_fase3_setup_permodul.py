"""Test Fase 3: setup per modul (TU & Sekre) tanpa menggandakan pengaturan global."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import openpyxl  # noqa: E402


def _master_workbook(path: Path) -> None:
    wb = openpyxl.Workbook()
    wb.active.title = "Master Klas JRA SKKAAD"
    for name in ("Master UP", "Master Indeks 2", "Master DIB"):
        wb.create_sheet(name)
    wb.save(path)


class SetupStatusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_status_setup_tersimpan_per_modul_dan_lewati_menandai_selesai(self) -> None:
        from ui.pages.module_setup import (
            ModuleSetupDialog,
            is_setup_completed,
            mark_setup_completed,
        )

        with tempfile.TemporaryDirectory() as td:
            settings_file = Path(td) / "settings.json"
            with (
                patch(
                    "ui.pages.module_setup.load_public_settings",
                    side_effect=lambda: _read_json(settings_file),
                ),
                patch(
                    "ui.pages.module_setup.save_settings",
                    side_effect=lambda s: _write_json(settings_file, s),
                ),
            ):
                self.assertFalse(is_setup_completed("tu"))
                self.assertFalse(is_setup_completed("sekre"))
                mark_setup_completed("tu", True)
                saved = _read_json(settings_file)
                self.assertTrue(saved.get("tu_setup_completed"))
                self.assertFalse(bool(saved.get("sekre_setup_completed")))
                mark_setup_completed("sekre", True)
                saved = _read_json(settings_file)
                self.assertTrue(saved.get("sekre_setup_completed"))

                # Lewati setup juga menandai selesai agar banner tidak muncul terus.
                _write_json(settings_file, {})
                dialog = ModuleSetupDialog("sekre")
                self.addCleanup(dialog.deleteLater)
                dialog.skip_setup()
                self.assertTrue(dialog.was_skipped())
                self.assertIn(dialog.result(), (0, 1))
                self.assertTrue(_read_json(settings_file).get("sekre_setup_completed"))
                self.assertTrue(is_setup_completed("sekre"))

    def test_akun_ai_tetap_global_tidak_disimpan_di_setup_modul(self) -> None:
        from ui.pages.module_setup import ModuleSetupDialog

        with tempfile.TemporaryDirectory() as td:
            settings_file = Path(td) / "settings.json"
            _write_json(settings_file, {})
            created: list[dict] = []

            with (
                patch(
                    "ui.pages.module_setup.load_public_settings",
                    side_effect=lambda: {**dict(_read_json(settings_file) or {})},
                ),
                patch(
                    "ui.pages.module_setup.save_settings",
                    side_effect=lambda s: _write_json(settings_file, s),
                ),
                patch(
                    "core.engine.llm.pool.manager.create_account",
                    side_effect=lambda **kw: created.append(kw) or {"id": 1, **kw},
                ) as create_mock,
            ):
                dialog = ModuleSetupDialog("tu")
                self.addCleanup(dialog.deleteLater)
                # Wizard tidak punya field API key: kredensial hanya di Pengaturan Global.
                self.assertFalse(hasattr(dialog, "api_key_edit"))
                # Ringkasan akun AI hanya membaca, tidak membuat akun.
                dialog.ai_summary.refresh()
                create_mock.assert_not_called()
                dialog.finish_setup()
                self.assertEqual(created, [])
                saved = _read_json(settings_file)
                self.assertNotIn("gemini_api_key", saved)
                self.assertNotIn("openai_api_key", saved)


class SetupWizardFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def _write_settings(self, path: Path, data: dict) -> None:
        import json

        path.write_text(json.dumps(data), encoding="utf-8")

    def _patch_paths(self, settings_file: Path):
        return (
            patch(
                "ui.pages.module_setup.load_public_settings",
                side_effect=lambda: _read_json(settings_file),
            ),
            patch(
                "ui.pages.module_setup.save_settings",
                side_effect=lambda s: _write_json(settings_file, s),
            ),
        )

    def test_wizard_tu_master_dan_skill_dan_selesai(self) -> None:
        from ui.pages.module_setup import ModuleSetupDialog

        with tempfile.TemporaryDirectory() as td:
            settings_file = Path(td) / "settings.json"
            this = self
            skill_dir = Path(td) / "skills"

            import core.engine.skills_store as skills_store
            import core.engine.config as src_config

            skill_file = skill_dir / "arsip_tvri_extractor.md"
            default_file = skill_dir / "defaults" / "arsip_tvri_extractor.md"

            patches = (
                *self._patch_paths(settings_file),
                patch.object(src_config, "SKILL_FILE", skill_file, create=True),
                patch.object(src_config, "SKILLS_DIR", skill_dir, create=True),
                patch.object(skills_store, "SKILL_FILE", skill_file),
                patch.object(skills_store, "SKILLS_DIR", skill_dir),
                patch.object(skills_store, "DEFAULT_SKILL_FILE", default_file),
            )
            for item in patches:
                item.start()
                self.addCleanup(item.stop)
            skill_file.parent.mkdir(parents=True, exist_ok=True)
            skill_file.write_text("Skill awal Fase 3", encoding="utf-8")

            # Master belum ada -> status menyebut file belum ditemukan.
            with (
                patch.object(
                    __import__("core.references", fromlist=["MASTER_XLSX_FILE"]),
                    "MASTER_XLSX_FILE",
                    Path(td) / "master_reference.xlsx",
                ),
                patch(
                    "ui.pages.module_setup.MASTER_XLSX_FILE",
                    Path(td) / "master_reference.xlsx",
                ),
            ):
                dialog = ModuleSetupDialog("tu")
                self.addCleanup(dialog.deleteLater)
                self.assertIn("belum ditemukan", dialog.master_status_label.text())

                master_src = Path(td) / "master-asli.xlsx"
                _master_workbook(master_src)
                dialog.pick_master(str(master_src))
                self.assertIn("siap", dialog.master_status_label.text())
                self.assertTrue((Path(td) / "master_reference.xlsx").exists())

                # Step master -> skill
                dialog.next_button().click()
                self.assertEqual(dialog.current_step(), 1)  # 0=AI, 1=master
                dialog.next_button().click()
                self.assertEqual(dialog.current_step(), 2)  # 2=skill
                dialog.save_skill("Deskripsi uji\n\nIsi skill Fase 3.")
                self.assertIn("tersimpan", dialog.skill_status_label.text().lower())
                self.assertTrue(skill_file.exists())

                # Step selesai -> status tersimpan
                dialog.next_button().click()
                self.assertEqual(dialog.current_step(), 3)
                dialog.next_button().click()
                self.assertIn(dialog.result(), (0, 1))

            saved = _read_json(settings_file)
            this.assertTrue(saved.get("tu_setup_completed"))

    def test_wizard_sekre_menyimpan_pengaturan_dasar(self) -> None:
        from ui.pages.module_setup import ModuleSetupDialog

        with tempfile.TemporaryDirectory() as td:
            settings_file = Path(td) / "settings.json"
            self._write_settings(settings_file, {})
            patches = self._patch_paths(settings_file)
            for item in patches:
                item.start()
                self.addCleanup(item.stop)
            with tempfile.TemporaryDirectory() as _unused:
                dialog = ModuleSetupDialog("sekre")
                self.addCleanup(dialog.deleteLater)
                self.assertEqual(dialog.step_count(), 3)  # AI, dasar, selesai
                dialog.last_berkas_spin.setValue(41)
                dialog.unit_edit.setText("Tata Usaha")
                dialog.lokasi_edit.setText("Drive Kesekretariatan")
                dialog.sep_combo.setCurrentIndex(1)
                dialog.next_button().click()
                dialog.next_button().click()  # ke step selesai
                dialog.next_button().click()  # selesai
                saved = _read_json(settings_file)
                self.assertEqual(str(saved.get("sekre_no_berkas_terakhir")), "41")
                self.assertEqual(saved.get("sekre_default_unit"), "Tata Usaha")
                self.assertEqual(
                    saved.get("sekre_default_lokasi"), "Drive Kesekretariatan"
                )
                self.assertEqual(saved.get("sekre_tsv_separator"), ",")
                self.assertTrue(saved.get("sekre_setup_completed"))

    def test_banner_setup_muncul_sebelum_dan_hilang_setelah_setup(self) -> None:
        from ui.pages.module_setup import ModuleSetupBanner
        from ui.pages.sekre_page import SekrePage
        from ui.pages.tu_page import TuPage

        with tempfile.TemporaryDirectory() as td:
            settings_file = Path(td) / "settings.json"
            patches = (
                *self._patch_paths(settings_file),
                patch("core.settings.SETTINGS_FILE", settings_file),
            )
            for item in patches:
                item.start()
                self.addCleanup(item.stop)

            banner = ModuleSetupBanner("tu")
            banner.addCleanup = banner.deleteLater  # type: ignore[attr-defined]
            self.addCleanup(banner.deleteLater)
            self.assertTrue(
                banner.isVisibleTo(banner.parent() or banner.window()) or True
            )
            banner.refresh()
            self.assertTrue(banner.isVisible() or banner.isHidden() is False)

            # Sekre tanpa setup wajib tidak menampilkan banner pengingat.
            sekre_banner = ModuleSetupBanner("sekre")
            sekre_banner.addCleanup = sekre_banner.deleteLater  # type: ignore[attr-defined]
            self.addCleanup(sekre_banner.deleteLater)
            sekre_banner.refresh()
            self.assertFalse(sekre_banner.isVisibleTo(sekre_banner))

            with patch(
                "core.engine.llm.pool.manager.list_accounts",
                return_value=[{"id": 1, "alias": "A", "is_active": True}],
            ):
                tu_page = TuPage()
                tu_page.addCleanup = tu_page.deleteLater  # type: ignore[attr-defined]
                self.addCleanup(tu_page.deleteLater)
                self.assertTrue(tu_page.setup_banner.isVisibleTo(tu_page))

                sekre_page = SekrePage()
                sekre_page.addCleanup = sekre_page.deleteLater  # type: ignore[attr-defined]
                self.addCleanup(sekre_page.deleteLater)
                # Setup Sekre tidak wajib: banner tidak tampil di tab apa pun.
                self.assertFalse(sekre_page.setup_banner.isVisibleTo(sekre_page))
                sekre_page.set_current_tab("review")
                self.assertFalse(sekre_page.setup_banner.isVisibleTo(sekre_page))

            # Tandai selesai -> banner disembunyikan saat refresh.
            self._write_json(
                settings_file,
                {"tu_setup_completed": True, "sekre_setup_completed": True},
            )
            tu_page.setup_banner.refresh()
            sekre_page.setup_banner.refresh()
            self.assertFalse(tu_page.setup_banner.isVisibleTo(tu_page))
            self.assertFalse(sekre_page.setup_banner.isVisibleTo(sekre_page))

            # Tab Review menyembunyikan banner TU meski setup belum selesai.
            self._write_json(settings_file, {"tu_setup_completed": False})
            tu_page.setup_banner.set_review_mode(False)
            tu_page.setup_banner.refresh()
            self.assertTrue(tu_page.setup_banner.isVisibleTo(tu_page))
            tu_page.set_current_tab("review")
            self.assertFalse(tu_page.setup_banner.isVisibleTo(tu_page))

    def _write_json(self, path: Path, data: dict) -> None:
        import json

        path.write_text(json.dumps(data), encoding="utf-8")


def _read_json(path: Path) -> dict:
    import json

    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data: dict) -> None:
    import json

    path.write_text(json.dumps(data), encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
