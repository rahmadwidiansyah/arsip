"""Ambil screenshot semua halaman UI (terang & gelap) dengan data rekaan.

Dijalankan headless::

    QT_QPA_PLATFORM=offscreen .venv/bin/python -m tools.screenshots \
        --out docs/screenshots

Skrip membuat runtime sementara (database, dokumen, pengaturan) di folder
temporer sehingga data pengguna di repo/komputer tidak tersentuh. Semua isi
yang tampil adalah data rekaan (nama berkas, nomor surat, akun AI palsu).
Keluaran: ``<out>/<halaman>-<light|dark>.png``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional


def _prepare_runtime(runtime: Path) -> None:
    """Arahkan seluruh data aplikasi ke runtime sementara sebelum import core."""
    xdg_data = runtime / "xdg"
    xdg_data.mkdir(parents=True, exist_ok=True)
    db_path = xdg_data / "ocr-arsip" / "data" / "ocr_arsip.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    os.environ.update(
        {
            "OCR_ARSIP_USE_PLATFORMDIRS": "1",
            "OCR_ARSIP_DISABLE_KEYRING": "1",
            "XDG_DATA_HOME": str(xdg_data),
            "XDG_CONFIG_HOME": str(runtime / "xdg-config"),
            "XDG_CACHE_HOME": str(runtime / "xdg-cache"),
            "DATABASE_URL": f"sqlite:///{db_path}",
            "QT_QPA_PLATFORM": os.environ.get("QT_QPA_PLATFORM", "offscreen"),
        }
    )


def _demo_pdf(title: str, lines: List[str]) -> bytes:
    """Buat PDF rekaan berisi teks contoh (bukan dokumen sungguhan)."""
    try:
        import pymupdf
    except ImportError:  # versi lama
        import fitz as pymupdf  # type: ignore[no-redef]

    doc = pymupdf.open()
    for page_index in range(2):
        page = doc.new_page(width=595, height=842)
        page.insert_text(
            (56, 78), "DOKUMEN REKAAN — CONTOH TAMPILAN", fontsize=9, fontname="helv"
        )
        page.insert_text((56, 112), title, fontsize=18, fontname="helv")
        y = 150
        for line in lines:
            page.insert_text((56, y), line, fontsize=11, fontname="helv")
            y += 20
        if page_index == 1:
            page.insert_text(
                (56, 260),
                "Lampiran / halaman kedua (data rekaan).",
                fontsize=11,
                fontname="helv",
            )
        page.insert_text(
            (56, 800), f"Halaman {page_index + 1} dari 2", fontsize=9, fontname="helv"
        )
    return doc.tobytes()


def _seed_demo_data() -> Dict[str, Any]:
    """Isi database sementara dengan data rekaan untuk semua halaman."""
    from core import documents as docs
    from core.db import SessionLocal, init_db
    from core.engine import jobs as jobs_mod
    from core.engine.llm.pool import manager as ai_manager
    from core.engine.llm.pool.crypto import encrypt
    from core.engine.llm.pool.models import AiAccount, AiModel
    from core.engine.notifications import TelegramSetting
    from core.paths import ensure_runtime_dirs
    from core.settings import load_settings, save_settings
    from modules.sekre.service import service as sekre_service

    ensure_runtime_dirs()
    init_db()

    settings = load_settings() or {}
    settings.update(
        {
            "theme": "light",
            "first_run_completed": True,
            "tu_setup_completed": True,
            "sekre_setup_completed": True,
            "sekre_no_berkas_terakhir": "43",
            "sekre_tsv_separator": ",",
            "llm_provider": "openai_compatible",
            "openai_base_url": "https://contoh.invalid/v1",
            "openai_model": "contoh-model-v1",
            "gemini_model": "gemini-2.5-flash",
            "default_unit": "Kasubbag TU (Contoh)",
            "default_location": "Ruang Arsip Contoh",
        }
    )
    save_settings(settings)

    now = time.time()

    # --- Dokumen PDF rekaan untuk viewer ---
    pdf_tu = docs.store_document_bytes(
        _demo_pdf(
            "Undangan Rapat Koordinasi",
            [
                "Nomor    : 16119/REK.01/XII/2026",
                "Tanggal  : 19 Desember 2026",
                "Dari     : Direktur Umum Kantor Contoh",
                "Kepada   : Kepala Stasiun Contoh",
                "Perihal  : Undangan Rapat Koordinasi Pengelolaan Arsip",
                "",
                "Dengan hormat, kami mengundang Saudara untuk menghadiri",
                "rapat koordinasi pengelolaan arsip digital pada:",
                "",
                "Hari/Tanggal : Senin, 22 Desember 2026",
                "Waktu        : 09.00 WIB",
                "Tempat       : Ruang Rapat Contoh",
                "",
                "(Seluruh isi dan nomor pada dokumen ini adalah data rekaan.)",
            ],
        ),
        original_name="undangan-rapat-koordinasi.pdf",
        source_type="local",
        session_factory=SessionLocal,
    )
    pdf_sekre = docs.store_document_bytes(
        _demo_pdf(
            "Sosialisasi Layanan Pengelolaan Arsip",
            [
                "Agenda   : 101",
                "Nomor    : 101/REK.02/XII/2026",
                "Tanggal  : 19 Desember 2026",
                "Asal     : Direktur Umum Kantor Contoh",
                "Perihal  : Sosialisasi Layanan Pengelolaan Arsip Digital",
                "",
                "Contoh paragraf rekaan untuk pratinjau halaman Review.",
            ],
        ),
        original_name="sosialisasi-pengelolaan-arsip.pdf",
        source_type="local",
        session_factory=SessionLocal,
    )

    # --- Job TU + Sekre rekaan ---
    tu_review_payload = {
        "no_berkas": "312 A",
        "kode_klasifikasi": "KP.16.04",
        "indeks_2": "Rapat Koordinasi",
        "suggested_indeks_1": "Koreksi",
        "tingkat_perkembangan": "Copy",
        "unit_pengolah": "Kasubbag TU",
        "lokasi_simpan": "Ruang Subbag TU",
        "no_rak": "2",
        "items": [
            {
                "no_item": 1,
                "jenis_dokumen": "SURAT",
                "nama_jenis_surat": "Surat Undangan",
                "nomor_dokumen": "16119/REK.01/XII/2026",
                "tanggal_iso": "2026-12-19",
                "page_start": 1,
                "page_end": 1,
                "jumlah": 1,
                "dari": "Direktur Umum Kantor Contoh",
                "kepada": "Kepala Stasiun Contoh",
                "perihal": "Undangan Rapat Koordinasi",
                "uraian_informasi": "Undangan Rapat Koordinasi Pengelolaan Arsip Digital",
            }
        ],
    }
    tu_review_result = {
        "confidence_score": 0.91,
        "review_flags": ["tanggal_surat"],
        "suggested_codes": [
            {"code": "KP.16.04", "uraian": "Rapat koordinasi dan rapat kerja"},
            {"code": "KP.16.01", "uraian": "Surat undangan kegiatan"},
        ],
    }
    tu_review_ocr = {
        "ocr_quality_score": 0.96,
        "full_text": "DOKUMEN REKAAN\nUndangan Rapat Koordinasi\nNomor 16119/REK.01/XII/2026",
    }

    demo_jobs = [
        {
            "id": "demo-tu-review",
            "module": "tu",
            "name": "Laporan Bulanan Arsip",
            "label": "Laporan Bulanan Arsip",
            "task_label": "laporan-bulanan-arsip.pdf",
            "drive_url": "https://drive.google.com/file/d/demoTUReview01/view",
            "file_id": "demoTUReview01",
            "document_id": int(pdf_tu["id"]),
            "status": "review",
            "stage": "review",
            "progress": 95,
            "result": json.dumps(tu_review_result),
            "review_payload": json.dumps(tu_review_payload),
            "ocr_meta": json.dumps(tu_review_ocr),
            "created_at": now - 900,
            "started_at": now - 850,
            "updated_at": now - 600,
        },
        {
            "id": "demo-tu-done",
            "module": "tu",
            "name": "Nota Dinas Perjalanan Dinas",
            "label": "Nota Dinas Perjalanan Dinas",
            "task_label": "nota-dinas-perjalanan.pdf",
            "drive_url": "https://drive.google.com/file/d/demoTUDone01/view",
            "file_id": "demoTUDone01",
            "status": "completed",
            "stage": "completed",
            "progress": 100,
            "result": json.dumps({"confidence_score": 0.93}),
            "created_at": now - 3600,
            "started_at": now - 3550,
            "updated_at": now - 3400,
            "finished_at": now - 3400,
        },
        {
            "id": "demo-tu-failed",
            "module": "tu",
            "name": "Dokumen Pindai Rusak",
            "label": "Dokumen Pindai Rusak",
            "task_label": "dokumen-pindai-rusak.pdf",
            "drive_url": "https://drive.google.com/file/d/demoTUFail01/view",
            "file_id": "demoTUFail01",
            "status": "failed",
            "stage": "extracting",
            "progress": 35,
            "error": "Halaman 3 tidak dapat dibaca mesin OCR.",
            "created_at": now - 7200,
            "updated_at": now - 7000,
        },
        {
            "id": "demo-tu-running",
            "module": "tu",
            "name": "Surat Permohonan Data",
            "label": "Surat Permohonan Data",
            "task_label": "surat-permohonan-data.pdf",
            "drive_url": "https://drive.google.com/file/d/demoTURun01/view",
            "file_id": "demoTURun01",
            "status": "running",
            "stage": "analyzing",
            "progress": 62,
            "created_at": now - 420,
            "started_at": now - 400,
            "updated_at": now - 180,
        },
        {
            "id": "demo-tu-queued",
            "module": "tu",
            "name": "Nota Dinas Anggaran",
            "label": "Nota Dinas Anggaran",
            "task_label": "nota-dinas-anggaran.pdf",
            "drive_url": "https://drive.google.com/file/d/demoTUQueue1/view",
            "file_id": "demoTUQueue1",
            "status": "queued",
            "stage": "queued",
            "progress": 0,
            "created_at": now - 120,
            "updated_at": now - 120,
        },
        {
            "id": "demo-tu-cancelled",
            "module": "tu",
            "name": "Dokumen Dibatalkan",
            "label": "Dokumen Dibatalkan",
            "task_label": "dokumen-dibatalkan.pdf",
            "drive_url": "https://drive.google.com/file/d/demoTUCancel1/view",
            "file_id": "demoTUCancel1",
            "status": "cancelled",
            "stage": "extracting",
            "progress": 30,
            "created_at": now - 9000,
            "updated_at": now - 8800,
        },
        {
            "id": "demo-sekre-running",
            "module": "sekre",
            "name": "Surat Tugas Narasumber",
            "label": "Surat Tugas Narasumber",
            "task_label": "surat-tugas-narasumber.pdf",
            "drive_url": "https://drive.google.com/file/d/demoSekreRun01/view",
            "file_id": "demoSekreRun01",
            "status": "running",
            "stage": "analyzing",
            "progress": 62,
            "created_at": now - 300,
            "started_at": now - 250,
            "updated_at": now - 120,
        },
        {
            "id": "demo-sekre-queued",
            "module": "sekre",
            "name": "Surat Edaran Penyiaran",
            "label": "Surat Edaran Penyiaran",
            "task_label": "surat-edaran-penyiaran.pdf",
            "drive_url": "https://drive.google.com/file/d/demoSekreQueue1/view",
            "file_id": "demoSekreQueue1",
            "status": "queued",
            "stage": "queued",
            "progress": 0,
            "created_at": now - 150,
            "updated_at": now - 150,
        },
        {
            "id": "demo-sekre-failed",
            "module": "sekre",
            "name": "Berkas Agenda Terkunci",
            "label": "Berkas Agenda Terkunci",
            "task_label": "berkas-agenda-terkunci.pdf",
            "drive_url": "https://drive.google.com/file/d/demoSekreFail1/view",
            "file_id": "demoSekreFail1",
            "status": "failed",
            "stage": "extracting",
            "progress": 40,
            "error": "PDF terenkripsi: kata sandi diperlukan untuk membuka berkas.",
            "created_at": now - 86400,
            "updated_at": now - 86000,
        },
    ]
    with SessionLocal.begin() as session:
        for data in demo_jobs:
            session.add(jobs_mod.Job(**data))
            session.add(
                jobs_mod.JobEvent(
                    job_id=data["id"],
                    stage=data["stage"],
                    status=data["status"],
                    detail=data.get("error") or "Data rekaan",
                    created_at=data.get("updated_at") or data["created_at"],
                )
            )

    # --- Baris DIB TU rekaan (halaman Data TU) ---
    dib_rows = [
        (
            "demo-tu-done",
            0,
            "312A",
            "KP.16.04",
            "Rapat Koordinasi",
            "Surat Undangan",
            "Undangan Rapat Koordinasi Pengelolaan Arsip",
            "2026-12-19",
            1,
        ),
        (
            "demo-tu-done",
            1,
            "312A",
            "KP.16.04",
            "Rapat Koordinasi",
            "Surat Undangan",
            "Lampiran Susunan Acara Rapat",
            "2026-12-19",
            2,
        ),
        (
            "demo-tu-done",
            2,
            "312B",
            "KP.16.01",
            "Kegiatan",
            "Nota Dinas",
            "Nota Dinas Perjalanan Dinas Luar Kota",
            "2026-12-18",
            1,
        ),
        (
            "demo-tu-done",
            3,
            "312C",
            "KU.01.02",
            "Keuangan",
            "Surat",
            "Permohonan Pembayaran Honor Narasumber",
            "2026-12-17",
            1,
        ),
        (
            "demo-tu-done",
            4,
            "313A",
            "UM.02.01",
            "Umum",
            "Surat Edaran",
            "Surat Edaran Jadwal Libur Akhir Tahun",
            "2026-12-16",
            3,
        ),
    ]
    with SessionLocal.begin() as session:
        for (
            job_id,
            idx,
            no_berkas,
            kode,
            indeks1,
            indeks2,
            uraian,
            tanggal,
            jumlah,
        ) in dib_rows:
            session.add(
                jobs_mod.DibRow(
                    job_id=job_id,
                    row_index=idx,
                    no_berkas=no_berkas,
                    kode=kode,
                    mid_code=kode[:8],
                    indeks_1=indeks1,
                    indeks_2=indeks2,
                    no_item=idx + 1,
                    uraian=uraian,
                    tanggal=tanggal,
                    development="Copy",
                    jumlah=jumlah,
                    unit="Kasubbag TU (Contoh)",
                    location="Ruang Arsip Contoh",
                    rack="2",
                    box="Box 12",
                    folder="Folder 3",
                    created_at=now - 3600 + idx,
                )
            )

    # --- Bundle Sekre rekaan (Data, Review, Tugas) ---
    bundles = [
        {
            "state": "completed",
            "sync_status": "sent",
            "kk_row": 4,
            "dib_rows": "5,6",
            "payload": {
                "common": {
                    "agenda_number": 101,
                    "no_berkas": 41,
                    "tanggal_agenda": "2026-12-19",
                    "tanggal_surat": "2026-12-19",
                    "asal_surat": "Direktur Umum Kantor Contoh",
                    "nomor_surat": "101/REK.02/XII/2026",
                    "hal": "Sosialisasi Layanan Pengelolaan Arsip Digital",
                    "lampiran": "-",
                    "jenis_surat": "Surat",
                    "sifat": "Biasa",
                    "kategori": "Ekstern",
                    "tingkat_perkembangan": "Asli",
                    "kode_klasifikasi": "KP.16.04",
                    "unit_pengolah": "Tata Usaha (Contoh)",
                    "lokasi_simpan": "Drive Kesekretariatan Contoh",
                    "link_url": "https://drive.google.com/file/d/demoSekreBundle1/view",
                    "link_display": "101",
                    "source_name": "sosialisasi-pengelolaan-arsip.pdf",
                    "penerima": "Kepala Stasiun Contoh",
                    "document_id": int(pdf_sekre["id"]),
                },
                "items": [
                    {
                        "no_item": 1,
                        "uraian": "Sosialisasi Layanan Pengelolaan Arsip Digital",
                        "tanggal_surat": "2026-12-19",
                        "jumlah": 2,
                        "tingkat": "Asli",
                    },
                    {
                        "no_item": 2,
                        "uraian": "Lampiran Jadwal Sosialisasi",
                        "tanggal_surat": "2026-12-19",
                        "jumlah": 1,
                        "tingkat": "Asli",
                    },
                ],
            },
        },
        {
            "state": "completed",
            "sync_status": "local",
            "payload": {
                "common": {
                    "agenda_number": 102,
                    "no_berkas": 42,
                    "tanggal_agenda": "2026-12-21",
                    "tanggal_surat": "2026-12-21",
                    "asal_surat": "Kepala Bagian Contoh",
                    "nomor_surat": "102/REK.03/XII/2026",
                    "hal": "Permohonan Produksi Acara Edukasi",
                    "jenis_surat": "Surat",
                    "kategori": "Intern",
                    "tingkat_perkembangan": "Asli",
                    "kode_klasifikasi": "KP.16.01",
                    "unit_pengolah": "Tata Usaha (Contoh)",
                    "lokasi_simpan": "Drive Kesekretariatan Contoh",
                    "source_name": "permohonan-produksi-acara.pdf",
                    "penerima": "Kepala Produksi Contoh",
                },
                "items": [
                    {
                        "no_item": 1,
                        "uraian": "Permohonan Produksi Acara Edukasi",
                        "tanggal_surat": "2026-12-21",
                        "jumlah": 1,
                        "tingkat": "Asli",
                    }
                ],
            },
        },
        {
            "state": "review",
            "sync_status": "failed",
            "sync_error": "Token Apps Script tidak valid (data rekaan).",
            "payload": {
                "common": {
                    "agenda_number": 103,
                    "no_berkas": 43,
                    "tanggal_agenda": "2026-12-22",
                    "tanggal_surat": "2026-12-22",
                    "asal_surat": "Sekretaris Contoh",
                    "nomor_surat": "103/REK.04/XII/2026",
                    "hal": "Undangan Evaluasi Program",
                    "jenis_surat": "Surat",
                    "kategori": "Intern",
                    "tingkat_perkembangan": "Asli",
                    "kode_klasifikasi": "KP.16.04",
                    "unit_pengolah": "Tata Usaha (Contoh)",
                    "lokasi_simpan": "Drive Kesekretariatan Contoh",
                    "source_name": "undangan-evaluasi-program.pdf",
                    "penerima": "Kepala Program Contoh",
                },
                "items": [
                    {
                        "no_item": 1,
                        "uraian": "Undangan Evaluasi Program Semester",
                        "tanggal_surat": "2026-12-22",
                        "jumlah": 1,
                        "tingkat": "Asli",
                    },
                    {
                        "no_item": 2,
                        "uraian": "Lampiran Instrumen Evaluasi",
                        "tanggal_surat": "2026-12-22",
                        "jumlah": 1,
                        "tingkat": "Asli",
                    },
                    {
                        "no_item": 3,
                        "uraian": "Lampiran Daftar Hadir",
                        "tanggal_surat": "2026-12-22",
                        "jumlah": 1,
                        "tingkat": "Asli",
                    },
                ],
            },
        },
    ]
    first_bundle_id = 0
    for spec in bundles:
        res = sekre_service.save_bundle(spec["payload"], state=spec["state"])
        bundle_id = int(res["bundle_id"])
        if not first_bundle_id:
            first_bundle_id = bundle_id
        with SessionLocal.begin() as session:
            from core.sekre_models import SekreBundle

            row = session.get(SekreBundle, bundle_id)
            if row is not None:
                row.sync_status = spec["sync_status"]
                row.kk_row = spec.get("kk_row")
                row.dib_rows = spec.get("dib_rows", "")
                row.sync_error = spec.get("sync_error", "")
                if spec["sync_status"] == "sent":
                    row.synced_at = now

    # --- Akun AI rekaan (kunci palsu) + routing ---
    openai = ai_manager.create_account(
        provider="openai_compatible",
        alias="Akun Rekaan (OpenAI-compatible)",
        api_key="sk-rekaan-000000000000",
        base_url="https://contoh.invalid/v1",
        priority=1,
        model="contoh-model-v1",
    )
    gemini_id = 0
    with SessionLocal.begin() as session:
        gemini = AiAccount(
            provider="gemini",
            alias="Akun Rekaan (Gemini)",
            api_key=encrypt("AIza-rekaan-000000000000"),
            is_active=True,
            is_valid=True,
            priority=2,
            health_status="healthy",
            last_tested_at=now,
            last_test_status="success",
            last_test_message="Koneksi rekaan berhasil",
            discovery_status="live",
            created_at=now,
            updated_at=now,
        )
        session.add(gemini)
        session.flush()
        gemini_id = int(gemini.id)
        for model_id, display in (
            ("gemini-2.5-flash", "Gemini 2.5 Flash"),
            ("gemini-2.5-pro", "Gemini 2.5 Pro"),
        ):
            session.add(
                AiModel(
                    account_id=gemini_id,
                    model_id=model_id,
                    display_name=display,
                    supports_generate=True,
                    category="text_generation",
                    variant="other",
                    release_channel="stable",
                    free_tier="free",
                    is_eligible=True,
                    is_enabled=True,
                    last_seen_at=now,
                )
            )
    with SessionLocal.begin() as session:
        row = session.get(AiAccount, int(openai["id"]))
        if row is not None:
            row.health_status = "healthy"
            row.last_tested_at = now
            row.last_test_status = "success"
            row.last_test_message = "Koneksi rekaan berhasil"
            row.updated_at = now
    ai_manager.update_routing(
        {
            "mode": "auto",
            "free_policy": "free_first",
            "allow_paid_fallback": False,
            "max_candidates": 8,
            "max_attempts": 3,
            "primary_provider": "gemini",
            "primary_model": "gemini-2.5-flash",
            "fallback_models": ["contoh-model-v1", "gemini-2.5-pro"],
        }
    )

    # --- Telegram rekaan (nonaktif, tanpa token asli) ---
    with SessionLocal.begin() as session:
        existing = session.get(TelegramSetting, 1)
        if existing is None:
            existing = TelegramSetting(id=1, updated_at=now)
            session.add(existing)
        existing.enabled = False
        existing.bot_token = ""
        existing.chat_id = "100000000"
        existing.notify_finished = True
        existing.notify_failed = True
        existing.updated_at = now

    return {"first_bundle_id": first_bundle_id}


def _settle(app: Any, ms: int = 120) -> None:
    """Proses event Qt beberapa kali agar repaint/async selesai."""
    deadline = time.monotonic() + ms / 1000.0
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()


def _grab(window: Any, target: Path) -> bool:
    pixmap = window.grab()
    return bool(pixmap.save(str(target), "PNG"))


def _scroll_to(widget: Any, y: int) -> None:
    bar = widget.verticalScrollBar()
    bar.setValue(max(0, min(y, bar.maximum())))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="tools.screenshots")
    parser.add_argument("--out", default="docs/screenshots")
    parser.add_argument(
        "--runtime",
        default="",
        help="Folder runtime sementara (default: folder temporer baru, dihapus lagi).",
    )
    args = parser.parse_args(argv)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    temp_ctx = None
    if args.runtime:
        runtime = Path(args.runtime)
    else:
        temp_ctx = tempfile.TemporaryDirectory(prefix="ocr-arsip-shots-")
        runtime = Path(temp_ctx.name)

    _prepare_runtime(runtime)

    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("OCR Arsip")

    ctx = _seed_demo_data()

    from core.settings import load_settings, save_settings
    from ui.main_window import MainWindow
    from ui.pages.sekre.settings_tab import SekreSettingsTab  # noqa: F401
    from ui.pages.sekre_page import SekrePage  # noqa: F401
    from ui.pages.tu_page import TuPage  # noqa: F401
    from ui.theme import apply_theme

    saved: List[Path] = []
    for mode in ("light", "dark"):
        settings = load_settings() or {}
        settings["theme"] = mode
        save_settings(settings)
        apply_theme(app, mode)

        window = MainWindow()
        window.resize(1366, 860)
        window.show()
        _settle(app, 250)
        # Hentikan timer latar agar tampilan tidak berubah saat diambil.
        for timer_name in ("_update_timer", "_status_timer"):
            timer = getattr(window, timer_name, None)
            if timer is not None:
                timer.stop()

        def shot(name: str) -> None:
            target = out_dir / f"{name}-{mode}.png"
            if _grab(window, target):
                saved.append(target)

        # --- Beranda ---
        window.show_home()
        _settle(app)
        shot("beranda")

        # --- Pengaturan Global (4 tab) ---
        from PySide6.QtWidgets import QScrollArea

        window.set_current_page("settings")
        _settle(app)
        settings_page = window.settings_page
        for idx, name in enumerate(("akun-model", "routing", "telegram", "tampilan")):
            settings_page.tabs.setCurrentIndex(idx)
            _settle(app)
            shot(f"pengaturan-{name}")

        # Kartu Google kini di tab Tampilan: ambil bagian atas tab itu.
        settings_page.tabs.setCurrentIndex(3)
        _settle(app)
        settings_scroll = settings_page.findChild(QScrollArea)
        google_card = getattr(settings_page, "google_card", None)
        if settings_scroll is not None and google_card is not None:
            _scroll_to(settings_scroll, 0)
            _settle(app)
            shot("pengaturan-google")

        # --- Dialog akun AI (kolom API key setinggi kolom lain) ---
        from ui.pages.ai_account_dialog import AccountDialog

        dialog = AccountDialog()
        dialog.resize(520, 620)
        dialog.show()
        _settle(app, 200)
        if _grab(dialog, out_dir / f"pengaturan-akun-dialog-{mode}.png"):
            saved.append(out_dir / f"pengaturan-akun-dialog-{mode}.png")
        dialog.close()
        _settle(app, 80)

        # --- Modul Tata Usaha ---
        window.open_module("tu")
        tu_page = window.module_pages["tu"]
        tu_page.setup_banner.setVisible(False)
        tu_page.set_current_tab("tasks")
        tu_page.tasks_tab.refresh()
        _settle(app)
        shot("tu-tugas")

        tu_page.open_job_by_id("demo-tu-review")
        _settle(app, 300)
        shot("tu-review")

        # Detail (drawer) per status: tombol aksi & warna tahap berbeda.
        tu_page.set_current_tab("tasks")
        tasks_tab = tu_page.tasks_tab
        tasks_tab.refresh()
        _settle(app, 150)
        for job_id, name in (
            ("demo-tu-queued", "antre"),
            ("demo-tu-running", "berjalan"),
            ("demo-tu-review", "review"),
            ("demo-tu-done", "selesai"),
            ("demo-tu-failed", "gagal"),
            ("demo-tu-cancelled", "dibatalkan"),
        ):
            if tasks_tab._find_job(job_id) is None:
                continue
            tasks_tab._open_job_id(job_id)
            _settle(app, 260)
            shot(f"tu-tugas-{name}")
        tasks_tab.close_drawer()
        _settle(app, 120)

        tu_page.set_current_tab("data")
        tu_page.data_tab.refresh()
        _settle(app)
        shot("tu-data")

        tu_page.set_current_tab("settings")
        _settle(app)
        shot("tu-pengaturan")

        tu_scroll = tu_page.settings_tab.findChild(QScrollArea)
        if tu_scroll is not None:
            _scroll_to(tu_scroll, tu_scroll.verticalScrollBar().maximum())
            _settle(app)
            shot("tu-pengaturan-bawah")
            _scroll_to(tu_scroll, 0)

        # --- Modul Sekretariat ---
        window.open_module("sekre")
        sekre_page = window.module_pages["sekre"]
        sekre_page.setup_banner.setVisible(False)
        sekre_page.set_current_tab("tasks")
        sekre_page.tasks_tab.refresh()
        _settle(app)
        shot("sekre-tugas")

        from modules.sekre.service import service as sekre_service

        bundle = sekre_service.get_bundle(int(ctx["first_bundle_id"]))
        sekre_page.open_bundle(bundle)
        _settle(app, 350)
        shot("sekre-review")
        sekre_page.review_tab.form_tabs.setCurrentIndex(1)
        _settle(app, 150)
        shot("sekre-review-dib")

        sekre_page.set_current_tab("data")
        sekre_page.data_tab.refresh()
        _settle(app)
        shot("sekre-data-kk")
        sekre_page.data_tab._tabs.setCurrentIndex(1)
        _settle(app)
        shot("sekre-data-dib")

        sekre_page.set_current_tab("settings")
        _settle(app)
        shot("sekre-pengaturan")

        # --- Modul Humas (placeholder) ---
        window.open_module("humas")
        _settle(app)
        shot("humas")

        window.close()
        _settle(app, 100)

    missing = [p for p in saved if not p.exists()]
    for path in saved:
        print(path)
    if missing:
        print(f"Gagal menyimpan {len(missing)} screenshot", file=sys.stderr)
    if temp_ctx is not None:
        temp_ctx.cleanup()
    return 0 if saved and not missing else 1


if __name__ == "__main__":
    raise SystemExit(main())
