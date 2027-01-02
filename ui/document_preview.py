"""Helper pratinjau dokumen: satu pintu ke ``core.documents.resolve_document``."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Optional

from ui.widgets.pdf_viewer import PdfViewerWidget


def load_document_into_viewer(
    viewer: PdfViewerWidget,
    document_id: Any,
    *,
    fallback_path: Any = None,
    fallback_missing_hint: str = "",
    on_relink: Optional[Callable[[], None]] = None,
    on_redownload: Optional[Callable[[], None]] = None,
) -> Optional[Dict[str, Any]]:
    """Tampilkan dokumen berdasarkan ``document_id`` (atau fallback lama).

    Semua pratinjau (TU, Sekre, Beranda, riwayat, Data) lewat resolver yang
    sama sehingga path absolut tidak pernah dibaca dari data tersimpan.
    """
    if document_id not in (None, "", 0, "0"):
        from core.documents import resolve_document

        resolution = resolve_document(document_id)
        if resolution.get("ok") and resolution.get("path"):
            viewer.load_pdf(
                Path(resolution["path"]),
                on_redownload=on_redownload
                if resolution.get("can_redownload")
                else None,
                on_relink=on_relink if resolution.get("can_relink") else None,
            )
        else:
            viewer.load_pdf(
                None,
                missing_hint=str(resolution.get("message") or fallback_missing_hint),
                on_redownload=on_redownload
                if resolution.get("can_redownload")
                else None,
                on_relink=on_relink if resolution.get("can_relink") else None,
            )
        return resolution

    if fallback_path:
        viewer.load_pdf(
            Path(str(fallback_path)),
            missing_hint=fallback_missing_hint,
            on_redownload=on_redownload,
            on_relink=None,
        )
    else:
        viewer.clear()
    return None


__all__ = ["load_document_into_viewer"]
