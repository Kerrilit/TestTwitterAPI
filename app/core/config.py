from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Twitter/X Collector"
    environment: str = "local"
    log_level: str = "INFO"

    twitter_provider_key: str = "twitterapi_io"
    twitterapi_io_api_key: str = ""
    twitterapi_io_base_url: str = "https://api.twitterapi.io"
    default_twitter_handles: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["elonmusk", "realDonaldTrump"]
    )

    http_timeout_seconds: float = 30.0
    http_max_retries: int = 3
    http_backoff_base_seconds: float = 0.5
    http_backoff_max_seconds: float = 10.0
    provider_max_requests_per_second: int = 5
    provider_max_requests_per_minute: int = 120

    raw_payload_log_enabled: bool = True
    raw_payload_log_dir: Path = Path("data/raw_payloads")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @field_validator("default_twitter_handles", mode="before")
    @classmethod
    def parse_default_handles(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [item.strip().lstrip("@") for item in value.split(",") if item.strip()]
        return [item.strip().lstrip("@") for item in value]


@lru_cache
def get_settings() -> Settings:
    return Settings()
