"""Test Fase 6: pemisahan dependensi inti vs desktop vs pengembangan."""

from __future__ import annotations

import tomllib
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _requirements(name: str) -> list[str]:
    text = (REPO_ROOT / name).read_text(encoding="utf-8")
    entries = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("-r"):
            continue
        entries.append(line)
    return entries


class DependencySeparationTests(unittest.TestCase):
    def test_inti_tanpa_pyside_dan_velopack(self) -> None:
        core = _requirements("requirements-core.txt")
        joined = " ".join(core)
        self.assertNotIn("PySide6", joined)
        self.assertNotIn("velopack", joined)
        self.assertTrue(core, "requirements-core.txt tidak boleh kosong")

    def test_desktop_menambahkan_pyside_dan_velopack_di_atas_inti(self) -> None:
        text = (REPO_ROOT / "requirements-desktop.txt").read_text(encoding="utf-8")
        self.assertIn("-r requirements-core.txt", text)
        desktop = _requirements("requirements-desktop.txt")
        joined = " ".join(desktop)
        self.assertIn("PySide6", joined)
        self.assertIn("velopack==", joined)

    def test_pyproject_dependencies_inti_saja(self) -> None:
        data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        deps = " ".join(data["project"]["dependencies"])
        self.assertNotIn("PySide6", deps)
        self.assertNotIn("velopack", deps)
        extra_desktop = " ".join(data["project"]["optional-dependencies"]["desktop"])
        self.assertIn("PySide6", extra_desktop)
        self.assertIn("velopack==1.2.161", extra_desktop)

    def test_server_dipisah_dari_pyside(self) -> None:
        server = _requirements("requirements-server.txt")
        joined = " ".join(server)
        self.assertNotIn("PySide6", joined)
        self.assertIn("fastapi", joined.lower())
        self.assertIn("psycopg", joined.lower())
        includes = [
            line.strip()
            for line in (REPO_ROOT / "requirements-server.txt")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip().startswith("-r ")
        ]
        self.assertIn("-r requirements-core.txt", includes)

    def test_pyproject_extra_server_ada_dan_tanpa_pyside(self) -> None:
        data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        extra = " ".join(data["project"]["optional-dependencies"]["server"])
        self.assertIn("fastapi", extra)
        self.assertNotIn("PySide6", extra)

    def test_requirements_lama_tetap_bekerja_sebagai_gabungan(self) -> None:
        text = (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("-r requirements-desktop.txt", text)


if __name__ == "__main__":
    unittest.main()
