from __future__ import annotations

import logging
import re
import subprocess
from difflib import get_close_matches
from typing import Any, Dict, List

from .master_loader import load_master_data
from .normalization import (
    normalize_kode_klasifikasi,
    normalize_no_berkas,
    normalize_nomor_surat,
)

logger = logging.getLogger("ocr-arsip.validator")

FLAG_MESSAGES = {
    "OCR_LOW_QUALITY": (
        "Kualitas OCR scan rendah atau buram pada sebagian halaman. "
        "Periksa nomor surat dan tanggal."
    ),
    "TEKS_MENCURIGAKAN": (
        "Teks dokumen mengandung indikasi upaya injeksi prompt (mis. perintah "
        "menimpa aturan). Hasil ekstraksi perlu pemeriksaan manual."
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
            timeout=3,
        )
    except Exception as exc:
        logger.debug("Notifikasi desktop gagal (abaikan): %s", exc)


def _coerce_float(value: Any, default: float) -> float:
    """Konversi angka tanpa mengubah nilai 0.0 menjadi nilai bawaan."""
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _coerce_int(value: Any, default: int = 0) -> int:
    if value is None or value == "":
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def validate_extraction(
    extraction: Dict[str, Any],
    ocr_result: Dict[str, Any],
    settings: Dict[str, Any],
) -> Dict[str, Any]:
    master = load_master_data()
    valid_codes = {
        normalize_kode_klasifikasi(c["code"]): c for c in master["classifications"]
    }
    valid_idx2_map = {it["index2"].lower(): it for it in master["indexes2"]}

    flags: List[str] = list(dict.fromkeys(extraction.get("review_flags") or []))
    llm_conf = _coerce_float(extraction.get("confidence_score"), 0.85)
    llm_conf = max(0.0, min(1.0, llm_conf))
    ocr_conf = _coerce_float(ocr_result.get("ocr_quality_score"), 0.95)
    ocr_conf = max(0.0, min(1.0, ocr_conf))

    no_berkas = normalize_no_berkas(extraction.get("no_berkas"))
    extraction["no_berkas"] = no_berkas
    if not no_berkas or not re.match(r"^[0-9]+[A-Z]?$", no_berkas):
        if "MISSING_AGENDA_NUMBER" not in flags:
            flags.append("MISSING_AGENDA_NUMBER")

    kode = normalize_kode_klasifikasi(extraction.get("kode_klasifikasi"))
    extraction["kode_klasifikasi"] = kode
    kode_disp = normalize_kode_klasifikasi(extraction.get("kode_klasifikasi_disposisi"))
    if extraction.get("kode_klasifikasi_disposisi") is not None:
        extraction["kode_klasifikasi_disposisi"] = kode_disp or None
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
    if not isinstance(items, list):
        items = []
        extraction["items"] = items
    sum_qty = 0
    for item in items:
        if not isinstance(item, dict):
            continue
        if "nomor_dokumen" in item:
            item["nomor_dokumen"] = normalize_nomor_surat(item.get("nomor_dokumen"))
        qty = _coerce_int(item.get("jumlah"), 1)
        if qty < 1:
            qty = 1
        item["jumlah"] = qty
        sum_qty += qty
    total_pages = _coerce_int(ocr_result.get("total_pages"), 0)
    if total_pages > 0 and sum_qty != total_pages:
        if "PAGE_COUNT_MISMATCH" not in flags:
            flags.append("PAGE_COUNT_MISMATCH")

    disp_dates = [
        it.get("tanggal_iso")
        for it in items
        if isinstance(it, dict)
        and it.get("jenis_dokumen") == "DISPOSISI"
        and it.get("tanggal_iso")
    ]
    other_dates = [
        it.get("tanggal_iso")
        for it in items
        if isinstance(it, dict)
        and it.get("jenis_dokumen") not in ("DISPOSISI", "LAMPIRAN")
        and it.get("tanggal_iso")
    ]
    if disp_dates and other_dates and disp_dates[0] < min(other_dates):
        if "DATE_ANOMALY" not in flags:
            flags.append("DATE_ANOMALY")
    if any(isinstance(it, dict) and not it.get("tanggal_iso") for it in items):
        if "DATE_ANOMALY" not in flags:
            flags.append("DATE_ANOMALY")

    low_text_pages = _coerce_int(ocr_result.get("low_text_pages"), 0)
    low_text_classified = bool(ocr_result.get("classified"))
    scan_buram_pages = _coerce_int(ocr_result.get("scan_buram_pages"), 0)
    # Flag kualitas rendah bila ada halaman minim teks DAN (belum terklasifikasi
    # via vision ATAU ada halaman scan_buram). Halaman foto/lampiran/kosong yang
    # sudah terklasifikasi tidak memicu penalti.
    if (
        low_text_pages > 0
        and "OCR_LOW_QUALITY" not in flags
        and (not low_text_classified or scan_buram_pages > 0)
    ):
        flags.append("OCR_LOW_QUALITY")

    penalty = 0.0
    for flag in flags:
        if flag in (
            "OCR_LOW_QUALITY",
            "TEKS_MENCURIGAKAN",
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
    threshold = _coerce_float(settings.get("confidence_threshold"), 0.85)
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
