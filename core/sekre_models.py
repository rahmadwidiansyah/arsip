"""Model DB Sekre (KK + DIB) — bagian inti, bukan UI.

Model diletakkan di ``core`` (bukan ``modules``) agar migrasi database dan
pembersihan job tidak bergantung pada paket modul/UI.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _json_object(value: Any) -> Dict[str, Any]:
    try:
        decoded = json.loads(value or "{}") if isinstance(value, str) else value
    except (TypeError, ValueError):
        return {}
    return decoded if isinstance(decoded, dict) else {}


class SekreBundle(Base):
    __tablename__ = "sekre_bundles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    agenda_number: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    no_berkas: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    kode_klasifikasi: Mapped[str] = mapped_column(
        String(64), default="", nullable=False
    )
    tanggal_agenda: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    tanggal_surat: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    asal_surat: Mapped[str] = mapped_column(Text, default="", nullable=False)
    nomor_surat: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    hal: Mapped[str] = mapped_column(Text, default="", nullable=False)
    lampiran: Mapped[str] = mapped_column(String(255), default="-", nullable=False)
    jenis_surat: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    sifat: Mapped[str] = mapped_column(String(64), default="Biasa", nullable=False)
    kategori: Mapped[str] = mapped_column(String(64), default="Intern", nullable=False)
    tingkat_kk: Mapped[str] = mapped_column(String(32), default="Asli", nullable=False)
    nomor_surat_tugas: Mapped[str] = mapped_column(
        String(255), default="", nullable=False
    )
    digitalisasi: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    link_display: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    link_url: Mapped[str] = mapped_column(Text, default="", nullable=False)
    bentuk_surat: Mapped[str] = mapped_column(String(32), default="Pdf", nullable=False)
    unit_pengolah: Mapped[str] = mapped_column(Text, default="", nullable=False)
    lokasi_simpan: Mapped[str] = mapped_column(Text, default="", nullable=False)
    rak: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    box: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    folder: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    keterangan: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_name: Mapped[str] = mapped_column(Text, default="", nullable=False)
    document_id: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True, index=True
    )
    penerima: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tipe_dokumen: Mapped[str] = mapped_column(
        String(64), default="Disposisi", nullable=False
    )
    tipe_dokumen_lainnya: Mapped[str] = mapped_column(Text, default="", nullable=False)
    format_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    year_fields: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    extra_data: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    sync_status: Mapped[str] = mapped_column(
        String(24), default="local", nullable=False
    )
    state: Mapped[str] = mapped_column(String(24), default="completed", nullable=False)
    sync_request_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    sync_error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    synced_at: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    kk_row: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    dib_rows: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    created_at: Mapped[float] = mapped_column(Float, nullable=False)

    items: Mapped[List["SekreItem"]] = relationship(
        "SekreItem", cascade="all, delete-orphan", passive_deletes=True
    )

    def to_dict(self, include_items: bool = False) -> Dict[str, Any]:
        data = {
            "id": self.id,
            "agenda_number": self.agenda_number,
            "no_berkas": self.no_berkas,
            "kode_klasifikasi": self.kode_klasifikasi,
            "tanggal_agenda": self.tanggal_agenda,
            "tanggal_surat": self.tanggal_surat,
            "asal_surat": self.asal_surat,
            "nomor_surat": self.nomor_surat,
            "hal": self.hal,
            "lampiran": self.lampiran,
            "jenis_surat": self.jenis_surat,
            "sifat": self.sifat,
            "kategori": self.kategori,
            "tingkat_kk": self.tingkat_kk,
            "nomor_surat_tugas": self.nomor_surat_tugas,
            "digitalisasi": bool(self.digitalisasi),
            "link_display": self.link_display,
            "link_url": self.link_url,
            "bentuk_surat": self.bentuk_surat,
            "unit_pengolah": self.unit_pengolah,
            "lokasi_simpan": self.lokasi_simpan,
            "rak": self.rak,
            "box": self.box,
            "folder": self.folder,
            "keterangan": self.keterangan,
            "source_name": self.source_name,
            "document_id": self.document_id,
            "penerima": self.penerima,
            "tipe_dokumen": self.tipe_dokumen,
            "tipe_dokumen_lainnya": self.tipe_dokumen_lainnya,
            "format_year": self.format_year,
            "year_fields": _json_object(self.year_fields),
            "extra_data": _json_object(self.extra_data),
            "sync_status": self.sync_status,
            "state": self.state,
            "sync_request_id": self.sync_request_id,
            "sync_error": self.sync_error,
            "synced_at": self.synced_at,
            "kk_row": self.kk_row,
            "dib_rows": self.dib_rows,
            "created_at": self.created_at,
        }
        if include_items:
            data["items"] = [item.to_dict() for item in self.items]
        return data


class SekreItem(Base):
    __tablename__ = "sekre_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bundle_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("sekre_bundles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    row_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    no_item: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    uraian: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tanggal_surat: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    tingkat: Mapped[str] = mapped_column(String(32), default="Asli", nullable=False)
    jumlah: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    extra_data: Mapped[str] = mapped_column(Text, default="{}", nullable=False)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "bundle_id": self.bundle_id,
            "row_index": self.row_index,
            "no_item": self.no_item,
            "uraian": self.uraian,
            "tanggal_surat": self.tanggal_surat,
            "tingkat": self.tingkat,
            "jumlah": self.jumlah,
            "extra_data": _json_object(self.extra_data),
        }
