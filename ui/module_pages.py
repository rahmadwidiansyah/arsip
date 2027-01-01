"""Registry halaman UI per modul (pemisahan inti dari UI).

Paket ``modules`` tidak boleh mengimpor PySide6 atau halaman UI. Pemetaan
id modul → widget halaman diletakkan di sini (lapisan UI) sehingga inti tetap
dapat diuji tanpa Qt dan modul bisa didaftarkan tanpa memuat UI.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional

_PAGE_FACTORIES: Dict[str, Callable[..., Any]] = {}
_IN_COMPLETION = False


def register_page(module_id: str, factory: Callable[..., Any]) -> None:
    """Daftarkan pabrik halaman untuk satu id modul."""
    key = str(module_id or "").strip()
    if not key:
        raise ValueError("Id modul halaman tidak boleh kosong.")
    _PAGE_FACTORIES[key] = factory


def _ensure_builtin_pages() -> None:
    global _IN_COMPLETION
    if _PAGE_FACTORIES or _IN_COMPLETION:
        return
    _IN_COMPLETION = True
    try:
        from ui.pages.humas_page import HumasPage
        from ui.pages.sekre_page import SekrePage
        from ui.pages.tu_page import TuPage

        register_page("tu", TuPage)
        register_page("sekre", SekrePage)
        register_page("humas", HumasPage)
    finally:
        _IN_COMPLETION = False


def create_page_for(module_id: str, parent: Optional[Any] = None) -> Any:
    """Buat halaman UI untuk modul; lempar LookupError bila tak terdaftar."""
    _ensure_builtin_pages()
    key = str(module_id or "").strip()
    if key not in _PAGE_FACTORIES:
        raise LookupError(f"Tidak ada halaman UI terdaftar untuk modul '{key}'.")
    return _PAGE_FACTORIES[key](parent=parent)


def registered_page_ids() -> list[str]:
    _ensure_builtin_pages()
    return sorted(_PAGE_FACTORIES)


__all__ = ["create_page_for", "register_page", "registered_page_ids"]
