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
    s3_endpoint_url: str = ""
    s3_region: str = "us-east-1"
    s3_bucket: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_addressing_style: str = "path"
    presigned_url_ttl_seconds: int = 900
    max_screenshot_bytes: int = 100_000_000
    device_poll_seconds: int = 45

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.app_env.lower() == "production" and len(self.app_secret_key) < 32:
            raise ValueError("APP_SECRET_KEY must contain at least 32 characters in production")
        return self

    @property
    def storage_configured(self) -> bool:
        return bool(
            self.s3_endpoint_url and self.s3_bucket
            and self.s3_access_key_id and self.s3_secret_access_key
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
