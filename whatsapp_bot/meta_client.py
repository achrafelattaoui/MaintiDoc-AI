"""Meta WhatsApp Cloud API client, response formatter, and message splitter."""

from __future__ import annotations

import asyncio
import logging

import httpx

from whatsapp_bot.api_client import RagQueryResult
from whatsapp_bot.security import mask_phone

logger = logging.getLogger("maintidoc.whatsapp_bot")

WHATSAPP_MAX_MESSAGE_LENGTH = 4096


def format_rag_response(result: RagQueryResult) -> str:
    """Format MaintiDoc RAG answer and verified citations for WhatsApp text messages."""
    parts: list[str] = []
    if result.status == "abstained":
        parts.append(f"Refus de sécurité :\n{result.answer}")
    elif result.status == "needs_clarification" and result.clarification_question:
        parts.append(f"{result.answer}\n\nPrécision demandée : {result.clarification_question}")
    else:
        parts.append(result.answer)

    if result.citations:
        cit_lines = ["", "Sources :"]
        for c in result.citations:
            doc = str(c.get("document_id") or "Document")
            page = c.get("page")
            elem = str(c.get("element_id") or "")
            page_str = f"Page {page}" if page is not None else "Page -"
            suffix = f" — {elem}" if elem else ""
            cit_lines.append(f"• {doc} — {page_str}{suffix}")
        parts.append("\n".join(cit_lines))

    return "\n".join(parts).strip()


def split_message(text: str, max_length: int = WHATSAPP_MAX_MESSAGE_LENGTH) -> list[str]:
    """Split long responses into WhatsApp-safe chunks without breaking lines/words."""
    cleaned = (text or "").strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_length:
        return [cleaned]

    chunks: list[str] = []
    remaining = cleaned
    while len(remaining) > max_length:
        split_at = remaining.rfind("\n", 0, max_length)
        if split_at <= 0:
            split_at = remaining.rfind(" ", 0, max_length)
        if split_at <= 0:
            split_at = max_length
        chunks.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip()
    if remaining:
        chunks.append(remaining)
    return chunks


class MetaWhatsAppError(RuntimeError):
    """Raised when Meta Cloud API rejects or fails message delivery."""

    def __init__(self, message: str, uncertain_delivery: bool = False) -> None:
        super().__init__(message)
        self.uncertain_delivery = uncertain_delivery


class MetaWhatsAppClient:
    """Async client for sending text replies via Meta WhatsApp Cloud API."""

    def __init__(
        self,
        access_token: str,
        phone_number_id: str,
        api_version: str = "v21.0",
        max_retries: int = 2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.access_token = access_token
        self.phone_number_id = phone_number_id
        self.api_version = api_version
        self.max_retries = max_retries
        self._transport = transport

    @property
    def messages_url(self) -> str:
        return f"https://graph.facebook.com/{self.api_version}/{self.phone_number_id}/messages"

    async def send_text_message(self, to_phone: str, body: str) -> None:
        """Send one or more split text chunks to a WhatsApp user with bounded retries."""
        chunks = split_message(body, max_length=WHATSAPP_MAX_MESSAGE_LENGTH)
        if not chunks:
            return

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=15.0, transport=self._transport) as client:
            for chunk in chunks:
                payload = {
                    "messaging_product": "whatsapp",
                    "recipient_type": "individual",
                    "to": to_phone,
                    "type": "text",
                    "text": {"preview_url": False, "body": chunk},
                }
                last_exc: Exception | None = None
                uncertain = False
                for attempt in range(self.max_retries + 1):
                    try:
                        resp = await client.post(self.messages_url, json=payload, headers=headers)
                        if resp.status_code < 300:
                            last_exc = None
                            uncertain = False
                            break
                        if resp.status_code >= 500 or resp.status_code == 429:
                            last_exc = MetaWhatsAppError(
                                f"Meta Cloud API temporaire (HTTP {resp.status_code})."
                            )
                        else:
                            raise MetaWhatsAppError(
                                f"Meta Cloud API erreur (HTTP {resp.status_code})."
                            )
                    except (httpx.ReadTimeout, httpx.WriteTimeout) as exc:
                        # Request may have reached Meta before response timeout -> uncertain
                        last_exc = exc
                        uncertain = True
                        break
                    except httpx.HTTPError as exc:
                        last_exc = exc

                    if attempt < self.max_retries:
                        await asyncio.sleep(0.3 * (attempt + 1))

                if last_exc is not None:
                    logger.error(
                        "Échec d'envoi WhatsApp vers %s (uncertain=%s).",
                        mask_phone(to_phone),
                        uncertain,
                    )
                    raise MetaWhatsAppError(
                        str(last_exc), uncertain_delivery=uncertain
                    ) from last_exc
