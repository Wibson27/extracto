"""Single source of truth for all extracto configuration.

Every setting is read from environment variables prefixed with EXTRACTO_.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # ── Database ──────────────────────────────────
    db_host: str = Field(alias="EXTRACTO_DB_HOST")
    db_port: int = Field(default=5432, alias="EXTRACTO_DB_PORT")
    db_name: str = Field(default="extracto", alias="EXTRACTO_DB_NAME")
    db_user: str = Field(alias="EXTRACTO_DB_USER")
    db_password: str = Field(alias="EXTRACTO_DB_PASSWORD")
    db_pool_size: int = Field(default=20, alias="EXTRACTO_DB_POOL_SIZE")
    db_max_overflow: int = Field(default=10, alias="EXTRACTO_DB_MAX_OVERFLOW")

    # ── Redis ─────────────────────────────────────
    redis_url: str = Field(default="redis://redis:6379/0", alias="EXTRACTO_REDIS_URL")
    celery_broker_url: str = Field(
        default="redis://redis:6379/1", alias="EXTRACTO_CELERY_BROKER_URL"
    )
    celery_result_backend: str = Field(
        default="redis://redis:6379/2", alias="EXTRACTO_CELERY_RESULT_BACKEND"
    )

    # ── LLM Providers ────────────────────────────
    anthropic_api_key: str = Field(default="", alias="EXTRACTO_ANTHROPIC_API_KEY")
    openai_api_key: str = Field(default="", alias="EXTRACTO_OPENAI_API_KEY")
    default_provider: str = Field(default="anthropic", alias="EXTRACTO_DEFAULT_PROVIDER")
    default_model: str = Field(
        default="claude-sonnet-4-20250514", alias="EXTRACTO_DEFAULT_MODEL"
    )
    llm_temperature: float = Field(default=0.0, alias="EXTRACTO_LLM_TEMPERATURE")
    llm_max_retries: int = Field(default=3, alias="EXTRACTO_LLM_MAX_RETRIES")

    # ── Object Storage (MinIO) ───────────────────
    minio_endpoint: str = Field(default="minio:9000", alias="EXTRACTO_MINIO_ENDPOINT")
    minio_access_key: str = Field(default="minioadmin", alias="EXTRACTO_MINIO_ACCESS_KEY")
    minio_secret_key: str = Field(default="minioadmin", alias="EXTRACTO_MINIO_SECRET_KEY")
    minio_bucket: str = Field(
        default="extracto-documents", alias="EXTRACTO_MINIO_BUCKET"
    )
    minio_use_ssl: bool = Field(default=False, alias="EXTRACTO_MINIO_USE_SSL")

    # ── Langfuse ─────────────────────────────────
    langfuse_public_key: str = Field(default="", alias="EXTRACTO_LANGFUSE_PUBLIC_KEY")
    langfuse_secret_key: str = Field(default="", alias="EXTRACTO_LANGFUSE_SECRET_KEY")
    langfuse_host: str = Field(
        default="http://langfuse:3000", alias="EXTRACTO_LANGFUSE_HOST"
    )

    # ── API ───────────────────────────────────────
    api_host: str = Field(default="0.0.0.0", alias="EXTRACTO_API_HOST")
    api_port: int = Field(default=8000, alias="EXTRACTO_API_PORT")
    cors_origins: str = Field(default="*", alias="EXTRACTO_CORS_ORIGINS")
    admin_api_key: str = Field(alias="EXTRACTO_ADMIN_API_KEY")

    # ── Upload ────────────────────────────────────
    max_upload_size_mb: int = Field(default=20, alias="EXTRACTO_MAX_UPLOAD_MB")

    @property
    def dsn_async(self) -> str:
        return (
            f"postgresql+asyncpg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def dsn_sync(self) -> str:
        return (
            f"postgresql+psycopg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def langfuse_enabled(self) -> bool:
        return bool(self.langfuse_public_key and self.langfuse_secret_key)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
