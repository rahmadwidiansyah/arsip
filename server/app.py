"""Aplikasi FastAPI server OCR Arsip (Fase 7: fondasi + login + validasi PDF).

Batasan keamanan yang dipasang di sini:

- tidak ada CORS ``*`` (aplikasi satu origin; HTMX memakai origin sama);
- cookie sesi ``HttpOnly``, ``SameSite=Lax``, dan ``Secure`` saat produksi;
- semua form POST wajib token CSRF (dicek di handler, bukan hanya template);
- halaman yang butuh login dialihkan ke ``/login``.
"""

from __future__ import annotations

import logging
import time
from typing import Optional

from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from . import config, deps, policies, security, uploads
from . import sekre_models as sekre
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
        return templates.TemplateResponse(
            request, name, payload, status_code=status_code
        )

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

    # ---- Antrean Sekre (Fase 8) -------------------------------------------

    def _visible_jobs(db: Session, session_row: SessionToken):
        user = session_row.user
        if policies.is_admin(user):
            return sekre.list_jobs(db)
        return sekre.list_jobs(db, division_id=user.division_id)

    @app.get("/sekre", response_class=HTMLResponse)
    def sekre_list(request: Request) -> Response:
        db = db_session()
        try:
            session_row = deps.current_session(db, request)
            if session_row is None:
                return RedirectResponse("/login", status_code=303)
            jobs = _visible_jobs(db, session_row)
            names = {d.id: d.name for d in db.query(Division).all()}
            return _render(
                request,
                "sekre_list.html",
                session_row=session_row,
                jobs=jobs,
                division_names=names,
                is_admin=policies.is_admin(session_row.user),
                can_upload=policies.can_upload(session_row.user),
                max_upload_mb=config.MAX_UPLOAD_BYTES // (1024 * 1024),
                max_pages=config.MAX_PDF_PAGES,
            )
        finally:
            db.close()

    @app.post("/sekre/jobs", response_class=HTMLResponse)
    async def sekre_upload(
        request: Request,
        file: UploadFile,
        csrf_token: str = Form(""),
        division_id: str = Form(""),
    ) -> Response:
        db = db_session()
        try:
            session_row = deps.current_session(db, request)
            if session_row is None:
                return RedirectResponse("/login", status_code=303)
            user = session_row.user
            if not security.csrf_valid(session_row.csrf_token, csrf_token):
                return _render(
                    request,
                    "sekre_list.html",
                    status_code=400,
                    session_row=session_row,
                    jobs=_visible_jobs(db, session_row),
                    division_names={d.id: d.name for d in db.query(Division).all()},
                    is_admin=policies.is_admin(user),
                    can_upload=policies.can_upload(user),
                    max_upload_mb=config.MAX_UPLOAD_BYTES // (1024 * 1024),
                    max_pages=config.MAX_PDF_PAGES,
                    error="Token CSRF tidak valid. Muat ulang halaman lalu coba lagi.",
                )
            try:
                policies.require_upload(user)
            except policies.PermissionError403 as exc:
                return _render(
                    request,
                    "sekre_list.html",
                    status_code=403,
                    session_row=session_row,
                    jobs=_visible_jobs(db, session_row),
                    division_names={d.id: d.name for d in db.query(Division).all()},
                    is_admin=policies.is_admin(user),
                    can_upload=policies.can_upload(user),
                    max_upload_mb=config.MAX_UPLOAD_BYTES // (1024 * 1024),
                    max_pages=config.MAX_PDF_PAGES,
                    error=str(exc),
                )

            # Divisi: admin boleh memilih; pengguna lain terikat divisinya.
            if policies.is_admin(user) and division_id.strip().isdigit():
                target_division = int(division_id)
            else:
                target_division = int(user.division_id or 0)
            if target_division <= 0:
                return _render(
                    request,
                    "sekre_list.html",
                    status_code=400,
                    session_row=session_row,
                    jobs=_visible_jobs(db, session_row),
                    division_names={d.id: d.name for d in db.query(Division).all()},
                    is_admin=policies.is_admin(user),
                    can_upload=policies.can_upload(user),
                    max_upload_mb=config.MAX_UPLOAD_BYTES // (1024 * 1024),
                    max_pages=config.MAX_PDF_PAGES,
                    error="Divisi pengguna belum diatur; minta admin mengaturnya.",
                )

            data = await file.read()
            try:
                info = uploads.validate_pdf(data)
            except uploads.UploadError as exc:
                return _render(
                    request,
                    "sekre_list.html",
                    status_code=400,
                    session_row=session_row,
                    jobs=_visible_jobs(db, session_row),
                    division_names={d.id: d.name for d in db.query(Division).all()},
                    is_admin=policies.is_admin(user),
                    can_upload=policies.can_upload(user),
                    max_upload_mb=config.MAX_UPLOAD_BYTES // (1024 * 1024),
                    max_pages=config.MAX_PDF_PAGES,
                    error=str(exc),
                )

            import secrets as _secrets
            from .storage import server_documents_dir, store_upload

            stored_name = f"{int(time.time())}-{_secrets.token_hex(4)}-{uploads.safe_filename(file.filename or 'dokumen.pdf')}"
            path = store_upload(server_documents_dir(), stored_name, data)

            sekre.create_job(
                db,
                division_id=target_division,
                uploaded_by=int(user.id),
                original_name=file.filename or "dokumen.pdf",
                stored_name=path.name,
                size_bytes=info.bytes_size,
                page_count=info.pages,
            )
            db.commit()
            return RedirectResponse("/sekre", status_code=303)
        finally:
            db.close()

    @app.get("/sekre/jobs/{job_id}", response_class=HTMLResponse)
    def sekre_detail(request: Request, job_id: int) -> Response:
        db = db_session()
        try:
            session_row = deps.current_session(db, request)
            if session_row is None:
                return RedirectResponse("/login", status_code=303)
            job = sekre.get_job(db, job_id)
            if job is None or not policies.can_view_division(
                session_row.user, job.division_id
            ):
                from fastapi import HTTPException

                raise HTTPException(status_code=404)
            division = db.get(Division, job.division_id)
            return _render(
                request,
                "sekre_detail.html",
                session_row=session_row,
                job=job,
                bundle=sekre.bundle_of(job),
                division_name=division.name if division else "—",
                can_upload=policies.can_upload(session_row.user),
            )
        finally:
            db.close()

    @app.post("/sekre/jobs/{job_id}/review", response_class=HTMLResponse)
    async def sekre_review(
        request: Request,
        job_id: int,
        action: str = Form("save"),
        csrf_token: str = Form(""),
    ) -> Response:
        db = db_session()
        try:
            session_row = deps.current_session(db, request)
            if session_row is None:
                return RedirectResponse("/login", status_code=303)
            job = sekre.get_job(db, job_id)
            if job is None or not policies.can_view_division(
                session_row.user, job.division_id
            ):
                from fastapi import HTTPException

                raise HTTPException(status_code=404)
            try:
                policies.require_upload(session_row.user)
            except policies.PermissionError403 as exc:
                return _render(
                    request,
                    "sekre_detail.html",
                    status_code=403,
                    session_row=session_row,
                    job=job,
                    bundle=sekre.bundle_of(job),
                    division_name="—",
                    can_upload=False,
                    error=str(exc),
                )
            if not security.csrf_valid(session_row.csrf_token, csrf_token):
                return _render(
                    request,
                    "sekre_detail.html",
                    status_code=400,
                    session_row=session_row,
                    job=job,
                    bundle=sekre.bundle_of(job),
                    division_name="—",
                    can_upload=True,
                    error="Token CSRF tidak valid. Muat ulang halaman lalu coba lagi.",
                )

            form = dict(await request.form())
            form.pop("csrf_token", None)
            form.pop("action", None)
            sekre.apply_review(db, job, form)
            db.commit()

            if action == "sync":
                from . import sheets_sync

                try:
                    sheets_sync.write_bundle(
                        sekre.bundle_of(job),
                        request_id=f"server-sekre-job-{job.id}",
                    )
                    sekre.mark_synced(db, job)
                except (sheets_sync.ServerSheetsError, Exception) as exc:  # noqa: BLE001
                    sekre.mark_synced(db, job, error=str(exc)[:300])
                db.commit()
            return RedirectResponse(f"/sekre/jobs/{job.id}", status_code=303)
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
