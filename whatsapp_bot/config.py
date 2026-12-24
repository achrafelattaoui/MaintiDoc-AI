"""Configuration loader for MaintiDoc WhatsApp Cloud API service."""

from __future__ import annotations

import os
from dataclasses import dataclass

from whatsapp_bot.security import parse_allowed_numbers


class WhatsAppConfigError(RuntimeError):
    """Raised when required WhatsApp configuration is missing or invalid."""


@dataclass(frozen=True)
class WhatsAppConfig:
    """Validated runtime configuration for the WhatsApp webhook service."""

    access_token: str
    app_secret: str
    verify_token: str
    phone_number_id: str
    allowed_numbers: frozenset[str]
    maintidoc_api_url: str = "http://api:8000"
    api_version: str = "v21.0"
    request_timeout_seconds: float = 180.0
    rate_limit_per_minute: int = 5
    queue_db_path: str = "/app/data/whatsapp_queue.db"
    max_attempts: int = 3
    api_bearer_token: str | None = None
    api_username: str | None = None
    api_password: str | None = None

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> WhatsAppConfig:
        """Load and validate configuration from environment without logging secrets."""
        src = env if env is not None else os.environ

        access_token = (src.get("WHATSAPP_ACCESS_TOKEN") or "").strip()
        app_secret = (src.get("META_APP_SECRET") or "").strip()
        verify_token = (src.get("WHATSAPP_VERIFY_TOKEN") or "").strip()
        phone_number_id = (src.get("WHATSAPP_PHONE_NUMBER_ID") or "").strip()

        missing = [
            name
            for name, val in (
                ("WHATSAPP_ACCESS_TOKEN", access_token),
                ("META_APP_SECRET", app_secret),
                ("WHATSAPP_VERIFY_TOKEN", verify_token),
                ("WHATSAPP_PHONE_NUMBER_ID", phone_number_id),
            )
            if not val
        ]
        if missing:
            raise WhatsAppConfigError(
                f"Configuration WhatsApp incomplète : {', '.join(missing)} manquant(s) dans .env."
            )

        allowed = parse_allowed_numbers(src.get("WHATSAPP_ALLOWED_NUMBERS") or "")
        api_url = (src.get("MAINTIDOC_API_URL") or "http://api:8000").strip().rstrip("/")
        if not api_url.startswith(("http://", "https://")):
            raise WhatsAppConfigError("MAINTIDOC_API_URL doit commencer par http:// ou https://.")

        api_version = (src.get("WHATSAPP_API_VERSION") or "v21.0").strip()
        try:
            timeout = float(src.get("WHATSAPP_REQUEST_TIMEOUT") or "180")
        except ValueError as exc:
            raise WhatsAppConfigError("WHATSAPP_REQUEST_TIMEOUT doit être un nombre.") from exc
        if timeout <= 0:
            raise WhatsAppConfigError("WHATSAPP_REQUEST_TIMEOUT doit être strictement positif.")

        try:
            rate_limit = int(src.get("WHATSAPP_RATE_LIMIT") or "5")
        except ValueError as exc:
            raise WhatsAppConfigError("WHATSAPP_RATE_LIMIT doit être un entier.") from exc
        if rate_limit <= 0:
            raise WhatsAppConfigError("WHATSAPP_RATE_LIMIT doit être strictement positif.")

        queue_db_path = (src.get("WHATSAPP_QUEUE_DB_PATH") or "/app/data/whatsapp_queue.db").strip()
        return cls(
            access_token=access_token,
            app_secret=app_secret,
            verify_token=verify_token,
            phone_number_id=phone_number_id,
            allowed_numbers=allowed,
            maintidoc_api_url=api_url,
            api_version=api_version,
            request_timeout_seconds=timeout,
            rate_limit_per_minute=rate_limit,
            queue_db_path=queue_db_path,
            api_bearer_token=(src.get("MAINTIDOC_API_TOKEN") or "").strip() or None,
            api_username=(src.get("MAINTIDOC_API_USERNAME") or "").strip() or None,
            api_password=(src.get("MAINTIDOC_API_PASSWORD") or "").strip() or None,
        )
