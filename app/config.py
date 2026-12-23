"""Application configuration powered by environment variables."""

from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the Sama speaking and accent reduction coach."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Sama — English Speaking & Accent Coach"
    app_env: str = Field(default="production", validation_alias="APP_ENV")
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")

    # Gemini API configuration
    gemini_api_key: str = Field(default="", validation_alias="GEMINI_API_KEY")
    google_api_key: str = Field(default="", validation_alias="GOOGLE_API_KEY")
    default_model: str = Field(default="gemini-helium", validation_alias="DEFAULT_MODEL")
    model_cache_ttl_seconds: int = Field(
        default=3600,
        ge=60,
        validation_alias="MODEL_CACHE_TTL_SECONDS",
    )

    # Storage and upload guards
    database_path: str = Field(default="data/sama.db", validation_alias="DATABASE_PATH")
    max_audio_upload_bytes: int = Field(
        default=10 * 1024 * 1024,  # 10 MB
        ge=1024,
        validation_alias="MAX_AUDIO_UPLOAD_BYTES",
    )
    allowed_origins: str = Field(default="*", validation_alias="ALLOWED_ORIGINS")
    agent_timeout_seconds: int = Field(
        default=60,
        ge=10,
        validation_alias="AGENT_TIMEOUT_SECONDS",
    )

    @property
    def resolved_api_key(self) -> str:
        """Return the configured Gemini API key (GOOGLE_API_KEY takes precedence)."""
        return (self.google_api_key or self.gemini_api_key).strip()

    @property
    def cors_origins(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        raw = self.allowed_origins.strip()
        if not raw or raw == "*":
            return ["*"]
        return [origin.strip() for origin in raw.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached singleton settings instance."""
    return Settings()
