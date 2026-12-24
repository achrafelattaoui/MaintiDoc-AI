"""Application configuration module using pydantic-settings."""

import secrets
import warnings
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_EPHEMERAL_AUTH_SECRET: str | None = None


def _get_ephemeral_auth_secret() -> str:
    """Generate a per-process ephemeral secret for development/test only."""
    global _EPHEMERAL_AUTH_SECRET
    if _EPHEMERAL_AUTH_SECRET is None:
        _EPHEMERAL_AUTH_SECRET = secrets.token_hex(32)
        warnings.warn(
            "AUTH_SECRET_KEY not configured; using ephemeral per-process secret (development only).",
            RuntimeWarning,
            stacklevel=2,
        )
    return _EPHEMERAL_AUTH_SECRET


class Settings(BaseSettings):
    """Central configuration class loading values from environment or .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Environment
    ENVIRONMENT: Literal["development", "staging", "production"] = "development"
    DEBUG: bool = True
    DEMO_MODE: bool = True

    # Application Server
    API_HOST: str = "127.0.0.1"
    API_PORT: int = 8000

    # Security & Authentication Secrets (never logged, validated at startup)
    AUTH_SECRET_KEY: SecretStr | None = None
    MCP_APPROVAL_SECRET: SecretStr | None = None
    SESSION_TTL_SECONDS: int = 3600
    COOKIE_SECURE: bool | None = None
    AUTH_USERS_JSON: str | None = None

    @field_validator("COOKIE_SECURE", mode="before")
    @classmethod
    def _empty_cookie_secure_to_none(cls, v: object) -> object:
        if isinstance(v, str) and not v.strip():
            return None
        return v

    # Audit & Governance
    AUDIT_LOG_PATH: str = "logs/security_audit.jsonl"
    AUDIT_RETENTION_DAYS: int = 90
    USER_QUOTA_PER_MINUTE: int = 30
    GPU_MAX_CONCURRENT_CALLS: int = 1

    # PostgreSQL with pgvector
    POSTGRES_HOST: str = "127.0.0.1"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "maintidoc"
    POSTGRES_USER: str = "maintidoc_user"
    POSTGRES_PASSWORD: str = "maintidoc_password"

    # Embedding Dimensions
    TEXT_EMBEDDING_DIM: int = 1024
    VISUAL_EMBEDDING_DIM: int = 512

    # Storage Paths
    PROCESSED_DATA_DIR: str = "data/processed"
    IMAGES_DIR: str = "data/processed/images"

    # Ollama LLM / Vision Configuration
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    OLLAMA_MODEL: str = "qwen2.5:7b"
    OLLAMA_TIMEOUT_SECONDS: float = 30.0

    # Agent Profiles & Budgets
    PROFILE: Literal["GPU", "CPU_DEMO"] = "CPU_DEMO"
    GPU_TIMEOUT_SECONDS: float = 60.0
    CPU_DEMO_TIMEOUT_SECONDS: float = 120.0

    TEXT_MODEL: str = "qwen2.5:3b"
    VISION_MODEL: str = "qwen2.5vl:3b"
    GPU_MODEL: str = "qwen2.5vl:7b"

    AGENT_MAX_LLM_CALLS: int = 6
    AGENT_MAX_TOOL_CALLS: int = 3
    AGENT_MAX_REFORMULATIONS: int = 1
    AGENT_TOTAL_TIMEOUT_SECONDS: float = 120.0
    AGENT_MAX_AUTO_SECONDS: float = 60.0
    AGENT_MAX_MCP_CALLS: int = 3

    # Retrieval options
    RERANK_ENABLED: bool = False
    MAX_IMAGE_DIM: int = 256

    # Optional Observability (LangSmith for LLM traces, MLflow for ML experiments)
    LANGSMITH_TRACING: bool = False
    LANGSMITH_API_KEY: SecretStr | None = None
    LANGSMITH_PROJECT: str = "maintidoc"
    MLFLOW_TRACKING_URI: str | None = None
    MLFLOW_EXPERIMENT_NAME: str = "maintidoc-eval"

    # Optional Telegram Integration
    TELEGRAM_BOT_TOKEN: SecretStr | None = None
    TELEGRAM_WEBHOOK_SECRET: SecretStr | None = None
    TELEGRAM_ALLOWED_USER_IDS: str = ""

    # CORS (restrictive by default)
    CORS_ALLOWED_ORIGINS: str = ""

    # Optional Speech-to-Text (ASR)
    ASR_MODEL_SIZE: str = "small"
    ASR_MAX_AUDIO_BYTES: int = 10 * 1024 * 1024
    ASR_MAX_AUDIO_SECONDS: float = 60.0

    def validate_security_config(self) -> None:
        """Validate secrets and security invariants at startup.

        Raises ValueError if production/staging is misconfigured.
        """
        if self.ENVIRONMENT in ("production", "staging"):
            if self.DEMO_MODE:
                raise ValueError(
                    "Configuration invalide : DEMO_MODE ne peut pas être activé en production/staging."
                )
            if not self.AUTH_SECRET_KEY or len(self.AUTH_SECRET_KEY.get_secret_value().strip()) < 32:
                raise ValueError(
                    "Configuration invalide : AUTH_SECRET_KEY (>= 32 caractères) est obligatoire hors développement."
                )
        if self.ENVIRONMENT == "production":
            if not self.MCP_APPROVAL_SECRET or len(self.MCP_APPROVAL_SECRET.get_secret_value().strip()) < 32:
                raise ValueError(
                    "Configuration invalide : MCP_APPROVAL_SECRET (>= 32 caractères) est obligatoire en production."
                )
            if not self.AUTH_USERS_JSON or not self.AUTH_USERS_JSON.strip():
                raise ValueError(
                    "Configuration invalide : AUTH_USERS_JSON est obligatoire en production."
                )
            if self.POSTGRES_PASSWORD in ("", "maintidoc_password", "CHANGE_ME_PASSWORD"):
                raise ValueError(
                    "Configuration invalide : un mot de passe PostgreSQL fort est obligatoire en production."
                )

    def get_auth_secret(self) -> str:
        """Return configured AUTH_SECRET_KEY or an ephemeral secret in development."""
        if self.AUTH_SECRET_KEY and self.AUTH_SECRET_KEY.get_secret_value().strip():
            return self.AUTH_SECRET_KEY.get_secret_value().strip()
        if self.ENVIRONMENT in ("production", "staging"):
            raise RuntimeError("AUTH_SECRET_KEY is required in production/staging.")
        return _get_ephemeral_auth_secret()

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_cookie_secure(self) -> bool:
        """Whether session cookies must carry the Secure flag."""
        if self.COOKIE_SECURE is not None:
            return self.COOKIE_SECURE
        return self.ENVIRONMENT == "production"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def effective_agent_timeout(self) -> float:
        """Dynamic total timeout based on active hardware profile."""
        if self.PROFILE == "GPU":
            return self.GPU_TIMEOUT_SECONDS
        return self.CPU_DEMO_TIMEOUT_SECONDS

    def get_model_for_request(self, has_image: bool = False) -> str:
        """Resolve model name based on hardware profile and query modality."""
        if self.PROFILE == "GPU":
            return self.GPU_MODEL
        if has_image:
            return self.VISION_MODEL
        return self.TEXT_MODEL

    @computed_field  # type: ignore[prop-decorator]
    @property
    def postgres_dsn(self) -> str:
        """Construct PostgreSQL connection DSN."""
        return (
            f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def images_path(self) -> Path:
        """Return Path object for extracted images directory."""
        path = Path(self.IMAGES_DIR)
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    """Return a cached instance of application settings."""
    return Settings()
