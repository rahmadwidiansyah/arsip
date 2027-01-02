"""Pengaturan dan pengiriman notifikasi Telegram."""

from __future__ import annotations

import logging
import re
import threading
import time
from typing import Any, Callable, Dict, Optional

import httpx
from sqlalchemy import Boolean, Float, Integer, String, Text, select
from sqlalchemy.orm import Mapped, mapped_column

from core.secrets import SECRET_TELEGRAM_TOKEN, get_secret, set_secret
from core.db import Base, SessionLocal
from .llm.pool.crypto import decrypt

logger = logging.getLogger("ocr-arsip.telegram")

TELEGRAM_API = "https://api.telegram.org"
CHAT_ID_PATTERN = re.compile(r"^(?:-?\d+|@[A-Za-z0-9_]{4,})$")
TOKEN_PATTERN = re.compile(r"^\d+:[A-Za-z0-9_-]{10,}$")
MAX_MESSAGE_LENGTH = 3900
MAX_ITEM_LINES = 10


class TelegramSetting(Base):
    __tablename__ = "telegram_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    bot_token: Mapped[str] = mapped_column(Text, default="", nullable=False)
    chat_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    notify_finished: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notify_failed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_sent_at: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_at: Mapped[float] = mapped_column(Float, nullable=False)


def _get_or_create(session: Any) -> TelegramSetting:
    row = session.scalar(select(TelegramSetting).where(TelegramSetting.id == 1))
    if row is None:
        row = TelegramSetting(
            id=1,
            enabled=False,
            bot_token="",
            chat_id="",
            notify_finished=True,
            notify_failed=True,
            updated_at=time.time(),
        )
        session.add(row)
        session.flush()
    return row


def _stored_token(row: Any = None) -> str:
    token = get_secret(SECRET_TELEGRAM_TOKEN)
    if token:
        return token
    legacy = str(getattr(row, "bot_token", "") or "").strip() if row is not None else ""
    return decrypt(legacy) if legacy else ""


def get_public_settings() -> Dict[str, Any]:
    with SessionLocal.begin() as session:
        row = _get_or_create(session)
        token = _stored_token(row)
        return {
            "enabled": bool(row.enabled),
            "chat_id": row.chat_id or "",
            "notify_finished": bool(row.notify_finished),
            "notify_failed": bool(row.notify_failed),
            "token_configured": bool(token),
            "token_suffix": token[-4:] if len(token) >= 4 else "",
            "last_sent_at": row.last_sent_at,
            "last_error": row.last_error or "",
            "updated_at": row.updated_at,
        }


def save_settings(payload: Dict[str, Any]) -> Dict[str, Any]:
    token_input = str(payload.get("bot_token") or "").strip()
    chat_id = str(payload.get("chat_id") or "").strip()
    enabled = bool(payload.get("enabled"))
    notify_finished = bool(payload.get("notify_finished", True))
    notify_failed = bool(payload.get("notify_failed", True))

    if chat_id and not CHAT_ID_PATTERN.match(chat_id):
        raise ValueError("Chat ID harus angka (boleh negatif) atau @username.")
    if enabled and not chat_id:
        raise ValueError("Chat ID wajib diisi saat notifikasi diaktifkan.")
    if token_input and not TOKEN_PATTERN.match(token_input):
        raise ValueError("Format Bot Token tidak valid (contoh: 123456789:AA...).")

    with SessionLocal.begin() as session:
        row = _get_or_create(session)
        if token_input:
            set_secret(SECRET_TELEGRAM_TOKEN, token_input)
            row.bot_token = ""
        if enabled and not _stored_token(row):
            raise ValueError("Bot Token wajib diisi saat notifikasi diaktifkan.")
        row.enabled = enabled
        row.chat_id = chat_id
        row.notify_finished = notify_finished
        row.notify_failed = notify_failed
        row.last_error = ""
        row.updated_at = time.time()

    return get_public_settings()


