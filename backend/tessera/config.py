"""Application settings, loaded from environment / .env.

Single-user deployment for now (see plan): one owner, one set of wearable tokens.
Secrets must come from the environment — never commit real tokens.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TESSERA_", env_file=".env", extra="ignore")

    # Storage. Defaults to a local SQLite file so the framework runs with zero infra;
    # docker-compose overrides this with Postgres.
    database_url: str = "sqlite:///./tessera.db"

    # Single-user identity + the IANA timezone used to bucket events into local days.
    user_timezone: str = "Europe/Rome"

    # Shared secret the iOS app presents on push endpoints (HealthKit / face presence).
    device_token: str = "dev-device-token-change-me"

    # Oura (https://cloud.ouraring.com) — OAuth2; a personal access token also works.
    oura_access_token: str | None = None
    oura_client_id: str | None = None
    oura_client_secret: str | None = None

    # Whoop (https://developer.whoop.com) — OAuth2 with `offline` scope for refresh.
    whoop_access_token: str | None = None
    whoop_refresh_token: str | None = None
    whoop_client_id: str | None = None
    whoop_client_secret: str | None = None
    whoop_webhook_secret: str | None = None

    # Google Calendar OAuth2.
    google_access_token: str | None = None
    google_refresh_token: str | None = None
    google_client_id: str | None = None
    google_client_secret: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
