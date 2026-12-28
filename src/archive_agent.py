from __future__ import annotations

import datetime as _dt
import re
from typing import Any, Dict, List, Optional

from .config import SKILL_FILE
from .llm_adapter import call_llm_json
from .master_loader import build_prompt_reference_context, load_master_data

MONTHS_ID = [
    "Januari",
    "Februari",
    "Maret",
    "April",
    "Mei",
    "Juni",
    "Juli",
    "Agustus",
    "September",
    "Oktober",
    "November",
    "Desember",
]

DOC_LABEL_MAP = {
    "DISPOSISI": "Disposisi",
    "NOTA_DINAS": "Nota Dinas",
    "SURAT_TUGAS": "Surat Tugas",
    "SURAT_UNDANGAN": "Surat Undangan",
    "SURAT_PERMOHONAN": "Surat Permohonan",
    "SURAT_PEMBERITAHUAN": "Surat Pemberitahuan",
    "SURAT_EDARAN": "Surat Edaran",
    "SURAT_TAGIHAN": "Surat Tagihan",
    "INSTRUKSI": "Instruksi",
    "KEPUTUSAN": "Keputusan",
    "SURAT_PENGANTAR": "Surat Pengantar",
    "SURAT_KETERANGAN": "Surat Keterangan",
    "SURAT_EKSTERNAL": "Surat",
    "LAMPIRAN": "Lampiran",
}

_MONTH_LOOKUP = {name.lower(): idx + 1 for idx, name in enumerate(MONTHS_ID)}
_MONTH_LOOKUP.update(
    {
        "jan": 1,
        "feb": 2,
        "mar": 3,
        "apr": 4,
        "may": 5,
        "jun": 6,
        "jul": 7,
        "aug": 8,
        "ags": 8,
        "sep": 9,
        "oct": 10,
        "okt": 10,
        "nov": 11,
        "dec": 12,
        "des": 12,
    }
)


class AgentError(RuntimeError):
    pass


def load_skill_system_prompt() -> str:
    if not SKILL_FILE.exists():
        raise FileNotFoundError(f"File skill tidak ditemukan: {SKILL_FILE}")
    raw = SKILL_FILE.read_text(encoding="utf-8")
    stripped = re.sub(r"^---\s*\n.*?\n---\s*\n", "", raw, count=1, flags=re.DOTALL)
    return stripped.strip()


def format_indonesian_date(iso_date: str) -> str:
    parts = str(iso_date or "").strip().split("-")
    if len(parts) != 3:
        return ""
    try:
        year, month, day = int(parts[0]), int(parts[1]), int(parts[2])
        if 1 <= month <= 12 and 1 <= day <= 31:
            return f"{day:02d} {MONTHS_ID[month - 1]} {year}"
    except ValueError:
        pass
    return ""


def normalize_iso_date(value: Any) -> str:
    if isinstance(value, (_dt.date, _dt.datetime)):
        return value.strftime("%Y-%m-%d")
    text = str(value or "").strip()
    if not text:
        return ""

    iso = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$", text)
    if iso:
        year, month, day = (int(g) for g in iso.groups())
    else:
        dmy = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$", text)
        if dmy:
            day, month, year = (int(g) for g in dmy.groups())
        else:
            named = re.match(r"^(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})$", text)
            if not named:
                return ""
            day = int(named.group(1))
            month = _MONTH_LOOKUP.get(named.group(2).lower(), 0)
            year = int(named.group(3))

    try:
        return _dt.date(year, month, day).strftime("%Y-%m-%d")
    except ValueError:
        return ""