def _escape_md(text: str) -> str:
    """Escape karakter khusus Telegram Markdown v1 pada konten dinamis."""
    for ch in ("*", "_", "`", "["):
        text = text.replace(ch, f"\\{ch}")
    return text


def _send_text(token: str, chat_id: str, text: str, timeout: float = 8.0) -> None:
    url = f"{TELEGRAM_API}/bot{token}/sendMessage"
    try:
        response = httpx.post(
            url,
            json={
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "Markdown",
                "disable_web_page_preview": True,
            },
            timeout=timeout,
        )
    except httpx.HTTPError as exc:
        raise RuntimeError(f"Tidak dapat menghubungi Telegram: {exc}") from exc

    if response.status_code >= 400:
        try:
            detail = response.json().get("description") or response.text
        except Exception:
            detail = response.text
        raise RuntimeError(f"Telegram API {response.status_code}: {str(detail)[:300]}")


def _record_result(error: str = "") -> None:
    with SessionLocal.begin() as session:
        row = session.get(TelegramSetting, 1)
        if row is None:
            return
        if error:
            row.last_error = error[:500]
        else:
            row.last_sent_at = time.time()
            row.last_error = ""


def _send_async(token: str, chat_id: str, text: str) -> None:
    def run() -> None:
        try:
            _send_text(token, chat_id, text)
        except Exception as exc:
            logger.warning("Gagal mengirim notifikasi Telegram: %s", exc)
            _record_result(str(exc))
        else:
            _record_result()

    threading.Thread(target=run, daemon=True, name="telegram-notify").start()


