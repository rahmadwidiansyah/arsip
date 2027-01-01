"""Test Fase 4: token desain tunggal, skala huruf, jarak, radius, tabel 52px.

Semua nilai visual harus berasal dari design/tokens.json agar redesign bisa
diaudit tanpa menyisir QSS.
"""

from __future__ import annotations

import json
import os
import re
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

TOKENS_PATH = Path(__file__).resolve().parent.parent / "design" / "tokens.json"


def _tokens() -> dict:
    return json.loads(TOKENS_PATH.read_text(encoding="utf-8"))


class DesignTokenTests(unittest.TestCase):
    def test_token_desain_memuat_palet_skala_jarak_radius_dan_ukuran(self) -> None:
        tokens = _tokens()
        self.assertEqual(set(tokens["color"]), {"light", "dark"})
        # Palet terang dan gelap harus memuat kunci yang sama persis.
        self.assertEqual(
            sorted(tokens["color"]["light"]), sorted(tokens["color"]["dark"])
        )
        self.assertEqual(
            tokens["typography"]["scale"],
            {"title": 22, "section": 15, "body": 13, "caption": 12},
        )
        self.assertEqual(tokens["spacing"]["unit"], 4)
        self.assertEqual(tokens["radius"]["card"], 16)
        self.assertEqual(tokens["radius"]["control"], 10)
        self.assertEqual(tokens["radius"]["chip"], 999)
        self.assertEqual(tokens["layout"]["sidebar_width"], 232)
        self.assertEqual(tokens["layout"]["table_row_height"], 52)

    def test_theme_membaca_token_dan_tidak_menyimpan_hex_palet(self) -> None:
        from ui import theme

        tokens = _tokens()
        self.assertEqual(theme.PALETTES["light"], tokens["color"]["light"])
        self.assertEqual(theme.PALETTES["dark"], tokens["color"]["dark"])
        self.assertEqual(theme.ROW_HEIGHT, 52)
        self.assertEqual(theme.SIDEBAR_WIDTH, 232)
        self.assertEqual(theme.FONT_SCALE["title"], 22)

        source = Path(theme.__file__).read_text(encoding="utf-8")
        # QSS tidak boleh menyimpan hex warna palet: semua lewat token @nama.
        css_block = source.split('_STYLESHEET = """', 1)[1].split('"""', 1)[0]
        palette_hex = {
            value.upper()
            for mode in tokens["color"].values()
            for value in mode.values()
            if value.startswith("#")
        }
        found = {h.upper() for h in re.findall(r"#[0-9A-Fa-f]{6}\b", css_block)}
        self.assertEqual(found & palette_hex, set())

    def test_token_hilang_menghasilkan_pesan_jelas(self) -> None:
        from ui import theme

        with self.assertRaises(RuntimeError) as ctx:
            theme.load_design_tokens(Path("/tmp/tidak-ada-tokens.json"))
        self.assertIn("Token desain tidak dapat dibaca", str(ctx.exception))
        self.assertIn("OCR_ARSIP_DESIGN_TOKENS", str(ctx.exception))

        broken = Path("/tmp/opencode/tokens-rusak.json")
        broken.parent.mkdir(parents=True, exist_ok=True)
        broken.write_text('{"color": {"light": {}}}', encoding="utf-8")
        with self.assertRaises(RuntimeError) as ctx2:
            theme.load_design_tokens(broken)
        self.assertIn("tidak memuat palet light/dark", str(ctx2.exception))

    def test_stylesheet_memakai_skala_huruf_token_dan_radius_token(self) -> None:
        from ui.theme import build_stylesheet

        for mode in ("light", "dark"):
            css = build_stylesheet(mode)
            self.assertIn("font-size: 22px", css)
            self.assertIn("font-size: 15px", css)
            self.assertIn("font-size: 13px", css)
            self.assertIn("font-size: 12px", css)
            # Tidak ada sisa placeholder token ({nama}, @nama) di QSS.
            self.assertEqual(re.findall(r"\{[a-z_]+\}", css), [])
            self.assertEqual(re.findall(r"@[a-z_]+", css), [])
            # Skala hanya 22/15/13/12 plus angka display statistik/skor.
            sizes = {int(v) for v in re.findall(r"font-size:\s*(\d+)px", css)}
            self.assertEqual(sizes, {22, 15, 13, 12, 28, 24})
            # Radius kontrol 10 dan kartu 16 dipakai.
            self.assertIn("border-radius: 10px", css)
            self.assertIn("border-radius: 16px", css)

    def test_jarak_ui_kelipatan_empat(self) -> None:
        offenders: list[str] = []
        pattern = re.compile(r"set(?:Spacing|ContentsMargins)\(([^)]*)\)")
        for path in sorted((TOKENS_PATH.parent.parent / "ui").rglob("*.py")):
            text = path.read_text(encoding="utf-8")
            for match in pattern.finditer(text):
                raw = match.group(1)
                values = [part.strip() for part in raw.split(",")]
                for value in values:
                    if not re.fullmatch(r"-?\d+", value):
                        continue
                    number = int(value)
                    if number < 0:
                        continue
                    if number % 4 != 0:
                        offenders.append(f"{path.name}:{match.group(0)}")
                        break
        self.assertEqual(offenders, [], f"Jarak bukan kelipatan 4: {offenders}")


class TableAndPaginationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_paginator_membatasi_halaman_dan_memotong_data(self) -> None:
        from ui.widgets.pagination import Paginator

        pager = Paginator(page_size=2)
        self.addCleanup(pager.deleteLater)
        items = list(range(5))
        pager.set_total(len(items))
        self.assertEqual(pager.total_pages(), 3)
        self.assertEqual(pager.slice(items), [0, 1])
        self.assertFalse(pager.prev_button.isEnabled())
        self.assertTrue(pager.next_button.isEnabled())

        changed: list[int] = []
        pager.page_changed.connect(changed.append)
        pager.next_button.click()
        self.assertEqual(pager.page(), 2)
        self.assertEqual(pager.slice(items), [2, 3])
        self.assertEqual(changed, [2])

        pager.next_button.click()
        self.assertEqual(pager.page(), 3)
        self.assertEqual(pager.slice(items), [4])
        self.assertFalse(pager.next_button.isEnabled())
        self.assertIn("Halaman 3 / 3", pager.page_label.text())

        # Total menyusut: halaman aktif dijepit, bukan menunjuk halaman kosong.
        pager.set_total(1)
        self.assertEqual(pager.page(), 1)
        self.assertEqual(pager.total_pages(), 1)

    def test_tabel_tugas_memakai_tinggi_baris_52_dan_bisa_difokus_keyboard(self) -> None:
        from PySide6.QtCore import Qt

        from ui.pages.sekre.tasks_tab import SekreTasksTab
        from ui.pages.tu.tasks_tab import TuTasksTab
        from ui.theme import ROW_HEIGHT

        self.assertEqual(ROW_HEIGHT, 52)
        with (
            patch("modules.tu.service.service.list_jobs", return_value=[]),
            patch("modules.sekre.service.service.list_jobs", return_value=[]),
            patch("modules.sekre.service.service.list_bundles", return_value=[]),
        ):
            tu_tab = TuTasksTab()
            self.addCleanup(tu_tab.deleteLater)
            sekre_tab = SekreTasksTab()
            self.addCleanup(sekre_tab.deleteLater)
            try:
                sekre_tab._timer.stop()
            except Exception:  # noqa: BLE001
                pass
            self.assertEqual(
                tu_tab.jobs_table.verticalHeader().defaultSectionSize(), ROW_HEIGHT
            )
            self.assertEqual(
                sekre_tab.tasks_table.verticalHeader().defaultSectionSize(), ROW_HEIGHT
            )
            self.assertNotEqual(
                tu_tab.jobs_table.focusPolicy(), Qt.FocusPolicy.NoFocus
            )
            self.assertNotEqual(
                sekre_tab.tasks_table.focusPolicy(), Qt.FocusPolicy.NoFocus
            )

    def test_baris_tersimpan_dib_memakai_paginator_bersama(self) -> None:
        from ui.pages.tu.saved_rows_tab import TuSavedRowsTab
        from ui.theme import ROW_HEIGHT
        from ui.widgets.pagination import Paginator

        rows = [
            {
                "row_number": index + 1,
                "no_berkas": f"B-{index + 1}",
                "kode": "01",
                "uraian": f"Berkas {index + 1}",
                "tanggal": "2026-12-19",
                "jumlah": "1",
            }
            for index in range(3)
        ]
        with patch(
            "modules.tu.service.service.list_saved_rows",
            return_value={"rows": rows, "total": 3, "total_pages": 1},
        ):
            tab = TuSavedRowsTab()
            self.addCleanup(tab.deleteLater)
            self.assertIsInstance(tab.paginator, Paginator)
            self.assertEqual(tab.rows_table.rowCount(), 3)
            self.assertIn("3", tab.total_label.text())
            self.assertIn("Halaman 1 / 1", tab.page_label.text())
            self.assertEqual(
                tab.rows_table.verticalHeader().defaultSectionSize(), ROW_HEIGHT
            )


class ScreenshotTests(unittest.TestCase):
    """Render offscreen Terang/Gelap sebagai bukti visual (bukan uji perangkat)."""

    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    def test_render_beranda_terang_dan_gelap_1366x768(self) -> None:
        from PySide6.QtGui import QPixmap

        from ui.pages.home_page import HomePage
        from ui.theme import apply_theme

        out_dir = Path("/tmp/opencode/screenshots-fase4")
        out_dir.mkdir(parents=True, exist_ok=True)
        with (
            patch("core.engine.jobs.list_jobs", return_value=[]),
            patch(
                "core.engine.dib_export.get_output_state_from_db",
                return_value={"total_rows": 0, "last_row": None},
            ),
            patch("ui.pages.home_page.list_jobs", return_value=[], create=True),
        ):
            page = HomePage()
            self.addCleanup(page.deleteLater)
            page.resize(1134, 768)  # area konten: 1366 dikurangi sidebar 232
            for mode in ("light", "dark"):
                apply_theme(self.app, mode)
                page.refresh_summary()
                page.show()
                self.app.processEvents()
                pixmap = page.grab()
                self.assertIsInstance(pixmap, QPixmap)
                self.assertFalse(pixmap.isNull())
                self.assertGreater(pixmap.width(), 0)
                pixmap.save(str(out_dir / f"beranda-{mode}.png"))
                page.hide()
        apply_theme(self.app, "light")


if __name__ == "__main__":
    unittest.main()
