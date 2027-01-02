"""Test fondasi Fase 1: settings, secrets, migrasi, DB, orphan job, bootstrap."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, event, func, inspect, select
from sqlalchemy.orm import sessionmaker

import core.engine.config as src_config
import core.engine.jobs as jobs_module
import core.engine.notifications as notifications_module
import core.engine.llm.pool.crypto as legacy_crypto
from core.bootstrap import bootstrap_application
from core.db import Base, PERMANENT_TABLES, TEMPORARY_TABLES
from core.migrations import migrate_legacy_secrets
from core.references import MasterReferenceStatus, check_master_reference
from core.secrets import (
    SECRET_LEGACY_GEMINI,
    SECRET_LEGACY_OPENAI,
    SECRET_TELEGRAM_TOKEN,
    SecretStore,
    account_secret_name,
)
from core.settings import (
    DEFAULT_SETTINGS,
    load_public_settings,
    load_runtime_settings,
    save_settings,
)
from core.engine.jobs import (
    Job,
    JobEvent,
    AiIndex2Entry,
    DibRow,
    ReviewCorrection,
    cleanup_jobs,
    delete_job,
    recover_orphaned_running_jobs,
    set_review,
    update_job,
)
from core.engine.llm.pool.models import AiAccount, AiModel, AiRouting
from core.engine.notifications import TelegramSetting


def make_temp_session_factory(testcase: unittest.TestCase):
    tmp = tempfile.TemporaryDirectory()
    testcase.addCleanup(tmp.cleanup)
    root = Path(tmp.name)
    engine = create_engine(
        f"sqlite:///{root / 'test.db'}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _pragmas(dbapi_conn, _record):  # type: ignore[no-untyped-def]
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    testcase.addCleanup(engine.dispose)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    return factory, root


def make_temp_store(root: Path) -> SecretStore:
    return SecretStore(
        keyring_enabled=False,
        key_path=root / "secret.key",
        vault_path=root / "secrets.vault",
    )


class SettingsSourceTests(unittest.TestCase):
    def test_settings_json_is_single_source_and_env_does_not_override(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        settings_path = root / "settings.json"
        settings_path.write_text(
            json.dumps(
                {
                    "llm_provider": "openai_compatible",
                    "gemini_model": "model-pilihan-ui",
                    "confidence_threshold": 0.72,
                    "sekre_uraian_disposisi_nomor": "nomor_agenda",
                    "sekre_no_berkas_terakhir": "045",
                }
            ),
            encoding="utf-8",
        )
        store = make_temp_store(root)
        env = {
            "LLM_PROVIDER": "gemini",
            "GEMINI_MODEL": "model-dari-env",
            "CONFIDENCE_THRESHOLD": "0.1",
            "SEKRE_URAIAN_DISPOSISI_NOMOR": "nomor_surat",
            "OCR_ARSIP_DISABLE_KEYRING": "1",
        }
        with patch.dict(os.environ, env, clear=False):
            public = load_public_settings(path=settings_path)
            runtime = load_runtime_settings(path=settings_path, store=store)
            src_loaded = src_config.load_settings(path=settings_path, store=store)

        for data in (public, runtime, src_loaded):
            self.assertEqual(data["llm_provider"], "openai_compatible")
            self.assertEqual(data["gemini_model"], "model-pilihan-ui")
            self.assertAlmostEqual(data["confidence_threshold"], 0.72)
            self.assertEqual(data["sekre_uraian_disposisi_nomor"], "nomor_agenda")
            self.assertEqual(data["sekre_no_berkas_terakhir"], "045")
        self.assertEqual(runtime["gemini_api_key"], "")
        self.assertEqual(runtime["openai_api_key"], "")

    def test_defaults_and_coercion_for_sekre_and_numeric_fields(self) -> None:
        self.assertEqual(
            DEFAULT_SETTINGS["sekre_uraian_disposisi_nomor"], "nomor_surat"
        )
        self.assertEqual(DEFAULT_SETTINGS["sekre_no_berkas_terakhir"], "")
        self.assertEqual(DEFAULT_SETTINGS["theme"], "light")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "settings.json"
        path.write_text(
            json.dumps(
                {
                    "sekre_uraian_disposisi_nomor": "tidak-dikenal",
                    "confidence_threshold": 9,
                    "llm_timeout": 0,
                    "send_vision_page1": "false",
                    "desktop_notification": 0,
                    "theme": "tidak-valid",
                }
            ),
            encoding="utf-8",
        )
        loaded = load_public_settings(path=path)
        self.assertEqual(loaded["sekre_uraian_disposisi_nomor"], "nomor_surat")
        self.assertEqual(loaded["confidence_threshold"], 1.0)
        self.assertEqual(loaded["llm_timeout"], 1)
        self.assertFalse(loaded["send_vision_page1"])
        self.assertFalse(loaded["desktop_notification"])
        self.assertEqual(loaded["theme"], "light")

        path.write_text(
            json.dumps(
                {"sekre_uraian_disposisi_nomor": "nomor_agenda", "theme": "DARK"}
            ),
            encoding="utf-8",
        )
        reloaded = load_public_settings(path=path)
        self.assertEqual(reloaded["sekre_uraian_disposisi_nomor"], "nomor_agenda")
        self.assertEqual(reloaded["theme"], "dark")

    def test_api_keys_stored_in_secret_store_not_settings_json(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        settings_path = root / "settings.json"
        store = make_temp_store(root)

        saved = save_settings(
            {
                "gemini_api_key": "AIza-rahasia-gemini",
                "openai_api_key": "sk-rahasia-openai",
                "llm_provider": "gemini",
                "sekre_uraian_disposisi_nomor": "nomor_agenda",
                "default_rack": "4",
            },
            path=settings_path,
            store=store,
        )

        raw_text = settings_path.read_text(encoding="utf-8")
        raw = json.loads(raw_text)
        self.assertNotIn("gemini_api_key", raw)
        self.assertNotIn("openai_api_key", raw)
        self.assertNotIn("AIza-rahasia-gemini", raw_text)
        self.assertNotIn("sk-rahasia-openai", raw_text)
        self.assertEqual(raw["default_rack"], "4")
        self.assertEqual(raw["sekre_uraian_disposisi_nomor"], "nomor_agenda")
        self.assertEqual(set(raw), set(DEFAULT_SETTINGS))

        self.assertNotIn("gemini_api_key", saved)
        self.assertEqual(saved["llm_provider"], "gemini")
        self.assertEqual(store.get(SECRET_LEGACY_GEMINI), "AIza-rahasia-gemini")
        self.assertEqual(store.get(SECRET_LEGACY_OPENAI), "sk-rahasia-openai")

        vault_text = store.vault_path.read_text(encoding="utf-8", errors="ignore")
        self.assertNotIn("AIza-rahasia-gemini", vault_text)
        self.assertNotIn("sk-rahasia-openai", vault_text)

        runtime = load_runtime_settings(path=settings_path, store=store)
        self.assertEqual(runtime["gemini_api_key"], "AIza-rahasia-gemini")
        public = load_public_settings(path=settings_path)
        self.assertNotIn("gemini_api_key", public)

        saved2 = src_config.save_settings(
            {"openai_api_key": "sk-rahasia-baru"}, path=settings_path, store=store
        )
        self.assertEqual(saved2["openai_api_key"], "sk-rahasia-baru")
        self.assertEqual(saved2["gemini_api_key"], "AIza-rahasia-gemini")

    def test_src_config_exposes_new_settings_defaults(self) -> None:
        self.assertIn("sekre_uraian_disposisi_nomor", src_config.DEFAULT_SETTINGS)
        self.assertIn("sekre_no_berkas_terakhir", src_config.DEFAULT_SETTINGS)


class SecretStoreTests(unittest.TestCase):
    def test_fernet_fallback_roundtrip_and_delete(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        store = make_temp_store(root)

        self.assertEqual(store.backend_status()["backend"], "fernet")
        self.assertEqual(store.set("ai_account:1", "sk-rahasia-123"), "fernet")
        self.assertTrue(store.key_path.exists())
        self.assertTrue(store.vault_path.exists())
        self.assertEqual(store.get("ai_account:1"), "sk-rahasia-123")
        self.assertNotIn(
            "sk-rahasia-123",
            store.vault_path.read_text(encoding="utf-8", errors="ignore"),
        )
        self.assertEqual(store.set("ai_account:1", "sk-baru"), "fernet")
        self.assertEqual(store.get("ai_account:1"), "sk-baru")
        store.delete("ai_account:1")
        self.assertEqual(store.get("ai_account:1"), "")
        store.set("ai_account:2", "")
        self.assertEqual(store.get("ai_account:2"), "")

    def test_keyring_is_preferred_when_available(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        fake_keyring: dict[tuple[str, str], str] = {}

        def fake_set(service, name, value):
            fake_keyring[(service, name)] = value

        def fake_get(service, name):
            return fake_keyring.get((service, name))

        def fake_delete(service, name):
            fake_keyring.pop((service, name), None)

        with (
            patch.dict(os.environ, {"OCR_ARSIP_DISABLE_KEYRING": "0"}, clear=False),
            patch("keyring.set_password", fake_set),
            patch("keyring.get_password", fake_get),
            patch("keyring.delete_password", fake_delete),
        ):
            store = SecretStore(
                keyring_enabled=True,
                key_path=root / "secret.key",
                vault_path=root / "secrets.vault",
            )
            self.assertEqual(store.backend_status()["backend"], "keyring")
            self.assertEqual(store.set("ai_account:7", "sk-keyring"), "keyring")
            self.assertEqual(fake_keyring[("ocr-arsip", "ai_account:7")], "sk-keyring")
            self.assertFalse(store.vault_path.exists())
            self.assertEqual(store.get("ai_account:7"), "sk-keyring")
            store.delete("ai_account:7")
            self.assertEqual(store.get("ai_account:7"), "")
            self.assertNotIn(("ocr-arsip", "ai_account:7"), fake_keyring)

    def test_keyring_failure_falls_back_to_fernet_vault(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        with (
            patch.dict(os.environ, {"OCR_ARSIP_DISABLE_KEYRING": "0"}, clear=False),
            patch(
                "keyring.set_password",
                side_effect=RuntimeError("backend tidak tersedia"),
            ),
            patch(
                "keyring.get_password",
                side_effect=RuntimeError("backend tidak tersedia"),
            ),
        ):
            store = SecretStore(
                keyring_enabled=True,
                key_path=root / "secret.key",
                vault_path=root / "secrets.vault",
            )
            self.assertEqual(store.backend_status()["backend"], "fernet")
            self.assertEqual(store.set("token", "nilai-rahasia"), "fernet")
            self.assertTrue(store.vault_path.exists())
            self.assertEqual(store.get("token"), "nilai-rahasia")

    def test_corrupt_vault_is_treated_as_empty(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        store = make_temp_store(root)
        store.vault_path.write_bytes(b"bukan-vault-valid")
        with self.assertLogs("ocr-arsip.secrets", level="WARNING"):
            self.assertEqual(store.get("apa-saja"), "")


class LegacyMigrationTests(unittest.TestCase):
    def _seed_legacy_data(self, session_factory, root: Path):
        legacy_key_path = root / "legacy.key"
        with patch.object(legacy_crypto, "SECRET_PATH", legacy_key_path):
            account_cipher = legacy_crypto.encrypt("sk-legacy-account")
            telegram_cipher = legacy_crypto.encrypt("123456789:ABCDEFGHIJKLMNOP")
            now = time.time()
            with session_factory.begin() as session:
                account = AiAccount(
                    provider="openai_compatible",
                    alias="Akun Lama",
                    api_key=account_cipher,
                    base_url="https://example.invalid/v1",
                    is_active=True,
                    is_valid=True,
                    priority=1,
                    created_at=now,
                    updated_at=now,
                )
                session.add(account)
                session.flush()
                account_id = account.id
                session.add(
                    AiModel(
                        account_id=account_id,
                        model_id="Coding",
                        display_name="Coding",
                        last_seen_at=now,
                    )
                )
                session.add(
                    TelegramSetting(
                        id=1,
                        enabled=False,
                        bot_token=telegram_cipher,
                        chat_id="-100123",
                        notify_finished=True,
                        notify_failed=True,
                        updated_at=now,
                    )
                )
                session.add(
                    Job(
                        id="job-lama",
                        name="Dokumen Lama",
                        drive_url="https://drive.example/file",
                        status="completed",
                        stage="completed",
                        progress=100,
                        created_at=now,
                        updated_at=now,
                    )
                )
                session.add(
                    DibRow(
                        job_id="job-lama",
                        row_index=0,
                        no_berkas="001",
                        uraian="Data lama",
                        tanggal="2026-01-01",
                        created_at=now,
                    )
                )
                session.add(
                    AiIndex2Entry(
                        job_id="job-lama",
                        index1="Kepegawaian",
                        index2="Surat Tugas",
                        jra_code="A.1",
                        keywords="tugas",
                        created_at=now,
                    )
                )
        return account_id, legacy_key_path

    def test_migration_moves_secrets_and_preserves_all_data(self) -> None:
        session_factory, root = make_temp_session_factory(self)
        settings_path = root / "settings.json"
        env_path = root / ".env"
        settings_path.write_text(
            json.dumps(
                {
                    "llm_provider": "gemini",
                    "gemini_api_key": "AIza-dari-settings",
                    "openai_api_key": "",
                    "default_rack": "7",
                    "sekre_uraian_disposisi_nomor": "nomor_agenda",
                }
            ),
            encoding="utf-8",
        )
        env_path.write_text(
            "# komentar\n"
            "APP_PORT=8000\n"
            "GEMINI_API_KEY=AIza-dari-env\n"
            "OPENAI_API_KEY=sk-dari-env\n"
            "LLM_PROVIDER=gemini\n",
            encoding="utf-8",
        )
        account_id, legacy_key_path = self._seed_legacy_data(session_factory, root)
        store = make_temp_store(root)

        with patch.object(legacy_crypto, "SECRET_PATH", legacy_key_path):
            counts = migrate_legacy_secrets(
                store=store,
                settings_path=settings_path,
                env_path=env_path,
                session_factory=session_factory,
            )

        self.assertEqual(counts["settings_keys"], 1)
        self.assertEqual(counts["env_keys"], 1)
        self.assertEqual(counts["ai_accounts"], 1)
        self.assertEqual(counts["telegram_tokens"], 1)
        self.assertEqual(counts["unreadable_secrets"], 0)
        self.assertEqual(counts["total"], 4)

        self.assertEqual(store.get(SECRET_LEGACY_GEMINI), "AIza-dari-settings")
        self.assertEqual(store.get(SECRET_LEGACY_OPENAI), "sk-dari-env")
        self.assertEqual(
            store.get(account_secret_name(account_id)), "sk-legacy-account"
        )
        self.assertEqual(store.get(SECRET_TELEGRAM_TOKEN), "123456789:ABCDEFGHIJKLMNOP")

        settings_after = json.loads(settings_path.read_text(encoding="utf-8"))
        self.assertNotIn("gemini_api_key", settings_after)
        self.assertNotIn("openai_api_key", settings_after)
        self.assertEqual(settings_after["default_rack"], "7")
        self.assertEqual(settings_after["sekre_uraian_disposisi_nomor"], "nomor_agenda")

        env_after = env_path.read_text(encoding="utf-8")
        self.assertNotIn("GEMINI_API_KEY", env_after)
        self.assertNotIn("OPENAI_API_KEY", env_after)
        self.assertIn("APP_PORT=8000", env_after)
        self.assertIn("LLM_PROVIDER=gemini", env_after)

        with session_factory() as session:
            account = session.get(AiAccount, account_id)
            self.assertIsNotNone(account)
            self.assertEqual(account.alias, "Akun Lama")
            self.assertEqual(account.provider, "openai_compatible")
            self.assertEqual(account.api_key, "")
            self.assertEqual(
                session.scalar(
                    select(func.count(AiModel.id)).where(
                        AiModel.account_id == account_id
                    )
                ),
                1,
            )
            telegram = session.get(TelegramSetting, 1)
            self.assertIsNotNone(telegram)
            self.assertEqual(telegram.bot_token, "")
            self.assertEqual(telegram.chat_id, "-100123")
            self.assertEqual(session.scalar(select(func.count(DibRow.id))), 1)
            self.assertEqual(session.scalar(select(func.count(AiIndex2Entry.id))), 1)
            self.assertEqual(session.scalar(select(func.count(Job.id))), 1)

        # Idempoten: menjalankan ulang tidak menghapus/menggandakan apa pun.
        with patch.object(legacy_crypto, "SECRET_PATH", legacy_key_path):
            second = migrate_legacy_secrets(
                store=store,
                settings_path=settings_path,
                env_path=env_path,
                session_factory=session_factory,
            )
        self.assertEqual(second["total"], 0)
        self.assertEqual(second["unreadable_secrets"], 0)
        with session_factory() as session:
            self.assertEqual(session.scalar(select(func.count(AiAccount.id))), 1)
            self.assertEqual(session.scalar(select(func.count(DibRow.id))), 1)
            self.assertEqual(session.scalar(select(func.count(AiIndex2Entry.id))), 1)
            self.assertEqual(session.scalar(select(func.count(Job.id))), 1)

    def test_unreadable_legacy_secret_does_not_delete_account(self) -> None:
        session_factory, root = make_temp_session_factory(self)
        legacy_key_path = root / "legacy.key"
        with patch.object(legacy_crypto, "SECRET_PATH", legacy_key_path):
            now = time.time()
            with session_factory.begin() as session:
                account = AiAccount(
                    provider="gemini",
                    alias="Rusak",
                    api_key="gAAAA-bukan-cipher-valid",
                    is_active=True,
                    is_valid=True,
                    priority=1,
                    created_at=now,
                    updated_at=now,
                )
                session.add(account)
                session.flush()
                account_id = account.id
            counts = migrate_legacy_secrets(
                store=make_temp_store(root),
                settings_path=root / "tidak-ada.json",
                env_path=root / "tidak-ada.env",
                session_factory=session_factory,
            )
        self.assertGreaterEqual(counts["unreadable_secrets"], 1)
        with session_factory() as session:
            account = session.get(AiAccount, account_id)
            self.assertIsNotNone(account)
            self.assertEqual(account.api_key, "gAAAA-bukan-cipher-valid")


class OrphanJobAndPermanentDataTests(unittest.TestCase):
    def test_permanent_and_temporary_tables_are_separated(self) -> None:
        self.assertTrue(set(PERMANENT_TABLES).isdisjoint(TEMPORARY_TABLES))
        for table in (
            "dib_rows",
            "ai_index2_entries",
            "ai_accounts",
            "ai_models",
            "ai_routing",
            "telegram_settings",
            "review_corrections",
        ):
            self.assertIn(table, PERMANENT_TABLES)
        for table in ("jobs", "job_events"):
            self.assertIn(table, TEMPORARY_TABLES)

    def test_review_correction_survives_job_deletion(self) -> None:
        session_factory, _root = make_temp_session_factory(self)
        now = time.time()
        with session_factory.begin() as session:
            session.add(
                Job(
                    id="review-1",
                    name="Berkas Direview",
                    drive_url="https://drive.example/review",
                    status="review",
                    stage="review",
                    progress=95,
                    created_at=now,
                    updated_at=now,
                )
            )
        with patch.object(jobs_module, "SessionLocal", session_factory):
            self.assertIsNotNone(
                set_review(
                    "review-1",
                    {"no_berkas": "001", "items": [{"uraian": "hasil AI"}]},
                    {"pages": 2},
                )
            )
            self.assertIsNotNone(
                update_job(
                    "review-1",
                    review_payload={"items": [{"uraian": "koreksi user"}]},
                )
            )
            self.assertTrue(delete_job("review-1"))

        with session_factory() as session:
            self.assertIsNone(session.get(Job, "review-1"))
            correction = session.scalar(
                select(ReviewCorrection).where(ReviewCorrection.job_id == "review-1")
            )
            self.assertIsNotNone(correction)
            self.assertEqual(
                json.loads(correction.ai_result),
                {"no_berkas": "001", "items": [{"uraian": "hasil AI"}]},
            )
            self.assertEqual(
                json.loads(correction.review_payload),
                {"items": [{"uraian": "koreksi user"}]},
            )

    def test_recover_orphaned_running_jobs_requeues_only_running(self) -> None:
        session_factory, _root = make_temp_session_factory(self)
        now = time.time()
        with session_factory.begin() as session:
            session.add(
                Job(
                    id="running-1",
                    name="Berjalan",
                    drive_url="https://drive.example/1",
                    status="running",
                    stage="extracting",
                    progress=42,
                    error="terputus",
                    started_at=now - 10,
                    created_at=now - 20,
                    updated_at=now - 5,
                    finished_at=now,
                )
            )
            session.add(
                Job(
                    id="done-1",
                    name="Selesai",
                    drive_url="https://drive.example/2",
                    status="completed",
                    stage="completed",
                    progress=100,
                    created_at=now - 30,
                    updated_at=now - 20,
                )
            )
            session.add(
                JobEvent(
                    job_id="running-1",
                    stage="extracting",
                    status="running",
                    detail="sedang jalan",
                    created_at=now - 5,
                )
            )

        recovered = recover_orphaned_running_jobs(session_factory=session_factory)
        self.assertEqual(recovered, 1)

        with session_factory() as session:
            running = session.get(Job, "running-1")
            self.assertEqual(running.status, "queued")
            self.assertEqual(running.stage, "queued")
            self.assertEqual(running.progress, 0)
            self.assertIsNone(running.started_at)
            self.assertIsNone(running.finished_at)
            self.assertIsNone(running.error)
            self.assertIn("Dikembalikan ke antrean", running.stage_detail or "")
            events = session.scalars(
                select(JobEvent).where(JobEvent.job_id == "running-1")
            ).all()
            self.assertTrue(any(event.status == "queued" for event in events))
            done = session.get(Job, "done-1")
            self.assertEqual(done.status, "completed")
            self.assertEqual(done.progress, 100)

        self.assertEqual(
            recover_orphaned_running_jobs(session_factory=session_factory), 0
        )

    def test_cleanup_jobs_removes_temp_jobs_but_keeps_permanent_data(self) -> None:
        session_factory, root = make_temp_session_factory(self)
        now = time.time()
        cache_dir = root / "cache"
        cache_dir.mkdir()
        (cache_dir / "file-done.pdf").write_bytes(b"%PDF-1.4")
        (cache_dir / "file-done.name").write_text("Dokumen", encoding="utf-8")
        (cache_dir / "orphan.pdf").write_bytes(b"%PDF-1.4")

        with session_factory.begin() as session:
            session.add(
                Job(
                    id="done-cleanup",
                    name="Selesai dibersihkan",
                    drive_url="https://drive.example/a",
                    file_id="file-done",
                    status="completed",
                    stage="completed",
                    progress=100,
                    created_at=now,
                    updated_at=now,
                )
            )
            session.add(
                Job(
                    id="review-keep",
                    name="Masih review",
                    drive_url="https://drive.example/b",
                    status="review",
                    stage="review",
                    progress=95,
                    created_at=now,
                    updated_at=now,
                )
            )
            session.add(
                DibRow(
                    job_id="done-cleanup",
                    row_index=0,
                    no_berkas="001",
                    uraian="Arsip permanen",
                    tanggal="2026-01-01",
                    created_at=now,
                )
            )
            session.add(
                AiIndex2Entry(
                    job_id="done-cleanup",
                    index1="Umum",
                    index2="Surat Masuk",
                    jra_code="B.1",
                    keywords="surat",
                    created_at=now,
                )
            )
            account = AiAccount(
                provider="gemini",
                alias="Akun",
                api_key="",
                is_active=True,
                is_valid=True,
                priority=1,
                created_at=now,
                updated_at=now,
            )
            session.add(account)
            session.flush()
            session.add(
                AiModel(
                    account_id=account.id,
                    model_id="gemini-2.5-flash",
                    display_name="Gemini Flash",
                    last_seen_at=now,
                )
            )
            session.add(
                AiRouting(
                    id=1,
                    mode="auto",
                    free_policy="free_first",
                    allow_paid_fallback=False,
                    max_candidates=12,
                    max_attempts=12,
                    updated_at=now,
                )
            )
            session.add(
                TelegramSetting(
                    id=1,
                    enabled=False,
                    bot_token="",
                    chat_id="",
                    notify_finished=True,
                    notify_failed=True,
                    updated_at=now,
                )
            )

        with (
            patch.object(jobs_module, "SessionLocal", session_factory),
            patch.object(jobs_module, "CACHE_DIR", cache_dir),
        ):
            result = cleanup_jobs(["completed"], remove_cache=True)

        self.assertEqual(result["deleted_jobs"], 1)
        self.assertIn("file-done.pdf", result["deleted_files"])
        self.assertIn("orphan.pdf", result["deleted_files"])
        self.assertFalse((cache_dir / "file-done.pdf").exists())
        self.assertFalse((cache_dir / "orphan.pdf").exists())

        with session_factory() as session:
            self.assertIsNone(session.get(Job, "done-cleanup"))
            self.assertIsNotNone(session.get(Job, "review-keep"))
            self.assertEqual(session.scalar(select(func.count(DibRow.id))), 1)
            self.assertEqual(session.scalar(select(func.count(AiIndex2Entry.id))), 1)
            self.assertEqual(session.scalar(select(func.count(AiAccount.id))), 1)
            self.assertEqual(session.scalar(select(func.count(AiModel.id))), 1)
            self.assertEqual(session.scalar(select(func.count(AiRouting.id))), 1)
            self.assertEqual(session.scalar(select(func.count(TelegramSetting.id))), 1)

    def test_telegram_token_saved_to_secret_store_not_database(self) -> None:
        session_factory, _root = make_temp_session_factory(self)
        fake_secrets: dict[str, str] = {}
        token = "123456789:ABCDEFGHIJKLMNOP"
        with (
            patch.object(notifications_module, "SessionLocal", session_factory),
            patch.object(
                notifications_module,
                "get_secret",
                side_effect=lambda name: fake_secrets.get(name, ""),
            ),
            patch.object(
                notifications_module,
                "set_secret",
                side_effect=lambda name, value: fake_secrets.__setitem__(name, value),
            ),
        ):
            public = notifications_module.save_settings(
                {
                    "enabled": True,
                    "bot_token": token,
                    "chat_id": "-100123",
                    "notify_finished": True,
                    "notify_failed": True,
                }
            )
            self.assertTrue(public["token_configured"])
            self.assertEqual(public["token_suffix"], token[-4:])
            with session_factory() as session:
                row = session.get(TelegramSetting, 1)
                self.assertEqual(row.bot_token, "")
                self.assertEqual(row.chat_id, "-100123")
            self.assertEqual(fake_secrets[SECRET_TELEGRAM_TOKEN], token)
            reloaded = notifications_module.get_public_settings()
            self.assertTrue(reloaded["token_configured"])


class ReferenceAndBootstrapTests(unittest.TestCase):
    def test_missing_master_returns_guidance_and_existing_master_is_clear(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        missing = check_master_reference(root / "config" / "master_reference.xlsx")
        self.assertFalse(missing.exists)
        self.assertIn("Master referensi belum ditemukan", missing.message)
        self.assertIn("config/master_reference.xlsx", missing.guidance)

        master_path = root / "config" / "master_reference.xlsx"
        master_path.parent.mkdir(parents=True)
        master_path.write_bytes(b"dummy")
        present = check_master_reference(master_path)
        self.assertTrue(present.exists)
        self.assertEqual(present.guidance, "")
        self.assertIn(str(master_path), present.message)

    def test_bootstrap_runs_init_migrate_recover_in_order(self) -> None:
        calls: list[str] = []
        master = MasterReferenceStatus(
            exists=True, path=Path("/tmp/master.xlsx"), message="tersedia", guidance=""
        )

        def fake_init() -> None:
            calls.append("init")

        def fake_migrate() -> dict:
            calls.append("migrate")
            return {"total": 1, "ai_accounts": 1}

        def fake_recover() -> int:
            calls.append("recover")
            return 2

        def fake_master() -> MasterReferenceStatus:
            calls.append("master")
            return master

        result = bootstrap_application(
            init_database=fake_init,
            migrate_secrets=fake_migrate,
            recover_jobs=fake_recover,
            check_master=fake_master,
        )
        self.assertEqual(calls, ["init", "migrate", "recover", "master"])
        self.assertEqual(result.migration["total"], 1)
        self.assertEqual(result.recovered_jobs, 2)
        self.assertIs(result.master, master)

    def test_bootstrap_continues_when_migration_fails(self) -> None:
        calls: list[str] = []
        master = MasterReferenceStatus(
            exists=False,
            path=Path("/tmp/master.xlsx"),
            message="hilang",
            guidance="taruh file",
        )

        def failing_migrate() -> dict:
            calls.append("migrate")
            raise RuntimeError("gagal migrasi")

        def fake_recover() -> int:
            calls.append("recover")
            return 0

        with self.assertLogs("ocr-arsip.bootstrap", level="ERROR"):
            result = bootstrap_application(
                init_database=lambda: calls.append("init"),
                migrate_secrets=failing_migrate,
                recover_jobs=fake_recover,
                check_master=lambda: master,
            )
        self.assertEqual(calls, ["init", "migrate", "recover"])
        self.assertEqual(result.migration, {})
        self.assertFalse(result.master.exists)

    def test_worker_and_entry_point_use_multiprocessing_freeze_support(self) -> None:
        import core.worker as core_worker
        import main as desktop_main

        self.assertTrue(callable(desktop_main.main))
        self.assertIs(
            core_worker.recover_orphaned_running_jobs, recover_orphaned_running_jobs
        )
        repo_root = Path(__file__).resolve().parent.parent
        self.assertIn(
            "freeze_support", (repo_root / "main.py").read_text(encoding="utf-8")
        )
        self.assertIn(
            "freeze_support",
            (repo_root / "core" / "worker.py").read_text(encoding="utf-8"),
        )
        self.assertIn(
            "multiprocessing",
            (repo_root / "core" / "worker.py").read_text(encoding="utf-8"),
        )


class PlatformdirsRuntimeRootTests(unittest.TestCase):
    def test_paths_uses_platformdirs_when_env_or_frozen_and_seeds_defaults(
        self,
    ) -> None:
        import core.paths as core_paths
        from core.paths import BASE_DIR, resolve_runtime_root, seed_bundled_defaults

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runtime_root = Path(tmp.name)

        # Branch frozen: tanpa env var, sys.frozen=1 mengarah ke platformdirs.
        with (
            patch.object(core_paths, "user_data_dir", return_value=str(runtime_root)),
            patch.object(sys, "frozen", True, create=True),
        ):
            self.assertEqual(resolve_runtime_root(), runtime_root)

        # Branch env: OCR_ARSIP_USE_PLATFORMDIRS=1 + seed defaults.
        with (
            patch.dict(os.environ, {"OCR_ARSIP_USE_PLATFORMDIRS": "1"}),
            patch.object(core_paths, "user_data_dir", return_value=str(runtime_root)),
        ):
            self.assertEqual(resolve_runtime_root(), runtime_root)
            (runtime_root / "config").mkdir(parents=True, exist_ok=True)
            existing = runtime_root / "config" / "settings.json"
            existing.write_text('{"llm_provider": "keep"}', encoding="utf-8")
            seed_bundled_defaults(BASE_DIR, runtime_root)

        # Skill di-seed dari bundle repo; file config yang sudah ada tak ditimpa.
        self.assertTrue((runtime_root / "skills" / "arsip_tvri_extractor.md").exists())
        self.assertEqual(
            existing.read_text(encoding="utf-8"), '{"llm_provider": "keep"}'
        )
        # Repo tidak tersentuh.
        self.assertTrue((BASE_DIR / "skills" / "arsip_tvri_extractor.md").exists())

    def test_module_paths_follow_frozen_runtime_root(self) -> None:
        import importlib
        import core.paths as core_paths

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runtime_root = Path(tmp.name)

        try:
            with (
                patch("platformdirs.user_data_dir", return_value=str(runtime_root)),
                patch.object(sys, "frozen", True, create=True),
            ):
                reloaded = importlib.reload(core_paths)

            self.assertEqual(reloaded.RUNTIME_ROOT, runtime_root)
            self.assertEqual(reloaded.DATA_DIR, runtime_root / "data")
            self.assertEqual(
                reloaded.DATABASE_PATH, runtime_root / "data" / "ocr_arsip.db"
            )
            self.assertEqual(
                reloaded.SETTINGS_FILE, runtime_root / "config" / "settings.json"
            )
            self.assertNotIn(reloaded.BASE_DIR, reloaded.DATA_DIR.parents)
            self.assertNotIn(reloaded.BASE_DIR, reloaded.CONFIG_DIR.parents)
        finally:
            importlib.reload(core_paths)

    def test_init_db_on_fresh_database_does_not_recurse(self) -> None:
        import core.db as core_db
        from core.schema import SCHEMA_VERSION, get_schema_version

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        temp_root = Path(tmp.name)
        temp_engine = create_engine(
            f"sqlite:///{temp_root / 'ocr_arsip.db'}", future=True
        )
        self.addCleanup(temp_engine.dispose)

        with (
            patch.object(core_db, "engine", temp_engine),
            patch("platformdirs.user_data_dir", return_value=str(temp_root)),
            self.assertNoLogs("ocr-arsip", level="ERROR"),
        ):
            core_db.init_db()

        self.assertEqual(get_schema_version(temp_engine), SCHEMA_VERSION)
        inspector = inspect(temp_engine)
        tables = set(inspector.get_table_names())
        self.assertIn("sekre_bundles", tables)
        self.assertIn("sekre_items", tables)

    def test_backup_and_restore_work_against_custom_runtime_root(self) -> None:
        import core.paths as core_paths
        from core.backup import create_backup_archive, restore_backup_archive

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runtime_root = Path(tmp.name)

        for sub in ("config", "data", "skills"):
            (runtime_root / sub).mkdir(parents=True, exist_ok=True)
        (runtime_root / "config" / "settings.json").write_text(
            json.dumps({"llm_provider": "openai_compatible"}), encoding="utf-8"
        )
        (runtime_root / "skills" / "arsip_tvri_extractor.md").write_text(
            "# skill", encoding="utf-8"
        )
        db = runtime_root / "data" / "ocr_arsip.db"
        conn = sqlite3.connect(db)
        conn.execute("create table t(id integer primary key, name text)")
        conn.execute("insert into t(name) values ('arsip')")
        conn.commit()
        conn.close()

        with (
            patch.dict(os.environ, {"OCR_ARSIP_USE_PLATFORMDIRS": "1"}),
            patch.object(core_paths, "user_data_dir", return_value=str(runtime_root)),
        ):
            archive = create_backup_archive()
            self.assertTrue(archive.exists())
            with zipfile.ZipFile(archive) as zf:
                names = zf.namelist()
            self.assertTrue(any(n.endswith("config/settings.json") for n in names))
            self.assertTrue(any(n.endswith("data/ocr_arsip.db") for n in names))

            target = Path(tmp.name) / "restore-target"
            result = restore_backup_archive(archive, target_root=target)
            self.assertTrue(result["ok"])

        restored_settings = target / "config" / "settings.json"
        restored_db = target / "data" / "ocr_arsip.db"
        self.assertTrue(restored_settings.exists())
        self.assertTrue(restored_db.exists())
        conn2 = sqlite3.connect(restored_db)
        row = conn2.execute("select name from t").fetchone()
        conn2.close()
        self.assertEqual(row[0], "arsip")


if __name__ == "__main__":
    unittest.main()