def test_connection(payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    overrides = payload or {}
    token = str(overrides.get("bot_token") or "").strip()
    chat_id = str(overrides.get("chat_id") or "").strip()

    if chat_id and not CHAT_ID_PATTERN.match(chat_id):
        raise ValueError("Chat ID harus angka (boleh negatif) atau @username.")
    if token and not TOKEN_PATTERN.match(token):
        raise ValueError("Format Bot Token tidak valid (contoh: 123456789:AA...).")

    if not token or not chat_id:
        with SessionLocal() as session:
            row = session.get(TelegramSetting, 1)
        saved_token = _stored_token(row)
        if not token:
            token = saved_token
        if not chat_id:
            chat_id = (row.chat_id or "") if row else ""

    if not token:
        raise ValueError("Bot Token belum diisi.")
    if not chat_id:
        raise ValueError("Chat ID belum diisi.")

    _send_text(token, chat_id, "*✅ Tes notifikasi OCR Arsip berhasil.*", timeout=10.0)
    _record_result()
    return {"sent": True}


def _format_date(value: Any) -> str:
    text = str(value or "").strip()
    try:
        year, month, day = text.split("-")
        return f"{day}/{month}/{year}"
    except ValueError:
        return text


def _format_finished(
    job: Dict[str, Any], result: Dict[str, Any], ocr_meta: Dict[str, Any]
) -> str:
    raw_name = str(ocr_meta.get("pdf_name") or job.get("name") or "Tanpa nama")
    needs_review = bool(result.get("needs_review"))

    if needs_review:
        header = "*⚠️ Pemrosesan Selesai — Perlu Review*"
        status = "Perlu review manual"
    else:
        header = "*✅ Pemrosesan Selesai*"
        status = "Siap disimpan"

    lines = [header, "", f"`{raw_name}`", ""]

    # --- Ringkasan ---
    lines.append("*📊 Ringkasan*")
    lines.append(f"• Status: {status}")

    no_berkas = str(result.get("no_berkas") or "").strip()
    if no_berkas:
        lines.append(f"• No. Berkas: {_escape_md(no_berkas)}")

    kode = str(result.get("kode_klasifikasi") or "").strip()
    if kode:
        lines.append(f"• Kode Klasifikasi: {_escape_md(kode)}")

    indeks_2 = str(result.get("indeks_2") or "").strip()
    if indeks_2:
        lines.append(f"• Indeks: {_escape_md(indeks_2)}")

    total_pages = ocr_meta.get("total_pages")
    if total_pages is not None:
        scan_pages = ocr_meta.get("scan_pages") or 0
        low_text_pages = ocr_meta.get("low_text_pages") or 0
        lines.append(
            f"• Halaman: {total_pages} total ({scan_pages} scan, {low_text_pages} teks rendah)"
        )

    items = result.get("items") or []
    if items:
        lines.append(f"• Jumlah Dokumen: {len(items)}")

    try:
        score = float(result.get("confidence_score"))
    except (TypeError, ValueError):
        score = None
    if score is not None:
        lines.append(f"• Skor: {int(round(score * 100))}%")

    # --- Rincian Dokumen ---
    if items:
        lines.append("")
        lines.append("*📑 Rincian Dokumen*")
        for index, item in enumerate(items[:MAX_ITEM_LINES], start=1):
            jenis = _escape_md(
                str(
                    item.get("nama_jenis_surat")
                    or item.get("jenis_dokumen")
                    or "Dokumen"
                ).strip()
            )

            start = item.get("page_start")
            end = item.get("page_end") or start
            if start and end and start != end:
                page_text = f"hal. {start}–{end}"
            elif start:
                page_text = f"hal. {start}"
            else:
                page_text = ""

            lines.append(f"{index}. *{jenis}*")
            if page_text:
                lines.append(f"   • Halaman: {page_text}")

            nomor = str(item.get("nomor_dokumen") or "").strip()
            if nomor:
                lines.append(f"   • Nomor: {_escape_md(nomor)}")

            tanggal = _format_date(item.get("tanggal_iso"))
            if tanggal:
                lines.append(f"   • Tanggal: {tanggal}")

        remaining = len(items) - MAX_ITEM_LINES
        if remaining > 0:
            lines.append(f"… dan {remaining} dokumen lainnya")

    # --- Catatan Review ---
    flag_details = result.get("flag_details") or []
    if flag_details:
        lines.append("")
        lines.append("*📝 Catatan Review*")
        for flag in flag_details[:6]:
            message = _escape_md(str(flag.get("message") or "").strip())
            lines.append(f"• {message}")

    return _truncate("\n".join(lines))


def _format_failed(job: Dict[str, Any], message: str) -> str:
    raw_name = str(job.get("name") or "Tanpa nama")
    stage = _escape_md(str(job.get("stage") or "-"))
    job_id = _escape_md(str(job.get("id") or "-"))
    error_text = _escape_md(str(message or "Tanpa keterangan")[:500])
    lines = [
        "*❌ Pemrosesan Gagal*",
        "",
        f"`{raw_name}`",
        "",
        f"• Tahap: {stage}",
        f"• Job ID: {job_id}",
        f"• Error: {error_text}",
    ]
    return _truncate("\n".join(lines))


def _truncate(text: str) -> str:
    if len(text) <= MAX_MESSAGE_LENGTH:
        return text
    return text[:MAX_MESSAGE_LENGTH].rstrip() + "\n…"


def _dispatch(event: str, builder: Callable[[], str]) -> None:
    with SessionLocal() as session:
        row = session.get(TelegramSetting, 1)
        if row is None or not row.enabled:
            return
        if event == "finished" and not row.notify_finished:
            return
        if event == "failed" and not row.notify_failed:
            return
        token = _stored_token(row)
        chat_id = row.chat_id

    if not token or not chat_id:
        return
    _send_async(token, chat_id, builder())


def notify_finished(
    job: Dict[str, Any], result: Dict[str, Any], ocr_meta: Dict[str, Any]
) -> None:
    _dispatch("finished", lambda: _format_finished(job, result, ocr_meta))


def notify_failed(job: Dict[str, Any], message: str) -> None:
    _dispatch("failed", lambda: _format_failed(job, message))
