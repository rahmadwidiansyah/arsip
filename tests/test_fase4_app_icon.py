"""Test ikon aplikasi: sumber PNG, .ico Windows, paket .deb, dan pemakaian UI.

Ikon aplikasi memakai satu sumber `ui/assets/app-icon.png` (512px). Dari sumber
itu diturunkan `packaging/ocr-arsip.ico` (multi-ukuran, untuk exe Windows) dan
`packaging/ocr-arsip.png` (256px, hicolor Linux). `desktop/app.py` memasangnya
sebagai window icon sehingga taskbar/dock memakai ikon baru.
"""

from __future__ import annotations

import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "ui" / "assets" / "app-icon.png"
ICO = ROOT / "packaging" / "ocr-arsip.ico"
PNG256 = ROOT / "packaging" / "ocr-arsip.png"


def _ico_sizes(data: bytes) -> list[tuple[int, int]]:
    count = struct.unpack_from("<H", data, 4)[0]
    sizes = []
    for index in range(count):
        offset = 6 + index * 16
        width, height = struct.unpack_from("<BB", data, offset)
        sizes.append((width or 256, height or 256))
    return sizes


class AppIconTests(unittest.TestCase):
    def test_aset_ikon_ada_dengan_ukuran_yang_benar(self) -> None:
        from PIL import Image

        self.assertTrue(SOURCE.is_file())
        self.assertTrue(ICO.is_file())
        self.assertTrue(PNG256.is_file())
        with Image.open(SOURCE) as image:
            self.assertEqual(image.size, (512, 512))
            self.assertEqual(image.mode, "RGBA")
        with Image.open(PNG256) as image:
            self.assertEqual(image.size, (256, 256))

    def test_ico_windows_multiukuran(self) -> None:
        sizes = _ico_sizes(ICO.read_bytes())
        # Windows memakai 16/24/32 (taskbar kecil), 48/64 (Explorer), 256 (besar).
        for expected in (16, 24, 32, 48, 64, 128, 256):
            self.assertIn((expected, expected), sizes)

    def test_spek_dan_paket_deb_memakai_ikon_baru(self) -> None:
        spec = (ROOT / "packaging" / "ocr-arsip.spec").read_text(encoding="utf-8")
        self.assertIn("ocr-arsip.ico", spec)
        nfpm = (ROOT / "packaging" / "nfpm.yaml.template").read_text(encoding="utf-8")
        self.assertIn("packaging/ocr-arsip.png", nfpm)
        self.assertIn("hicolor/256x256/apps/ocr-arsip.png", nfpm)
        desktop = (ROOT / "packaging" / "ocr-arsip.desktop").read_text(encoding="utf-8")
        self.assertIn("Icon=ocr-arsip", desktop)
        # Ikon SVG lama sudah diganti ikon raster baru.
        self.assertFalse((ROOT / "packaging" / "ocr-arsip.svg").exists())

    def test_aplikasi_memasang_window_icon_dari_aset(self) -> None:
        source = (ROOT / "desktop" / "app.py").read_text(encoding="utf-8")
        self.assertIn("_apply_app_icon", source)
        self.assertIn("app-icon.png", source)
        self.assertIn("setWindowIcon", source)


if __name__ == "__main__":
    unittest.main()
