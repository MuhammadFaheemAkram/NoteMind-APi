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
    app_version: str = "0.12.0"  # the phase, shown in /docs and /health

    # All business endpoints live under this prefix.
    api_v1_prefix: str = "/api/v1"

    # Signs the access tokens. Whoever has it can be any user. Required, so the API can't start
    # unprotected by accident. A new one ends every access token, but not the logins.
    jwt_secret_key: SecretStr = Field(min_length=32)
    access_token_minutes: int = Field(default=60, ge=1)
    refresh_token_days: int = Field(default=30, ge=1)
    # Against guessing passwords.
    logins_per_minute_per_email: int = Field(default=5, ge=1)
    logins_per_minute_per_address: int = Field(default=20, ge=1)

    # With a code, only people who have it can sign up. Empty: everybody can.
    signup_code: SecretStr | None = None
    # For scripts/seed_demo_user.py only.
    demo_user_password: SecretStr | None = None

    # Whose notes mcp_server/ shows to Claude Code. What it reads goes to Anthropic, and the
    # question goes to Google. The notes of the demo user are all made up or public.
    mcp_user_email: str = "demo@notemind.app"

    # Your own computer needs no password. Tables: `alembic upgrade head`.
    database_url: str = "postgresql+asyncpg://localhost:5432/notemind_db"

    # Optional until the first AI call. Without a key, everything else still works.
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    # Only for evals/run_voice.py, which compared two speech services. The app uses Google.
    elevenlabs_api_key: SecretStr | None = None
    # New AI calls stop for the day (UTC) after this much. About 1,300 short summaries.
    daily_limit_usd: Decimal = Field(default=Decimal("0.25"), ge=0)

    # For the AI endpoints together. Google's free tier takes about 15 calls a minute.
    ai_requests_per_minute: int = Field(default=15, ge=1)
    # So that one user can't use up the free tier, about 500 calls a day for everybody.
    ai_requests_per_user_per_day: int = Field(default=50, ge=1)

    # LOG_JSON=true for servers (one JSON object per line).
    log_level: str = "INFO"
    log_json: bool = False

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",  # an old setting that is still in .env, such as ACCESS_TOKEN
    )


# One shared instance: `from app.core.config import settings`
settings = Settings()
