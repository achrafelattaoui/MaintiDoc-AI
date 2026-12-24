"""Entrypoint for the MaintiDoc AI Telegram Long-Polling service."""

from __future__ import annotations

import logging
import sys

from telegram.ext import Application, CommandHandler, MessageHandler, filters

from telegram_bot.access_control import UserRateLimiter
from telegram_bot.api_client import MaintiDocApiClient
from telegram_bot.config import BotConfig, BotConfigError
from telegram_bot.handlers import MaintiDocBotHandlers


def configure_logging() -> None:
    """Configure structured logging without exposing Telegram tokens or HTTP query strings."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    # Prevent httpx / telegram libraries from logging Bot Token URLs at INFO level
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("telegram").setLevel(logging.WARNING)


def build_application(cfg: BotConfig) -> Application:
    """Wire handlers and API client into a python-telegram-bot Application."""
    api_client = MaintiDocApiClient(
        base_url=cfg.maintidoc_api_url,
        timeout_seconds=cfg.request_timeout_seconds,
        bearer_token=cfg.api_bearer_token,
        username=cfg.api_username,
        password=cfg.api_password,
    )
    rate_limiter = UserRateLimiter(max_requests=cfg.rate_limit_per_minute, window_seconds=60.0)
    handlers = MaintiDocBotHandlers(
        allowed_user_ids=cfg.allowed_user_ids,
        api_client=api_client,
        rate_limiter=rate_limiter,
    )

    app = Application.builder().token(cfg.telegram_bot_token).build()
    app.add_handler(CommandHandler("start", handlers.start_command))
    app.add_handler(CommandHandler("help", handlers.help_command))
    app.add_handler(CommandHandler("id", handlers.id_command))
    app.add_handler(CommandHandler("status", handlers.status_command))
    app.add_handler(CommandHandler("reset", handlers.reset_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handlers.handle_text_message))
    return app


def main() -> int:
    configure_logging()
    logger = logging.getLogger("maintidoc.telegram_bot")
    try:
        cfg = BotConfig.from_env()
    except BotConfigError as exc:
        logger.error("Configuration invalide : %s", exc)
        return 1

    if not cfg.allowed_user_ids:
        logger.warning(
            "TELEGRAM_ALLOWED_USER_IDS est vide : toutes les requêtes seront refusées par défaut."
        )

    logger.info(
        "Démarrage MaintiDoc Telegram Bot (Long Polling) -> API=%s, timeout=%.1fs, rate_limit=%d/min",
        cfg.maintidoc_api_url,
        cfg.request_timeout_seconds,
        cfg.rate_limit_per_minute,
    )
    app = build_application(cfg)
    app.run_polling(drop_pending_updates=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
