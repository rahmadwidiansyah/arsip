"""Aplikasi FastAPI server OCR Arsip (Fase 7: fondasi + login + validasi PDF).

Batasan keamanan yang dipasang di sini:

- tidak ada CORS ``*`` (aplikasi satu origin; HTMX memakai origin sama);
- cookie sesi ``HttpOnly``, ``SameSite=Lax``, dan ``Secure`` saat produksi;
- semua form POST wajib token CSRF (dicek di handler, bukan hanya template);
- halaman yang butuh login dialihkan ke ``/login``.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from . import config, deps, policies, security, uploads
from .db import get_session_factory, init_server_db
from .models import Division, SessionToken

logger = logging.getLogger("ocr-arsip.server")


def create_app(*, init_db: bool = True) -> FastAPI:
    app = FastAPI(
        title="OCR Arsip — Server",
        docs_url=None,  # tidak membuka /docs di produksi
        redoc_url=None,
        openapi_url=None,
    )

    templates = Jinja2Templates(directory=str(config.templates_dir()))
    app.mount("/static", StaticFiles(directory=str(config.static_dir())), name="static")

    if init_db:
        init_server_db()

    def db_session() -> Session:
        return get_session_factory()()

    def _render(
        request: Request,
        name: str,
        *,
        status_code: int = 200,
        session_row: Optional[SessionToken] = None,
        **context,
    ) -> HTMLResponse:
        payload = {
            "csrf_token": session_row.csrf_token if session_row else "",
            "current_user": session_row.user if session_row else None,
            "error": "",
            "message": "",
        }
        payload.update(context)
        return templates.TemplateResponse(request, name, payload, status_code=status_code)

    def _home_context(db: Session, session_row: SessionToken) -> dict:
        user = session_row.user
        return {
            "divisions": db.query(Division).order_by(Division.name).all(),
            "is_admin": policies.is_admin(user),
            "can_upload": policies.can_upload(user),
            "max_upload_mb": config.MAX_UPLOAD_BYTES // (1024 * 1024),
            "max_pages": config.MAX_PDF_PAGES,
        }

    def _home(
        request: Request,
        db: Session,
        session_row: SessionToken,
        *,
        status_code: int = 200,
        error: str = "",
        message: str = "",
    ) -> HTMLResponse:
        return _render(
            request,
            "home.html",
            status_code=status_code,
            session_row=session_row,
            error=error,
            message=message,
            **_home_context(db, session_row),
        )

    @app.get("/healthz")
    def healthz() -> dict:
        return {"ok": True, "service": "ocr-arsip-server"}

    @app.get("/login", response_class=HTMLResponse)
    def login_form(request: Request) -> Response:
        db = db_session()
        try:
            if deps.current_session(db, request) is not None:
                return RedirectResponse("/", status_code=303)
            return _render(request, "login.html")
        finally:
            db.close()

    @app.post("/login", response_class=HTMLResponse)
    def login_submit(
        request: Request,
        email: str = Form(""),
        password: str = Form(""),
    ) -> Response:
        db = db_session()
        try:
            client_ip = request.client.host if request.client else ""
            try:
                user = security.authenticate(db, email, password, client_ip)
            except security.AuthError as exc:
                db.commit()  # simpan catatan percobaan gagal untuk rate-limit
                return _render(request, "login.html", status_code=401, error=str(exc))
            token, _csrf = security.create_session(
                db, user, user_agent=request.headers.get("user-agent", "")
            )
            db.commit()
            response = RedirectResponse("/", status_code=303)
            response.set_cookie(
                config.SESSION_COOKIE_NAME,
                token,
                httponly=True,
                samesite="lax",
                secure=config.cookie_secure(),
                max_age=config.session_ttl_minutes() * 60,
                path="/",
            )
            return response
        finally:
            db.close()

    @app.post("/logout")
    def logout(request: Request, csrf_token: str = Form("")) -> Response:
        db = db_session()
        try:
            session_row = deps.current_session(db, request)
            if session_row is not None and security.csrf_valid(
                session_row.csrf_token, csrf_token
            ):
                security.revoke_session(
                    db, str(request.cookies.get(config.SESSION_COOKIE_NAME) or "")
                )
                db.commit()
            response = RedirectResponse("/login", status_code=303)
            response.delete_cookie(config.SESSION_COOKIE_NAME, path="/")
            return response
        finally:
            db.close()

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request) -> Response:
        db = db_session()
        try:
            session_row = deps.current_session(db, request)
            if session_row is None:
                return RedirectResponse("/login", status_code=303)
            return _home(request, db, session_row)
        finally:
            db.close()

    @app.post("/uploads", response_class=HTMLResponse)
    async def upload_pdf(
        request: Request,
        file: UploadFile,
        csrf_token: str = Form(""),
    ) -> Response:
        """Validasi PDF (ukuran, tipe, halaman) sebelum diproses lebih lanjut."""
        db = db_session()
        try:
            session_row = deps.current_session(db, request)
            if session_row is None:
                return RedirectResponse("/login", status_code=303)
            if not security.csrf_valid(session_row.csrf_token, csrf_token):
                return _home(
                    request,
                    db,
                    session_row,
                    status_code=400,
                    error="Token CSRF tidak valid. Muat ulang halaman lalu coba lagi.",
                )
            try:
                policies.require_upload(session_row.user)
            except policies.PermissionError403 as exc:
                return _home(request, db, session_row, status_code=403, error=str(exc))

            data = await file.read()
            try:
                info = uploads.validate_pdf(data)
            except uploads.UploadError as exc:
                return _home(request, db, session_row, status_code=400, error=str(exc))

            # Penyimpanan/antrean nyata menyusul pada Fase 8; di sini hanya
            # membuktikan validasi berjalan dan memberi umpan balik.
            return _home(
                request,
                db,
                session_row,
                message=(
                    f"PDF valid: {uploads.safe_filename(file.filename or 'dokumen.pdf')} "
                    f"({info.pages} halaman, {info.bytes_size // 1024} KB). "
                    "Pemrosesan antrean server menyusul pada fase berikutnya."
                ),
            )
        finally:
            db.close()

    return app


app: Optional[FastAPI] = None


def get_app() -> FastAPI:
    """Instance aplikasi untuk ``uvicorn server.app:app``."""
    global app
    if app is None:
        app = create_app()
    return app


__all__ = ["create_app", "get_app"]
