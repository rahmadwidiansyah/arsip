"""Penyimpanan baris DIB di database dan rebuild XLSX dari database."""

from __future__ import annotations

import datetime
import re
from typing import Any, Dict, List, Tuple

import openpyxl

from .config import MASTER_XLSX_FILE, OUTPUT_XLSX_FILE
from .dib_sort import ROLE_BERKAS, sort_dib_rows
from .jobs import (
    insert_dib_rows,
    insert_index2_entries,
    list_dib_rows,
    list_dib_rows_sorted,
    list_index2_entries,
)
from .master_loader import load_master_data
from .normalization import (
    normalize_kode_klasifikasi,
    normalize_no_berkas,
    sanitize_xlsx_text,
)
from .xlsx_exporter import (
    DATE_NUMBER_FORMAT,
    FIRST_DATA_ROW,
    SHEET_ARCHIVE,
    _append_new_index2_to_workbook,
    _copy_row_style,
    _parse_iso_date,
    _tsv_cell,
    init_output_workbook,
)


def build_rows(
    payload: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], str, Dict[str, Any] | None]:
    """Validasi payload, hasilkan baris DB, TSV, dan calon entri Indeks 2."""
    no_berkas_raw = normalize_no_berkas(payload.get("no_berkas"))
    if not no_berkas_raw or not re.match(r"^[0-9]+[A-Z]?$", no_berkas_raw):
        raise ValueError(
            "Nomor berkas wajib diisi, angka atau angka dengan satu huruf."
        )

    kode = normalize_kode_klasifikasi(payload.get("kode_klasifikasi"))
    if not kode:
        raise ValueError("Kode klasifikasi wajib diisi.")

    indeks_2 = str(payload.get("indeks_2") or "").strip()
    suggested_indeks_1 = str(payload.get("suggested_indeks_1") or "").strip()
    development = str(payload.get("tingkat_perkembangan") or "Copy").strip()
    unit = str(payload.get("unit_pengolah") or "Kasubbag TU").strip()
    location = str(payload.get("lokasi_simpan") or "Ruang Subbag TU").strip()
    rack = str(payload.get("no_rak") or "1").strip()
    box = str(payload.get("no_box") or "").strip()
    folder = str(payload.get("no_folder") or "").strip()
    drive_url = str(payload.get("drive_url") or "").strip()

    items = payload.get("items") or []
    if not isinstance(items, list) or not items:
        raise ValueError("Minimal harus ada 1 item dokumen.")

    master_lookup = {
        normalize_kode_klasifikasi(entry["code"]): entry
        for entry in load_master_data()["classifications"]
    }
    kode_info = master_lookup.get(kode, {})
    indeks_1 = suggested_indeks_1 or str(kode_info.get("fungsi") or "")

    rows: List[Dict[str, Any]] = []
    tsv_lines: List[str] = []

    for index, item in enumerate(items):
        item_no = index + 1
        if not isinstance(item, dict):
            raise ValueError(f"Item ke-{item_no} harus berupa objek data.")
        tanggal_dt = _parse_iso_date(str(item.get("tanggal_iso") or ""), item_no)
        try:
            jumlah = int(item.get("jumlah") or 1)
        except (TypeError, ValueError):
            raise ValueError(
                f"Jumlah halaman item ke-{item_no} tidak valid: {item.get('jumlah')!r}."
            ) from None
        if jumlah < 1:
            raise ValueError(f"Jumlah halaman item ke-{item_no} minimal 1.")
        uraian = str(item.get("uraian_informasi") or "").strip()
        if not uraian:
            raise ValueError(f"Uraian informasi item ke-{item_no} tidak boleh kosong.")

        raw_document_id = payload.get("document_id")
        try:
            document_id = (
                int(raw_document_id) if raw_document_id not in (None, "") else None
            )
        except (TypeError, ValueError):
            document_id = None
        row = {
            "job_id": str(payload.get("job_id") or ""),
            "row_index": index,
            "document_id": document_id,
            "no_berkas": no_berkas_raw if index == 0 else "",
            "kode": kode,
            "mid_code": kode[:8],
            "indeks_1": indeks_1,
            "indeks_2": indeks_2,
            "no_item": item_no,
            "uraian": uraian,
            "tanggal": tanggal_dt.strftime("%Y-%m-%d"),
            "development": development,
            "jumlah": jumlah,
            "unit": unit,
            "location": location,
            "retensi_aktif": str(kode_info.get("aktif") or ""),
            "retensi_inaktif": str(kode_info.get("inaktif") or ""),
            "status_akhir": str(kode_info.get("nasib") or ""),
            "skkaad": str(kode_info.get("skkaad") or ""),
            "rack": rack,
            "box": box,
            "folder": folder,
            "drive_url": drive_url if index == 0 else "",
        }
        rows.append(row)

        tsv_lines.append(
            "\t".join(
                _tsv_cell(value)
                for value in (
                    row["no_berkas"],
                    kode,
                    row["mid_code"],
                    indeks_1,
                    indeks_2,
                    str(item_no),
                    uraian,
                    f"{tanggal_dt.month}/{tanggal_dt.day}/{tanggal_dt.year}",
                    development,
                    str(jumlah),
                    unit,
                    location,
                    row["retensi_aktif"],
                    row["retensi_inaktif"],
                    row["status_akhir"],
                    row["skkaad"],
                    rack,
                    box,
                    folder,
                    row["drive_url"],
                )
            )
        )

    index2_entry = None
    if payload.get("save_new_index2") and indeks_2:
        index2_entry = {
            "job_id": str(payload.get("job_id") or ""),
            "index1": indeks_1 or "Umum / Fasilitatif",
            "index2": indeks_2,
            "jra_code": kode,
            "keywords": "",
        }

    return rows, "\n".join(tsv_lines), index2_entry


