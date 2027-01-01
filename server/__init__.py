"""Paket server web OCR Arsip (FastAPI + Jinja2). Tidak memuat PySide6."""

from __future__ import annotations

__all__ = ["create_app", "get_app"]


def create_app(*args, **kwargs):
    from .app import create_app as factory

    return factory(*args, **kwargs)


def get_app():
    from .app import get_app as factory

    return factory()
