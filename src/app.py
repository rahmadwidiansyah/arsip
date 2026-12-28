from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import notifications as telegram_notifier
from . import skills_store
from .archive_agent import run_extraction_agent
from .config import OUTPUT_XLSX_FILE, WEB_DIR, load_settings, save_settings
from .db import init_db
from .dib_export import (
    build_tsv_from_db,
    export_workbook_from_db,
    get_output_state_from_db,
    reset_output_data,
    save_payload_to_db,
)
from .jobs import list_dib_rows_sorted as _list_dib_rows
from .drive_fetcher import download_pdf_from_drive, extract_drive_file_id
from .jobs import (
    STATUS_COMPLETED,
    STATUS_REVIEW,
    append_event,
    create_job,
    delete_job,
    cleanup_jobs,
    emit_event,
    fetch_stream_events,
    get_job,
    list_file_index,
    list_jobs,
    retry_job,
    set_cancelled,
    set_label,
    update_job,
)
from .llm.pool import manager as ai_manager
from .llm.pool import resolver as ai_resolver
from .master_loader import load_master_data
from .ocr_processor import extract_pdf_pages
from .validator import validate_extraction

init_db()

app = FastAPI(title="OCR Arsip Web App", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ProcessUrlRequest(BaseModel):
    drive_url: str
    no_berkas_override: str = ""
    force_redownload: bool = False


class CreateJobRequest(BaseModel):
    drive_url: str
    name: str = ""
    no_berkas_override: str = ""
    force_redownload: bool = False


class LabelRequest(BaseModel):
    label: str


class CleanupJobsRequest(BaseModel):
    statuses: List[str] = ["completed"]
    remove_cache: bool = True


class CreateAiAccountRequest(BaseModel):
    provider: str = "gemini"
    alias: str = "Utama"
    api_key: str = ""
    base_url: str = ""
    model: str = ""
    priority: int = 1


class UpdateAiAccountRequest(BaseModel):
    alias: Optional[str] = None
    is_active: Optional[bool] = None
    priority: Optional[int] = None
    api_key: Optional[str] = None
    base_url: Optional[str] = None


class UpdateAiModelRequest(BaseModel):
    enabled: bool


class UpdateRoutingRequest(BaseModel):
    mode: Optional[str] = None
    free_policy: Optional[str] = None
    allow_paid_fallback: Optional[bool] = None
    max_candidates: Optional[int] = None
    max_attempts: Optional[int] = None
    primary_provider: Optional[str] = None
    primary_model: Optional[str] = None
    fallback_models: Optional[Any] = None


class TelegramSettingsRequest(BaseModel):
    enabled: bool = False
    bot_token: str = ""
    chat_id: str = ""
    notify_finished: bool = True
    notify_failed: bool = True


class TelegramTestRequest(BaseModel):
    bot_token: str = ""
    chat_id: str = ""


class SkillPayload(BaseModel):
    content: str


class ArchiveItemPayload(BaseModel):
    no_item: int
    jenis_dokumen: str
    nama_jenis_surat: Optional[str] = ""
    page_start: Optional[int] = 1
    page_end: Optional[int] = 1
    jumlah: int = 1
    nomor_dokumen: str = ""
    tanggal_iso: str
    dari: str = ""
    kepada: str = ""
    perihal: str = ""
    uraian_informasi: str


class SaveRecordRequest(BaseModel):
    no_berkas: str
    kode_klasifikasi: str
    indeks_2: str = ""
    suggested_indeks_1: str = ""
    save_new_index2: bool = False
    tingkat_perkembangan: str = "Copy"
    unit_pengolah: str = "Kasubbag TU"
    lokasi_simpan: str = "Ruang Subbag TU"
    no_rak: str = "1"
    no_box: str = ""
    no_folder: str = ""
    drive_url: str = ""
    row_override: Optional[int] = None
    items: List[ArchiveItemPayload]


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)


