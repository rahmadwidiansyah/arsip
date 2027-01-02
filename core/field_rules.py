"""Aturan field wajib review TU & Sekre (lapisan domain, bebas UI).

Sumber tunggal daftar field wajib: ``REQUIRED_FIELD_SPECS``. Service memakai
fungsi di sini sebelum menyimpan, dan UI (``ui/field_validation``) memakainya
untuk menandai widget, sehingga aturan tidak pernah berbeda antara UI dan
lapisan domain. Field manual KK 2027 (tujuan/status/metode dan field manual
lain) tidak pernah wajib.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

# Field wajib. Nilai adalah pesan siap tampil dalam bahasa Indonesia.
REQUIRED_FIELD_SPECS: Dict[str, str] = {
    "tanggal_agenda": "Tanggal agenda wajib diisi.",
    "tanggal_surat": "Tanggal surat wajib diisi.",
    "asal_surat": "Asal surat wajib diisi.",
    "nomor_surat": "Nomor surat wajib diisi.",
    "tujuan_surat": "Tujuan surat wajib diisi.",
    "perihal": "Perihal wajib diisi.",
    "jenis_surat": "Jenis surat wajib diisi.",
    "sifat": "Sifat surat wajib diisi.",
    "kategori": "Kategori wajib diisi.",
    "kode_klasifikasi": "Kode klasifikasi wajib diisi.",
    "uraian_informasi": "Uraian informasi wajib diisi.",
}

# Item dokumen wajib pada TU & Sekre.
REQUIRED_ITEM_FIELDS: tuple[str, ...] = ("uraian_informasi",)

# Padanan nama field bundle Sekre -> kunci spesifikasi di atas.
SEKRE_HEADER_FIELDS: Dict[str, str] = {
    "tanggal_agenda": "tanggal_agenda",
    "tanggal_surat": "tanggal_surat",
    "asal_surat": "asal_surat",
    "nomor_surat": "nomor_surat",
    "hal": "perihal",
    "jenis_surat": "jenis_surat",
    "sifat": "sifat",
    "kategori": "kategori",
    "kode_klasifikasi": "kode_klasifikasi",
}

# Padanan nama field item/payload TU -> kunci spesifikasi di atas.
TU_HEADER_FIELDS: Dict[str, str] = {
    "kode_klasifikasi": "kode_klasifikasi",
}

TU_ITEM_FIELDS: Dict[str, str] = {
    "tanggal_iso": "tanggal_surat",
    "dari": "asal_surat",
    "kepada": "tujuan_surat",
    "nomor_dokumen": "nomor_surat",
    "perihal": "perihal",
    "jenis_dokumen": "jenis_surat",
    "uraian_informasi": "uraian_informasi",
}


def normalize_empty(value: Any) -> bool:
    """Benar bila nilai dianggap kosong (``None`` atau string whitespace)."""
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    return False


def message_for(field: str) -> str:
    """Pesan bawaan untuk sebuah kunci field wajib."""
    return REQUIRED_FIELD_SPECS.get(
        field, f"{field.replace('_', ' ').capitalize()} wajib diisi."
    )


def validate_required_fields(
    values: Dict[str, Any],
    *,
    required: Optional[List[str]] = None,
) -> Dict[str, str]:
    """Kembalikan peta ``field -> pesan`` untuk field wajib yang kosong.

    ``values`` berisi nilai mentah form (string/bool). Field di luar daftar
    wajib diabaikan; isian manual KK 2027 tidak pernah wajib.
    """
    problems: Dict[str, str] = {}
    for field in required or list(REQUIRED_FIELD_SPECS):
        if normalize_empty(values.get(field)):
            problems[field] = message_for(field)
    return problems


def _first_value(*values: Any) -> Any:
    for value in values:
        if not normalize_empty(value):
            return value
    return ""


def validate_sekre_payload(payload: Dict[str, Any]) -> Dict[str, str]:
    """Validasi bundle Sekre (header KK + item DIB).

    ``payload`` boleh berbentuk ``{"common": {...}, "items": [...]}`` atau
    bundle datar hasil normalisasi service. Kunci hasil: nama field header,
    ``item:<index>:<field>`` untuk item, dan ``items`` bila tidak ada item.
    """
    common_raw = payload.get("common")
    common = common_raw if isinstance(common_raw, dict) else dict(payload)
    problems: Dict[str, str] = {}
    for source, spec in SEKRE_HEADER_FIELDS.items():
        value = common.get(source)
        if source == "hal":
            value = _first_value(value, common.get("perihal"))
        if normalize_empty(value):
            problems[spec] = message_for(spec)

    items = payload.get("items")
    if items is None:
        items = common.get("items")
    items = items or []
    if not isinstance(items, list) or not items:
        problems["items"] = "Minimal harus ada 1 item dokumen."
        return problems

    for index, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        uraian = _first_value(item.get("uraian"), item.get("uraian_informasi"))
        if normalize_empty(uraian):
            problems[f"item:{index}:uraian_informasi"] = message_for("uraian_informasi")
    return problems


def validate_tu_item(item: Dict[str, Any]) -> Dict[str, str]:
    """Validasi satu item TU terhadap field wajib setara."""
    problems: Dict[str, str] = {}
    for source, spec in TU_ITEM_FIELDS.items():
        if normalize_empty(item.get(source)):
            problems[spec] = message_for(spec)
    return problems


def validate_tu_payload(payload: Dict[str, Any]) -> Dict[str, str]:
    """Validasi payload review TU: header berkas + setiap item dokumen.

    Kunci hasil: nama field header (mis. ``kode_klasifikasi``) dan
    ``item:<index>:<field>`` untuk item.
    """
    problems: Dict[str, str] = {}
    for source, spec in TU_HEADER_FIELDS.items():
        if normalize_empty(payload.get(source)):
            problems[spec] = message_for(spec)
    items = payload.get("items") or []
    if not isinstance(items, list) or not items:
        problems["items"] = "Minimal harus ada 1 item dokumen."
        return problems
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        for field, message in validate_tu_item(item).items():
            problems[f"item:{index}:{field}"] = message
    return problems


def describe_problem_count(problems: Dict[str, str]) -> str:
    """Ringkasan jumlah masalah untuk label tab atau pilihan item."""
    count = len(problems)
    if count <= 0:
        return ""
    if count == 1:
        return "1 field wajib belum diisi"
    return f"{count} field wajib belum diisi"


def summary_text(problems: Dict[str, str]) -> str:
    """Gabungan pesan unik untuk ditampilkan dekat tombol simpan/kirim."""
    messages: List[str] = []
    for message in problems.values():
        if message not in messages:
            messages.append(message)
    return " ".join(messages)


__all__ = [
    "REQUIRED_FIELD_SPECS",
    "REQUIRED_ITEM_FIELDS",
    "SEKRE_HEADER_FIELDS",
    "TU_HEADER_FIELDS",
    "TU_ITEM_FIELDS",
    "describe_problem_count",
    "message_for",
    "normalize_empty",
    "summary_text",
    "validate_required_fields",
    "validate_sekre_payload",
    "validate_tu_item",
    "validate_tu_payload",
]
