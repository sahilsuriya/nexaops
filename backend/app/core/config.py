from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_DEV_KEY = "dev-only-insecure-key-change-me-0000000000"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    app_name: str = "NexaOps AI"
    app_env: str = "development"
    secret_key: str = INSECURE_DEV_KEY
    access_token_minutes: int = 30
    refresh_token_days: int = 7

    database_url: str = "sqlite:///./nexaops.db"
    cors_origins: str = "http://localhost:3000"
    storage_dir: Path = Path("./storage")
    max_upload_mb: int = 20

    rate_limit_per_minute: int = 240
    auth_rate_limit_per_minute: int = 30

    # LLM gateway: mock | groq | openai | gemini. Model IDs are always configurable.
    llm_provider: str = "mock"
    llm_timeout_seconds: float = 45.0
    groq_api_key: str | None = None
    groq_model: str = "llama-3.3-70b-versatile"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-1.5-flash"

    mcp_allowed_hosts: str = ""

    seed_demo_on_startup: bool = True

    @field_validator("secret_key")
    @classmethod
    def _min_len(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters")
        return v

    @property
    def is_dev(self) -> bool:
        return self.app_env == "development"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def mcp_allowed_host_list(self) -> set[str]:
        return {host.strip().lower().rstrip(".") for host in self.mcp_allowed_hosts.split(",") if host.strip()}


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if not s.is_dev and s.secret_key == INSECURE_DEV_KEY:
        raise RuntimeError("SECRET_KEY must be set outside development")
    return s
