"""Penulisan bundle Sekre ke Google Sheets dari server via service account.

Memakai ulang perancang baris dari modul desktop (``modules.sekre.formulas``)
dan penulisan API dari ``modules.sekre.sheets_writer``, tetapi token berasal
dari service account server (``server.service_account``), bukan OAuth pengguna.
Kredensial tidak pernah keluar dari proses server.

BELUM TERVERIFIKASI terhadap Google sungguhan (uji memakai transport palsu).
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

import httpx

from core.engine.google_sheets import SheetsApiClient
from server import service_account

logger = logging.getLogger("ocr-arsip.server.sheets")

CLIENT_TIMEOUT = 30.0


class ServerSheetsError(RuntimeError):
    """Gagal menulis ke Google Sheets dari server."""


def build_client(
    *,
    transport: Optional[httpx.BaseTransport] = None,
    account: Optional[service_account.ServiceAccount] = None,
) -> SheetsApiClient:
    token = service_account.access_token(account, transport=transport)
    return SheetsApiClient(token, timeout=CLIENT_TIMEOUT)


def write_bundle(
    bundle: Dict[str, Any],
    *,
    transport: Optional[httpx.BaseTransport] = None,
    account: Optional[service_account.ServiceAccount] = None,
    request_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Tulis bundle ke spreadsheet yang tersimpan di settings inti.

    Konfigurasi spreadsheet (KK/DIB) dibaca dari ``core.settings`` sama dengan
    desktop, sehingga admin mengatur sekali. Token service account dipakai
    untuk klien API.
    """
    from core.engine import google_credentials
    from core.settings import load_settings
    from modules.sekre import sheets_writer

    config = google_credentials.load_config()
    spreadsheet_url = str(config.get("spreadsheet_url") or "")
    spreadsheet_id = sheets_writer.extract_spreadsheet_id(spreadsheet_url)
    if not spreadsheet_id:
        raise ServerSheetsError(
            "URL spreadsheet belum diatur. Atur di aplikasi desktop terlebih dahulu."
        )

    kk_example_row, dib_example_row = sheets_writer.example_rows_from_settings(
        load_settings()
    )
    client = build_client(transport=transport, account=account)
    try:
        result = sheets_writer.write_bundle(
            "",  # token tidak dipakai bila client eksplisit diberikan
            spreadsheet_id,
            bundle,
            transport=transport,
            client=client,
            request_id=request_id,
            kk_example_row=kk_example_row,
            dib_example_row=dib_example_row,
        )
    except sheets_writer.SheetsWriteError as exc:
        raise ServerSheetsError(str(exc)) from exc
    logger.info("Bundle Sekre ditulis ke spreadsheet %s.", spreadsheet_id[:8])
    return result


__all__ = ["ServerSheetsError", "build_client", "write_bundle"]
