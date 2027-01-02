"""Test batas arsitektur (Fase 6): inti bebas PySide6/UI, UI tidak ke modul.

Aturan yang dijaga:

1. ``core/`` dan ``core/engine/`` tidak boleh mengimpor ``ui`` atau PySide6.
2. ``modules/`` tidak boleh mengimpor ``ui`` atau PySide6 (halaman UI
   didaftarkan lewat ``ui.module_pages``).
3. Tidak ada paket yang mengimpor ``src`` lagi; mesin ada di ``core.engine``.
4. ``core/db.py`` tidak mengimpor paket ``modules`` (migrasi di ``core``).
5. Setiap modul hanya boleh bergantung ke inti (``core``).

Pemeriksaan memakai AST, bukan pencocokan teks, agar komentar/docstring yang
menyebut nama paket tidak menghasilkan positif palsu.
"""

from __future__ import annotations

import ast
from pathlib import Path

import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent

# Satu-satunya ketergantungan ``core -> modules`` yang diizinkan: worker
# mengirim job ke pipeline modul (dipanggil malas di dalam fungsi, bukan saat
# impor). Dicatat di sini agar penambahan baru terdeteksi.
ALLOWED_CORE_TO_MODULES = {
    ("core/worker.py", "modules.sekre.service"),
}


def _iter_python_files(*roots: str):
    for root in roots:
        base = REPO_ROOT / root
        if not base.exists():
            continue
        for path in sorted(base.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            yield path


def _imports(path: Path) -> set[str]:
    """Semua nama modul yang diimpor berkas (termasuk impor di dalam fungsi)."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                # Impor relatif: bangun awalan paket dari lokasi berkas.
                parts = path.relative_to(REPO_ROOT).with_suffix("").parts
                base_parts = list(parts[: len(parts) - node.level])
                prefix = ".".join(base_parts)
                target = f"{prefix}.{node.module}" if node.module else prefix
                found.add(target)
            elif node.module:
                found.add(node.module)
    return found


def _violations(roots: tuple[str, ...], forbidden: tuple[str, ...]) -> list[str]:
    problems: list[str] = []
    for path in _iter_python_files(*roots):
        rel = path.relative_to(REPO_ROOT).as_posix()
        for module in _imports(path):
            if any(
                module == name or module.startswith(f"{name}.") for name in forbidden
            ):
                problems.append(f"{rel} -> {module}")
    return problems


class CoreHasNoUiDependencyTests(unittest.TestCase):
    def test_core_tidak_mengimpor_ui_atau_pyside(self) -> None:
        problems = _violations(("core",), ("ui", "PySide6", "PyQt5", "PyQt6"))
        self.assertEqual(problems, [], f"core bergantung ke UI: {problems}")

    def test_modules_tidak_mengimpor_ui_atau_pyside(self) -> None:
        # Pengecualian tunggal: ``ui.module_pages`` adalah mekanisme terbalik
        # (lapisan UI mendaftarkan halaman ke registry UI); modul tidak memuat
        # PySide6 maupun halaman UI langsung.
        problems = _violations(("modules",), ("PySide6", "PyQt5", "PyQt6"))
        self.assertEqual(problems, [], f"modul memuat PySide6: {problems}")
        # Satu-satunya impor ``ui`` yang diizinkan adalah registry halaman.
        ui_imports = _violations(("modules",), ("ui",))
        unexpected = [
            item for item in ui_imports if not item.endswith(" -> ui.module_pages")
        ]
        self.assertEqual(unexpected, [], f"modul mengimpor UI lain: {unexpected}")

    def test_desktop_boleh_memakai_ui(self) -> None:
        # Kontrol positif: paket desktop memang lapisan UI.
        found = set()
        for path in _iter_python_files("desktop"):
            found |= _imports(path)
        self.assertTrue(
            any(name == "ui" or name.startswith("ui.") for name in found),
            "desktop seharusnya memuat lapisan UI",
        )


class NoLegacySrcPackageTests(unittest.TestCase):
    def test_tidak_ada_paket_src_dan_tidak_ada_impor_src(self) -> None:
        self.assertFalse(
            (REPO_ROOT / "src").exists(),
            "paket src lama harus sudah dipindah ke core.engine",
        )
        problems = _violations(("core", "modules", "ui", "desktop", "tests"), ("src",))
        # Izinkan nama lokal seperti variabel ``src`` (bukan modul) — AST hanya
        # mencatat impor, jadi daftar ini seharusnya kosong.
        self.assertEqual(problems, [], f"masih ada impor src: {problems}")


class CoreModulesBoundaryTests(unittest.TestCase):
    def test_core_db_tidak_mengimpor_modules(self) -> None:
        imports = _imports(REPO_ROOT / "core" / "db.py")
        offenders = {
            name for name in imports if name == "modules" or name.startswith("modules.")
        }
        self.assertEqual(offenders, set(), "core/db.py harus bebas dari paket modul")

    def test_dependensi_core_ke_modules_hanya_worker_pipeline(self) -> None:
        problems: list[str] = []
        for path in _iter_python_files("core"):
            rel = path.relative_to(REPO_ROOT).as_posix()
            for module in _imports(path):
                if not (module == "modules" or module.startswith("modules.")):
                    continue
                if (rel, module) in ALLOWED_CORE_TO_MODULES:
                    continue
                problems.append(f"{rel} -> {module}")
        self.assertEqual(problems, [], f"dependensi core->modules baru: {problems}")

    def test_migrasi_sekre_di_lapisan_inti(self) -> None:
        from core import sekre_schema

        self.assertTrue(callable(sekre_schema.ensure_sekre_tables))
        imports = _imports(REPO_ROOT / "core" / "sekre_schema.py")
        self.assertNotIn("modules", {name.split(".")[0] for name in imports})


class DesktopEntryPointTests(unittest.TestCase):
    def test_entry_point_main_hanya_mendelegasikan_ke_desktop(self) -> None:
        root = REPO_ROOT / "main.py"
        self.assertIn("from desktop.app import main", root.read_text(encoding="utf-8"))
        # main.py tidak boleh mengimpor PySide6 langsung lagi.
        imports = _imports(root)
        self.assertNotIn("PySide6", {name.split(".")[0] for name in imports})

    def test_smoke_test_berada_di_desktop_bukan_core(self) -> None:
        self.assertTrue((REPO_ROOT / "desktop" / "smoke.py").exists())
        self.assertFalse((REPO_ROOT / "core" / "ocr_smoke.py").exists())


if __name__ == "__main__":
    unittest.main()
