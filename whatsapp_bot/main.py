"""FastAPI webhook entrypoint and durable async worker for MaintiDoc WhatsApp Cloud API."""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import json
import logging
from contextlib import asynccontextmanager
from typing import Any, Protocol

from fastapi import FastAPI, HTTPException, Query, Request, Response, status
from fastapi.responses import PlainTextResponse

from whatsapp_bot.api_client import MaintiDocApiClient, MaintiDocApiError, RagQueryResult
from whatsapp_bot.config import WhatsAppConfig
from whatsapp_bot.meta_client import MetaWhatsAppClient, MetaWhatsAppError, format_rag_response
from whatsapp_bot.queue_store import QueuedMessage, WhatsAppQueueStore
from whatsapp_bot.security import (
    UserRateLimiter,
    is_number_authorized,
    mask_phone,
    normalize_phone,
    verify_meta_signature,
)

logger = logging.getLogger("maintidoc.whatsapp_bot")

UNAUTHORIZED_REPLY = (
    "Accès refusé. Votre numéro WhatsApp n'est pas autorisé à utiliser MaintiDoc AI."
)
RATE_LIMIT_REPLY = (
    "Limite de débit atteinte. Veuillez patienter quelques instants avant une nouvelle question."
)
EMPTY_MESSAGE_REPLY = "Veuillez envoyer une question technique sous forme de texte non vide."


class ApiClientProtocol(Protocol):
    async def check_health(self) -> bool: ...
    async def ask(self, question: str) -> RagQueryResult: ...


class MetaClientProtocol(Protocol):
    async def send_text_message(self, to_phone: str, body: str) -> None: ...


def extract_incoming_text_messages(payload: dict[str, Any]) -> list[tuple[str, str, str]]:
    """Extract (message_id, sender_phone, text_body) tuples from Meta webhook payload."""
    extracted: list[tuple[str, str, str]] = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for msg in value.get("messages") or []:
                msg_id = str(msg.get("id") or "").strip()
                sender = str(msg.get("from") or "").strip()
                msg_type = str(msg.get("type") or "")
                body = ""
                if msg_type == "text":
                    body = str((msg.get("text") or {}).get("body") or "").strip()
                if msg_id and sender:
                    extracted.append((msg_id, sender, body))
    return extracted


async def process_single_job(
    job: QueuedMessage,
    queue: WhatsAppQueueStore,
    api: ApiClientProtocol,
    meta: MetaClientProtocol,
    max_attempts: int = 3,
    retry_backoff_seconds: float = 0.5,
) -> None:
    """Process one queued WhatsApp job safely with crash/uncertain-delivery guards."""
    reply_text = job.reply_text

    if job.status == "processing":
        try:
            result = await api.ask(question=job.question)
            reply_text = format_rag_response(result)
        except MaintiDocApiError as exc:
            final = queue.mark_retry_or_failed(
                job.msg_id,
                retry_status="pending",
                attempts=job.attempts,
                max_attempts=max_attempts,
                error=str(exc),
                backoff_seconds=retry_backoff_seconds,
            )
            if final == "failed":
                with contextlib.suppress(Exception):
                    await meta.send_text_message(job.sender, f"Erreur : {exc}")
            return
        except Exception as exc:
            logger.exception(
                "Erreur inattendue lors du traitement RAG WhatsApp (%s).",
                mask_phone(job.sender),
            )
            final = queue.mark_retry_or_failed(
                job.msg_id,
                retry_status="pending",
                attempts=job.attempts,
                max_attempts=max_attempts,
                error=str(exc),
                backoff_seconds=retry_backoff_seconds,
            )
            if final == "failed":
                with contextlib.suppress(Exception):
                    await meta.send_text_message(
                        job.sender,
                        "Erreur inattendue lors du traitement de votre question.",
                    )
            return

        queue.mark_rag_done_and_sending(job.msg_id, reply_text)

    if not reply_text:
        queue.mark_delivery_uncertain(job.msg_id, "missing_reply_text")
        return

    try:
        await meta.send_text_message(job.sender, reply_text)
        queue.mark_sent(job.msg_id)
    except MetaWhatsAppError as exc:
        if exc.uncertain_delivery:
            logger.warning(
                "Envoi Meta au résultat incertain pour %s (%s) : aucun retry aveugle.",
                job.msg_id,
                mask_phone(job.sender),
            )
            queue.mark_delivery_uncertain(job.msg_id, str(exc))
        else:
            queue.mark_retry_or_failed(
                job.msg_id,
                retry_status="rag_done",
                attempts=job.attempts,
                max_attempts=max_attempts,
                error=str(exc),
                backoff_seconds=retry_backoff_seconds,
            )
    except Exception as exc:
        logger.warning(
            "Erreur d'envoi Meta incertaine pour %s (%s).",
            job.msg_id,
            mask_phone(job.sender),
        )
        queue.mark_delivery_uncertain(job.msg_id, str(exc))