def _collapse_spaces(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def build_uraian_informasi(
    item: Dict[str, Any],
    parent_item: Optional[Dict[str, Any]],
    settings: Dict[str, Any],
) -> str:
    jtype = str(item.get("jenis_dokumen") or "").upper().strip()
    nomor = str(item.get("nomor_dokumen") or "").strip()
    tgl_id = format_indonesian_date(str(item.get("tanggal_iso") or ""))
    dari = str(item.get("dari") or "").strip()
    kepada = str(item.get("kepada") or "").strip()
    perihal = str(item.get("perihal") or "").strip()
    date_part = f"Tanggal {tgl_id} " if tgl_id else ""

    if jtype == "DISPOSISI":
        dari = settings.get(
            "default_disposition_from", "Kepala TVRI Stasiun Jawa Tengah"
        )
        kepada = settings.get(
            "default_disposition_to", "Kepala Sub Bagian Tata Usaha"
        )
        agenda_part = f"Nomor Agenda {nomor} " if nomor else ""
        text = (
            f"Disposisi {agenda_part}{date_part}"
            f"dari {dari} Kepada {kepada} Perihal {perihal}"
        )
        return _collapse_spaces(text)

    if jtype == "NOTA_DINAS":
        no_part = f"Nomor {nomor} " if nomor else ""
        text = (
            f"Nota Dinas {no_part}{date_part}"
            f"dari {dari} Kepada {kepada} Perihal {perihal}"
        )
        return _collapse_spaces(text)

    if jtype == "SURAT_TUGAS":
        no_part = f"nomor {nomor} " if nomor else ""
        text = (
            f"Surat Tugas {no_part}tanggal {tgl_id} "
            f"dari {dari} kepada Nama-nama terlampir "
            f"perihal untuk melaksanakan tugas {perihal}"
        )
        return _collapse_spaces(text)

    if jtype == "LAMPIRAN":
        if parent_item and parent_item.get("uraian_informasi"):
            return f"Lampiran {parent_item['uraian_informasi']}".strip()
        return str(item.get("uraian_informasi") or "Lampiran").strip()

    nama_jenis = str(
        item.get("nama_jenis_surat") or DOC_LABEL_MAP.get(jtype, "Surat")
    ).strip()
    no_part = f"Nomor {nomor} " if nomor else ""
    text = (
        f"{nama_jenis} {no_part}{date_part}"
        f"dari {dari} Kepada {kepada} Perihal {perihal}"
    )
    return _collapse_spaces(text)


def _resolve_suggested_indeks_1(
    raw_value: Any, indeks_2: str, indexes2: List[Dict[str, str]]
) -> str:
    value = str(raw_value or "").strip()
    if value:
        return value
    target = indeks_2.strip().lower()
    if not target:
        return ""
    for entry in indexes2:
        if entry["index2"].strip().lower() == target:
            return entry["index1"]
    return ""


def run_extraction_agent(
    ocr_result: Dict[str, Any],
    drive_url: str,
    settings: Dict[str, Any],
    no_berkas_override: str = "",
) -> Dict[str, Any]:
    master = load_master_data()
    system_prompt = load_skill_system_prompt()
    ref_context = build_prompt_reference_context(master)

    override = no_berkas_override.strip().upper()
    user_prompt = (
        "Ekstrak dokumen PDF berikut menjadi JSON terstruktur sesuai aturan SKILL.\n"
        f"- Total Halaman PDF: {ocr_result['total_pages']}\n"
        f"- Halaman Scan Murni: {ocr_result['scan_pages']}\n"
        f"- Tautan Google Drive: {drive_url}\n"
        f"{'- Override No. Berkas dari User: ' + override if override else ''}\n\n"
        f"{ref_context}\n\n"
        "### TEKS HASIL EKSTRAKSI / OCR PER HALAMAN:\n"
        f"{ocr_result['full_text']}"
    )

    raw_json = call_llm_json(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        settings=settings,
        image_b64=ocr_result.get("page1_image_b64"),
    )

    if override:
        raw_json["no_berkas"] = override
    else:
        raw_json["no_berkas"] = str(raw_json.get("no_berkas") or "").strip().upper()

    raw_json["total_pages"] = int(ocr_result["total_pages"])
    raw_json["kode_klasifikasi"] = str(
        raw_json.get("kode_klasifikasi") or ""
    ).strip().upper()
    disp_code = raw_json.get("kode_klasifikasi_disposisi")
    raw_json["kode_klasifikasi_disposisi"] = (
        str(disp_code).strip().upper() if disp_code else None
    )
    raw_json["indeks_2"] = str(raw_json.get("indeks_2") or "").strip()
    raw_json["suggested_indeks_1"] = _resolve_suggested_indeks_1(
        raw_json.get("suggested_indeks_1"), raw_json["indeks_2"], master["indexes2"]
    )
    raw_json["review_flags"] = list(dict.fromkeys(raw_json.get("review_flags") or []))

    items = raw_json.get("items") or []
    if not isinstance(items, list) or not items:
        raise AgentError("LLM tidak mengembalikan item dokumen pada hasil ekstraksi.")

    last_parent: Optional[Dict[str, Any]] = None

    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise AgentError(f"Item ke-{idx + 1} dari LLM bukan objek JSON.")
        item["no_item"] = idx + 1
        jtype = str(item.get("jenis_dokumen") or "SURAT_EKSTERNAL").upper().strip()
        item["jenis_dokumen"] = jtype
        if not item.get("nama_jenis_surat"):
            item["nama_jenis_surat"] = DOC_LABEL_MAP.get(jtype, "Surat")

        p_start = int(item.get("page_start") or (idx + 1))
        p_end = int(item.get("page_end") or p_start)
        if p_start < 1:
            p_start = 1
        if p_end < p_start:
            p_end = p_start
        item["page_start"] = p_start
        item["page_end"] = p_end
        item["jumlah"] = max(1, p_end - p_start + 1)
        item["tanggal_iso"] = normalize_iso_date(item.get("tanggal_iso"))

        if jtype == "DISPOSISI":
            item["dari"] = settings.get(
                "default_disposition_from", "Kepala TVRI Stasiun Jawa Tengah"
            )
            item["kepada"] = settings.get(
                "default_disposition_to", "Kepala Sub Bagian Tata Usaha"
            )
            if not item.get("nomor_dokumen") and raw_json["no_berkas"]:
                item["nomor_dokumen"] = raw_json["no_berkas"]
        elif jtype == "SURAT_TUGAS":
            item["kepada"] = "Nama-nama terlampir"
        elif jtype == "LAMPIRAN" and last_parent is not None:
            item["tanggal_iso"] = last_parent.get(
                "tanggal_iso", item.get("tanggal_iso", "")
            )
            item["nomor_dokumen"] = last_parent.get(
                "nomor_dokumen", item.get("nomor_dokumen", "")
            )
            item["dari"] = last_parent.get("dari", item.get("dari", ""))
            item["kepada"] = last_parent.get("kepada", item.get("kepada", ""))

        item["uraian_informasi"] = build_uraian_informasi(item, last_parent, settings)

        if jtype != "LAMPIRAN":
            last_parent = item

    if not raw_json["no_berkas"]:
        disposisi = next(
            (it for it in items if it.get("jenis_dokumen") == "DISPOSISI"), None
        )
        if disposisi:
            raw_json["no_berkas"] = str(disposisi.get("nomor_dokumen") or "").strip().upper()

    raw_json["items"] = items
    return raw_json
