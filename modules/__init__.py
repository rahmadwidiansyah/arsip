"""Modul fungsional aplikasi: TU, Sekre, dan Humas."""

from .base import ArchiveModule, ModuleInfo
from .registry import get_module, list_modules, register_module

__all__ = [
    "ArchiveModule",
    "ModuleInfo",
    "get_module",
    "list_modules",
    "register_module",
]
