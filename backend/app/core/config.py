from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    app_name: str = "SMARTCARE API"
    log_level: str = "INFO"
    database_url: str | None = None
    db_connect_timeout_seconds: int = 5
    auth_rate_limit_secret: SecretStr | None = None
    email_delivery_mode: str = "console"
    public_app_url: str = "http://localhost:5173"
    api_base_url: str = "http://localhost:8000"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
