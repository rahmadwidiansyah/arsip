"""Layanan domain modul Sekretariat (KK + DIB), terpisah dari UI."""

from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, select, text

from core.db import SessionLocal, init_db
from core.settings import load_settings, save_settings
from src.normalization import normalize_nomor_surat, sanitize_spreadsheet_cell

from .formulas import build_dib_formulas, build_kk_classification_formula, normalize_separator
from .models import SekreBundle, SekreItem


class SekreServiceError(RuntimeError):
    pass


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _safe_int(value: Any, default: int) -> int:
    try:
        if value is None or value == "":
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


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


class SekreService:
    def ensure_tables(self) -> None:
        init_db()
        # pastikan tabel sekre ada (init_db membuat semua model yang ter-import; import model di sini)
        from core.db import engine

        SekreBundle.__table__.create(bind=engine, checkfirst=True)
        SekreItem.__table__.create(bind=engine, checkfirst=True)

        # Migrasi ringan: tambahkan kolom penerima pada DB lama tanpa menurunkan ulang tabel.
        with engine.begin() as conn:
            existing = {
                row[1] for row in conn.execute(text("PRAGMA table_info(sekre_bundles)")).fetchall()
            }
            if existing and "penerima" not in existing:
                conn.execute(
                    text("ALTER TABLE sekre_bundles ADD COLUMN penerima TEXT NOT NULL DEFAULT ''")
                )

    # ---------- nomor ----------
    def get_next_numbers(self) -> Dict[str, int]:
        self.ensure_tables()
        settings = load_settings()
        last_berkas = _safe_int(settings.get("sekre_no_berkas_terakhir"), 0)
        with SessionLocal() as session:
            max_agenda = session.scalar(select(func.max(SekreBundle.agenda_number))) or 0
            max_berkas = session.scalar(select(func.max(SekreBundle.no_berkas))) or 0
        next_berkas = max(last_berkas, int(max_berkas)) + 1
        next_agenda = int(max_agenda) + 1
        return {
            "next_agenda": next_agenda,
            "next_no_berkas": next_berkas,
            "last_no_berkas": max(last_berkas, int(max_berkas)),
        }

    def set_last_no_berkas(self, value: int) -> Dict[str, Any]:
        last = max(0, int(value))
        settings = load_settings()
        settings["sekre_no_berkas_terakhir"] = str(last)
        save_settings(settings)
        return {"ok": True, "last_no_berkas": last, "next_no_berkas": last + 1}

    # ---------- normalisasi payload ----------
    def normalize_bundle(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        settings = load_settings()
        common = payload.get("common") or {}
        items_in = payload.get("items") or []
        if not isinstance(items_in, list) or not items_in:
            raise SekreServiceError("Minimal harus ada 1 item dokumen.")

        numbers = self.get_next_numbers()
        agenda = _safe_int(common.get("agenda_number"), 0) or numbers["next_agenda"]
        no_berkas = _safe_int(common.get("no_berkas"), 0) or numbers["next_no_berkas"]
        if agenda < 1 or no_berkas < 1:
            raise SekreServiceError("Nomor agenda dan nomor berkas harus >= 1.")

        first = items_in[0] if isinstance(items_in[0], dict) else {}
        nomor_surat = normalize_nomor_surat(first.get("nomor_surat") or common.get("nomor_surat"))
        kode = _clean(common.get("kode_klasifikasi") or _derive_classification(nomor_surat)).upper()
        tanggal_agenda = _norm_date_iso(common.get("tanggal_agenda") or first.get("tanggal_agenda") or first.get("tanggal_surat"))
        tanggal_surat = _norm_date_iso(first.get("tanggal_surat") or common.get("tanggal_surat") or tanggal_agenda)

        tingkat = _clean(common.get("tingkat_perkembangan") or settings.get("sekre_default_tingkat", "Asli")) or "Asli"
        bentuk = _clean(common.get("bentuk_surat") or settings.get("sekre_default_bentuk", "Pdf")) or "Pdf"
        kk_tingkat = "Asli" if tingkat == "Asli & Copy" else tingkat

        items: List[Dict[str, Any]] = []
        for i, raw in enumerate(items_in):
            if not isinstance(raw, dict):
                continue
            uraian = _clean(raw.get("uraian") or raw.get("uraian_informasi") or raw.get("perihal"))
            if not uraian:
                # fallback sederhana
                uraian = _clean(raw.get("perihal"))
            items.append({
                "row_index": i,
                "no_item": _safe_int(raw.get("no_item"), i + 1),
                "uraian": uraian,
                "tanggal_surat": _norm_date_iso(raw.get("tanggal_surat") or tanggal_surat),
                "tingkat": _clean(raw.get("tingkat_perkembangan") or raw.get("tingkat") or tingkat) or tingkat,
                "jumlah": max(1, _safe_int(raw.get("jumlah"), 1)),
            })
        if not items:
            raise SekreServiceError("Item dokumen tidak valid.")

        bundle = {
            "agenda_number": agenda,
            "no_berkas": no_berkas,
            "kode_klasifikasi": kode,
            "tanggal_agenda": tanggal_agenda,
            "tanggal_surat": tanggal_surat,
            "asal_surat": _clean(common.get("asal_surat") or first.get("asal_surat") or first.get("dari")),
            "nomor_surat": nomor_surat,
            "hal": _clean(common.get("hal") or first.get("hal") or first.get("perihal")),
            "lampiran": _clean(common.get("lampiran") or first.get("lampiran")) or "-",
            "jenis_surat": _clean(common.get("jenis_surat") or first.get("jenis_surat") or first.get("jenis_dokumen") or "Disposisi"),
            "sifat": _clean(common.get("sifat") or "Biasa") or "Biasa",
            "kategori": _clean(common.get("kategori") or "Intern") or "Intern",
            "tingkat_kk": kk_tingkat,
            "nomor_surat_tugas": _clean(common.get("nomor_surat_tugas") or first.get("nomor_surat_tugas")),
            "digitalisasi": bool(common.get("digitalisasi")),
            "link_display": _clean(common.get("link_display")) or str(agenda),
            "link_url": _clean(common.get("link_url") or common.get("drive_url") or ""),
            "bentuk_surat": bentuk,
            "unit_pengolah": _clean(common.get("unit_pengolah") or settings.get("sekre_default_unit", "Tata Usaha")) or "Tata Usaha",
            "lokasi_simpan": _clean(common.get("lokasi_simpan") or settings.get("sekre_default_lokasi", "Drive Kesekretariatan")) or "Drive Kesekretariatan",
            "rak": _clean(common.get("rak") or ""),
            "box": _clean(common.get("box") or ""),
            "folder": _clean(common.get("folder") or ""),
            "keterangan": _clean(common.get("keterangan") or ""),
            "source_name": _clean(common.get("source_name") or ""),
            "penerima": _clean(common.get("penerima") or ""),
            "items": items,
        }
        return bundle

    # ---------- build rows ----------
    def build_kk_row(self, bundle: Dict[str, Any]) -> Dict[str, Any]:
        # 23 kolom A-W (index 1-based in Apps Script)
        return {
            "A": bundle["tanggal_agenda"],
            "B": bundle["agenda_number"],
            "C": bundle["tanggal_surat"],
            "D": bundle["asal_surat"],
            "E": bundle["nomor_surat"],
            "F": bundle["hal"],
            "G": bundle["lampiran"],
            "H": bundle["jenis_surat"],
            "I": bundle["sifat"],
            "J_formula": True,  # formula
            "K": bundle["tingkat_kk"],
            "L": bundle["kategori"],
            "M": bundle["tanggal_agenda"],
            "N": bundle["nomor_surat_tugas"],
            "O": bundle["digitalisasi"],
            "P": bundle["link_display"],
            "Q": False,
            "R": "",
            "S": "",
            "T": "",
            "U": "",
            "V": "",
            "W": bundle["bentuk_surat"],
            "link_url": bundle["link_url"],
        }

    def build_dib_rows(self, bundle: Dict[str, Any]) -> List[Dict[str, Any]]:
        rows = []
        for item in bundle.get("items", []):
            rows.append({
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
            })
        return rows

    def build_kk_tsv(self, bundle: Dict[str, Any], separator: str = ";", row_number: int = 2) -> str:
        sep = normalize_separator(separator)
        row = self.build_kk_row(bundle)
        values: List[Any] = [
            _display_date_ddmmyyyy(row["A"]),
            row["B"],
            _display_date_ddmmyyyy(row["C"]),
            row["D"],
            row["E"],
            row["F"],
            row["G"],
            row["H"],
            row["I"],
            build_kk_classification_formula(row_number, sep),  # J formula
            row["K"],
            row["L"],
            _display_date_ddmmyyyy(row["M"]),
            row["N"],
            "TRUE" if row["O"] else "FALSE",
            row["P"],
            "FALSE",
            "", "", "", "", "",  # R..V
            row["W"],
        ]
        cells: List[str] = []
        for idx, value in enumerate(values, start=1):
            allow_formula = idx == 10  # J
            if isinstance(value, bool):
                cells.append("TRUE" if value else "FALSE")
            else:
                cells.append(_tsv_cell(value, allow_formula=allow_formula))
        return "\t".join(cells)

    def build_dib_tsv(self, bundle: Dict[str, Any], separator: str = ";", start_row: int = 2) -> str:
        sep = normalize_separator(separator)
        lines: List[str] = []
        for offset, row in enumerate(self.build_dib_rows(bundle)):
            r = start_row + offset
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

    def save_bundle(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        self.ensure_tables()
        bundle = self.normalize_bundle(payload)
        now = time.time()
        with SessionLocal.begin() as session:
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
                penerima=bundle["penerima"],
                created_at=now,
            )
            session.add(row)
            session.flush()
            for item in bundle["items"]:
                session.add(SekreItem(
                    bundle_id=row.id,
                    row_index=item["row_index"],
                    no_item=item["no_item"],
                    uraian=item["uraian"],
                    tanggal_surat=item["tanggal_surat"],
                    tingkat=item["tingkat"],
                    jumlah=item["jumlah"],
                ))
            bundle_id = row.id

        # update setting no_berkas_terakhir otomatis
        settings = load_settings()
        last = _safe_int(settings.get("sekre_no_berkas_terakhir"), 0)
        if bundle["no_berkas"] > last:
            settings["sekre_no_berkas_terakhir"] = str(bundle["no_berkas"])
            save_settings(settings)

        return {
            "ok": True,
            "bundle_id": bundle_id,
            "agenda_number": bundle["agenda_number"],
            "no_berkas": bundle["no_berkas"],
            "kk_tsv": self.build_kk_tsv(bundle),
            "dib_tsv": self.build_dib_tsv(bundle),
        }

    def list_bundles(self, limit: int = 100) -> List[Dict[str, Any]]:
        self.ensure_tables()
        with SessionLocal() as session:
            rows = session.scalars(select(SekreBundle).order_by(SekreBundle.id.desc()).limit(limit)).all()
            return [r.to_dict() for r in rows]

    def get_bundle(self, bundle_id: int) -> Dict[str, Any]:
        self.ensure_tables()
        with SessionLocal() as session:
            row = session.get(SekreBundle, int(bundle_id))
            if row is None:
                raise SekreServiceError("Data Sekre tidak ditemukan.")
            # load items
            items = session.scalars(select(SekreItem).where(SekreItem.bundle_id == row.id).order_by(SekreItem.row_index)).all()
            data = row.to_dict(include_items=False)
            data["items"] = [i.to_dict() for i in items]
            return data

    def build_export(self, payload: Dict[str, Any], separator: str = ";") -> Dict[str, Any]:
        """Lapisan ekspor terpisah (untuk UI dan calon pengirim Apps Script)."""
        bundle = self.normalize_bundle(payload)
        return {
            "bundle": bundle,
            "kk_tsv": self.build_kk_tsv(bundle, separator=separator),
            "dib_tsv": self.build_dib_tsv(bundle, separator=separator),
        }

    def process_pdf(self, pdf_path: str, source_name: str = "") -> Dict[str, Any]:
        """Proses PDF lokal dengan pipeline OCR/AI yang ada, lalu map ke bentuk Sekre."""
        from pathlib import Path
        from src.archive_agent import run_extraction_agent
        from src.ocr_processor import extract_pdf_pages
        from src.validator import validate_extraction

        settings = load_settings()
        ocr_result = extract_pdf_pages(Path(pdf_path))
        extraction = run_extraction_agent(
            ocr_result=ocr_result,
            drive_url="",
            settings=settings,
            no_berkas_override="",
        )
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
            validated, settings=settings, source_name=source_name, checkboxes=checkbox_result
        )
        return {
            "ok": True,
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
    ) -> Dict[str, Any]:
        settings = settings or load_settings()
        cb = checkboxes or {}
        checkbox_sifat = _clean(cb.get("sifat"))
        penerima_list = [str(x).strip() for x in (cb.get("penerima") or []) if str(x).strip()]
        penerima_ambiguous = bool(cb.get("penerima_ambiguous"))
        penerima_text = " dan ".join(penerima_list) if not penerima_ambiguous else ""
        sifat = checkbox_sifat if checkbox_sifat and not cb.get("sifat_ambiguous") else "Biasa"

        items = extraction.get("items") or []
        disposisi = next((i for i in items if isinstance(i, dict) and i.get("jenis_dokumen") == "DISPOSISI"), None)
        main = None
        for it in items:
            if isinstance(it, dict) and it.get("jenis_dokumen") not in {"DISPOSISI", "LAMPIRAN"}:
                main = it
                break
        if main is None and disposisi is not None:
            main = disposisi
        main = main or {}

        agenda = _safe_int((disposisi or {}).get("nomor_agenda") or (disposisi or {}).get("nomor_dokumen") or extraction.get("no_berkas"), 0)
        nomor_surat = normalize_nomor_surat(main.get("nomor_surat") or main.get("nomor_dokumen") or (disposisi or {}).get("nomor_surat"))
        tanggal_agenda = _norm_date_iso((disposisi or {}).get("tanggal_iso") or main.get("tanggal_iso"))
        tanggal_surat = _norm_date_iso(main.get("tanggal_iso") or tanggal_agenda)
        hal = _clean(main.get("perihal") or (disposisi or {}).get("perihal"))
        asal = _clean(main.get("dari") or (disposisi or {}).get("dari"))
        jenis = _clean(main.get("nama_jenis_surat") or main.get("jenis_dokumen") or "Surat")
        kode = _clean(extraction.get("kode_klasifikasi") or _derive_classification(nomor_surat))

        bundle_items = []
        for idx, it in enumerate(items):
            if not isinstance(it, dict):
                continue
            if it.get("jenis_dokumen") == "DISPOSISI":
                asal_disposisi = _clean(it.get("dari") or asal)
                uraian_disposisi = f"Disposisi dari {asal_disposisi}" if asal_disposisi else "Disposisi"
                if penerima_text:
                    uraian_disposisi += f" — Kepada {penerima_text}"
                bundle_items.append({
                    "no_item": len(bundle_items) + 1,
                    "uraian": uraian_disposisi,
                    "tanggal_surat": _norm_date_iso(it.get("tanggal_iso") or tanggal_surat),
                    "tingkat": "Asli",
                    "jumlah": 1,
                })
                continue
            bundle_items.append({
                "no_item": len(bundle_items) + 1,
                "uraian": _clean(it.get("uraian_informasi") or it.get("perihal")),
                "tanggal_surat": _norm_date_iso(it.get("tanggal_iso") or tanggal_surat),
                "tingkat": "Asli",
                "jumlah": max(1, _safe_int(it.get("jumlah"), 1)),
            })
        if not bundle_items:
            bundle_items = [{
                "no_item": 1,
                "uraian": hal,
                "tanggal_surat": tanggal_surat,
                "tingkat": "Asli",
                "jumlah": 1,
            }]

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
            "kategori": "Intern",
            "tingkat_perkembangan": "Asli",
            "nomor_surat_tugas": "",
            "digitalisasi": False,
            "link_display": str(agenda) if agenda else "",
            "link_url": "",
            "bentuk_surat": "Pdf",
            "unit_pengolah": settings.get("sekre_default_unit", "Tata Usaha"),
            "lokasi_simpan": settings.get("sekre_default_lokasi", "Drive Kesekretariatan"),
            "rak": "",
            "box": "",
            "folder": "",
            "keterangan": "",
            "source_name": source_name,
        }
        return self.normalize_bundle({"common": common, "items": bundle_items})


service = SekreService()

__all__ = ["SekreService", "SekreServiceError", "service"]
