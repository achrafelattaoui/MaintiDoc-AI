"""Application configuration module using pydantic-settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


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

    # Application Server
    API_HOST: str = "127.0.0.1"
    API_PORT: int = 8000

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

    # Agent Budgets & Safety Limits
    AGENT_MAX_LLM_CALLS: int = 6
    AGENT_MAX_TOOL_CALLS: int = 3
    AGENT_MAX_REFORMULATIONS: int = 1
    AGENT_TOTAL_TIMEOUT_SECONDS: float = 60.0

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
