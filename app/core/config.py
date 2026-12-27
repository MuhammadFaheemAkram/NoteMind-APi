"""Application settings, loaded from environment variables or the `.env` file."""

from decimal import Decimal
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# app/core/config.py -> go up 3 levels to reach the project root.
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """Each attribute is read from the env variable with the same (upper-case) name."""

    app_name: str = "NoteMind API"
    app_version: str = "0.7.0"  # the phase, shown in /docs and /health

    # All business endpoints live under this prefix.
    api_v1_prefix: str = "/api/v1"

    # The one private token the apps send: "Authorization: Bearer <token>".
    # Required, so the API can't start unprotected by accident.
    access_token: SecretStr = Field(min_length=32)

    # Your own computer needs no password. Tables: `alembic upgrade head`.
    database_url: str = "postgresql+asyncpg://localhost:5432/notemind_db"

    # Optional until the first AI call. Without a key, everything else still works.
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    # New AI calls stop for the day (UTC) after this much. About 1,300 short summaries.
    daily_limit_usd: Decimal = Field(default=Decimal("0.25"), ge=0)

    # For the AI endpoints together. Google's free tier takes about 15 calls a minute.
    ai_requests_per_minute: int = Field(default=15, ge=1)

    # LOG_JSON=true for servers (one JSON object per line).
    log_level: str = "INFO"
    log_json: bool = False

    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8")


# One shared instance: `from app.core.config import settings`
settings = Settings()
