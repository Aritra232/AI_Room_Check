from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(ROOT_DIR / ".env")


class Settings(BaseSettings):
    app_name: str = "Room AI Inspection Service"
    openai_api_key: str | None = None
    openai_model: str | None = None
    gemini_api_key: str
    gemini_model: str = "gemini-3.1-pro-preview"
    # Damage-box requests for a large upload are split into batches that run in parallel.
    # Lower this if Gemini starts returning 429 (rate limit) errors.
    gemini_max_parallel_requests: int = 6
    # One Gemini request may take this long before it is given up (30 photos on a Pro model take minutes).
    gemini_request_timeout_seconds: int = 300
    # Tries per Gemini request: a busy model answers 429/500/503 now and then, and a retry usually works.
    gemini_retry_attempts: int = 3
    database_url: str
    database_name: str
    aws_access_key_id: str
    aws_secret_access_key: str
    s3_region: str
    aws_s3_bucket_name: str
    cors_origins: list[str] = ["*"]

    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    return settings


settings = get_settings()
