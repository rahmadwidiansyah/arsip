from __future__ import annotations

import datetime
import re
import shutil
import threading
from copy import copy
from typing import Any, Dict, List

import openpyxl

from .config import MASTER_XLSX_FILE, OUTPUT_XLSX_FILE
from .master_loader import SHEET_ARCHIVE, ensure_master_exists, load_master_data
from .normalization import (
    normalize_kode_klasifikasi,
    normalize_no_berkas,
    sanitize_spreadsheet_cell,
    sanitize_xlsx_text,
)

FIRST_DATA_ROW = 10
PAYLOAD_COL_INDEXES = [0, 4, 5, 6, 7, 9, 19]
DATE_NUMBER_FORMAT = "mm-dd-yy"

_INDEX2_WRITE_LOCK = threading.Lock()


def _tsv_cell(value: Any, allow_formula: bool = False) -> str:
    """Satu sel TSV harus satu baris fisik dan aman dari formula injection."""
    text = "" if value is None else str(value)
    text = " ".join(text.replace("\t", " ").split())
    if allow_formula:
        return text
    return sanitize_spreadsheet_cell(text)


def _row_has_payload(row_values: tuple[Any, ...]) -> bool:
    for idx in PAYLOAD_COL_INDEXES:
        if idx < len(row_values):
            val = row_values[idx]
            if val is not None and str(val).strip() != "":
                return True
    return False


def init_output_workbook(force_reset: bool = False) -> None:
    ensure_master_exists()
    if OUTPUT_XLSX_FILE.exists() and not force_reset:
        return

    shutil.copy2(MASTER_XLSX_FILE, OUTPUT_XLSX_FILE)
    wb = openpyxl.load_workbook(OUTPUT_XLSX_FILE)
    if SHEET_ARCHIVE not in wb.sheetnames:
        wb.close()
        raise ValueError(f"Sheet '{SHEET_ARCHIVE}' tidak ditemukan di master workbook.")

    ws = wb[SHEET_ARCHIVE]
    if ws.max_row >= FIRST_DATA_ROW:
        for r in range(FIRST_DATA_ROW, ws.max_row + 1):
            for c in range(1, ws.max_column + 1):
                cell = ws.cell(r, c)
                cell.value = None
                cell.hyperlink = None
    wb.save(OUTPUT_XLSX_FILE)
    wb.close()


def get_output_state() -> Dict[str, Any]:
    init_output_workbook(force_reset=False)
    wb = openpyxl.load_workbook(OUTPUT_XLSX_FILE, data_only=True, read_only=True)
    ws = wb[SHEET_ARCHIVE]

    last_row = FIRST_DATA_ROW - 1
    max_berkas_num = 0
    latest_berkas_str = ""
    recent_rows: List[Dict[str, Any]] = []

    for r_idx, row in enumerate(
        ws.iter_rows(min_row=FIRST_DATA_ROW, min_col=1, max_col=20, values_only=True),
        start=FIRST_DATA_ROW,
    ):
        if _row_has_payload(row):
            last_row = r_idx
            berkas_val = str(row[0] or "").strip()
            if berkas_val:
                latest_berkas_str = berkas_val
                match = re.match(r"^(\d+)", berkas_val)
                if match:
                    num = int(match.group(1))
                    if num > max_berkas_num:
                        max_berkas_num = num
            recent_rows.append(
                {
                    "row": r_idx,
                    "no_berkas": berkas_val,
                    "kode": str(row[1] or ""),
                    "indeks_2": str(row[4] or ""),
                    "no_item": row[5],
                    "uraian": str(row[6] or ""),
                    "tanggal": (
                        row[7].strftime("%Y-%m-%d")
                        if isinstance(row[7], (datetime.date, datetime.datetime))
                        else str(row[7] or "")
                    ),
                    "jumlah": row[9],
                    "keterangan": str(row[19] or ""),
                }
            )

    wb.close()
    return {
        "output_path": str(OUTPUT_XLSX_FILE),
        "next_row": last_row + 1,
        "last_row": last_row if last_row >= FIRST_DATA_ROW else None,
        "latest_berkas": latest_berkas_str or None,
        "next_berkas_suggestion": str(max_berkas_num + 1),
        "total_saved_rows": len(recent_rows),
        "recent_rows": recent_rows[-15:],
    }


def _copy_row_style(
    ws: openpyxl.worksheet.worksheet.Worksheet, src_row: int, dst_row: int
) -> None:
    if src_row < 1 or src_row == dst_row:
        return
    for c in range(1, 21):
        src = ws.cell(src_row, c)
        dst = ws.cell(dst_row, c)
        if src.has_style:
            dst.font = copy(src.font)
            dst.fill = copy(src.fill)
            dst.border = copy(src.border)
            dst.alignment = copy(src.alignment)
            dst.number_format = src.number_format

    src_height = ws.row_dimensions[src_row].height
    if src_height:
        ws.row_dimensions[dst_row].height = src_height


