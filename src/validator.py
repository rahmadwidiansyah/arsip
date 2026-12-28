from __future__ import annotations

import re
import subprocess
from difflib import get_close_matches
from typing import Any, Dict, List

from .master_loader import load_master_data

FLAG_MESSAGES = {
    "OCR_LOW_QUALITY": (
        "Kualitas OCR scan rendah atau buram pada sebagian halaman. "
        "Periksa nomor surat dan tanggal."
    ),
    "PAGE_COUNT_MISMATCH": (
        "Total kolom Jumlah halaman item tidak sama dengan jumlah halaman PDF."
    ),
    "KODE_KLASIFIKASI_BERBEDA": (
        "Kode klasifikasi di Disposisi berbeda dengan Nota Dinas. "
        "Sistem memakai kode Nota Dinas."
    ),
    "KODE_KLASIFIKASI_TIDAK_YAKIN": (
        "Kode klasifikasi perlu diverifikasi manual terhadap Master JRA."
    ),
    "KODE_KLASIFIKASI_TIDAK_TERDAFTAR": (
        "Kode klasifikasi hasil ekstraksi tidak ditemukan di Master Klas JRA SKKAAD."
    ),
    "NEW_INDEX2_GENERATED": (
        "Indeks 2 baru dibuat karena belum ada di Master Indeks 2. "
        "Periksa dan centang simpan jika sudah sesuai."
    ),
    "DATE_ANOMALY": (
        "Tanggal Disposisi lebih awal daripada tanggal surat masuk atau "
        "format tanggal kosong."
    ),
    "MISSING_AGENDA_NUMBER": (
        "Nomor Berkas atau Nomor Agenda Disposisi kosong atau formatnya tidak valid."
    ),
}


def send_desktop_notification(title: str, body: str) -> None:
    try:
        subprocess.run(
            ["notify-send", "-u", "normal", "-a", "OCR Arsip", title, body],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def validate_extraction(
    extraction: Dict[str, Any],
    ocr_result: Dict[str, Any],
    settings: Dict[str, Any],
) -> Dict[str, Any]:
    master = load_master_data()
    valid_codes = {c["code"]: c for c in master["classifications"]}
    valid_idx2_map = {it["index2"].lower(): it for it in master["indexes2"]}

    flags: List[str] = list(dict.fromkeys(extraction.get("review_flags") or []))
    try:
        llm_conf = float(extraction.get("confidence_score") or 0.85)
    except (TypeError, ValueError):
        llm_conf = 0.85
    llm_conf = max(0.0, min(1.0, llm_conf))
    try:
        ocr_conf = float(ocr_result.get("ocr_quality_score") or 0.95)
    except (TypeError, ValueError):
        ocr_conf = 0.95

    no_berkas = str(extraction.get("no_berkas") or "").strip().upper()
    if not no_berkas or not re.match(r"^[0-9]+[A-Z]?$", no_berkas):
        if "MISSING_AGENDA_NUMBER" not in flags:
            flags.append("MISSING_AGENDA_NUMBER")

    kode = str(extraction.get("kode_klasifikasi") or "").strip().upper()
    kode_disp = str(extraction.get("kode_klasifikasi_disposisi") or "").strip().upper()
    suggested_codes: List[Dict[str, str]] = []

    if kode_disp and kode and kode_disp != kode:
        if "KODE_KLASIFIKASI_BERBEDA" not in flags:
            flags.append("KODE_KLASIFIKASI_BERBEDA")

    if not kode or kode not in valid_codes:
        if "KODE_KLASIFIKASI_TIDAK_TERDAFTAR" not in flags:
            flags.append("KODE_KLASIFIKASI_TIDAK_TERDAFTAR")
        close = get_close_matches(kode, list(valid_codes.keys()), n=5, cutoff=0.4)
        suggested_codes = [valid_codes[c] for c in close]
    else:
        suggested_codes = [valid_codes[kode]]

    idx2 = str(extraction.get("indeks_2") or "").strip()
    if idx2.lower() in valid_idx2_map:
        extraction["indeks_2"] = valid_idx2_map[idx2.lower()]["index2"]
        extraction["is_new_index2"] = False
        if "NEW_INDEX2_GENERATED" in flags:
            flags.remove("NEW_INDEX2_GENERATED")
    else:
        extraction["is_new_index2"] = True
        if idx2 and "NEW_INDEX2_GENERATED" not in flags:
            flags.append("NEW_INDEX2_GENERATED")

    items = extraction.get("items") or []
    total_pages = int(ocr_result.get("total_pages") or 0)
    sum_qty = sum(int(it.get("jumlah") or 1) for it in items)
    if total_pages > 0 and sum_qty != total_pages:
        if "PAGE_COUNT_MISMATCH" not in flags:
            flags.append("PAGE_COUNT_MISMATCH")

    disp_dates = [
        it.get("tanggal_iso")
        for it in items
        if it.get("jenis_dokumen") == "DISPOSISI" and it.get("tanggal_iso")
    ]
    other_dates = [
        it.get("tanggal_iso")
        for it in items
        if it.get("jenis_dokumen") not in ("DISPOSISI", "LAMPIRAN")
        and it.get("tanggal_iso")
    ]
    if disp_dates and other_dates and disp_dates[0] < min(other_dates):
        if "DATE_ANOMALY" not in flags:
            flags.append("DATE_ANOMALY")
    if any(not it.get("tanggal_iso") for it in items):
        if "DATE_ANOMALY" not in flags:
            flags.append("DATE_ANOMALY")

    if ocr_result.get("low_text_pages", 0) > 0 and "OCR_LOW_QUALITY" not in flags:
        flags.append("OCR_LOW_QUALITY")

    penalty = 0.0
    for flag in flags:
        if flag in (
            "OCR_LOW_QUALITY",
            "KODE_KLASIFIKASI_TIDAK_TERDAFTAR",
            "MISSING_AGENDA_NUMBER",
            "DATE_ANOMALY",
        ):
            penalty += 0.12
        elif flag in (
            "KODE_KLASIFIKASI_BERBEDA",
            "PAGE_COUNT_MISMATCH",
            "KODE_KLASIFIKASI_TIDAK_YAKIN",
        ):
            penalty += 0.08
        elif flag == "NEW_INDEX2_GENERATED":
            penalty += 0.04

    combined_score = round(max(0.10, min(llm_conf, ocr_conf) - penalty), 2)
    threshold = float(settings.get("confidence_threshold") or 0.85)
    needs_review = (combined_score < threshold) or (len(flags) > 0)

    extraction["confidence_score"] = combined_score
    extraction["review_flags"] = flags
    extraction["flag_details"] = [
        {"code": flag, "message": FLAG_MESSAGES.get(flag, flag)} for flag in flags
    ]
    extraction["needs_review"] = needs_review
    extraction["suggested_codes"] = suggested_codes

    if needs_review and settings.get("desktop_notification", True):
        reasons = ", ".join(flags) if flags else f"Skor {int(combined_score * 100)}%"
        send_desktop_notification(
            f"Perlu cek: Berkas {no_berkas or '?'} ({int(combined_score * 100)}%)",
            reasons,
        )

    return extraction
