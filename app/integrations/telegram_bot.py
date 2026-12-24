"""Secure Telegram bot integration for MaintiDoc.

Supports Telegram Webhook updates with:
- Secret token verification (X-Telegram-Bot-Api-Secret-Token)
- Explicit user allowlist (TELEGRAM_ALLOWED_USER_IDS)
- Per-user rate limiting
- Sanitization against command/shell injection
- Preservation of MaintiDoc citations and human-approval safety boundaries
"""

from __future__ import annotations

import hmac
import re
from typing import Any

from fastapi import HTTPException, status
from pydantic import BaseModel, Field

from app.agent.graph import MaintiDocAgent
from app.core.audit import UserQuotaLimiter, log_audit_event
from app.core.config import Settings, get_settings

_TELEGRAM_RATE_LIMITER = UserQuotaLimiter(max_requests_per_minute=20)
_COMMAND_PREFIX_RE = re.compile(r"^/[a-zA-Z0-9_]+(?:@[A-Za-z0-9_]+)?\s*")


class TelegramUser(BaseModel):
    id: int
    username: str | None = None
    first_name: str | None = None


class TelegramChat(BaseModel):
    id: int
    type: str = "private"


class TelegramPhotoSize(BaseModel):
    file_id: str
    width: int = 0
    height: int = 0


class TelegramMessage(BaseModel):
    message_id: int
    from_user: TelegramUser | None = Field(default=None, alias="from")
    chat: TelegramChat
    text: str | None = None
    caption: str | None = None
    photo: list[TelegramPhotoSize] = Field(default_factory=list)


class TelegramUpdate(BaseModel):
    update_id: int
    message: TelegramMessage | None = None


def parse_allowed_user_ids(raw: str) -> set[int]:
    """Parse comma-separated Telegram numeric user IDs."""
    ids: set[int] = set()
    for part in (raw or "").split(","):
        part = part.strip()
        if part.isdigit():
            ids.add(int(part))
    return ids


def verify_telegram_webhook_secret(
    header_token: str | None,
    settings: Settings | None = None,
) -> None:
    """Verify X-Telegram-Bot-Api-Secret-Token when TELEGRAM_WEBHOOK_SECRET is set."""
    cfg = settings or get_settings()
    expected = (
        cfg.TELEGRAM_WEBHOOK_SECRET.get_secret_value().strip()
        if cfg.TELEGRAM_WEBHOOK_SECRET
        else ""
    )
    if not expected:
        if cfg.ENVIRONMENT == "production":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="TELEGRAM_WEBHOOK_SECRET non configuré en production.",
            )
        return
    if not header_token or not hmac.compare_digest(header_token.strip(), expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Jeton webhook Telegram invalide.",
        )


def format_telegram_reply(agent_output: Any) -> str:
    """Format an AgentOutput into a concise Telegram message preserving citations."""
    status_label = getattr(agent_output, "status", "answered")
    answer = getattr(agent_output, "answer", "") or ""
    reason = getattr(agent_output, "clarification_question", "") or ""
    citations = getattr(agent_output, "citations", []) or []

    if status_label == "refused":
        header = "⛔ *Demande refusée*"
        body = reason or answer
    elif status_label == "needs_clarification":
        header = "❓ *Clarification requise*"
        body = answer or reason
    elif status_label == "abstained":
        header = "ℹ️ *Information absente du manuel*"
        body = answer or reason
    elif status_label == "needs_human_approval":
        header = "🛡️ *Approbation humaine requise sur l'interface web*"
        body = answer or "Un brouillon de ticket a été préparé et attend votre validation."
    else:
        header = "✅ *Réponse MaintiDoc*"
        body = answer

    lines = [header, "", body]
    if citations:
        lines.append("")
        lines.append("📚 *Sources :*")
        for cit in citations[:5]:
            doc_id = getattr(cit, "document_id", "SAN-MAN-001")
            page = getattr(cit, "page", "?")
            el_id = getattr(cit, "element_id", "")
            lines.append(f"- {doc_id} p.{page} ({el_id})")

    text = "\n".join(lines).strip()
    return text[:4000]


def handle_telegram_update(
    update: TelegramUpdate,
    agent: MaintiDocAgent,
    request_id: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Process a validated Telegram update and return reply payload."""
    cfg = settings or get_settings()
    if not update.message:
        return {"status": "ignored", "reason": "no_message"}

    msg = update.message
    if not msg.from_user:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Expéditeur Telegram manquant.")

    tg_uid = msg.from_user.id
    allowed_ids = parse_allowed_user_ids(cfg.TELEGRAM_ALLOWED_USER_IDS)
    if allowed_ids and tg_uid not in allowed_ids:
        log_audit_event(
            event_type="TELEGRAM_ACCESS",
            request_id=request_id,
            user_id=f"tg_{tg_uid}",
            user_groups=[],
            status="denied",
            details={"reason": "not_in_allowlist"},
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Utilisateur Telegram non autorisé.")

    allowed, _remaining = _TELEGRAM_RATE_LIMITER.check_and_consume(f"tg_{tg_uid}")
    if not allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Quota Telegram dépassé.")

    raw_text = (msg.text or msg.caption or "").strip()
    if raw_text.startswith("/start") or raw_text.startswith("/help"):
        return {
            "status": "replied",
            "chat_id": msg.chat.id,
            "text": "MaintiDoc Bot prêt. Posez une question technique sur le manuel SAN-MAN-001.",
        }

    # Strip any bot command prefix safely without executing commands
    clean_question = _COMMAND_PREFIX_RE.sub("", raw_text).strip()
    if not clean_question and msg.photo:
        clean_question = "Analyse cette image technique du système SAN."
    if not clean_question:
        return {
            "status": "replied",
            "chat_id": msg.chat.id,
            "text": "Veuillez envoyer une question technique ou une photo avec légende.",
        }

    output = agent.run(
        question=clean_question[:1000],
        user_id=f"tg_{tg_uid}",
        user_groups=["techniciens_stockage"],
        thread_id=f"tg_chat_{msg.chat.id}_{msg.message_id}",
    )

    reply_text = format_telegram_reply(output)
    log_audit_event(
        event_type="TELEGRAM_QUERY",
        request_id=request_id,
        user_id=f"tg_{tg_uid}",
        user_groups=["techniciens_stockage"],
        status=output.status,
    )
    return {
        "status": "replied",
        "chat_id": msg.chat.id,
        "text": reply_text,
        "agent_status": output.status,
    }