def _parse_iso_date(iso_str: str, item_no: int) -> datetime.date:
    text = str(iso_str or "").strip()
    parts = text.split("-")
    if len(parts) != 3:
        raise ValueError(
            f"Tanggal item ke-{item_no} kosong atau tidak valid. Gunakan format YYYY-MM-DD."
        )
    try:
        return datetime.date(int(parts[0]), int(parts[1]), int(parts[2]))
    except ValueError as exc:
        raise ValueError(
            f"Tanggal item ke-{item_no} tidak valid: {text}."
        ) from exc


def _append_new_index2_to_workbook(
    xlsx_path: Any,
    indeks_1: str,
    indeks_2: str,
    kode_jra: str,
) -> bool:
    if not indeks_2.strip():
        return False
    with _INDEX2_WRITE_LOCK:
        return _append_new_index2_unlocked(xlsx_path, indeks_1, indeks_2, kode_jra)


def _append_new_index2_unlocked(
    xlsx_path: Any,
    indeks_1: str,
    indeks_2: str,
    kode_jra: str,
) -> bool:
    wb = openpyxl.load_workbook(xlsx_path)
    idx2_sheet_name = next(
        (s for s in wb.sheetnames if s.lower().startswith("master indeks 2")),
        None,
    )
    if not idx2_sheet_name:
        wb.close()
        return False

    ws = wb[idx2_sheet_name]
    target_lower = indeks_2.strip().lower()
    for r in range(2, ws.max_row + 1):
        existing = str(ws.cell(r, 2).value or "").strip().lower()
        if existing == target_lower:
            wb.close()
            return False

    new_row = ws.max_row + 1
    ws.cell(new_row, 1).value = sanitize_xlsx_text(
        indeks_1.strip() or "Umum / Fasilitatif"
    )
    ws.cell(new_row, 2).value = sanitize_xlsx_text(indeks_2.strip())
    ws.cell(new_row, 3).value = sanitize_xlsx_text(kode_jra.strip().upper())
    ws.cell(new_row, 4).value = ""
    wb.save(xlsx_path)
    wb.close()
    return True


