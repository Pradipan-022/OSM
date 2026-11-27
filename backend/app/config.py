"""Application settings loaded from environment variables and the project .env file."""

from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime configuration for the API, database, and object storage."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ADMIN_EMAIL: str = Field(
        default="admin@gmail.com",
        validation_alias=AliasChoices("ADMIN_EMAIL", "AI_OSM_ADMIN_EMAIL"),
    )
    ADMIN_PASSWORD: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("ADMIN_PASSWORD", "AI_OSM_ADMIN_PASSWORD"),
    )
    JWT_SECRET: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("JWT_SECRET", "AI_OSM_JWT_SECRET"),
    )
    JWT_LIFETIME_MINUTES: int = Field(
        default=60,
        validation_alias=AliasChoices(
            "JWT_LIFETIME_MINUTES",
            "AI_OSM_JWT_LIFETIME_MINUTES",
        ),
    )
    CORS_ORIGINS: list[str] = Field(
        default=["http://localhost:5173", "http://127.0.0.1:5173"],
        validation_alias=AliasChoices("CORS_ORIGINS", "AI_OSM_CORS_ORIGINS"),
    )
    DATABASE_URL: SecretStr = Field(
        default=SecretStr("sqlite+aiosqlite:///./app.db"),
        validation_alias=AliasChoices("DATABASE_URL", "AI_OSM_DATABASE_URL"),
    )
    MINIO_ENDPOINT: str = Field(
        default="http://localhost:9000",
        validation_alias=AliasChoices("MINIO_ENDPOINT", "AI_OSM_MINIO_ENDPOINT"),
    )
    MINIO_ACCESS_KEY: SecretStr = Field(
        default=SecretStr("minioadmin"),
        validation_alias=AliasChoices(
            "MINIO_ACCESS_KEY",
            "AI_OSM_MINIO_ACCESS_KEY",
        ),
    )
    MINIO_SECRET_KEY: SecretStr = Field(
        default=SecretStr("minioadmin"),
        validation_alias=AliasChoices(
            "MINIO_SECRET_KEY",
            "AI_OSM_MINIO_SECRET_KEY",
        ),
    )
    MINIO_BUCKET: str = Field(
        default="answer-sheets",
        validation_alias=AliasChoices("MINIO_BUCKET", "AI_OSM_MINIO_BUCKET"),
    )
    MINIO_SECURE: bool = Field(
        default=False,
        validation_alias=AliasChoices("MINIO_SECURE", "AI_OSM_MINIO_SECURE"),
    )
    PRESIGNED_URL_EXPIRY: int = 3600
    GEMINI_API_KEY: SecretStr = SecretStr("")
    GEMINI_MODEL: str = Field(
        default="gemma-4-31b-it",
        validation_alias=AliasChoices("GEMINI_MODEL", "AI_OSM_GEMINI_MODEL"),
    )
    GROQ_API_KEY: SecretStr = SecretStr("")
    GROQ_MODEL: str = "qwen/qwen3.8-27b"
    LLM_API_URL: str = ""
    LLM_API_KEY: SecretStr = SecretStr("")
    LLM_MODEL: str = ""

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_async_database_url(cls, value: object) -> object:
        """Upgrade legacy synchronous SQLite/PostgreSQL URLs to async drivers."""

        if not isinstance(value, str):
            return value
        if value.startswith("sqlite:///"):
            return value.replace("sqlite:///", "sqlite+aiosqlite:///", 1)
        if value.startswith("sqlite://"):
            return value.replace("sqlite://", "sqlite+aiosqlite://", 1)
        if value.startswith(("postgres://", "postgresql://")):
            return value.replace("postgres://", "postgresql+asyncpg://", 1).replace(
                "postgresql://",
                "postgresql+asyncpg://",
                1,
            )
        if value.startswith("postgresql+psycopg://"):
            return value.replace(
                "postgresql+psycopg://",
                "postgresql+asyncpg://",
                1,
            )
        return value


settings = Settings()
