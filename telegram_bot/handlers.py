"""Telegram command and message handlers for MaintiDoc AI."""

from __future__ import annotations

import logging
from typing import Protocol

from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import ContextTypes

from telegram_bot.access_control import UserRateLimiter, is_authorized
from telegram_bot.api_client import MaintiDocApiError, RagQueryResult
from telegram_bot.message_formatter import format_rag_response, split_message

logger = logging.getLogger("maintidoc.telegram_bot")

UNAUTHORIZED_MESSAGE = "Accès refusé. Votre identifiant Telegram n'est pas autorisé à utiliser MaintiDoc AI."
UNAUTHORIZED_HELP_MESSAGE = (
    "Accès refusé. Votre identifiant Telegram n'est pas autorisé à utiliser MaintiDoc AI.\n\n"
    "Utilisez la commande /id pour afficher votre identifiant numérique Telegram "
    "et transmettez-le à l'administrateur."
)
WELCOME_MESSAGE = (
    "Bonjour ! Je suis MaintiDoc AI, votre assistant intelligent de maintenance industrielle.\n\n"
    "Vous pouvez me poser vos questions techniques sur les documents disponibles.\n\n"
    "Utilisez /help pour consulter les commandes."
)
HELP_MESSAGE = (
    "Commandes disponibles :\n"
    "- Envoyez directement une question technique pour interroger les manuels indexés.\n"
    "- Les réponses incluent les références documentaires vérifiées lorsqu'elles existent.\n"
    "- /id : afficher votre identifiant numérique Telegram.\n"
    "- /status : vérifier la disponibilité du backend MaintiDoc AI.\n"
    "- /reset : réinitialiser votre session utilisateur.\n"
    "- /help : afficher cette aide."
)


class ApiClientProtocol(Protocol):
    async def check_health(self) -> bool: ...
    async def ask(self, question: str, telegram_user_id: int) -> RagQueryResult: ...


class MaintiDocBotHandlers:
    """Encapsulates allowlist-enforced Telegram handlers."""

    def __init__(
        self,
        allowed_user_ids: set[int] | frozenset[int],
        api_client: ApiClientProtocol,
        rate_limiter: UserRateLimiter,
    ) -> None:
        self.allowed_user_ids = allowed_user_ids
        self.api_client = api_client
        self.rate_limiter = rate_limiter
        self._user_sessions: dict[int, int] = {}

    @staticmethod
    def _mask_user_id(user_id: int | None) -> str:
        if user_id is None:
            return "none"
        s = str(user_id)
        return f"***{s[-3:]}" if len(s) > 3 else "***"

    def _check_access(self, update: Update) -> int | None:
        user = update.effective_user
        user_id = user.id if user is not None else None
        if not is_authorized(user_id, self.allowed_user_ids):
            logger.warning(
                "Unauthorized Telegram access attempt blocked (user_id=%s).",
                self._mask_user_id(user_id),
            )
            return None
        return user_id

    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.message is None:
            return
        if self._check_access(update) is None:
            await update.message.reply_text(UNAUTHORIZED_HELP_MESSAGE)
            return
        await update.message.reply_text(WELCOME_MESSAGE)

    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.message is None:
            return
        if self._check_access(update) is None:
            await update.message.reply_text(UNAUTHORIZED_HELP_MESSAGE)
            return
        await update.message.reply_text(HELP_MESSAGE)

    async def id_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Return ONLY the sender's numeric Telegram ID (works even if not yet allowlisted)."""
        if update.message is None:
            return
        user = update.effective_user
        if user is None:
            await update.message.reply_text("Identifiant utilisateur introuvable.")
            return
        await update.message.reply_text(f"Votre identifiant numérique Telegram est : {user.id}")

    async def status_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.message is None:
            return
        if self._check_access(update) is None:
            await update.message.reply_text(UNAUTHORIZED_MESSAGE)
            return
        ok = await self.api_client.check_health()
        await update.message.reply_text("Backend disponible." if ok else "Backend indisponible.")

    async def reset_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.message is None:
            return
        user_id = self._check_access(update)
        if user_id is None:
            await update.message.reply_text(UNAUTHORIZED_MESSAGE)
            return
        self.rate_limiter.reset_user(user_id)
        self._user_sessions[user_id] = self._user_sessions.get(user_id, 0) + 1
        await update.message.reply_text("Votre session utilisateur a été réinitialisée.")

    async def handle_text_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.message is None:
            return
        user_id = self._check_access(update)
        if user_id is None:
            await update.message.reply_text(UNAUTHORIZED_MESSAGE)
            return

        question = (update.message.text or "").strip()
        if not question:
            await update.message.reply_text("Veuillez saisir une question technique non vide.")
            return

        if not self.rate_limiter.allow(user_id):
            await update.message.reply_text(
                "Limite de débit atteinte. Veuillez patienter quelques instants avant de poser une nouvelle question."
            )
            return

        if update.effective_chat is not None and context.bot is not None:
            try:
                await context.bot.send_chat_action(
                    chat_id=update.effective_chat.id,
                    action=ChatAction.TYPING,
                )
            except Exception:
                pass

        pending_msg = await update.message.reply_text("Recherche dans les documents techniques en cours...")

        try:
            result = await self.api_client.ask(question=question, telegram_user_id=user_id)
        except MaintiDocApiError as exc:
            await pending_msg.edit_text(f"Erreur : {exc}")
            return
        except Exception:
            logger.exception(
                "Unexpected error processing Telegram message for user_id=%s.",
                self._mask_user_id(user_id),
            )
            await pending_msg.edit_text("Erreur inattendue lors du traitement de votre question.")
            return

        formatted = format_rag_response(result)
        chunks = split_message(formatted)
        if not chunks:
            await pending_msg.edit_text("Aucune réponse disponible.")
            return

        await pending_msg.edit_text(chunks[0])
        for chunk in chunks[1:]:
            await update.message.reply_text(chunk)
