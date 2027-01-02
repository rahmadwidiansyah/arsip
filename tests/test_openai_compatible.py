from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

# Gunakan database SQLite terisolasi sebelum modul database diimpor.
# ruff: noqa: E402
_TMP_DIR = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TMP_DIR.name) / 'test_ocr_arsip.db'}"

from core.db import SessionLocal, init_db
from core.engine.llm.adapters.openai_compatible import OpenAICompatibleAdapter
from core.engine.llm.exceptions import (
    AiProviderException,
    AiRateLimitException,
    AiTimeoutException,
)
from core import secrets as core_secrets
from core.engine.llm.pool import classifier, discovery, manager, resolver
from core.engine.llm.pool import crypto as pool_crypto
from core.engine.llm.pool.crypto import encrypt
from core.engine.llm.pool.models import AiAccount, AiModel, AiRouting
from core.engine.llm.schemas import LLMRequest


class OpenAICompatibleAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        tmp_root = Path(_TMP_DIR.name)
        cls._secret_key_patch = patch.object(
            core_secrets, "SECRET_KEY_PATH", tmp_root / "secret.key"
        )
        cls._secret_vault_patch = patch.object(
            core_secrets, "SECRET_VAULT_PATH", tmp_root / "secrets.vault"
        )
        cls._pool_key_patch = patch.object(
            pool_crypto, "SECRET_PATH", tmp_root / "legacy_secret.key"
        )
        cls._secret_key_patch.start()
        cls._secret_vault_patch.start()
        cls._pool_key_patch.start()
        init_db()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._pool_key_patch.stop()
        cls._secret_vault_patch.stop()
        cls._secret_key_patch.stop()

    def setUp(self) -> None:
        with SessionLocal.begin() as session:
            session.query(AiModel).delete()
            session.query(AiAccount).delete()
            session.query(AiRouting).delete()

    def test_classifier_does_not_mark_upstream_unavailable_as_auth_error(self) -> None:
        exc_codex = AiProviderException(
            "openai_compatible",
            'HTTP 404: {"error":{"message":"No active credentials for provider: codex"}}',
        )
        exc_unavail = AiProviderException(
            "openai_compatible",
            'HTTP 400: {"error":{"message":"Upstream request failed: Model is unavailable."}}',
        )

        res_codex = classifier.classify(exc_codex)
        res_unavail = classifier.classify(exc_unavail)

        self.assertNotEqual(res_codex["category"], classifier.CAT_AUTH)
        self.assertEqual(res_codex["action"], classifier.ACTION_NEXT_MODEL)
        self.assertNotEqual(res_unavail["category"], classifier.CAT_AUTH)
        self.assertEqual(res_unavail["action"], classifier.ACTION_NEXT_MODEL)

    def test_openai_adapter_drops_image_on_fallback_and_skips_retry_on_404_or_timeout(
        self,
    ) -> None:
        adapter = OpenAICompatibleAdapter(base_url="https://example.invalid/v1")
        calls: list[dict] = []

        def fake_post(url, json=None, headers=None):  # type: ignore[no-untyped-def]
            calls.append(json)
            if len(calls) == 1:
                return httpx.Response(
                    400,
                    json={
                        "error": {"message": "vision / response_format not supported"}
                    },
                )
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": '{"ok": true}'}}]},
            )

        req = LLMRequest(
            system_prompt="sys",
            user_prompt="usr",
            api_key="sk-test",
            model="local-text-only",
            image_b64="ZmFrZQ==",
        )
        with patch("httpx.Client.post", side_effect=fake_post):
            parsed = adapter.parse_json(req)

        self.assertEqual(parsed, {"ok": True})
        self.assertEqual(len(calls), 2)
        # Percobaan fallback harus mengirim user content teks saja (tanpa image_url)
        user_msg = calls[1]["messages"][-1]["content"]
        self.assertIsInstance(user_msg, str)
        self.assertNotIn("response_format", calls[1])

        # Jangan mengulang request saat HTTP 404 atau rate limit / timeout
        calls_404: list[dict] = []

        def fake_post_404(url, json=None, headers=None):  # type: ignore[no-untyped-def]
            calls_404.append(json)
            return httpx.Response(404, json={"error": {"message": "model not found"}})

        with patch("httpx.Client.post", side_effect=fake_post_404):
            with self.assertRaises(AiProviderException):
                adapter.parse_json(req)
        self.assertEqual(len(calls_404), 1)

    def test_base_adapter_converts_read_timeout_to_ai_timeout_exception(self) -> None:
        adapter = OpenAICompatibleAdapter(base_url="https://example.invalid/v1")
        req = LLMRequest(
            system_prompt="sys",
            user_prompt="usr",
            api_key="sk-test",
            model="Coding",
            timeout=5,
        )
        with patch("httpx.Client.post", side_effect=httpx.ReadTimeout("timed out")):
            with self.assertRaises(AiTimeoutException):
                adapter.generate_text(req)

    def test_manual_routing_includes_openai_compatible_even_when_allow_paid_false(
        self,
    ) -> None:
        import time

        now = time.time()
        with SessionLocal.begin() as session:
            acc = AiAccount(
                provider="openai_compatible",
                alias="9router",
                api_key=encrypt("sk-test-key"),
                base_url="https://example.invalid/v1",
                is_active=True,
                is_valid=True,
                priority=1,
                health_status="unknown",
                discovery_status="manual",
                created_at=now,
                updated_at=now,
            )
            session.add(acc)
            session.flush()
            session.add(
                AiModel(
                    account_id=acc.id,
                    model_id="Coding",
                    display_name="Coding",
                    supports_generate=True,
                    category="text_generation",
                    variant="other",
                    release_channel="unknown",
                    free_tier="unknown",
                    is_eligible=True,
                    is_enabled=True,
                    last_seen_at=now,
                )
            )
            session.add(
                AiRouting(
                    id=1,
                    mode="manual",
                    free_policy="free_first",
                    allow_paid_fallback=False,
                    max_candidates=12,
                    max_attempts=12,
                    primary_provider="openai_compatible",
                    primary_model="Coding",
                    fallback_models="[]",
                    updated_at=now,
                )
            )

        with patch(
            "core.engine.llm.pool.resolver.load_settings",
            return_value={
                "gemini_api_key": "",
                "openai_api_key": "",
                "openai_base_url": "",
            },
        ):
            resolved = resolver.resolve()

        self.assertEqual(len(resolved["candidates"]), 1)
        self.assertEqual(resolved["candidates"][0]["provider"], "openai_compatible")
        self.assertEqual(resolved["candidates"][0]["model_id"], "Coding")

    def test_create_openai_compatible_account_allows_empty_api_key_for_local_server(
        self,
    ) -> None:
        acc = manager.create_account(
            provider="openai_compatible",
            alias="Ollama Lokal",
            api_key="",
            base_url="http://localhost:11434/v1",
            model="llama3.2",
        )
        self.assertEqual(acc["provider"], "openai_compatible")
        self.assertEqual(acc["alias"], "Ollama Lokal")

    def test_executor_respects_send_vision_page1_false(self) -> None:
        from core.engine.llm.pool import executor

        captured: list[LLMRequest] = []

        class FakeAdapter:
            def parse_json(self, req: LLMRequest) -> dict:
                captured.append(req)
                return {"ok": True}

        fake_resolved = {
            "method": "auto",
            "skipped": [],
            "routing": {"max_attempts": 1},
            "candidates": [
                {
                    "account_id": 1,
                    "alias": "9router",
                    "provider": "openai_compatible",
                    "api_key": "sk-test",
                    "base_url": "https://example.invalid/v1",
                    "model_id": "Coding",
                    "model_db_id": None,
                    "free_tier": "unknown",
                    "source": "auto",
                    "score": 100.0,
                }
            ],
        }
        with (
            patch("core.engine.llm.pool.executor.resolve", return_value=fake_resolved),
            patch(
                "core.engine.llm.pool.executor.LLMAdapterFactory.make",
                return_value=FakeAdapter(),
            ),
            patch("core.engine.llm.pool.executor.record_success"),
        ):
            out = executor.call_json_with_pool(
                "sys",
                "usr",
                {"send_vision_page1": False, "llm_timeout": 30},
                image_b64="ZmFrZQ==",
            )
        self.assertEqual(out, {"ok": True})
        self.assertIsNone(captured[0].image_b64)

    def test_openai_adapter_extracts_list_content_and_skips_retry_on_429(self) -> None:
        adapter = OpenAICompatibleAdapter(base_url="https://example.invalid/v1")
        text = adapter.extract_response_content(
            {
                "choices": [
                    {"message": {"content": [{"type": "text", "text": '{"a": 1}'}]}}
                ]
            }
        )
        self.assertEqual(text, '{"a": 1}')

        calls = 0

        def fake_post_429(url, json=None, headers=None):  # type: ignore[no-untyped-def]
            nonlocal calls
            calls += 1
            return httpx.Response(429, json={"error": {"message": "rate limited"}})

        req = LLMRequest(
            system_prompt="sys",
            user_prompt="usr",
            api_key="sk-test",
            model="Coding",
        )
        with patch("httpx.Client.post", side_effect=fake_post_429):
            with self.assertRaises(AiRateLimitException):
                adapter.parse_json(req)
        self.assertEqual(calls, 1)

    def test_discovery_and_test_account_recover_invalid_openai_compatible_account(
        self,
    ) -> None:
        acc = manager.create_account(
            provider="openai_compatible",
            alias="9router",
            api_key="sk-test",
            base_url="https://example.invalid/v1",
            model="Coding",
        )
        with SessionLocal.begin() as session:
            row = session.get(AiAccount, acc["id"])
            row.is_valid = False
            row.health_status = "invalid"
            row.last_test_status = "auth_error"
            model_row = session.query(AiModel).filter_by(account_id=acc["id"]).first()
            model_row.is_enabled = False

        def fake_get(self, url, **kwargs):  # type: ignore[no-untyped-def]
            return httpx.Response(
                200, json={"data": [{"id": "Coding"}, {"id": "General"}]}
            )

        with patch("httpx.Client.get", fake_get):
            disc = discovery.discover(acc["id"], force=True)
        self.assertEqual(disc["source"], "live")
        self.assertEqual(disc["discovered"], 2)

        refreshed = manager.get_account(acc["id"])
        self.assertTrue(refreshed["is_valid"])
        self.assertEqual(refreshed["health_status"], "unknown")

        def fake_post(url, json=None, headers=None):  # type: ignore[no-untyped-def]
            return httpx.Response(
                200, json={"choices": [{"message": {"content": "ok"}}]}
            )

        with patch("httpx.Client.post", side_effect=fake_post):
            test_res = manager.test_account(acc["id"], model="Coding")
        self.assertTrue(test_res["ok"])
        models = manager.list_models(acc["id"])
        coding = next(m for m in models if m["model_id"] == "Coding")
        self.assertTrue(coding["is_enabled"])


if __name__ == "__main__":
    unittest.main()
