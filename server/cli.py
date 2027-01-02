"""Perintah server: admin pertama dan pembuatan kunci sesi."""

from __future__ import annotations

import argparse
import sys
import time
from typing import Optional

from sqlalchemy import select

from . import config, security
from .db import init_server_db, session_scope
from .models import User


def _resolve_role(value: str) -> str:
    from .policies import normalize_role

    return normalize_role(value)


def create_admin(
    email: str,
    password: str,
    name: str = "",
    role: str = "admin",
    division_id: Optional[int] = None,
) -> dict:
    """Buat admin pertama. Hanya lewat perintah server, bukan halaman web."""
    clean_email = str(email or "").strip().lower()
    if not clean_email:
        raise ValueError("Email wajib diisi.")
    role = _resolve_role(role)
    if role != "admin":
        raise ValueError("Perintah ini hanya untuk admin pertama (role=admin).")
    password_hash = security.hash_password(password)
    init_server_db()
    with session_scope() as session:
        existing = session.scalars(
            select(User).where(User.email == clean_email)
        ).first()
        if existing is not None:
            raise ValueError(f"Pengguna dengan email {clean_email} sudah ada.")
        user = User(
            email=clean_email,
            name=str(name or "").strip(),
            password_hash=password_hash,
            role=role,
            division_id=division_id,
            is_active=True,
            created_at=time.time(),
        )
        session.add(user)
        session.flush()
        return {"id": int(user.id), "email": clean_email, "role": role}


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m server.cli",
        description="Perintah administrasi server OCR Arsip.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create-admin", help="Buat admin pertama.")
    create.add_argument("--email", required=True)
    create.add_argument("--password", required=True)
    create.add_argument("--name", default="")
    create.add_argument("--division-id", type=int, default=None)

    sub.add_parser(
        "create-secret-key", help="Cetak kunci sesi baru (OCR_ARSIP_SERVER_SECRET_KEY)."
    )

    work = sub.add_parser("process-jobs", help="Ekstraksi job Sekre berstatus queued.")
    work.add_argument(
        "--limit", type=int, default=1, help="Jumlah job per pemanggilan."
    )

    check = sub.add_parser(
        "check-config", help="Periksa konfigurasi wajib tanpa menjalankan server."
    )
    check.add_argument(
        "--skip-database", action="store_true", help="Lewati koneksi database."
    )

    args = parser.parse_args(argv)

    if args.command == "create-secret-key":
        print(config.generate_secret_key())
        return 0
    if args.command == "check-config":
        config.secret_key()
        if not args.skip_database:
            config.database_url()
        print("Konfigurasi OK.")
        return 0
    if args.command == "process-jobs":
        from .db import init_server_db as _init
        from .sekre_worker import process_pending_jobs

        _init()
        with session_scope() as session:
            stats = process_pending_jobs(session, limit=args.limit)
        print(f"Job diekstraksi: {stats['extracted']}, gagal: {stats['failed']}")
        return 0
    if args.command == "create-admin":
        user = create_admin(
            args.email,
            args.password,
            name=args.name,
            division_id=args.division_id,
        )
        print(f"Admin dibuat: id={user['id']} email={user['email']}")
        return 0
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"GAGAL: {exc}", file=sys.stderr)
        raise SystemExit(1)
