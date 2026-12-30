"""Sumber tunggal versi aplikasi.

Nilai ``APP_VERSION`` terbaca dari ``pyproject.toml`` (sumber yang sama yang
diperbarui ``semantic-release`` via ``version_toml``), sehingga versi yang
ditampilkan aplikasi selalu selaras dengan versi rilis.

Di build termuat, ``pyproject.toml`` dibekukan PyInstaller lewat ``datas`` ke
``pyproject.toml`` pada root bundle dan dibaca dari situ. Di source, dibaca
langsung dari repo. Bila tidak ditemukan (mis. runtime tanpa file), versi
fallback ``0.0.0`` dipakai — tidak ada cabang versi lain.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional


def _read_pyproject_version(root: Path) -> Optional[str]:
    """Ambil ``project.version`` dari pyproject.toml tanpa dependensi tambahan."""
    try:
        import tomllib
    except ModuleNotFoundError:  # Python < 3.11
        try:
            import tomli as tomllib  # type: ignore[no-redef]
        except ModuleNotFoundError:
            return None
    toml_path = root / "pyproject.toml"
    if not toml_path.is_file():
        return None
    try:
        with open(toml_path, "rb") as fh:
            data = tomllib.load(fh)
    except Exception:  # noqa: BLE001
        return None
    version = ((data or {}).get("project") or {}).get("version")
    return str(version) if version else None


def _resolve_root() -> Path:
    """Akar tempat mencari pyproject.toml: bundle termuat atau repo source."""
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", str(Path(sys.executable).parent)))
        candidate = base / "pyproject.toml"
        if candidate.is_file():
            return base
        # Onedir: pyproject.toml di samping executable.
        exe_dir = Path(sys.executable).parent
        if (exe_dir / "pyproject.toml").is_file():
            return exe_dir
    return Path(__file__).resolve().parent.parent


APP_VERSION: str = _read_pyproject_version(_resolve_root()) or "0.0.0"
