"""Uji keamanan inti server Fase 7: Argon2, sesi, CSRF, rate-limit."""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("OCR_ARSIP_DISABLE_KEYRING", "1")

from sqlalchemy import select  # noqa: E402

from server import security  # noqa: E402
from server.db import init_server_db, reset_server_state_for_tests, session_scope  # noqa: E402
from server.models import LoginAttempt, User  # noqa: E402
from server.security import AuthError  # noqa: E402


def _temp_server_env(testcase: unittest.TestCase) -> str:
    reset_server_state_for_tests()
    tmp = tempfile.TemporaryDirectory()
    testcase.addCleanup(tmp.cleanup)
    # Didaftarkan setelah tmp.cleanup agar dijalankan lebih dulu (LIFO):
    # engine SQLite harus di-dispose sebelum folder dihapus di Windows.
    testcase.addCleanup(reset_server_state_for_tests)
    url = f"sqlite:///{Path(tmp.name) / 'server.db'}"
    return url


class Argon2Tests(unittest.TestCase):
    def test_hash_dan_verifikasi_password(self) -> None:
        hashed = security.hash_password("kata-sandi-panjang-2026")
        self.assertNotIn("kata-sandi-panjang", hashed)
        self.assertTrue(hashed.startswith("$argon2"))
        self.assertTrue(security.verify_password("kata-sandi-panjang-2026", hashed))
        self.assertFalse(security.verify_password("salah-panjang-1234", hashed))

    def test_password_pendek_ditolak(self) -> None:
        with self.assertRaises(AuthError):
            security.hash_password("pendek")

    def test_hash_argon2_bukan_sha_bare(self) -> None:
        hashed = security.hash_password("s3cret-password-9999")
        self.assertNotEqual(hashed, hashed.encode().hex())


class SessionTests(unittest.TestCase):
    def test_token_disimpan_sebagai_hash_dan_csrf_beda_token(self) -> None:
        url = _temp_server_env(self)
        init_server_db(url)
        with session_scope(url) as session:
            user = User(
                email="a@b.c",
                password_hash=security.hash_password("s3cret-password-9999"),
                role="admin",
                created_at=time.time(),
            )
            session.add(user)
            session.flush()
            token, csrf = security.create_session(session, user, user_agent="ua")
            self.assertNotEqual(token, csrf)

            row = security.load_session(session, token)
            self.assertIsNotNone(row)
            self.assertNotEqual(token, row.token_hash)
            self.assertEqual(security.hash_session_token(token), row.token_hash)
            self.assertEqual(row.user.email, "a@b.c")

            # Token salah tidak mengembalikan sesi.
            self.assertIsNone(security.load_session(session, token + "x"))

            security.revoke_session(session, token)
            self.assertIsNone(security.load_session(session, token))

    def test_sesi_kedaluwarsa_dihapus(self) -> None:
        url = _temp_server_env(self)
        init_server_db(url)
        now = time.time()
        with session_scope(url) as session:
            user = User(
                email="old@b.c",
                password_hash=security.hash_password("s3cret-password-9999"),
                created_at=now,
            )
            session.add(user)
            session.flush()
            token, _csrf = security.create_session(session, user, now=now)
            row = session.scalars(
                select(security.SessionToken).where(
                    security.SessionToken.token_hash
                    == security.hash_session_token(token)
                )
            ).first()
            row.expires_at = now - 1
            session.flush()
            self.assertIsNone(security.load_session(session, token, now=now + 1))


class RateLimitTests(unittest.TestCase):
    def test_lima_gagal_memblokir_login(self) -> None:
        url = _temp_server_env(self)
        init_server_db(url)
        with session_scope(url) as session:
            session.add(
                User(
                    email="lock@b.c",
                    password_hash=security.hash_password("s3cret-password-9999"),
                    created_at=time.time(),
                )
            )

        def attempt() -> str:
            """Kembalikan pesan galat; kosong bila login berhasil."""
            try:
                with session_scope(url) as inner:
                    security.authenticate(
                        inner, "lock@b.c", "salah-total-123", "10.0.0.1"
                    )
                return ""
            except AuthError as exc:
                return str(exc)

        total = security.config.MAX_LOGIN_ATTEMPTS + 1
        results = [attempt() for _ in range(total)]
        # Semua percobaan gagal (sandi salah), tetapi MAX percobaan pertama
        # gagal karena kredensial, bukan karena blokir.
        self.assertTrue(all(results[: security.config.MAX_LOGIN_ATTEMPTS]))
        self.assertNotIn("Terlalu banyak", results[0])
        # Percobaan ke-6 dan seterusnya diblokir sebelum memverifikasi password.
        self.assertIn("Terlalu banyak", results[-1])

        with session_scope(url) as inner:
            blocked = security.login_blocked(inner, "lock@b.c")
        self.assertTrue(blocked)

        # Akun lain tidak ikut terblokir.
        with session_scope(url) as inner:
            self.assertFalse(security.login_blocked(inner, "lain@b.c"))

    def test_attempt_berhasil_tidak_menambah_blokir(self) -> None:
        url = _temp_server_env(self)
        init_server_db(url)
        with session_scope(url) as session:
            user = User(
                email="ok@b.c",
                password_hash=security.hash_password("s3cret-password-9999"),
                created_at=time.time(),
            )
            session.add(user)
            session.flush()
            security.authenticate(session, "ok@b.c", "s3cret-password-9999", "10.0.0.2")
            self.assertFalse(security.login_blocked(session, "ok@b.c"))
            failures = session.scalars(
                select(LoginAttempt).where(LoginAttempt.success.is_(False))
            ).all()
            self.assertEqual(failures, [])


if __name__ == "__main__":
    unittest.main()
