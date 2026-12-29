"""Registry modul bawaan aplikasi."""

from __future__ import annotations

from typing import Dict, List

from .base import ArchiveModule
from .humas import HumasModule
from .sekre import SekreModule
from .tu import TuModule

_BUILTIN_MODULES: Dict[str, ArchiveModule] = {}


def register_module(module: ArchiveModule) -> ArchiveModule:
    module_id = module.id.strip()
    if not module_id:
        raise ValueError("Modul harus memiliki id.")
    if module_id in _BUILTIN_MODULES:
        raise ValueError(f"Modul dengan id '{module_id}' sudah terdaftar.")
    _BUILTIN_MODULES[module_id] = module
    return module


def _ensure_builtin_modules() -> None:
    if _BUILTIN_MODULES:
        return
    for module in (TuModule(), SekreModule(), HumasModule()):
        register_module(module)


def list_modules() -> List[ArchiveModule]:
    _ensure_builtin_modules()
    return sorted(_BUILTIN_MODULES.values(), key=lambda item: (item.order, item.name))


def get_module(module_id: str) -> ArchiveModule:
    _ensure_builtin_modules()
    try:
        return _BUILTIN_MODULES[module_id]
    except KeyError as exc:
        raise KeyError(f"Modul '{module_id}' tidak ditemukan.") from exc


__all__ = ["get_module", "list_modules", "register_module"]