@app.get("/api/init")
def api_init() -> Dict[str, Any]:
    try:
        settings = load_settings()
        master = load_master_data()
        state = get_output_state_from_db()
        return {
            "ok": True,
            "settings": dict(settings),
            "classifications": master["classifications"],
            "units": master["units"],
            "indexes2": master["indexes2"],
            "telegram": telegram_notifier.get_public_settings(),
            "master_warning": (master.get("warnings") or [""])[0],
            "state": state,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/settings")
def api_save_settings(payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        updated = save_settings(payload)
        return {"ok": True, "settings": updated}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/skill")
def api_get_skill() -> Dict[str, Any]:
    try:
        return {"ok": True, "skill": skills_store.read_skill()}
    except skills_store.SkillNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except skills_store.SkillError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.put("/api/skill")
def api_save_skill(payload: SkillPayload) -> Dict[str, Any]:
    try:
        return {"ok": True, "skill": skills_store.write_skill(payload.content)}
    except skills_store.SkillError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/skill/reset")
def api_reset_skill() -> Dict[str, Any]:
    try:
        return {"ok": True, "skill": skills_store.reset_skill()}
    except skills_store.SkillNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except skills_store.SkillError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/notifications/telegram")
def api_get_telegram_settings() -> Dict[str, Any]:
    try:
        return {"ok": True, "telegram": telegram_notifier.get_public_settings()}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/notifications/telegram")
def api_save_telegram_settings(req: TelegramSettingsRequest) -> Dict[str, Any]:
    try:
        return {"ok": True, "telegram": telegram_notifier.save_settings(req.model_dump())}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/notifications/telegram/test")
def api_test_telegram_settings(req: Optional[TelegramTestRequest] = None) -> Dict[str, Any]:
    try:
        payload = req.model_dump() if req else None
        return {"ok": True, "result": telegram_notifier.test_connection(payload)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/jobs", status_code=202)
def api_create_job(req: CreateJobRequest) -> Dict[str, Any]:
    try:
        file_id = extract_drive_file_id(req.drive_url)
        name = (req.name or "").strip() or f"Menyiapkan {file_id}"
        job = create_job(
            drive_url=req.drive_url.strip(),
            name=name,
            no_berkas_override=req.no_berkas_override,
            force_redownload=req.force_redownload,
        )
        return {"ok": True, "job": job}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/jobs")
def api_list_jobs(limit: int = 50) -> Dict[str, Any]:
    return {"ok": True, "jobs": list_jobs(limit=limit)}


@app.get("/api/jobs/file-index")
def api_jobs_file_index() -> Dict[str, Any]:
    return {"ok": True, "file_index": list_file_index()}


@app.get("/api/jobs/{job_id}")
def api_get_job(job_id: str) -> Dict[str, Any]:
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
    return {"ok": True, "job": job}


@app.patch("/api/jobs/{job_id}")
def api_update_job_label(job_id: str, req: LabelRequest) -> Dict[str, Any]:
    job = set_label(job_id, req.label.strip())
    if job is None:
        raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
    return {"ok": True, "job": job}


@app.post("/api/jobs/{job_id}/cancel")
def api_cancel_job(job_id: str) -> Dict[str, Any]:
    if not set_cancelled(job_id):
        raise HTTPException(status_code=400, detail="Job tidak bisa dibatalkan pada status saat ini.")
    return {"ok": True, "job": get_job(job_id)}


@app.post("/api/jobs/{job_id}/retry")
def api_retry_job(job_id: str) -> Dict[str, Any]:
    if not retry_job(job_id):
        raise HTTPException(status_code=400, detail="Job tidak bisa diulang pada status saat ini.")
    return {"ok": True, "job": get_job(job_id)}


@app.delete("/api/jobs/{job_id}")
def api_delete_job(job_id: str) -> Dict[str, Any]:
    if not delete_job(job_id):
        raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
    return {"ok": True}


@app.post("/api/jobs/cleanup")
def api_cleanup_jobs(req: CleanupJobsRequest) -> Dict[str, Any]:
    try:
        return {"ok": True, "cleanup": cleanup_jobs(req.statuses, req.remove_cache)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def _save_job_payload(job_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        res = save_payload_to_db(job_id, payload)
        update_job(
            job_id,
            status=STATUS_COMPLETED,
            stage=STATUS_COMPLETED,
            progress=100,
            stage_detail="Tersimpan di database",
            review_payload=payload,
            finished_at=time.time(),
        )
        append_event(job_id, STATUS_COMPLETED, STATUS_COMPLETED, "Berkas tersimpan di database")
        emit_event(
            "job.saved",
            job_id,
            {"status": STATUS_COMPLETED, "stage": STATUS_COMPLETED, "progress": 100},
        )
        res["job"] = get_job(job_id)
        return res
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/jobs/{job_id}/save")
def api_save_job(job_id: str, req: SaveRecordRequest) -> Dict[str, Any]:
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
    if job["status"] != STATUS_REVIEW:
        raise HTTPException(status_code=400, detail="Job belum siap disimpan.")

    payload = req.model_dump()
    if not payload.get("drive_url"):
        payload["drive_url"] = job.get("drive_url", "")
    return _save_job_payload(job_id, payload)


@app.post("/api/jobs/{job_id}/save-result")
def api_save_job_result(job_id: str) -> Dict[str, Any]:
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
    if job["status"] != STATUS_REVIEW:
        raise HTTPException(status_code=400, detail="Job belum siap disimpan.")

    result = job.get("result") or {}
    items = result.get("items") or []
    if not items:
        raise HTTPException(status_code=400, detail="Hasil ekstraksi tidak memuat item dokumen.")

    for index, item in enumerate(items, start=1):
        if not str(item.get("tanggal_iso") or "").strip():
            raise HTTPException(status_code=400, detail=f"Item ke-{index} belum memiliki tanggal.")
        if not str(item.get("uraian_informasi") or "").strip():
            raise HTTPException(status_code=400, detail=f"Item ke-{index} belum memiliki uraian informasi.")

    settings = load_settings()
    payload = {
        "no_berkas": str(result.get("no_berkas") or "").strip(),
        "kode_klasifikasi": str(result.get("kode_klasifikasi") or "").strip(),
        "indeks_2": str(result.get("indeks_2") or "").strip(),
        "suggested_indeks_1": str(result.get("suggested_indeks_1") or "").strip(),
        "save_new_index2": bool(result.get("is_new_index2")),
        "tingkat_perkembangan": settings.get("default_development", "Copy"),
        "unit_pengolah": settings.get("default_unit", "Kasubbag TU"),
        "lokasi_simpan": settings.get("default_location", "Ruang Subbag TU"),
        "no_rak": settings.get("default_rack", "1"),
        "no_box": "",
        "no_folder": "",
        "drive_url": job.get("drive_url", ""),
        "row_override": None,
        "items": items,
    }
    return _save_job_payload(job_id, payload)


@app.post("/api/process-url")
def api_process_url(req: ProcessUrlRequest) -> Dict[str, Any]:
    try:
        settings = load_settings()
        pdf_path, file_id, canonical_url = download_pdf_from_drive(
            req.drive_url, force_redownload=req.force_redownload
        )
        ocr_result = extract_pdf_pages(pdf_path)
        extraction = run_extraction_agent(
            ocr_result=ocr_result,
            drive_url=canonical_url,
            settings=settings,
            no_berkas_override=req.no_berkas_override,
        )
        validated = validate_extraction(extraction, ocr_result, settings)
        return {
            "ok": True,
            "file_id": file_id,
            "drive_url": canonical_url,
            "ocr_meta": {
                "total_pages": ocr_result["total_pages"],
                "scan_pages": ocr_result["scan_pages"],
                "low_text_pages": ocr_result["low_text_pages"],
                "ocr_quality_score": ocr_result["ocr_quality_score"],
                "full_text": ocr_result["full_text"],
            },
            "result": validated,
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/save-record")
def api_save_record(req: SaveRecordRequest) -> Dict[str, Any]:
    try:
        return save_payload_to_db("", req.model_dump())
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/reset-xlsx")
def api_reset_xlsx() -> Dict[str, Any]:
    try:
        return {"ok": True, "state": reset_output_data()}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/ai/accounts")
def api_list_ai_accounts() -> Dict[str, Any]:
    try:
        return {"ok": True, "accounts": ai_manager.list_accounts()}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/ai/accounts", status_code=201)
def api_create_ai_account(req: CreateAiAccountRequest) -> Dict[str, Any]:
    try:
        account = ai_manager.create_account(
            req.provider, req.alias, req.api_key, req.base_url, req.priority, req.model
        )
        return {"ok": True, "account": account}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/api/ai/accounts/{account_id}")
def api_update_ai_account(account_id: int, req: UpdateAiAccountRequest) -> Dict[str, Any]:
    try:
        payload = req.model_dump(exclude_none=True)
        account = ai_manager.update_account(account_id, **payload)
        return {"ok": True, "account": account}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/ai/accounts/{account_id}")
def api_delete_ai_account(account_id: int) -> Dict[str, Any]:
    try:
        ai_manager.delete_account(account_id)
        return {"ok": True}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/ai/accounts/{account_id}/test")
def api_test_ai_account(account_id: int, payload: Dict[str, Any] | None = None) -> Dict[str, Any]:
    try:
        model = (payload or {}).get("model") or None
        return {"ok": True, "result": ai_manager.test_account(account_id, model)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/ai/accounts/{account_id}/discover")
def api_discover_ai_account(account_id: int) -> Dict[str, Any]:
    try:
        result = ai_manager.discover_account(account_id, force=True)
        return {"ok": True, "discovery": result}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/ai/accounts/{account_id}/models")
def api_list_ai_models(account_id: int) -> Dict[str, Any]:
    try:
        return {"ok": True, "models": ai_manager.list_models(account_id)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/api/ai/models/{model_id}")
def api_update_ai_model(model_id: int, req: UpdateAiModelRequest) -> Dict[str, Any]:
    try:
        return {"ok": True, "model": ai_manager.set_model_enabled(model_id, req.enabled)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/ai/routing")
def api_get_routing() -> Dict[str, Any]:
    return {"ok": True, "routing": ai_manager.get_routing()}


@app.patch("/api/ai/routing")
def api_update_routing(req: UpdateRoutingRequest) -> Dict[str, Any]:
    try:
        payload = req.model_dump(exclude_none=True)
        routing = ai_manager.update_routing(payload)
        return {"ok": True, "routing": routing}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/ai/status")
def api_ai_status() -> Dict[str, Any]:
    try:
        resolved = ai_resolver.resolve()
        candidates = [
            {
                "account": item["alias"],
                "provider": item["provider"],
                "model": item["model_id"],
                "free_tier": item["free_tier"],
                "source": item["source"],
                "score": round(item["score"], 1),
            }
            for item in resolved["candidates"]
        ]
        return {
            "ok": True,
            "accounts": ai_manager.list_accounts(),
            "routing": resolved["routing"],
            "candidates": candidates,
            "skipped": resolved["skipped"],
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/saved-rows")
def api_saved_rows(page: int = 1, per_page: int = 50) -> Dict[str, Any]:
    try:
        all_rows = _list_dib_rows()
        total = len(all_rows)
        per_page = max(1, min(per_page, 200))
        page = max(1, page)
        total_pages = max(1, (total + per_page - 1) // per_page)
        page = min(page, total_pages)
        start = (page - 1) * per_page
        end = start + per_page
        rows = all_rows[start:end]
        from .xlsx_exporter import FIRST_DATA_ROW
        numbered = [
            {**r, "row_number": FIRST_DATA_ROW + start + idx}
            for idx, r in enumerate(rows)
        ]
        return {
            "ok": True,
            "rows": numbered,
            "total": total,
            "page": page,
            "per_page": per_page,
            "total_pages": total_pages,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/build-tsv")
def api_build_tsv(
    separator: str = "semicolon",
    row_from: Optional[int] = None,
    row_to: Optional[int] = None,
) -> Dict[str, Any]:
    try:
        tsv = build_tsv_from_db(separator, row_from=row_from, row_to=row_to)
        return {
            "ok": True,
            "tsv": tsv,
            "row_count": len(tsv.splitlines()) if tsv else 0,
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/download-xlsx")
def api_download_xlsx() -> FileResponse:
    export_workbook_from_db()
    return FileResponse(
        path=OUTPUT_XLSX_FILE,
        filename="hasil_input_dib.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.get("/api/stream")
async def api_stream(request: Request) -> StreamingResponse:
    header = (request.headers.get("last-event-id") or "").strip()
    last_id = int(header) if header.isdigit() else 0

    async def event_generator():
        nonlocal last_id
        idle = 0
        while True:
            if await request.is_disconnected():
                break
            rows = await asyncio.to_thread(fetch_stream_events, last_id, 50)
            if rows:
                idle = 0
                for row in rows:
                    last_id = row["id"]
                    data = row["payload"]
                    yield f"id: {last_id}\nevent: job\ndata: {data}\n\n"
            else:
                idle += 1
                if idle >= 15:
                    idle = 0
                    yield ": keepalive\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
