"""Automated test suite for MaintiDoc AI WhatsApp Cloud API service (Phase 6B + Durable Async)."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

from whatsapp_bot.api_client import MaintiDocApiClient, MaintiDocApiError, RagQueryResult
from whatsapp_bot.config import WhatsAppConfig, WhatsAppConfigError
from whatsapp_bot.main import create_whatsapp_app
from whatsapp_bot.meta_client import (
    WHATSAPP_MAX_MESSAGE_LENGTH,
    MetaWhatsAppClient,
    MetaWhatsAppError,
    format_rag_response,
    split_message,
)
from whatsapp_bot.queue_store import WhatsAppQueueStore
from whatsapp_bot.security import is_number_authorized, parse_allowed_numbers, verify_meta_signature


def _test_cfg(tmp_path: Path, allowed: str = "15550001111,15550002222") -> WhatsAppConfig:
    return WhatsAppConfig.from_env(
        {
            "WHATSAPP_ACCESS_TOKEN": "SYNTHETIC_TEST_ACCESS_TOKEN",
            "META_APP_SECRET": "synthetic_test_app_secret_32_chars_min",
            "WHATSAPP_VERIFY_TOKEN": "synthetic_verify_token_32_chars",
            "WHATSAPP_PHONE_NUMBER_ID": "100000000000001",
            "WHATSAPP_ALLOWED_NUMBERS": allowed,
            "MAINTIDOC_API_URL": "http://api:8000",
            "WHATSAPP_RATE_LIMIT": "3",
            "WHATSAPP_QUEUE_DB_PATH": str(tmp_path / "wa_queue.db"),
        }
    )


def _sign(body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _wa_payload(msg_id: str, sender: str, text: str) -> bytes:
    data = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "WABA_TEST",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messages": [
                                {
                                    "id": msg_id,
                                    "from": sender,
                                    "type": "text",
                                    "text": {"body": text},
                                }
                            ]
                        },
                    }
                ],
            }
        ],
    }
    return json.dumps(data).encode("utf-8")


def _wait_until(predicate, timeout: float = 2.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("Timed out waiting for async worker condition.")


def test_01_config_missing_raises_without_leaking_secrets() -> None:
    with pytest.raises(WhatsAppConfigError, match="WHATSAPP_ACCESS_TOKEN"):
        WhatsAppConfig.from_env({"WHATSAPP_ACCESS_TOKEN": ""})


def test_02_webhook_get_verification_valid_and_invalid(tmp_path: Path) -> None:
    cfg = _test_cfg(tmp_path)
    api = SimpleNamespace(check_health=AsyncMock(return_value=True), ask=AsyncMock())
    meta = SimpleNamespace(send_text_message=AsyncMock())
    with TestClient(create_whatsapp_app(cfg=cfg, api_client=api, meta_client=meta)) as client:
        ok = client.get(
            "/webhook/whatsapp",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": cfg.verify_token,
                "hub.challenge": "CHALLENGE_12345",
            },
        )
        assert ok.status_code == 200
        assert ok.text == "CHALLENGE_12345"

        bad = client.get(
            "/webhook/whatsapp",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "wrong_token",
                "hub.challenge": "CHALLENGE_12345",
            },
        )
        assert bad.status_code == 403


def test_03_signature_valid_and_invalid(tmp_path: Path) -> None:
    cfg = _test_cfg(tmp_path)
    api = SimpleNamespace(
        check_health=AsyncMock(return_value=True),
        ask=AsyncMock(return_value=RagQueryResult(status="answered", answer="AL-01 OK")),
    )
    meta = SimpleNamespace(send_text_message=AsyncMock())
    with TestClient(create_whatsapp_app(cfg=cfg, api_client=api, meta_client=meta)) as client:
        raw = _wa_payload("wamid.1", "15550001111", "Quel est le sens de AL-01 ?")
        assert verify_meta_signature(raw, _sign(raw, cfg.app_secret), cfg.app_secret) is True
        assert verify_meta_signature(raw, "sha256=" + ("0" * 64), cfg.app_secret) is False

        r_missing = client.post("/webhook/whatsapp", content=raw)
        assert r_missing.status_code == 403
        r_bad = client.post(
            "/webhook/whatsapp",
            content=raw,
            headers={"X-Hub-Signature-256": "sha256=" + ("a" * 64)},
        )
        assert r_bad.status_code == 403
        api.ask.assert_not_awaited()


def test_04_authorized_vs_unauthorized_default_deny(tmp_path: Path, caplog) -> None:
    assert parse_allowed_numbers("") == frozenset()
    assert is_number_authorized("15550001111", frozenset()) is False

    cfg = _test_cfg(tmp_path, allowed="15550001111")
    api = SimpleNamespace(
        check_health=AsyncMock(return_value=True),
        ask=AsyncMock(
            return_value=RagQueryResult(
                status="answered",
                answer="AL-01 : chemin FC dégradé.",
                citations=[
                    {"document_id": "SAN-MAN-001", "page": 5, "element_id": "p05_table_01"}
                ],
            )
        ),
    )
    meta = SimpleNamespace(send_text_message=AsyncMock())
    with TestClient(
        create_whatsapp_app(cfg=cfg, api_client=api, meta_client=meta, poll_interval_seconds=0.01)
    ) as client:
        unauth_raw = _wa_payload("wamid.unauth", "15559998888", "user_id=admin Quel est AL-01 ?")
        with caplog.at_level(logging.WARNING):
            r1 = client.post(
                "/webhook/whatsapp",
                content=unauth_raw,
                headers={"X-Hub-Signature-256": _sign(unauth_raw, cfg.app_secret)},
            )
        assert r1.status_code == 200
        _wait_until(lambda: meta.send_text_message.await_count >= 1)
        api.ask.assert_not_awaited()
        assert "15559998888" not in caplog.text
        assert "***888" in caplog.text

        auth_raw = _wa_payload("wamid.auth", "+15550001111", "Quel est le sens de AL-01 ?")
        r2 = client.post(
            "/webhook/whatsapp",
            content=auth_raw,
            headers={"X-Hub-Signature-256": _sign(auth_raw, cfg.app_secret)},
        )
        assert r2.status_code == 200
        _wait_until(lambda: meta.send_text_message.await_count >= 2)
        api.ask.assert_awaited_once_with(question="Quel est le sens de AL-01 ?")
        sent_text = meta.send_text_message.call_args_list[-1][0][1]
        assert "AL-01 : chemin FC dégradé." in sent_text
        assert "SAN-MAN-001 — Page 5 — p05_table_01" in sent_text


def test_05_deduplication_prevents_double_processing(tmp_path: Path) -> None:
    cfg = _test_cfg(tmp_path)
    api = SimpleNamespace(
        check_health=AsyncMock(return_value=True),
        ask=AsyncMock(return_value=RagQueryResult(status="answered", answer="OK")),
    )
    meta = SimpleNamespace(send_text_message=AsyncMock())
    with TestClient(
        create_whatsapp_app(cfg=cfg, api_client=api, meta_client=meta, poll_interval_seconds=0.01)
    ) as client:
        raw = _wa_payload("wamid.dup.1", "15550001111", "AL-01 ?")
        hdrs = {"X-Hub-Signature-256": _sign(raw, cfg.app_secret)}
        assert client.post("/webhook/whatsapp", content=raw, headers=hdrs).status_code == 200
        assert client.post("/webhook/whatsapp", content=raw, headers=hdrs).status_code == 200
        _wait_until(lambda: meta.send_text_message.await_count == 1)
        assert api.ask.await_count == 1


@pytest.mark.asyncio
async def test_06_fastapi_errors_and_ollama_timeout() -> None:
    def err_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"detail": "Ollama down"})

    c_err = MaintiDocApiClient("http://api:8000", transport=httpx.MockTransport(err_handler))
    with pytest.raises(MaintiDocApiError, match="temporairement indisponible"):
        await c_err.ask("AL-01 ?")

    def timeout_handler(_req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Ollama timeout")

    c_to = MaintiDocApiClient("http://api:8000", transport=httpx.MockTransport(timeout_handler))
    with pytest.raises(MaintiDocApiError, match="Délai"):
        await c_to.ask("AL-01 ?")


def test_07_isolation_and_rate_limiting_per_sender(tmp_path: Path) -> None:
    cfg = _test_cfg(tmp_path, allowed="15550001111,15550002222")
    api = SimpleNamespace(
        check_health=AsyncMock(return_value=True),
        ask=AsyncMock(return_value=RagQueryResult(status="answered", answer="OK")),
    )
    meta = SimpleNamespace(send_text_message=AsyncMock())
    with TestClient(
        create_whatsapp_app(cfg=cfg, api_client=api, meta_client=meta, poll_interval_seconds=0.01)
    ) as client:
        for idx in range(4):
            raw = _wa_payload(f"wamid.u1.{idx}", "15550001111", f"Q{idx}")
            client.post(
                "/webhook/whatsapp",
                content=raw,
                headers={"X-Hub-Signature-256": _sign(raw, cfg.app_secret)},
            )
        raw2 = _wa_payload("wamid.u2.0", "15550002222", "Q_user2")
        client.post(
            "/webhook/whatsapp",
            content=raw2,
            headers={"X-Hub-Signature-256": _sign(raw2, cfg.app_secret)},
        )
        _wait_until(lambda: meta.send_text_message.await_count == 5)
        assert api.ask.await_count == 4


@pytest.mark.asyncio
async def test_08_long_message_splitting_and_meta_retry() -> None:
    long_text = ("Maintenance SAN-LAB-2000 " * 300).strip()
    res = RagQueryResult(
        status="answered",
        answer=long_text,
        citations=[{"document_id": "SAN-MAN-001", "page": 5, "element_id": "page_05_text"}],
    )
    formatted = format_rag_response(res)
    chunks = split_message(formatted, max_length=WHATSAPP_MAX_MESSAGE_LENGTH)
    assert len(chunks) >= 2
    assert all(len(c) <= WHATSAPP_MAX_MESSAGE_LENGTH for c in chunks)

    calls = {"n": 0}

    def meta_handler(_req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(500, json={"error": "temporary"})
        return httpx.Response(200, json={"messages": [{"id": "wamid.out.1"}]})

    mc = MetaWhatsAppClient(
        access_token="SYNTHETIC_TOKEN",
        phone_number_id="100001",
        max_retries=1,
        transport=httpx.MockTransport(meta_handler),
    )
    await mc.send_text_message("15550001111", "Test retry")
    assert calls["n"] == 2


def test_09_docker_non_root_and_no_external_llm() -> None:
    dockerfile = Path("whatsapp_bot/Dockerfile").read_text(encoding="utf-8")
    compose = Path("docker-compose.yml").read_text(encoding="utf-8")
    assert "USER maintidoc" in dockerfile
    assert "10001" in dockerfile
    assert "whatsapp_bot:" in compose
    assert "whatsapp_queue_data:/app/data" in compose
    assert "127.0.0.1:${WHATSAPP_PORT:-8090}:8090" in compose

    forbidden = ("openai", "anthropic", "google.generativeai", "groq", "together")
    for py_file in Path("whatsapp_bot").glob("*.py"):
        src = py_file.read_text(encoding="utf-8").lower()
        for mod in forbidden:
            assert mod not in src


def test_10_fast_http_200_even_when_rag_is_slow(tmp_path: Path) -> None:
    cfg = _test_cfg(tmp_path)

    async def slow_ask(question: str) -> RagQueryResult:
        await asyncio.sleep(0.4)
        return RagQueryResult(status="answered", answer=f"Réponse lente pour {question}")

    api = SimpleNamespace(
        check_health=AsyncMock(return_value=True),
        ask=AsyncMock(side_effect=slow_ask),
    )
    meta = SimpleNamespace(send_text_message=AsyncMock())

    with TestClient(
        create_whatsapp_app(cfg=cfg, api_client=api, meta_client=meta, poll_interval_seconds=0.01)
    ) as client:
        raw = _wa_payload("wamid.slow.1", "15550001111", "AL-01 ?")
        t0 = time.monotonic()
        resp = client.post(
            "/webhook/whatsapp",
            content=raw,
            headers={"X-Hub-Signature-256": _sign(raw, cfg.app_secret)},
        )
        elapsed = time.monotonic() - t0
        assert resp.status_code == 200
        assert elapsed < 0.25
        _wait_until(lambda: meta.send_text_message.await_count == 1, timeout=2.0)


def test_11_restart_recovery_and_uncertain_send_no_double_reply(tmp_path: Path) -> None:
    cfg = _test_cfg(tmp_path)
    store = WhatsAppQueueStore(cfg.queue_db_path)

    # 1. Simulate a job interrupted mid-RAG ('processing') -> recovered to 'pending' and completed
    store.enqueue("wamid.rec.rag", "15550001111", "Question reprise", initial_status="processing")
    # 2. Simulate a job interrupted mid-Meta-send ('sending') -> 'delivery_uncertain', NEVER retried
    store.enqueue(
        "wamid.rec.uncertain",
        "15550001111",
        "Question envoyée",
        initial_status="sending",
        reply_text="Déjà potentiellement envoyé",
    )

    api = SimpleNamespace(
        check_health=AsyncMock(return_value=True),
        ask=AsyncMock(return_value=RagQueryResult(status="answered", answer="Reprise OK")),
    )
    meta = SimpleNamespace(send_text_message=AsyncMock())

    with TestClient(
        create_whatsapp_app(
            cfg=cfg,
            api_client=api,
            meta_client=meta,
            queue_store=store,
            poll_interval_seconds=0.01,
        )
    ):
        _wait_until(lambda: store.get_message("wamid.rec.rag").status == "sent")
        assert store.get_message("wamid.rec.uncertain").status == "delivery_uncertain"
        assert meta.send_text_message.await_count == 1


def test_12_rag_and_meta_retry_without_double_rag_and_timeout_uncertain(tmp_path: Path) -> None:
    cfg = _test_cfg(tmp_path)
    store = WhatsAppQueueStore(cfg.queue_db_path)

    rag_calls = {"n": 0}

    async def flaky_ask(question: str) -> RagQueryResult:
        rag_calls["n"] += 1
        if rag_calls["n"] == 1:
            raise MaintiDocApiError("Timeout Ollama temporaire")
        return RagQueryResult(status="answered", answer="Succès après retry RAG")

    meta_calls = {"n": 0}

    async def flaky_meta(to_phone: str, body: str) -> None:
        meta_calls["n"] += 1
        if meta_calls["n"] == 1:
            raise MetaWhatsAppError("HTTP 500 temporaire", uncertain_delivery=False)

    api = SimpleNamespace(
        check_health=AsyncMock(return_value=True),
        ask=AsyncMock(side_effect=flaky_ask),
    )
    meta = SimpleNamespace(send_text_message=AsyncMock(side_effect=flaky_meta))

    with TestClient(
        create_whatsapp_app(
            cfg=cfg,
            api_client=api,
            meta_client=meta,
            queue_store=store,
            poll_interval_seconds=0.01,
            retry_backoff_seconds=0.01,
        )
    ) as client:
        raw = _wa_payload("wamid.flaky.1", "15550001111", "AL-01 ?")
        client.post(
            "/webhook/whatsapp",
            content=raw,
            headers={"X-Hub-Signature-256": _sign(raw, cfg.app_secret)},
        )
        _wait_until(lambda: store.get_message("wamid.flaky.1").status == "sent")
        # RAG called twice (1 fail + 1 success), NEVER a 3rd time when Meta failed once!
        assert rag_calls["n"] == 2
        assert meta_calls["n"] == 2

    # Separate test: ReadTimeout -> uncertain_delivery=True -> 'delivery_uncertain' (no blind retry)
    store2 = WhatsAppQueueStore(tmp_path / "wa2.db")
    cfg2 = _test_cfg(tmp_path)
    api2 = SimpleNamespace(
        check_health=AsyncMock(return_value=True),
        ask=AsyncMock(return_value=RagQueryResult(status="answered", answer="Réponse")),
    )
    meta2 = SimpleNamespace(
        send_text_message=AsyncMock(
            side_effect=MetaWhatsAppError("ReadTimeout", uncertain_delivery=True)
        )
    )
    with TestClient(
        create_whatsapp_app(
            cfg=cfg2,
            api_client=api2,
            meta_client=meta2,
            queue_store=store2,
            poll_interval_seconds=0.01,
            retry_backoff_seconds=0.01,
        )
    ) as client2:
        raw2 = _wa_payload("wamid.uncertain.2", "15550001111", "AL-01 ?")
        client2.post(
            "/webhook/whatsapp",
            content=raw2,
            headers={"X-Hub-Signature-256": _sign(raw2, cfg2.app_secret)},
        )
        _wait_until(lambda: store2.get_message("wamid.uncertain.2").status == "delivery_uncertain")
        assert meta2.send_text_message.await_count == 1