def save_payload_to_db(job_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    payload = dict(payload)
    payload["job_id"] = job_id
    rows, tsv, index2_entry = build_rows(payload)

    inserted_ids = insert_dib_rows(rows)
    index2_added_db = 0
    index2_added_master = False
    index2_master_error = ""
    if index2_entry:
        index2_added_db = insert_index2_entries([index2_entry])
        try:
            index2_added_master = _append_new_index2_to_workbook(
                MASTER_XLSX_FILE,
                index2_entry["index1"],
                index2_entry["index2"],
                index2_entry["jra_code"],
            )
        except Exception as exc:
            index2_master_error = str(exc)

    raw_rows = list_dib_rows()
    ordered = sort_dib_rows(raw_rows)
    state = _build_output_state(raw_rows, ordered)
    position_by_id = {row["id"]: index for index, row in enumerate(ordered)}
    inserted_positions = [
        position_by_id[row_id] for row_id in inserted_ids if row_id in position_by_id
    ]
    if inserted_positions:
        first_row = FIRST_DATA_ROW + min(inserted_positions)
        last_row = FIRST_DATA_ROW + max(inserted_positions)
    else:
        first_row = state["last_row"] or FIRST_DATA_ROW
        last_row = first_row
    indexes2 = load_master_data()["indexes2"]
    index2_in_master = bool(index2_entry) and any(
        item["index2"].strip().lower() == index2_entry["index2"].strip().lower()
        for item in indexes2
    )
    return {
        "ok": True,
        "no_berkas": rows[0]["no_berkas"],
        "first_row": first_row,
        "last_row": last_row,
        "item_count": len(rows),
        "index2_added": bool(index2_added_db or index2_added_master),
        "index2_added_db": bool(index2_added_db),
        "index2_added_master": bool(index2_added_master),
        "index2_in_master": index2_in_master,
        "index2_master_error": index2_master_error,
        "row_override_ignored": bool(payload.get("row_override")),
        "tsv_clipboard": tsv,
        "state": state,
        "indexes2": indexes2,
    }


def write_rows_to_workbook(rows: List[Dict[str, Any]]) -> None:
    init_output_workbook(force_reset=True)
    wb = openpyxl.load_workbook(OUTPUT_XLSX_FILE)
    ws = wb[SHEET_ARCHIVE]

    for offset, row in enumerate(rows):
        r = FIRST_DATA_ROW + offset
        if r > FIRST_DATA_ROW:
            _copy_row_style(ws, FIRST_DATA_ROW, r)

        values = [
            (
                int(row["no_berkas"])
                if row["no_berkas"].isdigit()
                else sanitize_xlsx_text(row["no_berkas"]) or None
            ),
            sanitize_xlsx_text(row["kode"]),
            f"=MID(B{r},1,8)",
            f'=IF(B{r}="","",VLOOKUP(C{r},\'Master Klas JRA SKKAAD\'!$B$8:$H$1101,2,FALSE))',
            sanitize_xlsx_text(row["indeks_2"]) or None,
            row["no_item"],
            sanitize_xlsx_text(row["uraian"]),
        ]
        for column, value in enumerate(values, start=1):
            ws.cell(r, column).value = value

        date_cell = ws.cell(r, 8)
        year, month, day = [int(part) for part in row["tanggal"].split("-")]
        import datetime

        date_cell.value = datetime.date(year, month, day)
        date_cell.number_format = DATE_NUMBER_FORMAT

        ws.cell(r, 9).value = sanitize_xlsx_text(row["development"])
        ws.cell(r, 10).value = row["jumlah"]
        ws.cell(r, 11).value = sanitize_xlsx_text(row["unit"])
        ws.cell(r, 12).value = sanitize_xlsx_text(row["location"])
        for column, lookup_column in ((13, 4), (14, 5), (15, 6), (16, 7)):
            ws.cell(
                r, column
            ).value = f'=IF(B{r}="","",VLOOKUP(B{r},\'Master Klas JRA SKKAAD\'!$B$8:$H$1101,{lookup_column},FALSE))'
        ws.cell(r, 17).value = (
            int(row["rack"])
            if row["rack"].isdigit()
            else sanitize_xlsx_text(row["rack"])
        )
        ws.cell(r, 18).value = sanitize_xlsx_text(row["box"]) if row["box"] else None
        ws.cell(r, 19).value = (
            sanitize_xlsx_text(row["folder"]) if row["folder"] else None
        )
        ws.cell(r, 20).value = (
            sanitize_xlsx_text(row["drive_url"]) if row["drive_url"] else None
        )

    wb.save(OUTPUT_XLSX_FILE)
    wb.close()


def apply_index2_entries() -> None:
    entries = list_index2_entries()
    if not entries:
        return
    for entry in entries:
        _append_new_index2_to_workbook(
            MASTER_XLSX_FILE, entry["index1"], entry["index2"], entry["jra_code"]
        )
        _append_new_index2_to_workbook(
            OUTPUT_XLSX_FILE, entry["index1"], entry["index2"], entry["jra_code"]
        )


def export_workbook_from_db() -> str:
    rows = list_dib_rows_sorted()
    write_rows_to_workbook(rows)
    apply_index2_entries()
    return OUTPUT_XLSX_FILE


def reset_output_data() -> Dict[str, Any]:
    """Kosongkan file output tanpa menghapus baris database."""
    init_output_workbook(force_reset=True)
    return get_output_state_from_db()


def _tsv_formula_columns(separator: str) -> Dict[int, str]:
    """Rumus bebas tanda kutip agar aman saat di-paste sebagai TSV."""
    b_ref = f"INDEX(B:B{separator}ROW())"
    c_ref = f"INDEX(C:C{separator}ROW())"
    empty_ref = "INDEX(A:A;ROW())" if separator == ";" else "INDEX(A:A,ROW())"
    lookup = "'Master Klas JRA SKKAAD'!$B$8:$H$1101"
    columns = {
        3: f"=MID({b_ref}{separator}1{separator}8)",
        4: f"=VLOOKUP({c_ref}{separator}{lookup}{separator}2{separator}0)",
    }
    for column, lookup_index in ((13, 4), (14, 5), (15, 6), (16, 7)):
        columns[column] = (
            f"=IFERROR(VLOOKUP({b_ref}{separator}{lookup}{separator}{lookup_index}{separator}0)"
            f"{separator}{empty_ref})"
        )
    return columns


def _tsv_date(iso_date: str) -> str:
    try:
        value = datetime.date.fromisoformat(iso_date)
    except (TypeError, ValueError):
        return iso_date
    return f"{value.month}/{value.day}/{value.year}"


def _resolve_formula_separator(value: str | None) -> str:
    text = str(value or "").strip().lower()
    return "," if text in {"comma", ","} else ";"


def _build_tsv_lines(rows: List[Dict[str, Any]], resolved_separator: str) -> List[str]:
    formulas = _tsv_formula_columns(resolved_separator)
    lines: List[str] = []
    for row in rows:
        values: List[Any] = [
            row.get("no_berkas", ""),
            row.get("kode", ""),
            row.get("mid_code", ""),
            row.get("indeks_1", ""),
            row.get("indeks_2", ""),
            row.get("no_item", 1),
            row.get("uraian", ""),
            _tsv_date(str(row.get("tanggal") or "")),
            row.get("development", ""),
            row.get("jumlah", 1),
            row.get("unit", ""),
            row.get("location", ""),
            row.get("retensi_aktif", ""),
            row.get("retensi_inaktif", ""),
            row.get("status_akhir", ""),
            row.get("skkaad", ""),
            row.get("rack", ""),
            row.get("box", ""),
            row.get("folder", ""),
            row.get("drive_url", ""),
        ]
        cells: List[str] = []
        for column, value in enumerate(values, start=1):
            if column in formulas:
                cells.append(_tsv_cell(formulas[column], allow_formula=True))
            else:
                cells.append(_tsv_cell(value))
        lines.append("\t".join(cells))
    return lines


def build_tsv_from_rows(
    rows: List[Dict[str, Any]],
    separator: str | None = "semicolon",
) -> str:
    """Bangun TSV 20 kolom untuk baris-baris DIB tertentu (misal baris terpilih)."""
    resolved_separator = _resolve_formula_separator(separator)
    return "\n".join(_build_tsv_lines(list(rows or []), resolved_separator))


def build_tsv_from_db(
    separator: str | None = "semicolon",
    row_from: int | None = None,
    row_to: int | None = None,
) -> str:
    """Bangun TSV 20 kolom dari database, lengkap dengan rumus MID/VLOOKUP.

    row_from dan row_to adalah nomor baris 1-based (urutan di database).
    None berarti tidak ada batas di sisi tersebut.
    """
    resolved_separator = _resolve_formula_separator(separator)
    all_rows = list_dib_rows_sorted()
    start = (row_from - 1) if row_from and row_from >= 1 else 0
    end = row_to if row_to and row_to >= 1 else len(all_rows)
    selected_rows = all_rows[start:end]
    return "\n".join(_build_tsv_lines(selected_rows, resolved_separator))


def _build_output_state(
    raw_rows: List[Dict[str, Any]], rows: List[Dict[str, Any]]
) -> Dict[str, Any]:
    total = len(rows)

    parents = [
        row
        for row in rows
        if row["role"] == ROLE_BERKAS and str(row["no_berkas"]).strip()
    ]
    latest = parents[-1]["no_berkas"] if parents else ""
    max_number = 0
    for row in parents:
        match = re.match(r"^(\d+)", row["no_berkas"])
        if match:
            max_number = max(max_number, int(match.group(1)))

    position_by_id = {row["id"]: index for index, row in enumerate(rows)}
    recent = [
        {
            "row": FIRST_DATA_ROW + position_by_id.get(row["id"], 0),
            "no_berkas": row["no_berkas"],
            "kode": row["kode"],
            "indeks_2": row["indeks_2"],
            "no_item": row["no_item"],
            "uraian": row["uraian"],
            "tanggal": row["tanggal"],
            "jumlah": row["jumlah"],
            "keterangan": row["drive_url"],
        }
        for row in raw_rows[-15:]
    ]

    return {
        "output_path": str(OUTPUT_XLSX_FILE),
        "next_row": FIRST_DATA_ROW + total,
        "last_row": FIRST_DATA_ROW + total - 1 if total else None,
        "latest_berkas": latest or None,
        "next_berkas_suggestion": str(max_number + 1),
        "total_saved_rows": total,
        "recent_rows": recent,
    }


def get_output_state_from_db() -> Dict[str, Any]:
    raw_rows = list_dib_rows()
    return _build_output_state(raw_rows, sort_dib_rows(raw_rows))
