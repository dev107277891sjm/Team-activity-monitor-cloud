import os
from functools import lru_cache
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    app_secret_key: str = "development-only-change-this-secret"
    database_url: str = "sqlite+aiosqlite:///./activity.db"
    cookie_secure: bool = False
    cookie_name: str = "activity_session"
    session_ttl_hours: int = 12
    owner_email: str = "owner@example.com"
    server_host: str = "127.0.0.1"
    server_port: int = 8765
    max_screenshot_bytes: int = 100_000_000
    retention_days: int = 90
    device_poll_seconds: int = 45

    model_config = SettingsConfigDict(
        env_file=os.environ.get("TEAM_ACTIVITY_ENV_FILE", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.app_env.lower() == "production" and len(self.app_secret_key) < 32:
            raise ValueError("APP_SECRET_KEY must contain at least 32 characters in production")
        if self.server_port < 1 or self.server_port > 65535:
            raise ValueError("SERVER_PORT must be between 1 and 65535")
        if self.retention_days < 1:
            raise ValueError("RETENTION_DAYS must be at least 1")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
