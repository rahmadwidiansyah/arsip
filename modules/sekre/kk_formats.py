"""Definisi format KK 2026/2027 sebagai data (header + sumber nilai).

Semua kolom KK didefinisikan berurutan di sini, bukan disebar sebagai indeks
huruf di service/UI/writer. Dengan begitu penambahan kolom baru cukup mengubah
satu daftar ``KKColumn`` dan TSV, penulisan Sheets, validasi header, serta
label UI otomatis mengikuti urutan yang sama.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple

SUPPORTED_KK_YEARS: Tuple[int, ...] = (2026, 2027)
LATEST_KK_YEAR = max(SUPPORTED_KK_YEARS)

KK_2027_JENIS_SURAT_CHOICES: Tuple[str, ...] = (
    "Nota Dinas",
    "Surat",
    "Undangan",
    "Surat Perintah",
    "Surat Keputusan",
    "Surat Edaran",
    "Surat Tugas",
)
# 2026 tetap mempertahankan pilihan lama (termasuk Disposisi) dan bisa diisi
# nilai lain; daftar ini hanya saran dropdown.
KK_2026_JENIS_SURAT_CHOICES: Tuple[str, ...] = (
    "Disposisi",
    "Nota Dinas",
    "Surat",
    "Undangan",
    "Surat Perintah",
    "Surat Keputusan",
    "Surat Edaran",
    "Surat Tugas",
)
KK_2027_TUJUAN_CHOICES: Tuple[str, ...] = (
    "Kasubag TU",
    "KPP Umum",
    "KPP Keuangan",
    "KPP Teknik",
    "KPP PU",
    "KPP Promo",
    "KPP KMB",
    "KPP Program",
    "KPP Berita",
    "PPK 1",
    "PPK 2",
)
KK_2027_STATUS_CHOICES: Tuple[str, ...] = (
    "Hadir",
    "Tidak Hadir",
    "Diwakilkan",
    "Reschedule",
)
KK_2027_METODE_CHOICES: Tuple[str, ...] = ("Luring", "Daring")

MANUAL_FIELD_CHOICES: Dict[str, Tuple[str, ...]] = {
    "tujuan": KK_2027_TUJUAN_CHOICES,
    "status": KK_2027_STATUS_CHOICES,
    "metode": KK_2027_METODE_CHOICES,
}
# Field yang hanya ada pada format 2027 dan tidak boleh diisi AI.
MANUAL_2027_FIELDS: Tuple[str, ...] = ("tujuan", "status", "metode")
# Field manual opsional yang tersedia pada kedua format.
MANUAL_COMMON_FIELDS: Tuple[str, ...] = (
    "tamu",
    "tanggal_pelaksanaan",
    "waktu",
    "tempat",
)
MANUAL_YEAR_FIELDS: Tuple[str, ...] = MANUAL_2027_FIELDS + MANUAL_COMMON_FIELDS

MANUAL_FIELD_LABELS: Dict[str, str] = {
    "tujuan": "Tujuan",
    "status": "Status",
    "metode": "Metode",
    "tamu": "Tamu",
    "tanggal_pelaksanaan": "Tanggal Pelaksanaan",
    "waktu": "Waktu",
    "tempat": "Tempat",
}


@dataclass(frozen=True)
class KKColumn:
    """Satu kolom KK: header tampilan + kunci sumber nilai."""

    header: str
    source: str
    kind: str = "text"  # text | number | date | bool | formula


@dataclass(frozen=True)
class KKFormat:
    year: int
    columns: Tuple[KKColumn, ...]

    @property
    def headers(self) -> Tuple[str, ...]:
        return tuple(column.header for column in self.columns)

    @property
    def column_letters(self) -> Tuple[str, ...]:
        return tuple(chr(ord("A") + index) for index in range(len(self.columns)))

    def field_columns(self) -> Dict[str, str]:
        """Peta sumber nilai tahun khusus -> huruf kolom (kompatibilitas)."""
        return {
            column.source: letter
            for column, letter in zip(self.columns, self.column_letters)
            if column.source
            in {
                "tanggal_disposisi",
                "nomor_surat_tugas",
                "digitalisasi",
                "link_digitalisasi",
                "arsip",
                "link_arsip",
                "tujuan",
                "tamu",
                "tanggal_pelaksanaan",
                "waktu",
                "tempat",
                "status",
                "metode",
                "bentuk_surat",
            }
        }


KK_2026_FORMAT = KKFormat(
    year=2026,
    columns=(
        KKColumn("Tanggal", "tanggal_agenda", "date"),
        KKColumn("Nomor Agenda", "agenda_number", "number"),
        KKColumn("Tanggal Surat", "tanggal_surat", "date"),
        KKColumn("Asal Surat", "asal_surat"),
        KKColumn("Nomor Surat", "nomor_surat"),
        KKColumn("Hal", "hal"),
        KKColumn("Lampiran", "lampiran"),
        KKColumn("Jenis Surat", "jenis_surat"),
        KKColumn("Sifat", "sifat"),
        KKColumn("Klasifikasi Surat", "klasifikasi_formula", "formula"),
        KKColumn("Tingkat Perkembangan", "tingkat_kk"),
        KKColumn("Kategori", "kategori"),
        KKColumn("Tanggal Disposisi", "tanggal_disposisi", "date"),
        KKColumn("Nomor Surat Tugas", "nomor_surat_tugas"),
        KKColumn("Digitalisai", "digitalisasi", "bool"),
        KKColumn("Link Digitalisai", "link_digitalisasi"),
        KKColumn("Arsip", "arsip", "bool"),
        KKColumn("Link Arsip", "link_arsip"),
        KKColumn("Tamu", "tamu"),
        KKColumn("Tanggal Pelaksanaan", "tanggal_pelaksanaan", "date"),
        KKColumn("Waktu", "waktu"),
        KKColumn("Tempat", "tempat"),
        KKColumn("Bentuk Surat", "bentuk_surat"),
    ),
)

KK_2027_FORMAT = KKFormat(
    year=2027,
    columns=(
        KKColumn("Tanggal", "tanggal_agenda", "date"),
        KKColumn("Nomor Agenda", "agenda_number", "number"),
        KKColumn("Tanggal Surat", "tanggal_surat", "date"),
        KKColumn("Asal Surat", "asal_surat"),
        KKColumn("Nomor Surat", "nomor_surat"),
        KKColumn("Hal", "hal"),
        KKColumn("Lampiran", "lampiran"),
        KKColumn("Jenis Surat", "jenis_surat"),
        KKColumn("Sifat", "sifat"),
        KKColumn("Klasifikasi Surat", "klasifikasi_formula", "formula"),
        KKColumn("Tingkat Perkembangan", "tingkat_kk"),
        KKColumn("Kategori", "kategori"),
        KKColumn("Tanggal Disposisi", "tanggal_disposisi", "date"),
        KKColumn("Tujuan", "tujuan"),
        KKColumn("Nomor Surat Tugas", "nomor_surat_tugas"),
        KKColumn("Digitalisai", "digitalisasi", "bool"),
        KKColumn("Link Arsip", "link_arsip"),
        KKColumn("Tamu", "tamu"),
        KKColumn("Tanggal Pelaksanaan", "tanggal_pelaksanaan", "date"),
        KKColumn("Waktu", "waktu"),
        KKColumn("Tempat", "tempat"),
        KKColumn("Status", "status"),
        KKColumn("Metode", "metode"),
        KKColumn("Bentuk Surat", "bentuk_surat"),
    ),
)

KK_FORMATS: Dict[int, KKFormat] = {
    format_.year: format_ for format_ in (KK_2026_FORMAT, KK_2027_FORMAT)
}
KK_YEAR_HEADERS: Dict[int, Tuple[str, ...]] = {
    year: format_.headers for year, format_ in KK_FORMATS.items()
}
KK_YEAR_FIELD_COLUMNS: Dict[int, Dict[str, Tuple[str, str]]] = {
    year: {
        letter: (format_.columns[index].header, source)
        for source, letter in format_.field_columns().items()
        for index in [ord(letter) - ord("A")]
    }
    for year, format_ in KK_FORMATS.items()
}

PENERIMA_TO_TUJUAN: Dict[str, str] = {
    "kasubag tu": "Kasubag TU",
    "kepala sub bagian tata usaha": "Kasubag TU",
    "katim pp umum": "KPP Umum",
    "katim pp keuangan": "KPP Keuangan",
    "katim pp teknik": "KPP Teknik",
    "katim pp pu": "KPP PU",
    "katim pp promo": "KPP Promo",
    "katim pp kmb": "KPP KMB",
    "katim pp program": "KPP Program",
    "katim pp berita": "KPP Berita",
    "ppk 1": "PPK 1",
    "ppk 2": "PPK 2",
}
_KATIM_PP = re.compile(r"^(?:ketua\s+tim|katim)\s+pp\s+(.+)$", re.IGNORECASE)


def _clean(value: Any) -> str:
    return " ".join(str(value or "").split())


def _json_object(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, str):
        try:
            decoded = json.loads(value)
        except (TypeError, ValueError):
            return {}
        return decoded if isinstance(decoded, dict) else {}
    return {}


def get_kk_format(year: Any) -> KKFormat:
    """Format untuk tahun tertentu; tahun > terbaru memakai format terbaru."""
    try:
        normalized = int(year)
    except (TypeError, ValueError):
        normalized = LATEST_KK_YEAR
    if normalized > LATEST_KK_YEAR:
        normalized = LATEST_KK_YEAR
    if normalized < min(SUPPORTED_KK_YEARS):
        normalized = min(SUPPORTED_KK_YEARS)
    return KK_FORMATS[normalized]


def extract_year(value: Any) -> Optional[int]:
    """Ambil tahun 4 digit dari teks/ISO/serial tampilan tanggal."""
    match = re.search(r"(?<!\d)(20\d{2})(?!\d)", _clean(value))
    return int(match.group(1)) if match else None


def agenda_year_for(tanggal_agenda: Any, format_year: Any = None) -> Optional[int]:
    """Tahun agenda; fallback ke format_year bila tanggal agenda kosong."""
    year = extract_year(tanggal_agenda)
    if year is not None:
        return year
    try:
        return int(format_year)
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class FormatResolution:
    year: int
    agenda_year: Optional[int]
    warning: str = ""
    explicit: bool = False


def _explicit_year(value: Any) -> Optional[int]:
    if value in (None, ""):
        return None
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    if number <= 0:
        return None
    return number


def resolve_format_year(
    *,
    agenda_date: Any = "",
    tanggal_surat: Any = "",
    explicit: Any = None,
) -> FormatResolution:
    """Pilih format KK: override eksplisit, atau otomatis dari tahun agenda.

    Tanggal surat hanya dipakai sebagai cadangan bila tanggal agenda kosong.
    Data lama tanpa tanggal agenda tetap memakai format 2026.
    """
    agenda_year = extract_year(agenda_date)
    explicit_year = _explicit_year(explicit)
    if explicit_year is not None:
        if explicit_year > LATEST_KK_YEAR:
            return FormatResolution(
                LATEST_KK_YEAR,
                agenda_year,
                warning=(
                    f"Format {explicit_year} belum tersedia; memakai format "
                    f"terbaru {LATEST_KK_YEAR}."
                ),
                explicit=True,
            )
        return FormatResolution(
            explicit_year if explicit_year in KK_FORMATS else 2026,
            agenda_year,
            explicit=True,
        )

    source_year = (
        agenda_year if agenda_year is not None else extract_year(tanggal_surat)
    )
    if source_year is None:
        return FormatResolution(2026, agenda_year)
    if source_year > LATEST_KK_YEAR:
        return FormatResolution(
            LATEST_KK_YEAR,
            agenda_year,
            warning=(
                f"Tahun agenda {source_year} lebih baru dari format terbaru "
                f"({LATEST_KK_YEAR}); memakai format {LATEST_KK_YEAR}."
            ),
        )
    if source_year >= LATEST_KK_YEAR:
        return FormatResolution(LATEST_KK_YEAR, agenda_year)
    return FormatResolution(2026, agenda_year)


def tujuan_from_penerima(name: Any) -> str:
    """Petakan nama penerima disposisi ke pilihan Tujuan KK 2027."""
    text = _clean(name)
    if not text:
        return ""
    lowered = text.lower()
    direct = PENERIMA_TO_TUJUAN.get(lowered)
    if direct:
        return direct
    match = _KATIM_PP.match(text)
    if match:
        mapped = f"KPP {_clean(match.group(1))}"
        if mapped.lower() in {choice.lower() for choice in KK_2027_TUJUAN_CHOICES}:
            return mapped
    return ""


def tujuan_suggestions(penerima: Iterable[Any]) -> List[str]:
    """Saran Tujuan dari penerima tercentang; tidak pernah memilih otomatis."""
    out: List[str] = []
    seen = set()
    for name in penerima or []:
        mapped = tujuan_from_penerima(name)
        if not mapped or mapped in seen:
            continue
        seen.add(mapped)
        out.append(mapped)
    return out


def jenis_surat_for_year(value: Any, year: Any) -> str:
    """Jenis Surat yang boleh masuk KK untuk tahun format terpilih."""
    text = _clean(value)
    selected = get_kk_format(year).year
    if selected == 2027:
        if text.lower() in {"", "disposisi"}:
            return ""
        return text
    return text or "Disposisi"


def kk_sheet_url_setting_key(year: Any) -> str:
    return f"sekre_sheet_kk_url_{get_kk_format(year).year}"


def resolve_kk_spreadsheet_url(
    year: Any,
    settings: Optional[Dict[str, Any]] = None,
    google_config: Optional[Dict[str, Any]] = None,
) -> str:
    """Link spreadsheet KK per tahun, fallback ke link Google global."""
    cfg = settings or {}
    per_year = _clean(cfg.get(kk_sheet_url_setting_key(year)))
    if per_year:
        return per_year
    return _clean((google_config or {}).get("spreadsheet_url"))


def build_kk_values(common: Dict[str, Any], year: Any) -> Dict[str, Any]:
    """Nilai semua sumber kolom KK dari bundle/common + year_fields."""
    bundle = common or {}
    selected = get_kk_format(year).year
    fields = _json_object(bundle.get("year_fields"))
    link_url = _clean(bundle.get("link_url") or bundle.get("drive_url"))

    def field_value(key: str, default: Any = "") -> Any:
        value = fields.get(key, default)
        if value is None:
            return default
        if isinstance(value, str) and value == "":
            return default
        return value

    tingkat = (
        _clean(bundle.get("tingkat_kk") or bundle.get("tingkat_perkembangan")) or "Asli"
    )
    if tingkat == "Asli & Copy":
        tingkat = "Asli"

    if selected == 2026:
        link_digitalisasi = field_value("link_digitalisasi", link_url)
        link_arsip = field_value("link_arsip", "")
    else:
        link_digitalisasi = ""
        link_arsip = field_value("link_arsip", link_url)

    return {
        "tanggal_agenda": _clean(
            bundle.get("tanggal_agenda") or bundle.get("tanggal_surat")
        ),
        "agenda_number": bundle.get("agenda_number") or "",
        "tanggal_surat": _clean(bundle.get("tanggal_surat")),
        "asal_surat": _clean(bundle.get("asal_surat")),
        "nomor_surat": _clean(bundle.get("nomor_surat")),
        "hal": _clean(bundle.get("hal")),
        "lampiran": _clean(bundle.get("lampiran")) or "-",
        "jenis_surat": jenis_surat_for_year(bundle.get("jenis_surat"), selected),
        "sifat": _clean(bundle.get("sifat")) or "Biasa",
        "klasifikasi_formula": "",
        "tingkat_kk": tingkat,
        "kategori": _clean(bundle.get("kategori")) or "Intern",
        "tanggal_disposisi": _clean(
            field_value(
                "tanggal_disposisi",
                bundle.get("tanggal_agenda") or bundle.get("tanggal_surat"),
            )
        ),
        "nomor_surat_tugas": _clean(
            field_value("nomor_surat_tugas", bundle.get("nomor_surat_tugas"))
        ),
        "digitalisasi": bool(field_value("digitalisasi", bundle.get("digitalisasi"))),
        "link_digitalisasi": _clean(link_digitalisasi),
        "arsip": bool(field_value("arsip", bundle.get("arsip"))),
        "link_arsip": _clean(link_arsip),
        "tujuan": _clean(field_value("tujuan", "")),
        "tamu": _clean(field_value("tamu", "")),
        "tanggal_pelaksanaan": _clean(field_value("tanggal_pelaksanaan", "")),
        "waktu": _clean(field_value("waktu", "")),
        "tempat": _clean(field_value("tempat", "")),
        "status": _clean(field_value("status", "")),
        "metode": _clean(field_value("metode", "")),
        "bentuk_surat": _clean(field_value("bentuk_surat", bundle.get("bentuk_surat")))
        or "Pdf",
    }


def format_label(year: Any) -> str:
    return str(get_kk_format(year).year)


def tsv_copy_label(year: Any) -> str:
    return f"Salin TSV KK ({format_label(year)})"


__all__ = [
    "FormatResolution",
    "KKColumn",
    "KKFormat",
    "KK_2026_FORMAT",
    "KK_2026_JENIS_SURAT_CHOICES",
    "KK_2027_FORMAT",
    "KK_2027_JENIS_SURAT_CHOICES",
    "KK_2027_METODE_CHOICES",
    "KK_2027_STATUS_CHOICES",
    "KK_2027_TUJUAN_CHOICES",
    "KK_FORMATS",
    "KK_YEAR_FIELD_COLUMNS",
    "KK_YEAR_HEADERS",
    "LATEST_KK_YEAR",
    "MANUAL_2027_FIELDS",
    "MANUAL_COMMON_FIELDS",
    "MANUAL_FIELD_CHOICES",
    "MANUAL_FIELD_LABELS",
    "MANUAL_YEAR_FIELDS",
    "SUPPORTED_KK_YEARS",
    "agenda_year_for",
    "build_kk_values",
    "extract_year",
    "format_label",
    "get_kk_format",
    "jenis_surat_for_year",
    "kk_sheet_url_setting_key",
    "resolve_format_year",
    "resolve_kk_spreadsheet_url",
    "tsv_copy_label",
    "tujuan_from_penerima",
    "tujuan_suggestions",
]
