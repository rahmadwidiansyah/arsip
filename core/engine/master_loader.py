from __future__ import annotations

from typing import Any, Dict, List
import openpyxl

from .config import MASTER_XLSX_FILE

SHEET_CLASSIFICATION = "Master Klas JRA SKKAAD"
SHEET_UNIT = "Master UP"
SHEET_INDEX2 = "Master Indeks 2"
SHEET_ARCHIVE = "Master DIB"


def ensure_master_exists() -> None:
    if not MASTER_XLSX_FILE.exists():
        raise FileNotFoundError(
            f"File master tidak ditemukan di '{MASTER_XLSX_FILE}'. "
            "Letakkan workbook master di config/master_reference.xlsx. "
            "Workbook ini memuat sheet Master Klas JRA SKKAAD, Master UP, "
            "Master Indeks 2, dan Master DIB. Setelah file tersedia, jalankan "
            "kembali proses."
        )


def _detect_template_warning(wb: openpyxl.Workbook) -> str:
    if SHEET_CLASSIFICATION not in wb.sheetnames:
        return ""
    try:
        first_cell = wb[SHEET_CLASSIFICATION].cell(1, 1).value
    except Exception:
        return ""
    marker = str(first_cell or "").upper()
    if "TEMPLATE" in marker or "GANTI ISI" in marker:
        return (
            "Master referensi masih memakai template awal. Ganti "
            "config/master_reference.xlsx dengan workbook master asli agar "
            "kode klasifikasi, retensi, dan Indeks 2 lengkap."
        )
    return ""


def load_master_data() -> Dict[str, Any]:
    ensure_master_exists()
    wb = openpyxl.load_workbook(MASTER_XLSX_FILE, data_only=True, read_only=True)
    warning = _detect_template_warning(wb)

    classifications: List[Dict[str, str]] = []
    seen_codes = set()
    if SHEET_CLASSIFICATION in wb.sheetnames:
        ws_jra = wb[SHEET_CLASSIFICATION]
        for row in ws_jra.iter_rows(
            min_row=8, max_row=1101, min_col=2, max_col=8, values_only=True
        ):
            code = str(row[0] or "").strip()
            if not code or code in seen_codes:
                continue
            seen_codes.add(code)
            classifications.append(
                {
                    "code": code,
                    "fungsi": str(row[1] or "").strip(),
                    "uraian": str(row[2] or "").strip(),
                    "aktif": str(row[3] or "").strip(),
                    "inaktif": str(row[4] or "").strip(),
                    "nasib": str(row[5] or "").strip(),
                    "skkaad": str(row[6] or "").strip(),
                }
            )

    units: List[str] = []
    if SHEET_UNIT in wb.sheetnames:
        ws_up = wb[SHEET_UNIT]
        for row in ws_up.iter_rows(
            min_row=4, max_row=79, min_col=1, max_col=1, values_only=True
        ):
            unit = str(row[0] or "").strip()
            if unit and unit not in units:
                units.append(unit)

    indexes2: List[Dict[str, str]] = []
    seen_idx2 = set()
    idx2_sheet_name = next(
        (s for s in wb.sheetnames if s.lower().startswith("master indeks 2")),
        None,
    )
    if idx2_sheet_name:
        ws_idx2 = wb[idx2_sheet_name]
        for row in ws_idx2.iter_rows(min_row=2, min_col=1, max_col=4, values_only=True):
            idx1 = str(row[0] or "").strip()
            idx2 = str(row[1] or "").strip()
            if not idx2:
                continue
            key = idx2.lower()
            if key in seen_idx2:
                continue
            seen_idx2.add(key)
            indexes2.append(
                {
                    "index1": idx1,
                    "index2": idx2,
                    "jra_code": str(row[2] or "").strip(),
                    "keywords": str(row[3] or "").strip(),
                }
            )

    wb.close()
    return {
        "classifications": classifications,
        "units": units,
        "indexes2": indexes2,
        "warnings": [warning] if warning else [],
    }


def build_prompt_reference_context(master: Dict[str, Any]) -> str:
    """Menyusun ringkasan Master Indeks 2 dan Master Klas JRA untuk prompt LLM."""
    lines: List[str] = []
    lines.append(
        "### DAFTAR REFERENSI MASTER INDEKS 2 (Indeks 2 | Kode JRA | Indeks 1):"
    )
    for it in master["indexes2"]:
        lines.append(f"- {it['index2']} | {it['jra_code']} | {it['index1']}")

    lines.append(
        "\n### DAFTAR KODE KLASIFIKASI MASTER JRA (Kode | Fungsi | Ringkasan):"
    )
    for c in master["classifications"]:
        if "." in c["code"]:
            uraian_short = c["uraian"].replace("\n", " ")[:110]
            lines.append(f"- {c['code']} | {c['fungsi']} | {uraian_short}")

    return "\n".join(lines)
