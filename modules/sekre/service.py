"""Layanan domain modul Sekretariat (KK + DIB), terpisah dari UI."""

from __future__ import annotations

import json
import logging
import re
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy import func, select

from core.db import SessionLocal, init_db
from core.settings import load_settings, save_settings
from core.engine.normalization import normalize_nomor_surat, sanitize_spreadsheet_cell

from .checkboxes import format_penerima_list, parse_penerima_list
from .formulas import (
    build_dib_formulas,
    build_kk_classification_formula,
    normalize_separator,
)
from .kk_formats import (
    MANUAL_FIELD_CHOICES,
    MANUAL_YEAR_FIELDS,
    agenda_year_for,
    build_kk_values,
    get_kk_format,
    jenis_surat_for_year,
    resolve_format_year,
    resolve_kk_spreadsheet_url,
)
from core.sekre_models import SekreBundle, SekreItem
from core.field_rules import summary_text, validate_sekre_payload

logger = logging.getLogger("ocr-arsip.sekre.service")


class SekreServiceError(RuntimeError):
    pass


def _required_guard(payload: Dict[str, Any]) -> None:
    """Validasi field wajib sebelum menyimpan (aturan sama dengan UI)."""
    problems = validate_sekre_payload(payload)
    if problems:
        raise SekreServiceError("Data belum lengkap: " + summary_text(problems))


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _safe_int(value: Any, default: int) -> int:
    try:
        if value is None or value == "":
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def _json_object(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _infer_format_year(*dates: Any) -> int:
    """Tahun format dari tanggal terbaik; bila kosong memakai 2026."""
    from .kk_formats import extract_year

    for value in dates:
        year = extract_year(value)
        if year is not None:
            return get_kk_format(year).year
    return 2026


def _year_fields_for(bundle: Dict[str, Any], year: int) -> Dict[str, Any]:
    from .kk_formats import _json_object as _kk_json_object

    fields = _kk_json_object(bundle.get("year_fields"))
    fields.setdefault("tanggal_disposisi", bundle.get("tanggal_agenda", ""))
    fields.setdefault("nomor_surat_tugas", bundle.get("nomor_surat_tugas", ""))
    fields.setdefault("digitalisasi", bool(bundle.get("digitalisasi")))
    if year == 2026:
        fields.setdefault("link_digitalisasi", bundle.get("link_url", ""))
    else:
        fields.setdefault("link_arsip", bundle.get("link_url", ""))
    fields.setdefault("bentuk_surat", bundle.get("bentuk_surat", "Pdf"))
    return fields


def _norm_date_iso(value: Any) -> str:
    text = _clean(value)
    if not text:
        return ""
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", text)
    if m:
        return text
    # accept dd/mm/yyyy or mm/dd/yyyy? be strict: prefer ISO
    m = re.match(r"^(\d{2})/(\d{2})/(\d{4})$", text)
    if m:
        d, mo, y = m.groups()
        return f"{y}-{mo}-{d}"
    return text


def _display_date_ddmmyyyy(iso_date: str) -> str:
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", _clean(iso_date))
    if not m:
        return _clean(iso_date)
    y, mo, d = m.groups()
    return f"{d}/{mo}/{y}"


def _display_date_mmddyyyy(iso_date: str) -> str:
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", _clean(iso_date))
    if not m:
        return _clean(iso_date)
    y, mo, d = m.groups()
    return f"{mo}/{d}/{y}"


def _derive_classification(nomor_surat: str) -> str:
    text = normalize_nomor_surat(nomor_surat)
    # Cari pola segmen kode seperti TU.02.01 setelah nomor/garis miring.
    m = re.search(r"/([A-Z]{2}\.[0-9]{2}(?:\.[0-9]{2})?)/", text.upper())
    if m:
        return m.group(1)
    m = re.search(r"\b([A-Z]{2}\.[0-9]{2}\.[0-9]{2})\b", text.upper())
    if m:
        return m.group(1)
    return ""


def _tsv_cell(value: Any, allow_formula: bool = False) -> str:
    text = "" if value is None else str(value)
    text = " ".join(text.replace("\t", " ").split())
    if allow_formula:
        return text
    return sanitize_spreadsheet_cell(text)


def build_sekre_disposisi_uraian(
    *,
    nomor_surat: str = "",
    agenda_number: Any = "",
    tanggal_iso: str = "",
    dari: str = "",
    kepada: Any = "",
    perihal: str = "",
    settings: Optional[Dict[str, Any]] = None,
) -> str:
    """Format uraian Disposisi Sekre sesuai Master DIB asli (semua penerima disebut utuh).

    Contoh asli:
    ``Disposisi Kepala TVRI Stasiun Jawa Tengah Nomor 1377 Tanggal 02 Oktober 2026
    Dari <asal surat> Kepada Kasubag TU, Katim PP Keuangan, dan PPK 1 Perihal <hal>``
    """
    from core.engine.archive_agent import format_indonesian_date

    cfg = settings or {}
    mode = str(cfg.get("sekre_uraian_disposisi_nomor") or "nomor_surat").strip().lower()
    agenda_text = _clean(agenda_number)
    nomor_text = normalize_nomor_surat(nomor_surat)
    if mode == "nomor_agenda" and agenda_text:
        nomor_part = f"Nomor {agenda_text} "
    elif nomor_text:
        nomor_part = f"Nomor {nomor_text} "
    elif agenda_text:
        nomor_part = f"Nomor {agenda_text} "
    else:
        nomor_part = ""

    tgl_id = format_indonesian_date(_norm_date_iso(tanggal_iso))
    date_part = f"Tanggal {tgl_id} " if tgl_id else ""
    pejabat = (
        _clean(cfg.get("sekre_default_disposition_from"))
        or "Kepala TVRI Stasiun Jawa Tengah"
    )
    dari_text = _clean(dari)
    kepada_text = format_penerima_list(parse_penerima_list(kepada)) if kepada else ""
    perihal_text = _clean(perihal)

    parts = [f"Disposisi {pejabat} {nomor_part}{date_part}".strip()]
    if dari_text:
        parts.append(f"Dari {dari_text}")
    if kepada_text:
        parts.append(f"Kepada {kepada_text}")
    if perihal_text:
        parts.append(f"Perihal {perihal_text}")
    return " ".join(" ".join(parts).split())


def build_sekre_nota_dinas_uraian(
    *,
    nomor_surat: str = "",
    tanggal_iso: str = "",
    dari: str = "",
    kepada: str = "",
    perihal: str = "",
) -> str:
    """Format uraian Nota Dinas Sekre sesuai Master DIB asli."""
    from core.engine.archive_agent import format_indonesian_date

    nomor_text = normalize_nomor_surat(nomor_surat)
    no_part = f"Nomor {nomor_text} " if nomor_text else ""
    tgl_id = format_indonesian_date(_norm_date_iso(tanggal_iso))
    date_part = f"Tanggal {tgl_id} " if tgl_id else ""
    dari_text = _clean(dari)
    kepada_text = format_penerima_list(parse_penerima_list(kepada)) if kepada else ""
    perihal_text = _clean(perihal)

    parts = [f"Nota Dinas {no_part}{date_part}".strip()]
    if dari_text:
        parts.append(f"Dari {dari_text}")
    if kepada_text:
        parts.append(f"Kepada {kepada_text}")
    if perihal_text:
        parts.append(f"Perihal {perihal_text}")
    return " ".join(" ".join(parts).split())


def _separator_from_settings() -> str:
    """Pemisah argumen rumus untuk Sheets API: koma (default API) atau titik koma."""
    value = str(load_settings().get("sekre_tsv_separator") or ",").strip().lower()
    return ";" if value in {";", "semicolon"} else ","


class SekreService:
    def ensure_tables(self) -> None:
        """Tabel Sekre dibuat/dimigrasi lewat inti (core.sekre_schema)."""
        init_db()
        from core.sekre_schema import ensure_sekre_tables

        ensure_sekre_tables()

    # ---------- nomor ----------
    def max_agenda_for_year(self, year: Optional[int]) -> int:
        """Nomor agenda terbesar untuk tahun tertentu (atau semua data)."""
        self.ensure_tables()
        with SessionLocal() as session:
            if year is None:
                return int(
                    session.scalar(select(func.max(SekreBundle.agenda_number))) or 0
                )
            from_date = f"{int(year)}-01-01"
            to_date = f"{int(year)}-12-31"
            max_agenda = session.scalar(
                select(func.max(SekreBundle.agenda_number)).where(
                    SekreBundle.tanggal_agenda >= from_date,
                    SekreBundle.tanggal_agenda <= to_date,
                )
            )
            # Fallback: bundle tanpa tanggal agenda memakai tahun format.
            fallback = session.scalar(
                select(func.max(SekreBundle.agenda_number)).where(
                    SekreBundle.format_year == int(year),
                    SekreBundle.tanggal_agenda == "",
                )
            )
            return int(max_agenda or fallback or 0)

    def get_next_numbers(self, agenda_year: Optional[int] = None) -> Dict[str, int]:
        """Nomor berikutnya; agenda unik per tahun bila tahun diketahui."""
        self.ensure_tables()
        settings = load_settings()
        last_berkas = _safe_int(settings.get("sekre_no_berkas_terakhir"), 0)
        with SessionLocal() as session:
            max_berkas = session.scalar(select(func.max(SekreBundle.no_berkas))) or 0
        next_berkas = max(last_berkas, int(max_berkas)) + 1
        max_agenda = self.max_agenda_for_year(agenda_year)
        next_agenda = int(max_agenda) + 1
        return {
            "next_agenda": next_agenda,
            "next_no_berkas": next_berkas,
            "last_no_berkas": max(last_berkas, int(max_berkas)),
            "agenda_year": agenda_year,
        }

    def set_last_no_berkas(self, value: int) -> Dict[str, Any]:
        last = max(0, int(value))
        settings = load_settings()
        settings["sekre_no_berkas_terakhir"] = str(last)
        save_settings(settings)
        return {"ok": True, "last_no_berkas": last, "next_no_berkas": last + 1}

    # ---------- normalisasi payload ----------
    def find_agenda_duplicate(
        self, agenda_number: int, year: int, exclude_id: Optional[int] = None
    ) -> Optional[int]:
        """Cari bundle lain dengan nomor agenda sama pada tahun yang sama."""
        self.ensure_tables()
        from_date = f"{int(year)}-01-01"
        to_date = f"{int(year)}-12-31"
        with SessionLocal() as session:
            stmt = select(SekreBundle.id).where(
                SekreBundle.agenda_number == int(agenda_number),
                SekreBundle.tanggal_agenda >= from_date,
                SekreBundle.tanggal_agenda <= to_date,
            )
            if exclude_id:
                stmt = stmt.where(SekreBundle.id != int(exclude_id))
            match = session.scalars(stmt).first()
            if match is not None:
                return int(match)
            stmt = select(SekreBundle.id).where(
                SekreBundle.agenda_number == int(agenda_number),
                SekreBundle.tanggal_agenda == "",
                SekreBundle.format_year == int(year),
            )
            if exclude_id:
                stmt = stmt.where(SekreBundle.id != int(exclude_id))
            match = session.scalars(stmt).first()
            return int(match) if match is not None else None

    def normalize_bundle(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        settings = load_settings()
        common_raw = payload.get("common")
        if isinstance(common_raw, dict):
            common = common_raw
        else:
            # Kompatibilitas bundle datar hasil map_extraction_to_bundle/UI.
            common = {
                key: value
                for key, value in payload.items()
                if key not in {"items", "common"}
            }
        items_in = payload.get("items") or []
        if not isinstance(items_in, list) or not items_in:
            raise SekreServiceError("Minimal harus ada 1 item dokumen.")

        numbers = self.get_next_numbers()
        agenda = _safe_int(common.get("agenda_number"), 0) or numbers["next_agenda"]
        no_berkas = _safe_int(common.get("no_berkas"), 0) or numbers["next_no_berkas"]
        if agenda < 1 or no_berkas < 1:
            raise SekreServiceError("Nomor agenda dan nomor berkas harus >= 1.")

        first = items_in[0] if isinstance(items_in[0], dict) else {}
        nomor_surat = normalize_nomor_surat(
            first.get("nomor_surat") or common.get("nomor_surat")
        )
        kode = _clean(
            common.get("kode_klasifikasi") or _derive_classification(nomor_surat)
        ).upper()
        tanggal_agenda = _norm_date_iso(
            common.get("tanggal_agenda")
            or first.get("tanggal_agenda")
            or first.get("tanggal_surat")
        )
        tanggal_surat = _norm_date_iso(
            first.get("tanggal_surat") or common.get("tanggal_surat") or tanggal_agenda
        )

        # Nomor agenda otomatis unik per tahun agenda; hitung ulang setelah
        # tanggal agenda diketahui.
        agenda_year = agenda_year_for(tanggal_agenda, common.get("format_year"))
        if not _safe_int(common.get("agenda_number"), 0):
            numbers = self.get_next_numbers(agenda_year)
            agenda = numbers["next_agenda"]

        tingkat = (
            _clean(
                common.get("tingkat_perkembangan")
                or settings.get("sekre_default_tingkat", "Asli")
            )
            or "Asli"
        )
        bentuk = (
            _clean(
                common.get("bentuk_surat")
                or settings.get("sekre_default_bentuk", "Pdf")
            )
            or "Pdf"
        )
        kk_tingkat = "Asli" if tingkat == "Asli & Copy" else tingkat
        format_resolution = resolve_format_year(
            agenda_date=tanggal_agenda,
            tanggal_surat=tanggal_surat,
            explicit=common.get("format_year") or common.get("tahun_format"),
        )
        format_year = format_resolution.year
        year_fields = _json_object(common.get("year_fields"))
        # Field manual opsional tidak pernah diisi otomatis oleh AI/service.
        for key in MANUAL_YEAR_FIELDS:
            if year_fields.get(key) in (None, ""):
                year_fields[key] = ""
        if format_year == 2027:
            # Nilai Tujuan/Status/Metode di luar pilihan resmi ditolak.
            for key, choices in MANUAL_FIELD_CHOICES.items():
                value = _clean(year_fields.get(key))
                if not value:
                    continue
                matched = next(
                    (choice for choice in choices if choice.lower() == value.lower()),
                    "",
                )
                if not matched:
                    raise SekreServiceError(
                        f"Nilai {key.title()} '{value}' tidak dikenal. Pilihan: "
                        + ", ".join(choices)
                    )
                year_fields[key] = matched

        known_common = {
            "agenda_number",
            "no_berkas",
            "kode_klasifikasi",
            "tanggal_agenda",
            "tanggal_surat",
            "asal_surat",
            "nomor_surat",
            "hal",
            "lampiran",
            "jenis_surat",
            "sifat",
            "kategori",
            "tingkat_perkembangan",
            "tingkat_kk",
            "nomor_surat_tugas",
            "digitalisasi",
            "link_display",
            "link_url",
            "drive_url",
            "bentuk_surat",
            "unit_pengolah",
            "lokasi_simpan",
            "rak",
            "box",
            "folder",
            "keterangan",
            "source_name",
            "document_id",
            "penerima",
            "tipe_dokumen",
            "tipe_dokumen_lainnya",
            "format_year",
            "tahun_format",
            "year_fields",
            "extra_data",
            "items",
            "id",
            "state",
            "sync_status",
        }
        extra_data = _json_object(common.get("extra_data"))
        for key, value in common.items():
            if key not in known_common:
                extra_data.setdefault(key, value)

        items: List[Dict[str, Any]] = []
        for i, raw in enumerate(items_in):
            if not isinstance(raw, dict):
                continue
            uraian = _clean(
                raw.get("uraian") or raw.get("uraian_informasi") or raw.get("perihal")
            )
            if not uraian:
                # fallback sederhana
                uraian = _clean(raw.get("perihal"))
            known_item = {
                "row_index",
                "no_item",
                "uraian",
                "uraian_informasi",
                "perihal",
                "tanggal_surat",
                "tingkat_perkembangan",
                "tingkat",
                "jumlah",
                "jenis_dokumen",
                "nomor_surat",
                "dari",
                "kepada",
                "page_start",
                "extra_data",
                "id",
                "bundle_id",
            }
            item_extra = _json_object(raw.get("extra_data"))
            for key, value in raw.items():
                if key not in known_item:
                    item_extra.setdefault(key, value)
            items.append(
                {
                    "row_index": i,
                    "no_item": _safe_int(raw.get("no_item"), i + 1),
                    "uraian": uraian,
                    "tanggal_surat": _norm_date_iso(
                        raw.get("tanggal_surat") or tanggal_surat
                    ),
                    "tingkat": _clean(
                        raw.get("tingkat_perkembangan") or raw.get("tingkat") or tingkat
                    )
                    or tingkat,
                    "jumlah": max(1, _safe_int(raw.get("jumlah"), 1)),
                    "jenis_dokumen": _clean(raw.get("jenis_dokumen")),
                    "nomor_surat": _clean(raw.get("nomor_surat")),
                    "dari": _clean(raw.get("dari")),
                    "kepada": _clean(raw.get("kepada")),
                    "perihal": _clean(raw.get("perihal")),
                    "page_start": _safe_int(raw.get("page_start"), 1),
                    "extra_data": item_extra,
                }
            )
        if not items:
            raise SekreServiceError("Item dokumen tidak valid.")

        raw_document_id = common.get("document_id")
        if raw_document_id in (None, ""):
            raw_document_id = payload.get("document_id")
        document_id = _safe_int(raw_document_id, 0) or None
        bundle = {
            "agenda_number": agenda,
            "no_berkas": no_berkas,
            "kode_klasifikasi": kode,
            "tanggal_agenda": tanggal_agenda,
            "tanggal_surat": tanggal_surat,
            "asal_surat": _clean(
                common.get("asal_surat") or first.get("asal_surat") or first.get("dari")
            ),
            "nomor_surat": nomor_surat,
            "hal": _clean(
                common.get("hal") or first.get("hal") or first.get("perihal")
            ),
            "lampiran": _clean(common.get("lampiran") or first.get("lampiran")) or "-",
            "jenis_surat": jenis_surat_for_year(
                common.get("jenis_surat")
                or first.get("jenis_surat")
                or first.get("jenis_dokumen")
                or "Disposisi",
                format_year,
            ),
            "sifat": _clean(common.get("sifat") or "Biasa") or "Biasa",
            "kategori": _clean(
                common.get("kategori")
                or settings.get("sekre_default_kategori", "Intern")
            )
            or "Intern",
            "tingkat_kk": kk_tingkat,
            "nomor_surat_tugas": _clean(
                common.get("nomor_surat_tugas") or first.get("nomor_surat_tugas")
            ),
            "digitalisasi": bool(common.get("digitalisasi")),
            "link_display": _clean(common.get("link_display")) or str(agenda),
            "link_url": _clean(common.get("link_url") or common.get("drive_url") or ""),
            "bentuk_surat": bentuk,
            "unit_pengolah": _clean(
                common.get("unit_pengolah")
                or settings.get("sekre_default_unit", "Tata Usaha")
            )
            or "Tata Usaha",
            "lokasi_simpan": _clean(
                common.get("lokasi_simpan")
                or settings.get("sekre_default_lokasi", "Drive Kesekretariatan")
            )
            or "Drive Kesekretariatan",
            "rak": _clean(
                common.get("rak")
                if common.get("rak") not in (None, "")
                else settings.get("sekre_default_rak", "")
            ),
            "box": _clean(
                common.get("box")
                if common.get("box") not in (None, "")
                else settings.get("sekre_default_box", "")
            ),
            "folder": _clean(
                common.get("folder")
                if common.get("folder") not in (None, "")
                else settings.get("sekre_default_folder", "")
            ),
            "keterangan": _clean(
                common.get("keterangan")
                if common.get("keterangan") not in (None, "")
                else settings.get("sekre_default_keterangan", "")
            ),
            "source_name": _clean(common.get("source_name") or ""),
            "document_id": document_id,
            "penerima": format_penerima_list(
                parse_penerima_list(common.get("penerima") or "")
            ),
            "tipe_dokumen": _clean(common.get("tipe_dokumen") or "Disposisi")
            or "Disposisi",
            "tipe_dokumen_lainnya": _clean(common.get("tipe_dokumen_lainnya")),
            "format_year": format_year,
            "format_warning": format_resolution.warning,
            "year_fields": year_fields,
            "extra_data": extra_data,
            "items": items,
        }
        return bundle

    # ---------- build rows ----------
    def build_kk_row(self, bundle: Dict[str, Any]) -> Dict[str, Any]:
        """Baris KK (huruf kolom -> nilai) sesuai format tahun terpilih."""
        resolution = resolve_format_year(
            agenda_date=bundle.get("tanggal_agenda"),
            tanggal_surat=bundle.get("tanggal_surat"),
            explicit=bundle.get("format_year") or bundle.get("tahun_format"),
        )
        year = resolution.year
        values = build_kk_values(bundle, year)
        columns = get_kk_format(year).column_letters
        row: Dict[str, Any] = {
            letter: values.get(column.source, "")
            for letter, column in zip(columns, get_kk_format(year).columns)
        }
        row["J"] = ""
        row["J_formula"] = True
        row["link_url"] = bundle.get("link_url", "")
        row["format_year"] = year
        if resolution.warning:
            row["format_warning"] = resolution.warning
        return row

    def build_dib_rows(self, bundle: Dict[str, Any]) -> List[Dict[str, Any]]:
        rows = []
        for item in bundle.get("items", []):
            rows.append(
                {
                    "A": bundle["no_berkas"] if item["row_index"] == 0 else "",
                    "B": bundle["kode_klasifikasi"],
                    "C_formula": True,
                    "D_formula": True,
                    "E": bundle["hal"],
                    "F": item["no_item"],
                    "G": item["uraian"],
                    "H": item["tanggal_surat"],
                    "I": item["tingkat"],
                    "J": item["jumlah"],
                    "K": bundle["unit_pengolah"],
                    "L": bundle["lokasi_simpan"],
                    "M_formula": True,
                    "N_formula": True,
                    "O_formula": True,
                    "P_formula": True,
                    "Q": bundle["rak"],
                    "R": bundle["box"],
                    "S": bundle["folder"],
                    "T": bundle["keterangan"],
                }
            )
        return rows

    def build_kk_tsv(
        self,
        bundle: Dict[str, Any],
        separator: str = ";",
        row_number: Optional[int] = None,
    ) -> str:
        sep = normalize_separator(separator)
        row = self.build_kk_row(bundle)
        year = row["format_year"]
        format_ = get_kk_format(year)
        date_sources = {
            "tanggal_agenda",
            "tanggal_surat",
            "tanggal_disposisi",
            "tanggal_pelaksanaan",
        }
        values: List[Any] = []
        for index, column in enumerate(format_.columns, start=1):
            if column.source == "klasifikasi_formula":
                values.append(build_kk_classification_formula(row_number, sep))
                continue
            letter = format_.column_letters[index - 1]
            value = row.get(letter, "")
            if column.source in date_sources and value:
                value = _display_date_ddmmyyyy(str(value))
            if isinstance(value, bool):
                value = "TRUE" if value else "FALSE"
            values.append(value)
        cells: List[str] = []
        for idx, value in enumerate(values, start=1):
            allow_formula = idx == 10  # J
            if isinstance(value, bool):
                cells.append("TRUE" if value else "FALSE")
            else:
                cells.append(_tsv_cell(value, allow_formula=allow_formula))
        return "\t".join(cells)

    def build_dib_tsv(
        self,
        bundle: Dict[str, Any],
        separator: str = ";",
        start_row: Optional[int] = None,
        start_item: int = 1,
        end_item: Optional[int] = None,
    ) -> str:
        sep = normalize_separator(separator)
        all_rows = self.build_dib_rows(bundle)
        start_idx = max(0, start_item - 1)
        end_idx = len(all_rows) if end_item is None else min(end_item, len(all_rows))
        rows = all_rows[start_idx:end_idx]
        lines: List[str] = []
        for offset, row in enumerate(rows):
            r = None if start_row is None else start_row + offset
            formulas = build_dib_formulas(r, sep)
            values: List[Any] = [
                row["A"],
                row["B"],
                formulas["C"],
                formulas["D"],
                row["E"],
                row["F"],
                row["G"],
                _display_date_mmddyyyy(str(row["H"])),
                row["I"],
                row["J"],
                row["K"],
                row["L"],
                formulas["M"],
                formulas["N"],
                formulas["O"],
                formulas["P"],
                row["Q"],
                row["R"],
                row["S"],
                row["T"],
            ]
            cells: List[str] = []
            for idx, value in enumerate(values, start=1):
                allow_formula = idx in {3, 4, 13, 14, 15, 16}
                cells.append(_tsv_cell(value, allow_formula=allow_formula))
            lines.append("\t".join(cells))
        return "\n".join(lines)

    def save_bundle(
        self,
        payload: Dict[str, Any],
        bundle_id: Optional[int] = None,
        state: str = "completed",
        enforce_required: bool = True,
    ) -> Dict[str, Any]:
        self.ensure_tables()
        bundle = self.normalize_bundle(payload)
        if enforce_required:
            _required_guard(bundle)
        raw_id = (
            bundle_id
            if bundle_id is not None
            else (payload.get("bundle_id") or (payload.get("common") or {}).get("id"))
        )
        target_id = _safe_int(raw_id, 0) or None
        now = time.time()
        updated = False
        agenda_year = agenda_year_for(
            bundle.get("tanggal_agenda"), bundle.get("format_year")
        )
        if agenda_year is not None:
            duplicate = self.find_agenda_duplicate(
                int(bundle["agenda_number"]), agenda_year, exclude_id=target_id
            )
            if duplicate is not None:
                raise SekreServiceError(
                    f"Nomor agenda {bundle['agenda_number']} sudah dipakai tahun "
                    f"{agenda_year} (bundle #{duplicate}). Gunakan nomor lain."
                )
        with SessionLocal.begin() as session:
            existing_row = session.get(SekreBundle, target_id) if target_id else None
            if existing_row is not None:
                updated = True
                row = existing_row
                row.agenda_number = bundle["agenda_number"]
                row.no_berkas = bundle["no_berkas"]
                row.kode_klasifikasi = bundle["kode_klasifikasi"]
                row.tanggal_agenda = bundle["tanggal_agenda"]
                row.tanggal_surat = bundle["tanggal_surat"]
                row.asal_surat = bundle["asal_surat"]
                row.nomor_surat = bundle["nomor_surat"]
                row.hal = bundle["hal"]
                row.lampiran = bundle["lampiran"]
                row.jenis_surat = bundle["jenis_surat"]
                row.sifat = bundle["sifat"]
                row.kategori = bundle["kategori"]
                row.tingkat_kk = bundle["tingkat_kk"]
                row.nomor_surat_tugas = bundle["nomor_surat_tugas"]
                row.digitalisasi = 1 if bundle["digitalisasi"] else 0
                row.link_display = bundle["link_display"]
                row.link_url = bundle["link_url"]
                row.bentuk_surat = bundle["bentuk_surat"]
                row.unit_pengolah = bundle["unit_pengolah"]
                row.lokasi_simpan = bundle["lokasi_simpan"]
                row.rak = bundle["rak"]
                row.box = bundle["box"]
                row.folder = bundle["folder"]
                row.keterangan = bundle["keterangan"]
                row.source_name = bundle["source_name"]
                if bundle.get("document_id") is not None:
                    row.document_id = bundle["document_id"]
                row.penerima = bundle["penerima"]
                row.tipe_dokumen = bundle["tipe_dokumen"]
                row.tipe_dokumen_lainnya = bundle["tipe_dokumen_lainnya"]
                row.format_year = bundle["format_year"]
                row.year_fields = json.dumps(
                    bundle["year_fields"], ensure_ascii=False, default=str
                )
                row.extra_data = json.dumps(
                    bundle["extra_data"], ensure_ascii=False, default=str
                )
                row.state = state
                # Ganti daftar item lama dengan item terbaru.
                old_items = session.scalars(
                    select(SekreItem).where(SekreItem.bundle_id == row.id)
                ).all()
                for old_item in old_items:
                    session.delete(old_item)
                session.flush()
            else:
                row = SekreBundle(
                    agenda_number=bundle["agenda_number"],
                    no_berkas=bundle["no_berkas"],
                    kode_klasifikasi=bundle["kode_klasifikasi"],
                    tanggal_agenda=bundle["tanggal_agenda"],
                    tanggal_surat=bundle["tanggal_surat"],
                    asal_surat=bundle["asal_surat"],
                    nomor_surat=bundle["nomor_surat"],
                    hal=bundle["hal"],
                    lampiran=bundle["lampiran"],
                    jenis_surat=bundle["jenis_surat"],
                    sifat=bundle["sifat"],
                    kategori=bundle["kategori"],
                    tingkat_kk=bundle["tingkat_kk"],
                    nomor_surat_tugas=bundle["nomor_surat_tugas"],
                    digitalisasi=1 if bundle["digitalisasi"] else 0,
                    link_display=bundle["link_display"],
                    link_url=bundle["link_url"],
                    bentuk_surat=bundle["bentuk_surat"],
                    unit_pengolah=bundle["unit_pengolah"],
                    lokasi_simpan=bundle["lokasi_simpan"],
                    rak=bundle["rak"],
                    box=bundle["box"],
                    folder=bundle["folder"],
                    keterangan=bundle["keterangan"],
                    source_name=bundle["source_name"],
                    document_id=bundle.get("document_id"),
                    penerima=bundle["penerima"],
                    tipe_dokumen=bundle["tipe_dokumen"],
                    tipe_dokumen_lainnya=bundle["tipe_dokumen_lainnya"],
                    format_year=bundle["format_year"],
                    year_fields=json.dumps(
                        bundle["year_fields"], ensure_ascii=False, default=str
                    ),
                    extra_data=json.dumps(
                        bundle["extra_data"], ensure_ascii=False, default=str
                    ),
                    sync_status="local",
                    state=state,
                    created_at=now,
                )
                session.add(row)
                session.flush()

            for item in bundle["items"]:
                session.add(
                    SekreItem(
                        bundle_id=row.id,
                        row_index=item["row_index"],
                        no_item=item["no_item"],
                        uraian=item["uraian"],
                        tanggal_surat=item["tanggal_surat"],
                        tingkat=item["tingkat"],
                        jumlah=item["jumlah"],
                        extra_data=json.dumps(
                            item["extra_data"], ensure_ascii=False, default=str
                        ),
                    )
                )
            saved_id = row.id

        # update setting no_berkas_terakhir otomatis
        settings = load_settings()
        last = _safe_int(settings.get("sekre_no_berkas_terakhir"), 0)
        if bundle["no_berkas"] > last:
            settings["sekre_no_berkas_terakhir"] = str(bundle["no_berkas"])
            save_settings(settings)

        sep = normalize_separator(settings.get("sekre_tsv_separator", ";"))
        result = {
            "ok": True,
            "updated": updated,
            "bundle_id": saved_id,
            "agenda_number": bundle["agenda_number"],
            "no_berkas": bundle["no_berkas"],
            "format_year": bundle["format_year"],
            "kk_tsv": self.build_kk_tsv(bundle, separator=sep),
            "dib_tsv": self.build_dib_tsv(bundle, separator=sep),
        }
        warning = bundle.get("format_warning")
        if warning:
            result["format_warning"] = warning
        return result

    def auto_save_bundle(
        self,
        bundle: Dict[str, Any],
        pdf_path: str = "",
    ) -> Dict[str, Any]:
        """Simpan otomatis hasil proses PDF ke DB lokal dengan status review.

        Mirip job TU yang persisten di DB: hasil proses tidak hilang saat
        aplikasi di-restart. Bundle dengan ``link_url`` yang sama dan masih
        berstatus ``review`` diperbarui (dedup), bukan dibuat baris baru.
        """
        self.ensure_tables()
        normalized = self.normalize_bundle(bundle)
        link = _clean(normalized.get("link_url"))

        with SessionLocal() as session:
            target: Optional[SekreBundle] = None
            if link:
                target = session.scalars(
                    select(SekreBundle)
                    .where(SekreBundle.link_url == link, SekreBundle.state == "review")
                    .order_by(SekreBundle.id.desc())
                ).first()

        payload = {
            "common": {k: v for k, v in normalized.items() if k != "items"},
            "items": normalized.get("items") or [],
        }
        if target is not None:
            res = self.save_bundle(
                payload,
                bundle_id=target.id,
                state="review",
                enforce_required=False,
            )
        else:
            res = self.save_bundle(payload, state="review", enforce_required=False)
        res["auto_saved"] = True
        res["state"] = "review"
        res["pdf_path"] = pdf_path
        res["document_id"] = normalized.get("document_id")
        return res

    def delete_bundle(self, bundle_id: int) -> bool:
        self.ensure_tables()
        with SessionLocal.begin() as session:
            row = session.get(SekreBundle, int(bundle_id))
            if row is None:
                return False
            session.delete(row)
        return True

    def sync_bundle_to_sheets(self, bundle_id: int) -> Dict[str, Any]:
        """Kirim bundle ke Google Sheets; backend OAuth langsung bila terhubung.

        Bila Google OAuth (Fase 5) belum dikonfigurasi, jalur Apps Script legacy
        tetap dipakai. Keduanya idempotent lewat ``sync_request_id``/status.
        """
        from .sheets_client import SheetsSyncError, send_bundle

        self.ensure_tables()
        target_id = int(bundle_id)
        with SessionLocal.begin() as session:
            row = session.get(SekreBundle, target_id)
            if row is None:
                raise SekreServiceError("Data Sekre tidak ditemukan.")
            if row.sync_status == "sent" and row.kk_row:
                return {
                    "ok": True,
                    "already_sent": True,
                    "bundle_id": row.id,
                    "kkRow": row.kk_row,
                    "dibRows": [
                        int(x) for x in row.dib_rows.split(",") if x.strip().isdigit()
                    ],
                }
            if not row.sync_request_id:
                row.sync_request_id = f"sekre-{row.id}-{uuid.uuid4().hex[:16]}"
            request_id = row.sync_request_id
            items = session.scalars(
                select(SekreItem)
                .where(SekreItem.bundle_id == row.id)
                .order_by(SekreItem.row_index)
            ).all()
            bundle_data = row.to_dict(include_items=False)
            bundle_data["items"] = [i.to_dict() for i in items]

        # Backend utama: Google Sheets API langsung (OAuth Desktop), bila aktif.
        direct = None
        try:
            from core.engine import google_credentials as google_creds
            from .sheets_writer import example_rows_from_settings, write_bundle

            config = google_creds.load_config()
            settings = load_settings()
            if config.get("configured"):
                access = google_creds.get_access_token()
                spreadsheet_url = resolve_kk_spreadsheet_url(
                    bundle_data.get("format_year"),
                    settings=settings,
                    google_config=config,
                )
                if not spreadsheet_url:
                    raise SekreServiceError(
                        "Tautan spreadsheet KK belum diisi di Pengaturan Sekre "
                        f"untuk tahun format {bundle_data.get('format_year')}."
                    )
                kk_example_row, dib_example_row = example_rows_from_settings(settings)
                direct = write_bundle(
                    access,
                    spreadsheet_url,
                    bundle_data,
                    separator=_separator_from_settings(),
                    request_id=request_id,
                    kk_example_row=kk_example_row,
                    dib_example_row=dib_example_row,
                )
        except Exception as exc:  # noqa: BLE001 - OAuth gagal: fallback ke Apps Script
            logger.warning("Google Sheets API langsung gagal: %s", exc)
            direct = None
        else:
            if direct is not None:
                res = direct
                kk_row = _safe_int(res.get("kkRow"), 0) or None
                dib_rows_list = res.get("dibRows") or []
                dib_rows_str = ",".join(str(x) for x in dib_rows_list)
                with SessionLocal.begin() as session:
                    row = session.get(SekreBundle, target_id)
                    if row is not None:
                        row.sync_status = "sent"
                        row.state = "synced"
                        row.sync_error = ""
                        row.synced_at = time.time()
                        row.kk_row = kk_row
                        row.dib_rows = dib_rows_str
                return {
                    "ok": True,
                    "bundle_id": target_id,
                    "backend": "google_sheets_api",
                    "requestId": request_id,
                    "kkRow": kk_row,
                    "dibRows": dib_rows_list,
                    "deduplicated": bool(res.get("deduplicated")),
                }
        try:
            res = send_bundle(bundle_data, request_id=request_id)
        except SheetsSyncError as exc:
            with SessionLocal.begin() as session:
                row = session.get(SekreBundle, target_id)
                if row is not None:
                    row.sync_status = "failed"
                    row.sync_error = str(exc)
                    if row.state == "synced":
                        row.state = "completed"
            raise SekreServiceError(str(exc)) from exc

        kk_row = _safe_int(res.get("kkRow"), 0) or None
        dib_rows_list = res.get("dibRows") or []
        dib_rows_str = ",".join(str(x) for x in dib_rows_list)
        with SessionLocal.begin() as session:
            row = session.get(SekreBundle, target_id)
            if row is not None:
                row.sync_status = "sent"
                row.state = "synced"
                row.sync_error = ""
                row.synced_at = time.time()
                row.kk_row = kk_row
                row.dib_rows = dib_rows_str

        return {
            "ok": True,
            "bundle_id": target_id,
            "kkRow": kk_row,
            "dibRows": dib_rows_list,
            "deduplicated": bool(res.get("deduplicated")),
        }

    def list_bundles(self, limit: int = 100) -> List[Dict[str, Any]]:
        self.ensure_tables()
        with SessionLocal() as session:
            rows = session.scalars(
                select(SekreBundle).order_by(SekreBundle.id.desc()).limit(limit)
            ).all()
            return [r.to_dict() for r in rows]

    def get_bundle(self, bundle_id: int) -> Dict[str, Any]:
        self.ensure_tables()
        with SessionLocal() as session:
            row = session.get(SekreBundle, int(bundle_id))
            if row is None:
                raise SekreServiceError("Data Sekre tidak ditemukan.")
            # load items
            items = session.scalars(
                select(SekreItem)
                .where(SekreItem.bundle_id == row.id)
                .order_by(SekreItem.row_index)
            ).all()
            data = row.to_dict(include_items=False)
            data["items"] = [i.to_dict() for i in items]
            return data

    def build_export(
        self, payload: Dict[str, Any], separator: str = ";"
    ) -> Dict[str, Any]:
        """Lapisan ekspor terpisah (untuk UI dan calon pengirim Apps Script)."""
        bundle = self.normalize_bundle(payload)
        return {
            "bundle": bundle,
            "kk_tsv": self.build_kk_tsv(bundle, separator=separator),
            "dib_tsv": self.build_dib_tsv(bundle, separator=separator),
        }

    # ---------- antrean job bersama ----------
    def create_job(
        self,
        source: str = "",
        name: str = "",
        no_berkas_override: str = "",
        force_redownload: bool = False,
        drive_url: str = "",
    ) -> Dict[str, Any]:
        """Buat satu job Sekre pada antrean bersama (worker yang memproses)."""
        from modules import job_service

        raw = str(source or drive_url or "").strip()
        if not raw:
            raise SekreServiceError(
                "Sumber PDF kosong. Isi tautan Google Drive atau pilih file PDF lokal."
            )
        try:
            return job_service.create_job_for_source(
                job_service.MODULE_SEKRE,
                source=raw,
                name=name,
                no_berkas_override=no_berkas_override,
                force_redownload=force_redownload,
            )
        except job_service.BatchValidationError as exc:
            raise SekreServiceError(str(exc)) from exc

    def create_jobs_batch_detailed(
        self, entries: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        from modules import job_service

        return job_service.create_jobs_batch_detailed(
            entries or [], module=job_service.MODULE_SEKRE
        )

    def create_jobs_batch(self, entries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        result = self.create_jobs_batch_detailed(entries)
        self.last_batch_errors = result["failed"]
        self.last_batch_results = result["results"]
        if not result["jobs"] and result["failed"]:
            failure = result["failed"][0]
            exc = failure.get("exception")
            if isinstance(exc, SekreServiceError):
                raise exc
            if isinstance(exc, Exception):
                raise exc
            raise SekreServiceError(str(failure.get("error") or "Gagal membuat tugas."))
        return result["jobs"]

    def list_jobs(
        self,
        limit: int = 50,
        include_events: bool = False,
    ) -> List[Dict[str, Any]]:
        from modules import job_service
        from core.engine.jobs import list_jobs

        return list_jobs(
            limit=limit,
            include_events=include_events,
            module=job_service.MODULE_SEKRE,
        )

    def get_job(self, job_id: str) -> Dict[str, Any]:
        from core.engine.jobs import get_job

        job = get_job(job_id)
        if job is None:
            raise SekreServiceError("Job tidak ditemukan.")
        return job

    def cancel_job(self, job_id: str) -> Dict[str, Any]:
        from core.engine.jobs import get_job, set_cancelled

        if not set_cancelled(job_id):
            raise SekreServiceError("Job tidak bisa dibatalkan pada status saat ini.")
        job = get_job(job_id)
        if job is None:
            raise SekreServiceError("Job tidak ditemukan.")
        return job

    def retry_job(self, job_id: str) -> Dict[str, Any]:
        from core.engine.jobs import get_job, retry_job

        if not retry_job(job_id):
            raise SekreServiceError("Job tidak bisa diulang pada status saat ini.")
        job = get_job(job_id)
        if job is None:
            raise SekreServiceError("Job tidak ditemukan.")
        return job

    def delete_job(self, job_id: str) -> None:
        from core.engine.jobs import delete_job

        if not delete_job(job_id):
            raise SekreServiceError("Job tidak ditemukan.")

    def update_job_label(self, job_id: str, label: str) -> Dict[str, Any]:
        from core.engine.jobs import get_job, set_label

        if get_job(job_id, include_events=False) is None:
            raise SekreServiceError("Job tidak ditemukan.")
        job = set_label(job_id, label.strip())
        if job is None:
            raise SekreServiceError("Job tidak ditemukan.")
        return job

    def cleanup_jobs(
        self, statuses: Optional[List[str]] = None, remove_cache: bool = True
    ) -> Dict[str, Any]:
        from modules import job_service
        from core.engine.jobs import cleanup_jobs

        return cleanup_jobs(
            statuses or ["completed"],
            remove_cache=remove_cache,
            module=job_service.MODULE_SEKRE,
        )

    def recover_orphaned_jobs(self) -> int:
        from core.engine.jobs import recover_orphaned_running_jobs

        return recover_orphaned_running_jobs()

    def complete_job_for_bundle(self, bundle_id: int) -> Optional[Dict[str, Any]]:
        """Tandai job Sekre yang menghasilkan bundle ini sebagai selesai."""
        from core.engine.jobs import (
            STATUS_COMPLETED,
            STATUS_REVIEW,
            append_event,
            list_jobs,
            update_job,
        )

        try:
            target_bid = int(bundle_id)
        except (TypeError, ValueError):
            return None
        for job in list_jobs(limit=200, include_events=False, module="sekre"):
            if str(job.get("status") or "") != STATUS_REVIEW:
                continue
            result = job.get("result") or {}
            if not isinstance(result, dict):
                continue
            try:
                jb = int(result.get("bundle_id"))
            except (TypeError, ValueError):
                continue
            if jb != target_bid:
                continue
            now = time.time()
            updated = update_job(
                str(job.get("id") or ""),
                status=STATUS_COMPLETED,
                stage=STATUS_COMPLETED,
                progress=100,
                stage_detail="Tersimpan setelah review",
                finished_at=now,
            )
            append_event(
                str(job.get("id") or ""),
                STATUS_COMPLETED,
                STATUS_COMPLETED,
                "Hasil Sekre disimpan setelah review",
            )
            return updated
        return None

    def process_pdf(
        self,
        pdf_path: str,
        source_name: str = "",
        drive_url: str = "",
        progress: Optional[Callable[[str, int, str], None]] = None,
        no_berkas_override: str = "",
    ) -> Dict[str, Any]:
        """Proses PDF lokal atau hasil unduh Google Drive dengan pipeline OCR/AI."""
        from pathlib import Path
        from core.engine.archive_agent import run_extraction_agent
        from core.engine.ocr_processor import extract_pdf_pages
        from core.engine.validator import validate_extraction

        def emit(stage: str, pct: int, detail: str) -> None:
            if progress is not None:
                progress(stage, pct, detail)

        settings = load_settings()
        clean_drive_url = _clean(drive_url)
        document_id: Optional[int] = None
        try:
            from core.documents import (
                SOURCE_DRIVE,
                SOURCE_LOCAL,
                store_document_from_file,
            )

            source_pdf = Path(pdf_path)
            doc = store_document_from_file(
                source_pdf,
                original_name=source_name or source_pdf.name,
                source_type=SOURCE_DRIVE
                if clean_drive_url.lower().startswith("http")
                else SOURCE_LOCAL,
                source_url=clean_drive_url or f"local://{source_pdf.name}",
            )
            document_id = int(doc["id"])
        except Exception:  # noqa: BLE001 - proses OCR tetap jalan walau penyimpanan gagal
            logger.exception("Gagal menyimpan dokumen permanen Sekre: %s", pdf_path)
            document_id = None
        emit("ocr", 25, "Mengekstrak teks dan OCR halaman PDF")
        ocr_result = extract_pdf_pages(Path(pdf_path))
        emit("extract", 60, "Menganalisis dokumen dengan AI")
        extraction = run_extraction_agent(
            ocr_result=ocr_result,
            drive_url=clean_drive_url,
            settings=settings,
            no_berkas_override=_clean(no_berkas_override),
        )
        emit("validate", 85, "Memvalidasi hasil ekstraksi")
        validated = validate_extraction(extraction, ocr_result, settings)

        # Halaman digital: deteksi centang vektor untuk Sifat/Penerima (tanpa OCR).
        checkbox_result: Optional[Dict[str, Any]] = None
        try:
            from modules.sekre.checkboxes import detect_disposition_checkboxes

            probed = detect_disposition_checkboxes(Path(pdf_path))
            if not probed.get("is_scan"):
                checkbox_result = probed
        except Exception:  # noqa: BLE001
            checkbox_result = None

        mapped = self.map_extraction_to_bundle(
            validated,
            settings=settings,
            source_name=source_name,
            checkboxes=checkbox_result,
            drive_url=clean_drive_url,
        )
        if document_id is not None:
            mapped["document_id"] = document_id
        return {
            "ok": True,
            "document_id": document_id,
            "ocr_meta": {
                "total_pages": ocr_result["total_pages"],
                "scan_pages": ocr_result["scan_pages"],
                "low_text_pages": ocr_result["low_text_pages"],
                "ocr_quality_score": ocr_result["ocr_quality_score"],
            },
            "result": validated,
            "bundle": mapped,
            "checkboxes": checkbox_result,
        }

    def map_extraction_to_bundle(
        self,
        extraction: Dict[str, Any],
        settings: Optional[Dict[str, Any]] = None,
        source_name: str = "",
        checkboxes: Optional[Dict[str, Any]] = None,
        drive_url: str = "",
    ) -> Dict[str, Any]:
        settings = settings or load_settings()
        cb = checkboxes or {}
        checkbox_sifat = _clean(cb.get("sifat"))
        penerima_list = [
            str(x).strip() for x in (cb.get("penerima") or []) if str(x).strip()
        ]
        penerima_ambiguous = bool(cb.get("penerima_ambiguous"))
        penerima_text = (
            format_penerima_list(penerima_list) if not penerima_ambiguous else ""
        )
        sifat = (
            checkbox_sifat
            if checkbox_sifat and not cb.get("sifat_ambiguous")
            else "Biasa"
        )

        items = extraction.get("items") or []
        disposisi = next(
            (
                i
                for i in items
                if isinstance(i, dict) and i.get("jenis_dokumen") == "DISPOSISI"
            ),
            None,
        )
        main = None
        for it in items:
            if isinstance(it, dict) and it.get("jenis_dokumen") not in {
                "DISPOSISI",
                "LAMPIRAN",
            }:
                main = it
                break
        if main is None and disposisi is not None:
            main = disposisi
        main = main or {}

        agenda = _safe_int(
            (disposisi or {}).get("nomor_agenda")
            or (disposisi or {}).get("nomor_dokumen")
            or extraction.get("no_berkas"),
            0,
        )
        nomor_surat = normalize_nomor_surat(
            main.get("nomor_surat")
            or main.get("nomor_dokumen")
            or (disposisi or {}).get("nomor_surat")
        )
        tanggal_agenda = _norm_date_iso(
            (disposisi or {}).get("tanggal_iso") or main.get("tanggal_iso")
        )
        tanggal_surat = _norm_date_iso(main.get("tanggal_iso") or tanggal_agenda)
        hal = _clean(main.get("perihal") or (disposisi or {}).get("perihal"))
        asal = _clean(main.get("dari") or (disposisi or {}).get("dari"))
        jenis = _clean(
            main.get("nama_jenis_surat") or main.get("jenis_dokumen") or "Surat"
        )
        kode = _clean(
            extraction.get("kode_klasifikasi") or _derive_classification(nomor_surat)
        )

        default_tingkat = (
            _clean(settings.get("sekre_default_tingkat") or "Asli") or "Asli"
        )
        bundle_items = []
        for idx, it in enumerate(items):
            if not isinstance(it, dict):
                continue
            jtype = _clean(it.get("jenis_dokumen")).upper()
            if jtype == "DISPOSISI":
                asal_disposisi = _clean(it.get("dari") or asal)
                uraian_disposisi = build_sekre_disposisi_uraian(
                    nomor_surat=nomor_surat,
                    agenda_number=agenda,
                    tanggal_iso=_norm_date_iso(
                        it.get("tanggal_iso") or tanggal_agenda or tanggal_surat
                    ),
                    dari=asal_disposisi,
                    kepada=penerima_text,
                    perihal=_clean(it.get("perihal") or hal),
                    settings=settings,
                )
                bundle_items.append(
                    {
                        "no_item": len(bundle_items) + 1,
                        "uraian": uraian_disposisi,
                        "tanggal_surat": _norm_date_iso(
                            it.get("tanggal_iso") or tanggal_surat
                        ),
                        "tingkat": default_tingkat,
                        "jumlah": 1,
                        "jenis_dokumen": "DISPOSISI",
                        "nomor_surat": nomor_surat,
                        "dari": asal_disposisi,
                        "kepada": penerima_text,
                        "perihal": _clean(it.get("perihal") or hal),
                        "page_start": _safe_int(it.get("page_start"), 1),
                        "extra_data": dict(it),
                    }
                )
                continue
            uraian_item = _clean(it.get("uraian_informasi") or it.get("perihal"))
            if jtype == "NOTA_DINAS" and not uraian_item:
                uraian_item = build_sekre_nota_dinas_uraian(
                    nomor_surat=_clean(
                        it.get("nomor_surat") or it.get("nomor_dokumen") or nomor_surat
                    ),
                    tanggal_iso=_norm_date_iso(it.get("tanggal_iso") or tanggal_surat),
                    dari=_clean(it.get("dari") or asal),
                    kepada=_clean(it.get("kepada")),
                    perihal=_clean(it.get("perihal") or hal),
                )
            bundle_items.append(
                {
                    "no_item": len(bundle_items) + 1,
                    "uraian": uraian_item,
                    "tanggal_surat": _norm_date_iso(
                        it.get("tanggal_iso") or tanggal_surat
                    ),
                    "tingkat": default_tingkat,
                    "jumlah": max(1, _safe_int(it.get("jumlah"), 1)),
                    "jenis_dokumen": jtype or "SURAT",
                    "nomor_surat": _clean(
                        it.get("nomor_surat") or it.get("nomor_dokumen") or nomor_surat
                    ),
                    "dari": _clean(it.get("dari") or asal),
                    "kepada": _clean(it.get("kepada")),
                    "perihal": _clean(it.get("perihal") or hal),
                    "page_start": _safe_int(it.get("page_start"), 1),
                    "extra_data": dict(it),
                }
            )
        if not bundle_items:
            bundle_items = [
                {
                    "no_item": 1,
                    "uraian": hal,
                    "tanggal_surat": tanggal_surat,
                    "tingkat": default_tingkat,
                    "jumlah": 1,
                    "jenis_dokumen": "SURAT",
                    "nomor_surat": nomor_surat,
                    "dari": asal,
                    "kepada": "",
                    "perihal": hal,
                    "page_start": 1,
                    "extra_data": {},
                }
            ]

        clean_drive_url = _clean(drive_url)
        common = {
            "agenda_number": agenda,
            "no_berkas": 0,  # auto
            "kode_klasifikasi": kode,
            "tanggal_agenda": tanggal_agenda,
            "tanggal_surat": tanggal_surat,
            "asal_surat": asal,
            "nomor_surat": nomor_surat,
            "hal": hal,
            "lampiran": "-",
            "jenis_surat": jenis,
            "sifat": sifat,
            "penerima": penerima_text,
            "kategori": _clean(settings.get("sekre_default_kategori") or "Intern")
            or "Intern",
            "tingkat_perkembangan": default_tingkat,
            "nomor_surat_tugas": "",
            "digitalisasi": bool(clean_drive_url.lower().startswith("http")),
            "link_display": str(agenda) if agenda else "",
            "link_url": clean_drive_url,
            "bentuk_surat": _clean(settings.get("sekre_default_bentuk") or "Pdf")
            or "Pdf",
            "unit_pengolah": settings.get("sekre_default_unit", "Tata Usaha"),
            "lokasi_simpan": settings.get(
                "sekre_default_lokasi", "Drive Kesekretariatan"
            ),
            "rak": settings.get("sekre_default_rak", ""),
            "box": settings.get("sekre_default_box", ""),
            "folder": settings.get("sekre_default_folder", ""),
            "keterangan": settings.get("sekre_default_keterangan", ""),
            "source_name": source_name,
            "ocr_data": extraction,
        }
        return self.normalize_bundle({"common": common, "items": bundle_items})


service = SekreService()

__all__ = [
    "SekreService",
    "SekreServiceError",
    "build_sekre_disposisi_uraian",
    "build_sekre_nota_dinas_uraian",
    "service",
]
