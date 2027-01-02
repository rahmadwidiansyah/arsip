"""Penulisan langsung ke Google Sheets API v4 (pengganti Apps Script legacy).

Alur ini menulis satu bundle Sekre ke dua sheet pada spreadsheet terpilih:
- KK  : sheet ``DISPOSISI`` (23 kolom A..W untuk 2026, 24 kolom A..X untuk 2027)
- DIB : sheet ``Master DIB`` (20 kolom A..T)

Aturan keamanan:
- Semua teks dari PDF/AI disanitasi lebih dulu (tidak boleh jadi rumus).
- Rumus yang ditulis hanya rumus yang dibangun aplikasi sendiri
  (``modules.sekre.formulas``), sama dengan template Apps Script.
- KK + DIB + salinan dropdown/format + metadata ID unik ditulis dalam SATU
  ``spreadsheets.batchUpdate`` atomik (tidak ada tulis parsial).
- ID unik permintaan (``request_id``) disimpan sebagai developer metadata di
  baris KK & DIB. Pengiriman ulang/retry dengan ID sama mengembalikan baris
  yang sudah ada (``deduplicated: True``) tanpa menulis baris baru.
- Nomor agenda yang sudah ada di kolom B ``DISPOSISI`` ditolak (dengan ID
  permintaan berbeda) agar data tidak dobel.
- Dropdown/validasi data dan format baris disalin dari baris contoh tetap
  (bawaan baris 2 ``DISPOSISI`` dan baris 17 ``Master DIB``, dapat diubah di
  Pengaturan Sekre) memakai ``copyPaste``
  PASTE_DATA_VALIDATION/PASTE_FORMAT.

BELUM TERVERIFIKASI terhadap Google sungguhan: pengujian memakai transport
HTTP palsu karena kredensial OAuth pengguna belum tersedia.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from core.engine.google_sheets import (
    SheetsApiClient,
    SheetsApiError,
    extract_spreadsheet_id,
)
from core.engine.normalization import clean_sheet_text

from .formulas import build_dib_formulas, build_kk_classification_formula
from .kk_formats import (
    build_kk_values,
    get_kk_format,
    resolve_format_year,
)

SHEET_KK = "DISPOSISI"
SHEET_DIB = "Master DIB"

KK_COLUMNS = 24  # A..X (2027); 2026 rows are written as A..W.
DIB_COLUMNS = 20  # A..T

# Baris contoh tetap untuk salin dropdown/format (bisa diubah di pengaturan).
DEFAULT_KK_EXAMPLE_ROW = 2
DEFAULT_DIB_EXAMPLE_ROW = 17

KK_LAST_ROW_SCAN = 4000
DIB_LAST_ROW_SCAN = 8000

KK_NUMBER_INDEX = 1  # kolom B (nomor agenda)
DIB_NUMBER_INDEX = 0  # kolom A (no. berkas)

# Kunci developer metadata untuk ID unik penulisan (anti-dobel/retry).
METADATA_KEY = "ocr_arsip_request_id"

# Signature header & kolom payload disamakan dengan template Apps Script agar
# baris kop/header DIB (mis. baris 1..15) tidak dianggap data.
KK_HEADER_SIGNATURE = ("tanggal", "nomor agenda", "hal", "sifat", "klasifikasi surat")
KK_HEADER_SCAN_ROWS = 10
KK_PAYLOAD_INDEXES = (0, 2, 3, 4, 5, 6, 7, 8, 12, 13, 15)

DIB_HEADER_SIGNATURE = ("no. berkas", "kode klasifikasi master", "uraian informasi")
DIB_HEADER_SCAN_ROWS = 25
DIB_PAYLOAD_INDEXES = (0, 4, 5, 6, 7, 9)


class SheetsWriteError(RuntimeError):
    """Gagal menulis bundle ke Google Sheets."""


class _SheetFormula(str):
    """Penanda sel rumus buatan aplikasi (ditulis sebagai ``formulaValue``)."""


def _clean(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split())


def _to_serial(iso_date: Any) -> Any:
    """Tanggal ISO -> serial tanggal Google Sheets (hari sejak 1899-12-30)."""
    text = _clean(iso_date)
    if not text:
        return ""
    try:
        day = date.fromisoformat(text[:10])
    except ValueError:
        return sheet_safe_text(text)
    return (day - date(1899, 12, 30)).days


def sheet_safe_text(value: str) -> str:
    return clean_sheet_text(value)


def resolve_example_row(value: Any, default: int) -> int:
    """Baris contoh 1-based yang valid; nilai rusak/kosong kembali ke bawaan."""
    try:
        row = int(value)
    except (TypeError, ValueError):
        row = default
    return row if row >= 1 else default


def example_rows_from_settings(settings: Optional[Dict[str, Any]]) -> Tuple[int, int]:
    """Ambil baris contoh KK & DIB dari pengaturan (bawaan 2 dan 17)."""
    cfg = settings or {}
    return (
        resolve_example_row(
            cfg.get("sekre_sheet_kk_example_row"), DEFAULT_KK_EXAMPLE_ROW
        ),
        resolve_example_row(
            cfg.get("sekre_sheet_dib_example_row"), DEFAULT_DIB_EXAMPLE_ROW
        ),
    )


def _normalize_header(value: Any) -> str:
    return _clean(value).lower()


def _number_token(value: Any) -> str:
    text = _clean(value)
    if not text:
        return ""
    try:
        number = float(text.replace(",", "."))
    except ValueError:
        return text.lower()
    if number.is_integer():
        return str(int(number))
    return str(number)


def _find_header_row(
    values: List[List[Any]],
    signature: Tuple[str, ...],
    scan_rows: int,
) -> Optional[int]:
    """Cari baris header (1-based) berdasarkan signature; None bila tak ada."""
    limit = min(len(values or []), max(1, int(scan_rows)))
    targets = tuple(_normalize_header(item) for item in signature)
    for row_index in range(limit):
        row = values[row_index]
        if not isinstance(row, (list, tuple)):
            continue
        cells = {_normalize_header(cell) for cell in row}
        if all(target in cells for target in targets):
            return row_index + 1
    return None


def _row_has_payload(row: Any, payload_indexes: Tuple[int, ...]) -> bool:
    if not isinstance(row, (list, tuple)):
        return False
    for index in payload_indexes:
        if index < len(row) and _clean(row[index]):
            return True
    return False


def _sheet_state(
    values: List[List[Any]],
    *,
    signature: Tuple[str, ...],
    scan_rows: int,
    payload_indexes: Tuple[int, ...],
    number_index: int,
) -> Dict[str, Any]:
    """Hitung baris header, baris data terakhir (contoh), dan baris berikutnya.

    Bila signature tidak ditemukan (mis. sheet uji minimal), baris 1 dianggap
    header. Baris yang tidak punya nilai di kolom payload (mis. baris kop atau
    baris rumus kosong) dilewati, sama seperti template Apps Script.
    """
    rows = [row for row in (values or []) if isinstance(row, (list, tuple))]
    header_row = _find_header_row(rows, signature, scan_rows) or 1
    first_data_row = header_row + 1
    last_payload_row = header_row
    numbers: List[Tuple[int, str]] = []
    for row_number in range(first_data_row, len(rows) + 1):
        row = rows[row_number - 1]
        if not _row_has_payload(row, payload_indexes):
            continue
        last_payload_row = row_number
        if number_index < len(row):
            token = _number_token(row[number_index])
            if token:
                numbers.append((row_number, token))
    return {
        "header_row": header_row,
        "first_data_row": first_data_row,
        "last_payload_row": last_payload_row,
        "next_row": max(last_payload_row + 1, first_data_row),
        "numbers": numbers,
    }


def _sheet_id_from_meta(meta: Dict[str, Any], title: str) -> Optional[int]:
    for sheet in meta.get("sheets") or []:
        if not isinstance(sheet, dict):
            continue
        props = sheet.get("properties") or {}
        if str(props.get("title") or "") == title:
            sheet_id = props.get("sheetId")
            if isinstance(sheet_id, int):
                return sheet_id
    return None


def _derive_request_id(common: Dict[str, Any], items: List[Dict[str, Any]]) -> str:
    canonical = json.dumps(
        {"common": common, "items": items},
        sort_keys=True,
        ensure_ascii=True,
        default=str,
    )
    return "auto-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]


def _cell_data(value: Any) -> Dict[str, Any]:
    """Nilai Python -> CellData untuk ``updateCells`` (tanpa input USER_ENTERED).

    Teks biasa selalu memakai ``stringValue`` sehingga tidak dianggap rumus dan
    tidak perlu apostrof pengaman (``"-"`` tetap ``"-"``). Hanya sel yang
    ditandai :class:`_SheetFormula` (rumus buatan aplikasi) yang menjadi
    ``formulaValue``.
    """
    if value is None or (isinstance(value, str) and value == ""):
        return {}
    if isinstance(value, _SheetFormula):
        return {"userEnteredValue": {"formulaValue": str(value)}}
    if isinstance(value, bool):
        return {"userEnteredValue": {"boolValue": value}}
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return {"userEnteredValue": {"numberValue": value}}
    return {"userEnteredValue": {"stringValue": str(value)}}


def _grid_range(
    sheet_id: int, first_row: int, row_count: int, columns: int
) -> Dict[str, Any]:
    return {
        "sheetId": sheet_id,
        "startRowIndex": first_row - 1,
        "endRowIndex": first_row - 1 + row_count,
        "startColumnIndex": 0,
        "endColumnIndex": columns,
    }


def _update_cells_request(
    sheet_id: int,
    first_row: int,
    rows: List[List[Any]],
    columns: int,
) -> Dict[str, Any]:
    return {
        "updateCells": {
            "range": _grid_range(sheet_id, first_row, len(rows), columns),
            "rows": [{"values": [_cell_data(value) for value in row]} for row in rows],
            "fields": "userEnteredValue",
        }
    }


def _copy_requests(
    sheet_id: int,
    source_row: Optional[int],
    first_dest_row: int,
    dest_rows: int,
    columns: int,
) -> List[Dict[str, Any]]:
    """Salin format + dropdown (data validation) dari baris contoh ke baris baru."""
    if not source_row or source_row < 1 or dest_rows <= 0:
        return []
    requests: List[Dict[str, Any]] = []
    source_range = _grid_range(sheet_id, source_row, 1, columns)
    for offset in range(dest_rows):
        destination = _grid_range(sheet_id, first_dest_row + offset, 1, columns)
        for paste_type in ("PASTE_FORMAT", "PASTE_DATA_VALIDATION"):
            requests.append(
                {
                    "copyPaste": {
                        "source": source_range,
                        "destination": destination,
                        "pasteType": paste_type,
                        "pasteOrientation": "NORMAL",
                    }
                }
            )
    return requests


def _metadata_request(
    sheet_id: int,
    first_row: int,
    row_count: int,
    request_id: str,
) -> Dict[str, Any]:
    return {
        "createDeveloperMetadata": {
            "developerMetadata": {
                "metadataKey": METADATA_KEY,
                "metadataValue": request_id,
                "location": {
                    "dimensionRange": {
                        "sheetId": sheet_id,
                        "dimension": "ROWS",
                        "startIndex": first_row - 1,
                        "endIndex": first_row - 1 + row_count,
                    }
                },
                "visibility": "DOCUMENT",
            }
        }
    }


def _matched_rows(
    matched: List[Dict[str, Any]],
    request_id: str,
    kk_sheet_id: int,
    dib_sheet_id: int,
) -> Optional[Dict[str, Any]]:
    """Cari lokasi baris milik ``request_id`` dari hasil developerMetadata.search."""
    kk_rows: List[int] = []
    dib_rows: List[int] = []
    found = False
    for entry in matched or []:
        metadata = entry.get("developerMetadata") if isinstance(entry, dict) else None
        if not isinstance(metadata, dict):
            continue
        if str(metadata.get("metadataValue") or "") != request_id:
            continue
        found = True
        location = metadata.get("location") or {}
        dimension = location.get("dimensionRange") or {}
        sheet_id = dimension.get("sheetId")
        start = dimension.get("startIndex")
        end = dimension.get("endIndex")
        if (
            not isinstance(sheet_id, int)
            or not isinstance(start, int)
            or not isinstance(end, int)
        ):
            continue
        rows = list(range(start + 1, end + 1))
        if sheet_id == kk_sheet_id:
            kk_rows.extend(rows)
        elif sheet_id == dib_sheet_id:
            dib_rows.extend(rows)
    if not found:
        return None
    kk_rows.sort()
    dib_rows.sort()
    if not kk_rows or not dib_rows:
        raise SheetsWriteError(
            "ID penulisan sudah tercatat di metadata, tetapi lokasi baris KK/DIB "
            "tidak lengkap. Periksa spreadsheet sebelum mengirim ulang."
        )
    return {"kkRow": kk_rows[0], "dibRows": dib_rows}


def _validate_kk_header(
    values: List[List[Any]],
    year: int,
    header_row: int,
) -> None:
    """Bandingkan header sheet DISPOSISI dengan format tahun terpilih.

    Penulisan dibatalkan bila ada kolom yang berbeda agar data tidak masuk ke
    kolom yang salah. ``Digitalisai`` vs ``Digitalisasi`` dianggap sama (typo
    pada workbook asli), perbedaan lain harus diperbaiki pengguna. Baris yang
    jelas bukan header KK (mis. sheet uji minimal) dilewati.
    """
    format_ = get_kk_format(year)
    row = values[header_row - 1] if header_row <= len(values or []) else []
    found = [_normalize_header(cell) for cell in (row or []) if _clean(cell)]
    if not found:
        return
    core = {_normalize_header(item) for item in KK_HEADER_SIGNATURE}
    if not core <= set(found):
        return  # bukan header KK yang dikenali
    expected = [_normalize_header(h) for h in format_.headers]

    def _canon(text: str) -> str:
        return text.replace("digitalisasi", "digitalisai")

    expected_canon = [_canon(h) for h in expected]
    found_canon = [_canon(h) for h in found]
    missing = [
        format_.headers[i]
        for i, token in enumerate(expected_canon)
        if i >= len(found_canon) or found_canon[i] != token
    ]
    unexpected = [
        (i + 1, row[i])
        for i in range(len(found_canon))
        if i >= len(expected_canon) or found_canon[i] != expected_canon[i]
    ]
    if missing or unexpected:
        detail = []
        if missing:
            detail.append("kolom hilang/berbeda: " + ", ".join(missing))
        if unexpected:
            detail.append(
                "kolom tak terduga: "
                + ", ".join(
                    f"kolom {chr(64 + pos)}='{val}'" for pos, val in unexpected[:6]
                )
            )
        raise SheetsWriteError(
            f"Header sheet {SHEET_KK} tidak cocok dengan format KK {year}. "
            + "; ".join(detail)
            + ". Periksa spreadsheet atau pilih format tahun yang sesuai."
        )


def build_kk_row(
    common: Dict[str, Any], row_number: int, separator: str = ","
) -> List[Any]:
    """Susun baris KK dari spesifikasi format tahun terpilih (data-driven)."""
    resolution = resolve_format_year(
        agenda_date=common.get("tanggal_agenda"),
        tanggal_surat=common.get("tanggal_surat"),
        explicit=common.get("format_year") or common.get("tahun_format"),
    )
    year = resolution.year
    format_ = get_kk_format(year)
    values = build_kk_values(common, year)
    row: List[Any] = [""] * len(format_.columns)
    for index, column in enumerate(format_.columns):
        value = values.get(column.source, "")
        if column.source == "klasifikasi_formula":
            row[index] = _SheetFormula(
                build_kk_classification_formula(row=row_number, separator=separator)
            )
        elif column.kind == "date":
            row[index] = _to_serial(value)
        elif column.kind == "number":
            row[index] = int(value or 0) or ""
        elif column.kind == "bool":
            row[index] = bool(value)
        else:
            row[index] = clean_sheet_text(_clean(value))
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
        row[1] = clean_sheet_text(kode)
        row[4] = clean_sheet_text(_clean(common.get("hal")))
        row[5] = max(1, int(item.get("no_item") or (index + 1)))
        row[6] = clean_sheet_text(_clean(item.get("uraian")))
        row[7] = _to_serial(
            item.get("tanggal_surat")
            or common.get("tanggal_surat")
            or common.get("tanggal_agenda")
        )
        row[8] = clean_sheet_text(
            _clean(item.get("tingkat"))
            or _clean(common.get("tingkat_perkembangan"))
            or "Asli"
        )
        row[9] = max(1, int(item.get("jumlah") or 1))
        row[10] = clean_sheet_text(_clean(common.get("unit_pengolah")) or "Tata Usaha")
        row[11] = clean_sheet_text(
            _clean(common.get("lokasi_simpan")) or "Drive Kesekretariatan"
        )
        row[16] = clean_sheet_text(_clean(common.get("rak")))
        row[17] = clean_sheet_text(_clean(common.get("box")))
        row[18] = clean_sheet_text(_clean(common.get("folder")))
        row[19] = clean_sheet_text(_clean(common.get("keterangan")))

        formulas = build_dib_formulas(row=row_number, separator=separator)
        for letter, column_index in (
            ("C", 2),
            ("D", 3),
            ("M", 12),
            ("N", 13),
            ("O", 14),
            ("P", 15),
        ):
            row[column_index] = _SheetFormula(formulas[letter])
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
    request_id: Optional[str] = None,
    kk_example_row: Any = DEFAULT_KK_EXAMPLE_ROW,
    dib_example_row: Any = DEFAULT_DIB_EXAMPLE_ROW,
) -> Dict[str, Any]:
    """Tulis satu bundle (KK + DIB) dalam satu batchUpdate; kembalikan baris tertulis."""
    common = bundle.get("common") if isinstance(bundle.get("common"), dict) else bundle
    items = [item for item in (bundle.get("items") or []) if isinstance(item, dict)]
    if not items:
        raise SheetsWriteError("Bundle tidak memiliki item untuk ditulis.")

    uid = _clean(request_id) or _derive_request_id(common, items)
    sheets = client or SheetsApiClient(access_token)
    spreadsheet_id = extract_spreadsheet_id(spreadsheet_url_or_id)

    # 1) Metadata sheet (sheetId) + cek ID unik untuk anti-dobel/retry.
    try:
        meta = sheets.get_spreadsheet(spreadsheet_id, transport=transport)
        kk_sheet_id = _sheet_id_from_meta(meta, SHEET_KK)
        dib_sheet_id = _sheet_id_from_meta(meta, SHEET_DIB)
        if kk_sheet_id is None or dib_sheet_id is None:
            missing = SHEET_KK if kk_sheet_id is None else SHEET_DIB
            raise SheetsWriteError(
                f"Sheet '{missing}' tidak ditemukan di spreadsheet. "
                "Pastikan spreadsheet memiliki sheet DISPOSISI dan Master DIB."
            )
        matched = sheets.search_developer_metadata(
            spreadsheet_id, METADATA_KEY, transport=transport
        )
    except SheetsApiError as exc:
        raise SheetsWriteError(str(exc)) from exc

    existing = _matched_rows(matched, uid, kk_sheet_id, dib_sheet_id)
    if existing is not None:
        return {
            "ok": True,
            "spreadsheet_id": spreadsheet_id,
            "requestId": uid,
            "kkRow": existing["kkRow"],
            "dibRows": existing["dibRows"],
            "deduplicated": True,
        }

    # 2) Baca data untuk menentukan baris tujuan + cek nomor agenda duplikat.
    try:
        kk_values = sheets.get_values(
            spreadsheet_id,
            f"'{SHEET_KK}'!A1:X{KK_LAST_ROW_SCAN}",
            transport=transport,
        )
        dib_values = sheets.get_values(
            spreadsheet_id,
            f"'{SHEET_DIB}'!A1:T{DIB_LAST_ROW_SCAN}",
            transport=transport,
        )
    except SheetsApiError as exc:
        raise SheetsWriteError(str(exc)) from exc

    kk_state = _sheet_state(
        kk_values,
        signature=KK_HEADER_SIGNATURE,
        scan_rows=KK_HEADER_SCAN_ROWS,
        payload_indexes=KK_PAYLOAD_INDEXES,
        number_index=KK_NUMBER_INDEX,
    )
    dib_state = _sheet_state(
        dib_values,
        signature=DIB_HEADER_SIGNATURE,
        scan_rows=DIB_HEADER_SCAN_ROWS,
        payload_indexes=DIB_PAYLOAD_INDEXES,
        number_index=DIB_NUMBER_INDEX,
    )

    agenda_token = _number_token(common.get("agenda_number"))
    resolution = resolve_format_year(
        agenda_date=common.get("tanggal_agenda"),
        tanggal_surat=common.get("tanggal_surat"),
        explicit=common.get("format_year") or common.get("tahun_format"),
    )
    format_year = resolution.year
    if agenda_token and agenda_token != "0":
        for row_number, token in kk_state["numbers"]:
            if token == agenda_token:
                raise SheetsWriteError(
                    f"Nomor agenda {agenda_token} sudah ada di sheet {SHEET_KK} "
                    f"baris {row_number} pada tahun {format_year}. "
                    "Penulisan dibatalkan agar tidak dobel."
                )
    _validate_kk_header(kk_values, format_year, kk_state["header_row"])

    kk_row_number = kk_state["next_row"]
    dib_row_number = dib_state["next_row"]
    kk_row = build_kk_row(common, kk_row_number, separator=separator)
    dib_rows = build_dib_rows(common, items, dib_row_number, separator=separator)
    kk_columns = len(kk_row)

    # 3) Satu batchUpdate atomik: KK + DIB + dropdown/format + metadata ID unik.
    requests: List[Dict[str, Any]] = [
        _update_cells_request(kk_sheet_id, kk_row_number, [kk_row], kk_columns),
        _update_cells_request(dib_sheet_id, dib_row_number, dib_rows, DIB_COLUMNS),
    ]
    requests.extend(
        _copy_requests(
            kk_sheet_id,
            resolve_example_row(kk_example_row, DEFAULT_KK_EXAMPLE_ROW),
            kk_row_number,
            1,
            kk_columns,
        )
    )
    requests.extend(
        _copy_requests(
            dib_sheet_id,
            resolve_example_row(dib_example_row, DEFAULT_DIB_EXAMPLE_ROW),
            dib_row_number,
            len(dib_rows),
            DIB_COLUMNS,
        )
    )
    requests.append(_metadata_request(kk_sheet_id, kk_row_number, 1, uid))
    requests.append(_metadata_request(dib_sheet_id, dib_row_number, len(dib_rows), uid))

    try:
        sheets.batch_update(spreadsheet_id, requests, transport=transport)
    except SheetsApiError as exc:
        raise SheetsWriteError(str(exc)) from exc

    return {
        "ok": True,
        "spreadsheet_id": spreadsheet_id,
        "requestId": uid,
        "kkRow": kk_row_number,
        "dibRows": [dib_row_number + index for index in range(len(dib_rows))],
        "deduplicated": False,
    }


__all__ = [
    "DEFAULT_DIB_EXAMPLE_ROW",
    "DEFAULT_KK_EXAMPLE_ROW",
    "DIB_COLUMNS",
    "KK_COLUMNS",
    "METADATA_KEY",
    "SHEET_DIB",
    "SHEET_KK",
    "SheetsWriteError",
    "build_dib_rows",
    "build_kk_row",
    "example_rows_from_settings",
    "resolve_example_row",
    "write_bundle",
]