def create_whatsapp_app(
    cfg: WhatsAppConfig | None = None,
    api_client: ApiClientProtocol | None = None,
    meta_client: MetaClientProtocol | None = None,
    queue_store: WhatsAppQueueStore | None = None,
    poll_interval_seconds: float = 0.05,
    retry_backoff_seconds: float = 0.5,
) -> FastAPI:
    """Create the FastAPI webhook application with durable SQLite queue & background worker."""
    runtime_cfg = cfg or WhatsAppConfig.from_env()
    api = api_client or MaintiDocApiClient(
        base_url=runtime_cfg.maintidoc_api_url,
        timeout_seconds=runtime_cfg.request_timeout_seconds,
        bearer_token=runtime_cfg.api_bearer_token,
        username=runtime_cfg.api_username,
        password=runtime_cfg.api_password,
    )
    meta = meta_client or MetaWhatsAppClient(
        access_token=runtime_cfg.access_token,
        phone_number_id=runtime_cfg.phone_number_id,
        api_version=runtime_cfg.api_version,
    )
    queue = queue_store or WhatsAppQueueStore(runtime_cfg.queue_db_path)
    rate_limiter = UserRateLimiter(
        max_requests=runtime_cfg.rate_limit_per_minute,
        window_seconds=60.0,
    )

    if not runtime_cfg.allowed_numbers:
        logger.warning(
            "WHATSAPP_ALLOWED_NUMBERS est vide : toutes les requêtes entrantes seront refusées."
        )

    wake_event = asyncio.Event()

    async def _worker_loop(stop_event: asyncio.Event) -> None:
        rec_proc, rec_send = queue.recover_on_startup()
        if rec_proc or rec_send:
            logger.info(
                "Reprise file WhatsApp : %d RAG remis en file, %d envoi(s) incertains isolés.",
                rec_proc,
                rec_send,
            )
        while not stop_event.is_set():
            job = queue.claim_next_job()
            if job is None:
                wake_event.clear()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(wake_event.wait(), timeout=poll_interval_seconds)
                continue
            await process_single_job(
                job=job,
                queue=queue,
                api=api,
                meta=meta,
                max_attempts=runtime_cfg.max_attempts,
                retry_backoff_seconds=retry_backoff_seconds,
            )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        stop_event = asyncio.Event()
        task = asyncio.create_task(_worker_loop(stop_event))
        try:
            yield
        finally:
            stop_event.set()
            wake_event.set()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(task, timeout=5.0)

    app = FastAPI(title="MaintiDoc WhatsApp Webhook", version="0.2.0", lifespan=lifespan)

    @app.get("/health")
    async def health() -> dict[str, object]:
        backend_ok = await api.check_health()
        return {"status": "ok", "service": "maintidoc-whatsapp-bot", "backend_ok": backend_ok}

    @app.get("/webhook/whatsapp")
    async def verify_webhook(
        hub_mode: str | None = Query(default=None, alias="hub.mode"),
        hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
        hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
    ) -> Response:
        if (
            hub_mode == "subscribe"
            and hub_verify_token is not None
            and hub_challenge is not None
            and hmac.compare_digest(hub_verify_token, runtime_cfg.verify_token)
        ):
            return PlainTextResponse(content=hub_challenge, status_code=status.HTTP_200_OK)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vérification webhook Meta refusée.",
        )

    @app.post("/webhook/whatsapp")
    async def receive_webhook(request: Request) -> dict[str, str]:
        raw_body = await request.body()
        sig_header = request.headers.get("X-Hub-Signature-256")
        if not verify_meta_signature(raw_body, sig_header, runtime_cfg.app_secret):
            logger.warning("Signature X-Hub-Signature-256 invalide rejetée.")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Signature webhook invalide.",
            )

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Payload JSON invalide.",
            ) from exc

        enqueued_any = False
        for msg_id, raw_sender, question in extract_incoming_text_messages(payload):
            sender = normalize_phone(raw_sender)
            if not is_number_authorized(sender, runtime_cfg.allowed_numbers):
                logger.warning("Accès WhatsApp refusé pour %s.", mask_phone(sender))
                if queue.enqueue(
                    msg_id,
                    sender,
                    "",
                    initial_status="rag_done",
                    reply_text=UNAUTHORIZED_REPLY,
                ):
                    enqueued_any = True
                continue

            if not question:
                if queue.enqueue(
                    msg_id,
                    sender,
                    "",
                    initial_status="rag_done",
                    reply_text=EMPTY_MESSAGE_REPLY,
                ):
                    enqueued_any = True
                continue

            if not rate_limiter.allow(sender):
                if queue.enqueue(
                    msg_id,
                    sender,
                    "",
                    initial_status="rag_done",
                    reply_text=RATE_LIMIT_REPLY,
                ):
                    enqueued_any = True
                continue

            if queue.enqueue(msg_id, sender, question, initial_status="pending"):
                enqueued_any = True

        if enqueued_any:
            wake_event.set()

        return {"status": "ok"}

    return app


def run() -> None:
    import uvicorn

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    app = create_whatsapp_app()
    uvicorn.run(app, host="0.0.0.0", port=8090)


if __name__ == "__main__":
    run()
