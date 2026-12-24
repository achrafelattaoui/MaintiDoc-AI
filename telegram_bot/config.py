"""Configuration loader for MaintiDoc Telegram Bot."""

from __future__ import annotations

import os
from dataclasses import dataclass

from telegram_bot.access_control import parse_allowed_user_ids


class BotConfigError(RuntimeError):
    """Raised when required Telegram bot configuration is missing or invalid."""


@dataclass(frozen=True)
class BotConfig:
    """Validated runtime configuration for the Telegram bot."""

    telegram_bot_token: str
    allowed_user_ids: frozenset[int]
    maintidoc_api_url: str = "http://api:8000"
    request_timeout_seconds: float = 180.0
    rate_limit_per_minute: int = 5
    api_bearer_token: str | None = None
    api_username: str | None = None
    api_password: str | None = None

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> BotConfig:
        """Load and validate configuration from environment variables without logging secrets."""
        src = env if env is not None else os.environ
        token = (src.get("TELEGRAM_BOT_TOKEN") or "").strip()
        if not token:
            raise BotConfigError(
                "TELEGRAM_BOT_TOKEN est manquant ou vide. "
                "Configurez le jeton @BotFather dans le fichier .env local avant de démarrer le bot."
            )

        allowed = frozenset(parse_allowed_user_ids(src.get("TELEGRAM_ALLOWED_USER_IDS") or ""))
        api_url = (src.get("MAINTIDOC_API_URL") or "http://api:8000").strip().rstrip("/")
        if not api_url.startswith(("http://", "https://")):
            raise BotConfigError("MAINTIDOC_API_URL doit commencer par http:// ou https://.")

        try:
            timeout = float(src.get("TELEGRAM_REQUEST_TIMEOUT") or "180")
        except ValueError as exc:
            raise BotConfigError("TELEGRAM_REQUEST_TIMEOUT doit être un nombre.") from exc
        if timeout <= 0:
            raise BotConfigError("TELEGRAM_REQUEST_TIMEOUT doit être strictement positif.")

        try:
            rate_limit = int(src.get("TELEGRAM_RATE_LIMIT") or "5")
        except ValueError as exc:
            raise BotConfigError("TELEGRAM_RATE_LIMIT doit être un entier.") from exc
        if rate_limit <= 0:
            raise BotConfigError("TELEGRAM_RATE_LIMIT doit être strictement positif.")

        return cls(
            telegram_bot_token=token,
            allowed_user_ids=allowed,
            maintidoc_api_url=api_url,
            request_timeout_seconds=timeout,
            rate_limit_per_minute=rate_limit,
            api_bearer_token=(src.get("MAINTIDOC_API_TOKEN") or "").strip() or None,
            api_username=(src.get("MAINTIDOC_API_USERNAME") or "").strip() or None,
            api_password=(src.get("MAINTIDOC_API_PASSWORD") or "").strip() or None,
        )