def append_berkas_to_xlsx(payload: Dict[str, Any]) -> Dict[str, Any]:
    init_output_workbook(force_reset=False)
    state = get_output_state()

    no_berkas_raw = normalize_no_berkas(payload.get("no_berkas"))
    if not no_berkas_raw or not re.match(r"^[0-9]+[A-Z]?$", no_berkas_raw):
        raise ValueError(
            "Nomor berkas wajib diisi (angka atau angka+huruf seperti 312 atau 312A)."
        )

    no_berkas_val: int | str = (
        int(no_berkas_raw) if no_berkas_raw.isdigit() else no_berkas_raw
    )

    kode = normalize_kode_klasifikasi(payload.get("kode_klasifikasi"))
    if not kode:
        raise ValueError("Kode klasifikasi wajib diisi.")

    indeks_2 = str(payload.get("indeks_2") or "").strip()
    suggested_indeks_1 = str(payload.get("suggested_indeks_1") or "").strip()
    save_new_index2 = bool(payload.get("save_new_index2", False))

    development = str(payload.get("tingkat_perkembangan") or "Copy").strip()
    unit = str(payload.get("unit_pengolah") or "Kasubbag TU").strip()
    location = str(payload.get("lokasi_simpan") or "Ruang Subbag TU").strip()
    rack_raw = str(payload.get("no_rak") or "1").strip()
    rack_val: int | str = int(rack_raw) if rack_raw.isdigit() else rack_raw
    box = str(payload.get("no_box") or "").strip() or None
    folder = str(payload.get("no_folder") or "").strip() or None
    drive_url = str(payload.get("drive_url") or "").strip() or None

    items: List[Dict[str, Any]] = payload.get("items") or []
    if not items:
        raise ValueError("Minimal harus ada 1 item dokumen dalam berkas.")

    row_override = payload.get("row_override")
    start_row = int(row_override) if row_override else int(state["next_row"])
    if start_row < FIRST_DATA_ROW:
        raise ValueError(f"Baris mulai minimal baris {FIRST_DATA_ROW}.")

    wb = openpyxl.load_workbook(OUTPUT_XLSX_FILE)
    ws = wb[SHEET_ARCHIVE]

    for offset in range(len(items)):
        check_vals = tuple(
            ws.cell(start_row + offset, c).value for c in range(1, 21)
        )
        if _row_has_payload(check_vals):
            wb.close()
            raise ValueError(
                f"Baris {start_row + offset} pada file output sudah berisi data. "
                "Kosongkan override baris atau reset file output terlebih dahulu."
            )

    written_tsv_lines: List[str] = []
    master_lookup: Dict[str, Dict[str, str]] = {}
    for entry in load_master_data()["classifications"]:
        master_lookup[entry["code"]] = entry

    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            wb.close()
            raise ValueError(f"Item ke-{idx + 1} harus berupa objek data.")
        r = start_row + idx
        is_first = idx == 0
        item_no = idx + 1

        if r > FIRST_DATA_ROW:
            _copy_row_style(ws, FIRST_DATA_ROW, r)

        tanggal_dt = _parse_iso_date(str(item.get("tanggal_iso")), item_no)
        try:
            jumlah_val = int(item.get("jumlah") or 1)
        except (TypeError, ValueError):
            wb.close()
            raise ValueError(
                f"Jumlah halaman item ke-{item_no} tidak valid: {item.get('jumlah')!r}."
            ) from None
        if jumlah_val < 1:
            wb.close()
            raise ValueError(f"Jumlah halaman item ke-{item_no} minimal 1.")
        uraian_val = str(item.get("uraian_informasi") or "").strip()
        if not uraian_val:
            wb.close()
            raise ValueError(
                f"Uraian informasi pada item ke-{item_no} tidak boleh kosong."
            )

        ws.cell(r, 1).value = no_berkas_val if is_first else None
        ws.cell(r, 2).value = sanitize_xlsx_text(kode)
        ws.cell(r, 3).value = f"=MID(B{r},1,8)"
        ws.cell(r, 4).value = (
            f'=IF(B{r}="","",VLOOKUP(C{r},\'Master Klas JRA SKKAAD\'!$B$8:$H$1101,2,FALSE))'
        )
        ws.cell(r, 5).value = sanitize_xlsx_text(indeks_2) or None
        ws.cell(r, 6).value = idx + 1
        ws.cell(r, 7).value = sanitize_xlsx_text(uraian_val)

        cell_date = ws.cell(r, 8)
        cell_date.value = tanggal_dt
        cell_date.number_format = DATE_NUMBER_FORMAT

        ws.cell(r, 9).value = sanitize_xlsx_text(development)
        ws.cell(r, 10).value = jumlah_val
        ws.cell(r, 11).value = sanitize_xlsx_text(unit)
        ws.cell(r, 12).value = sanitize_xlsx_text(location)
        ws.cell(r, 13).value = (
            f'=IF(B{r}="","",VLOOKUP(B{r},\'Master Klas JRA SKKAAD\'!$B$8:$H$1101,4,FALSE))'
        )
        ws.cell(r, 14).value = (
            f'=IF(B{r}="","",VLOOKUP(B{r},\'Master Klas JRA SKKAAD\'!$B$8:$H$1101,5,FALSE))'
        )
        ws.cell(r, 15).value = (
            f'=IF(B{r}="","",VLOOKUP(B{r},\'Master Klas JRA SKKAAD\'!$B$8:$H$1101,6,FALSE))'
        )
        ws.cell(r, 16).value = (
            f'=IF(B{r}="","",VLOOKUP(B{r},\'Master Klas JRA SKKAAD\'!$B$8:$H$1101,7,FALSE))'
        )
        ws.cell(r, 17).value = (
            rack_val if isinstance(rack_val, int) else sanitize_xlsx_text(rack_val)
        )
        ws.cell(r, 18).value = sanitize_xlsx_text(box) if box else None
        ws.cell(r, 19).value = sanitize_xlsx_text(folder) if folder else None
        ws.cell(r, 20).value = (
            sanitize_xlsx_text(drive_url) if is_first and drive_url else None
        )

        kode_info = master_lookup.get(kode, {})
        tsv_indeks_1 = suggested_indeks_1 or str(kode_info.get("fungsi") or "")

        tsv_cols = [
            str(no_berkas_val) if is_first else "",
            kode,
            kode[:8],
            tsv_indeks_1,
            indeks_2,
            str(idx + 1),
            uraian_val,
            f"{tanggal_dt.month}/{tanggal_dt.day}/{tanggal_dt.year}",
            development,
            str(jumlah_val),
            unit,
            location,
            str(kode_info.get("aktif") or ""),
            str(kode_info.get("inaktif") or ""),
            str(kode_info.get("nasib") or ""),
            str(kode_info.get("skkaad") or ""),
            str(rack_val),
            box or "",
            folder or "",
            (drive_url or "") if is_first else "",
        ]
        written_tsv_lines.append("\t".join(_tsv_cell(col) for col in tsv_cols))

    wb.save(OUTPUT_XLSX_FILE)
    wb.close()

    index2_added = False
    if save_new_index2 and indeks_2:
        _append_new_index2_to_workbook(
            MASTER_XLSX_FILE, suggested_indeks_1, indeks_2, kode
        )
        index2_added = _append_new_index2_to_workbook(
            OUTPUT_XLSX_FILE, suggested_indeks_1, indeks_2, kode
        )

    return {
        "ok": True,
        "no_berkas": no_berkas_raw,
        "first_row": start_row,
        "last_row": start_row + len(items) - 1,
        "item_count": len(items),
        "index2_added": index2_added,
        "tsv_clipboard": "\n".join(written_tsv_lines),
        "state": get_output_state(),
    }
