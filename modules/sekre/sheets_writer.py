"""Penulisan langsung ke Google Sheets API v4 (pengganti Apps Script legacy).

Alur ini menulis satu bundle Sekre ke dua spreadsheet terpilih:
- KK  : sheet ``DISPOSISI`` (23 kolom A..W)
- DIB : sheet ``Master DIB`` (20 kolom A..T)

Aturan keamanan:
- Semua teks dari PDF/AI disanitasi lebih dulu (tidak boleh jadi rumus).
- Rumus yang ditulis hanya rumus yang dibangun aplikasi sendiri
  (``modules.sekre.formulas``), sama dengan template Apps Script.
- Baris tujuan dihitung dari data yang ada, bukan dari asumsi baris terakhir.

BELUM TERVERIFIKASI terhadap Google sungguhan: pengujian memakai transport
HTTP palsu karena kredensial OAuth pengguna belum tersedia.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from core.engine.google_sheets import SheetsApiClient, SheetsApiError, extract_spreadsheet_id
from core.engine.sheet_sanitize import sanitize_sheet_value

from .formulas import build_dib_formulas, build_kk_classification_formula

SHEET_KK = "DISPOSISI"
SHEET_DIB = "Master DIB"

KK_COLUMNS = 23  # A..W
DIB_COLUMNS = 20  # A..T

KK_LAST_ROW_SCAN = 4000
DIB_LAST_ROW_SCAN = 8000

KK_NUMBER_INDEX = 1  # kolom B (nomor agenda)
DIB_NUMBER_INDEX = 0  # kolom A (no. berkas)


class SheetsWriteError(RuntimeError):
    """Gagal menulis bundle ke Google Sheets."""


def _clean(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split())


def _to_serial(iso_date: str) -> Any:
    """Tanggal ISO -> serial tanggal Google Sheets (USER_ENTERED memahami ISO)."""
    text = _clean(iso_date)
    if not text:
        return ""
    return text


def _next_row(values: List[List[Any]], number_index: int) -> int:
    """Baris kosong berikutnya setelah baris berisi nomor terakhir."""
    last = 0
    for offset, row in enumerate(values or []):
        if not isinstance(row, (list, tuple)):
            continue
        if number_index >= len(row):
            continue
        if _clean(row[number_index]):
            last = offset + 1
    return last + 1


def build_kk_row(common: Dict[str, Any], row_number: int, separator: str = ",") -> List[Any]:
    """Susun satu baris KK (23 kolom) sesuai pemetaan template Apps Script."""
    row: List[Any] = [""] * KK_COLUMNS
    tingkat = _clean(common.get("tingkat_perkembangan")) or "Asli"
    row[0] = _to_serial(common.get("tanggal_agenda") or common.get("tanggal_surat"))
    row[1] = int(common.get("agenda_number") or 0) or ""
    row[3] = sanitize_sheet_value(_clean(common.get("asal_surat")))
    row[4] = sanitize_sheet_value(_clean(common.get("nomor_surat")))
    row[5] = sanitize_sheet_value(_clean(common.get("hal")))
    row[6] = sanitize_sheet_value(_clean(common.get("lampiran")) or "-")
    row[7] = sanitize_sheet_value(_clean(common.get("jenis_surat")) or "Disposisi")
    row[8] = sanitize_sheet_value(_clean(common.get("sifat")) or "Biasa")
    row[9] = build_kk_classification_formula(row=row_number, separator=separator)
    row[10] = "Asli" if tingkat == "Asli & Copy" else sanitize_sheet_value(tingkat)
    row[11] = sanitize_sheet_value(_clean(common.get("kategori")) or "Intern")
    row[12] = _to_serial(common.get("tanggal_agenda") or common.get("tanggal_surat"))
    row[13] = sanitize_sheet_value(_clean(common.get("nomor_surat_tugas")))
    row[14] = bool(common.get("digitalisasi"))
    row[15] = sanitize_sheet_value(
        _clean(common.get("link_display")) or _clean(common.get("agenda_number"))
    )
    row[16] = False
    row[21] = ""
    row[22] = sanitize_sheet_value(_clean(common.get("bentuk_surat")) or "Pdf")
    return row


def build_dib_rows(
    common: Dict[str, Any],
    items: List[Dict[str, Any]],
    first_row: int,
    separator: str = ",",
) -> List[List[Any]]:
    """Susun baris DIB (20 kolom per item) plus rumus kolom C/D/M/N/O/P."""
    rows: List[List[Any]] = []
    no_berkas = int(common.get("no_berkas") or 0) or ""
    kode = _clean(common.get("kode_klasifikasi")).upper()
    for index, item in enumerate(items):
        row_number = first_row + index
        row: List[Any] = [""] * DIB_COLUMNS
        if index == 0:
            row[0] = no_berkas
        row[1] = sanitize_sheet_value(kode)
        row[4] = sanitize_sheet_value(_clean(common.get("hal")))
        row[5] = max(1, int(item.get("no_item") or (index + 1)))
        row[6] = sanitize_sheet_value(_clean(item.get("uraian")))
        row[7] = _to_serial(
            item.get("tanggal_surat")
            or common.get("tanggal_surat")
            or common.get("tanggal_agenda")
        )
        row[8] = sanitize_sheet_value(
            _clean(item.get("tingkat")) or _clean(common.get("tingkat_perkembangan")) or "Asli"
        )
        row[9] = max(1, int(item.get("jumlah") or 1))
        row[10] = sanitize_sheet_value(_clean(common.get("unit_pengolah")) or "Tata Usaha")
        row[11] = sanitize_sheet_value(
            _clean(common.get("lokasi_simpan")) or "Drive Kesekretariatan"
        )
        row[16] = sanitize_sheet_value(_clean(common.get("rak")))
        row[17] = sanitize_sheet_value(_clean(common.get("box")))
        row[18] = sanitize_sheet_value(_clean(common.get("folder")))
        row[19] = sanitize_sheet_value(_clean(common.get("keterangan")))

        formulas = build_dib_formulas(row=row_number, separator=separator)
        for letter, column_index in (("C", 2), ("D", 3), ("M", 12), ("N", 13), ("O", 14), ("P", 15)):
            row[column_index] = formulas[letter]
        rows.append(row)
    return rows


def write_bundle(
    access_token: str,
    spreadsheet_url_or_id: str,
    bundle: Dict[str, Any],
    *,
    separator: str = ",",
    transport=None,
    client: Optional[SheetsApiClient] = None,
) -> Dict[str, Any]:
    """Tulis satu bundle (KK + DIB) ke spreadsheet terpilih; kembalikan baris tertulis."""
    common = bundle.get("common") if isinstance(bundle.get("common"), dict) else bundle
    items = [item for item in (bundle.get("items") or []) if isinstance(item, dict)]
    if not items:
        raise SheetsWriteError("Bundle tidak memiliki item untuk ditulis.")

    sheets = client or SheetsApiClient(access_token)
    spreadsheet_id = extract_spreadsheet_id(spreadsheet_url_or_id)

    try:
        kk_values = sheets.get_values(
            spreadsheet_id,
            f"'{SHEET_KK}'!A1:W{KK_LAST_ROW_SCAN}",
            transport=transport,
        )
        dib_values = sheets.get_values(
            spreadsheet_id,
            f"'{SHEET_DIB}'!A1:T{DIB_LAST_ROW_SCAN}",
            transport=transport,
        )
    except SheetsApiError as exc:
        raise SheetsWriteError(str(exc)) from exc

    kk_row_number = _next_row(kk_values, KK_NUMBER_INDEX)
    dib_row_number = _next_row(dib_values, DIB_NUMBER_INDEX)

    kk_row = build_kk_row(common, kk_row_number, separator=separator)
    dib_rows = build_dib_rows(common, items, dib_row_number, separator=separator)

    try:
        # USER_ENTERED agar rumus aplikasi (KK kolom J, DIB C/D/M/N/O/P) dihitung.
        sheets.append_rows(
            spreadsheet_id,
            f"'{SHEET_KK}'!A{kk_row_number}:W{kk_row_number}",
            [kk_row],
            value_input_option="USER_ENTERED",
            transport=transport,
        )
        sheets.append_rows(
            spreadsheet_id,
            f"'{SHEET_DIB}'!A{dib_row_number}:T{dib_row_number + len(dib_rows) - 1}",
            dib_rows,
            value_input_option="USER_ENTERED",
            transport=transport,
        )
    except SheetsApiError as exc:
        raise SheetsWriteError(str(exc)) from exc

    return {
        "ok": True,
        "spreadsheet_id": spreadsheet_id,
        "kkRow": kk_row_number,
        "dibRows": [dib_row_number + index for index in range(len(dib_rows))],
    }


__all__ = [
    "DIB_COLUMNS",
    "KK_COLUMNS",
    "SHEET_DIB",
    "SHEET_KK",
    "SheetsWriteError",
    "build_dib_rows",
    "build_kk_row",
    "write_bundle",
]
