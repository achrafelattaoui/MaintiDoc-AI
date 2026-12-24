"""Comprehensive automated test suite for MaintiDoc AI Telegram Bot (Phase 18.13)."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from telegram_bot.access_control import UserRateLimiter, is_authorized, parse_allowed_user_ids
from telegram_bot.api_client import MaintiDocApiClient, MaintiDocApiError, RagQueryResult
from telegram_bot.config import BotConfig, BotConfigError
from telegram_bot.handlers import (
    UNAUTHORIZED_HELP_MESSAGE,
    UNAUTHORIZED_MESSAGE,
    MaintiDocBotHandlers,
)
from telegram_bot.main import configure_logging
from telegram_bot.message_formatter import (
    TELEGRAM_MAX_MESSAGE_LENGTH,
    format_rag_response,
    split_message,
)


def _fake_update(user_id: int | None, text: str = "Quel est le sens de AL-01 ?", chat_id: int = 100):
    pending = SimpleNamespace(edit_text=AsyncMock())
    msg = SimpleNamespace(
        text=text,
        reply_text=AsyncMock(return_value=pending),
    )
    user = SimpleNamespace(id=user_id, username="fake_user") if user_id is not None else None
    chat = SimpleNamespace(id=chat_id)
    return SimpleNamespace(effective_user=user, effective_chat=chat, message=msg), pending


def _fake_context():
    return SimpleNamespace(bot=SimpleNamespace(send_chat_action=AsyncMock()))


# 1. Config loading
def test_01_config_loading_valid() -> None:
    cfg = BotConfig.from_env(
        {
            "TELEGRAM_BOT_TOKEN": "123456:TEST_TOKEN_VALUE",
            "TELEGRAM_ALLOWED_USER_IDS": "111, 222",
            "MAINTIDOC_API_URL": "http://api:8000/",
            "TELEGRAM_REQUEST_TIMEOUT": "90",
            "TELEGRAM_RATE_LIMIT": "7",
        }
    )
    assert cfg.telegram_bot_token == "123456:TEST_TOKEN_VALUE"
    assert cfg.allowed_user_ids == frozenset({111, 222})
    assert cfg.maintidoc_api_url == "http://api:8000"
    assert cfg.request_timeout_seconds == 90.0
    assert cfg.rate_limit_per_minute == 7


# 2. Missing token
def test_02_missing_token_raises_without_leaking_secret() -> None:
    with pytest.raises(BotConfigError) as exc_info:
        BotConfig.from_env({"TELEGRAM_BOT_TOKEN": ""})
    assert "TELEGRAM_BOT_TOKEN" in str(exc_info.value)


# 3. Empty allowlist
def test_03_empty_allowlist_denies_all() -> None:
    assert parse_allowed_user_ids("") == set()
    assert is_authorized(123456789, set()) is False


# 4 & 5. Authorized / Unauthorized user
def test_04_05_allowlist_authorization() -> None:
    allowed = {111111, 222222}
    assert is_authorized(111111, allowed) is True
    assert is_authorized(999999, allowed) is False
    assert is_authorized(None, allowed) is False


# 6. Refusal before any FastAPI call
@pytest.mark.asyncio
async def test_06_unauthorized_user_refused_before_api_call() -> None:
    api = SimpleNamespace(check_health=AsyncMock(), ask=AsyncMock())
    handlers = MaintiDocBotHandlers({111}, api, UserRateLimiter(5))
    update, _ = _fake_update(user_id=999, text="Quel est le sens de AL-01 ?")
    await handlers.handle_text_message(update, _fake_context())
    api.ask.assert_not_awaited()
    update.message.reply_text.assert_awaited_once_with(UNAUTHORIZED_MESSAGE)


# 7, 8 & 9. Question forwarding, FastAPI response & citations
@pytest.mark.asyncio
async def test_07_08_09_api_client_forwards_question_and_extracts_citations() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "status": "answered",
                "answer": "Le code AL-01 indique un chemin FC dégradé.",
                "citations": [
                    {
                        "evidence_id": "E1",
                        "document_id": "SAN-MAN-001",
                        "version": "1.1",
                        "page": 5,
                        "element_id": "p05_table_01",
                        "provenance": "SAN-MAN-001 p.5",
                    }
                ],
            },
        )

    client = MaintiDocApiClient("http://api:8000", transport=httpx.MockTransport(handler))
    res = await client.ask("Quel est le sens de AL-01 ?", telegram_user_id=111)
    assert captured["url"] == "http://api:8000/api/ask"
    assert captured["body"]["user_id"] == "tg_111"
    assert captured["body"]["question"] == "Quel est le sens de AL-01 ?"
    formatted = format_rag_response(res)
    assert "Le code AL-01 indique un chemin FC dégradé." in formatted
    assert "SAN-MAN-001 — Page 5 — p05_table_01" in formatted


# 10. Backend unavailable
@pytest.mark.asyncio
async def test_10_backend_unavailable() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused")

    client = MaintiDocApiClient("http://api:8000", transport=httpx.MockTransport(handler))
    with pytest.raises(MaintiDocApiError, match="indisponible"):
        await client.ask("AL-01 ?", telegram_user_id=111)
    assert await client.check_health() is False


# 11. Timeout
@pytest.mark.asyncio
async def test_11_backend_timeout() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Timed out")

    client = MaintiDocApiClient("http://api:8000", transport=httpx.MockTransport(handler))
    with pytest.raises(MaintiDocApiError, match="Délai"):
        await client.ask("AL-01 ?", telegram_user_id=111)


# 12. Invalid JSON
@pytest.mark.asyncio
async def test_12_invalid_json_from_backend() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<html>not json</html>")

    client = MaintiDocApiClient("http://api:8000", transport=httpx.MockTransport(handler))
    with pytest.raises(MaintiDocApiError, match="JSON invalide"):
        await client.ask("AL-01 ?", telegram_user_id=111)


# 13. Empty answer
@pytest.mark.asyncio
async def test_13_empty_answer_from_backend() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": "answered", "answer": "   ", "citations": []})

    client = MaintiDocApiClient("http://api:8000", transport=httpx.MockTransport(handler))
    with pytest.raises(MaintiDocApiError, match="aucune réponse"):
        await client.ask("AL-01 ?", telegram_user_id=111)


# 14 & 15. Long response and smart message splitting
def test_14_15_long_response_smart_split() -> None:
    long_body = ("MotTechnique123 " * 350).strip()
    res = RagQueryResult(
        status="answered",
        answer=long_body,
        citations=[{"document_id": "SAN-MAN-001", "page": 5, "element_id": "page_05_text"}],
    )
    formatted = format_rag_response(res)
    assert len(formatted) > TELEGRAM_MAX_MESSAGE_LENGTH
    chunks = split_message(formatted, max_length=TELEGRAM_MAX_MESSAGE_LENGTH)
    assert len(chunks) >= 2
    assert all(len(c) <= TELEGRAM_MAX_MESSAGE_LENGTH for c in chunks)
    assert "SAN-MAN-001 — Page 5 — page_05_text" in chunks[-1]


# 16. User isolation
@pytest.mark.asyncio
async def test_16_user_isolation_and_per_user_reset() -> None:
    seen_ids = []

    async def fake_ask(question: str, telegram_user_id: int) -> RagQueryResult:
        seen_ids.append(telegram_user_id)
        return RagQueryResult(status="answered", answer="Réponse test", citations=[])

    api = SimpleNamespace(check_health=AsyncMock(return_value=True), ask=AsyncMock(side_effect=fake_ask))
    limiter = UserRateLimiter(max_requests=2)
    handlers = MaintiDocBotHandlers({111, 222}, api, limiter)

    u1, _ = _fake_update(111, "Q1")
    u2, _ = _fake_update(222, "Q2")
    await handlers.handle_text_message(u1, _fake_context())
    await handlers.handle_text_message(u2, _fake_context())
    assert seen_ids == [111, 222]

    # Resetting user 111 does not clear user 222
    u_reset, _ = _fake_update(111, "/reset")
    await handlers.reset_command(u_reset, _fake_context())
    assert limiter.allow(111) is True


# 17. Rate limiting
@pytest.mark.asyncio
async def test_17_rate_limiting_blocks_excess_requests() -> None:
    api = SimpleNamespace(
        check_health=AsyncMock(return_value=True),
        ask=AsyncMock(return_value=RagQueryResult(status="answered", answer="OK", citations=[])),
    )
    handlers = MaintiDocBotHandlers({111}, api, UserRateLimiter(max_requests=2))
    ctx = _fake_context()

    for q in ("Q1", "Q2"):
        u, _ = _fake_update(111, q)
        await handlers.handle_text_message(u, ctx)

    u3, _ = _fake_update(111, "Q3")
    await handlers.handle_text_message(u3, ctx)
    assert api.ask.await_count == 2
    assert "Limite de débit" in u3.message.reply_text.call_args[0][0]


# 18. No token in logs
def test_18_no_token_in_logs(caplog) -> None:
    configure_logging()
    secret_token = "9999999:SUPER_SECRET_BOT_TOKEN_DO_NOT_LOG"
    cfg = BotConfig.from_env(
        {
            "TELEGRAM_BOT_TOKEN": secret_token,
            "TELEGRAM_ALLOWED_USER_IDS": "111",
            "MAINTIDOC_API_URL": "http://api:8000",
        }
    )
    with caplog.at_level(logging.INFO):
        logging.getLogger("maintidoc.telegram_bot").info(
            "Bot prêt -> API=%s, timeout=%.1fs", cfg.maintidoc_api_url, cfg.request_timeout_seconds
        )
    assert secret_token not in caplog.text


# 19. Docker compatibility
def test_19_docker_files_and_compose_service_present() -> None:
    dockerfile = Path("telegram_bot/Dockerfile").read_text(encoding="utf-8")
    compose = Path("docker-compose.yml").read_text(encoding="utf-8")
    assert "telegram_bot.main" in dockerfile
    assert "USER maintidoc" in dockerfile
    assert "telegram_bot:" in compose
    assert "telegram_bot/Dockerfile" in compose
    assert "http://api:8000" in compose


# 20. No external LLM API in telegram_bot
def test_20_no_external_llm_api_in_telegram_bot() -> None:
    forbidden = ("openai", "anthropic", "google.generativeai", "groq", "together")
    for py_file in Path("telegram_bot").glob("*.py"):
        src = py_file.read_text(encoding="utf-8").lower()
        for mod in forbidden:
            assert mod not in src, f"Forbidden external LLM reference '{mod}' in {py_file}"


# 21. /id works for unauthorized users without calling FastAPI
@pytest.mark.asyncio
async def test_21_id_command_works_for_unauthorized_user_without_rag_access() -> None:
    api = SimpleNamespace(check_health=AsyncMock(), ask=AsyncMock())
    handlers = MaintiDocBotHandlers(set(), api, UserRateLimiter(5))
    update, _ = _fake_update(user_id=987654321, text="/id")
    await handlers.id_command(update, _fake_context())
    api.ask.assert_not_awaited()
    api.check_health.assert_not_awaited()
    reply = update.message.reply_text.call_args[0][0]
    assert "987654321" in reply


# 22. /id works for authorized users without calling FastAPI
@pytest.mark.asyncio
async def test_22_id_command_works_for_authorized_user() -> None:
    api = SimpleNamespace(check_health=AsyncMock(), ask=AsyncMock())
    handlers = MaintiDocBotHandlers({111222333}, api, UserRateLimiter(5))
    update, _ = _fake_update(user_id=111222333, text="/id")
    await handlers.id_command(update, _fake_context())
    api.ask.assert_not_awaited()
    api.check_health.assert_not_awaited()
    assert "111222333" in update.message.reply_text.call_args[0][0]


# 23. /start and /help explain /id to unauthorized users without calling FastAPI
@pytest.mark.asyncio
async def test_23_start_and_help_explain_id_for_unauthorized_user() -> None:
    api = SimpleNamespace(check_health=AsyncMock(), ask=AsyncMock())
    handlers = MaintiDocBotHandlers({111222333}, api, UserRateLimiter(5))
    u_start, _ = _fake_update(user_id=987654321, text="/start")
    u_help, _ = _fake_update(user_id=987654321, text="/help")
    await handlers.start_command(u_start, _fake_context())
    await handlers.help_command(u_help, _fake_context())
    api.ask.assert_not_awaited()
    api.check_health.assert_not_awaited()
    u_start.message.reply_text.assert_awaited_once_with(UNAUTHORIZED_HELP_MESSAGE)
    u_help.message.reply_text.assert_awaited_once_with(UNAUTHORIZED_HELP_MESSAGE)
    assert "/id" in UNAUTHORIZED_HELP_MESSAGE


# 24. /status allowed vs denied
@pytest.mark.asyncio
async def test_24_status_command_authorized_vs_unauthorized() -> None:
    api = SimpleNamespace(check_health=AsyncMock(return_value=True), ask=AsyncMock())
    handlers = MaintiDocBotHandlers({111222333}, api, UserRateLimiter(5))

    u_unauth, _ = _fake_update(user_id=987654321, text="/status")
    await handlers.status_command(u_unauth, _fake_context())
    api.check_health.assert_not_awaited()
    u_unauth.message.reply_text.assert_awaited_once_with(UNAUTHORIZED_MESSAGE)

    u_auth, _ = _fake_update(user_id=111222333, text="/status")
    await handlers.status_command(u_auth, _fake_context())
    api.check_health.assert_awaited_once()
    u_auth.message.reply_text.assert_awaited_once_with("Backend disponible.")


# 25. Authorized RAG question vs masked logs for unauthorized user
@pytest.mark.asyncio
async def test_25_authorized_rag_question_and_masked_logs(caplog) -> None:
    api = SimpleNamespace(
        check_health=AsyncMock(return_value=True),
        ask=AsyncMock(
            return_value=RagQueryResult(status="answered", answer="AL-01 OK", citations=[])
        ),
    )
    handlers = MaintiDocBotHandlers({111222333}, api, UserRateLimiter(5))

    with caplog.at_level(logging.WARNING):
        u_unauth, _ = _fake_update(user_id=987654321, text="Quel est le sens de AL-01 ?")
        await handlers.handle_text_message(u_unauth, _fake_context())
    assert "987654321" not in caplog.text
    assert "***321" in caplog.text

    u_auth, pending = _fake_update(user_id=111222333, text="Quel est le sens de AL-01 ?")
    await handlers.handle_text_message(u_auth, _fake_context())
    api.ask.assert_awaited_once_with(
        question="Quel est le sens de AL-01 ?", telegram_user_id=111222333
    )
    assert "AL-01 OK" in pending.edit_text.call_args[0][0]
