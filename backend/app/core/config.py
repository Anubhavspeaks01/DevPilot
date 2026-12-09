"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Centralized typed configuration for DevPilot backend and worker."""

    model_config = SettingsConfigDict(
        env_file=(str(_ROOT_ENV_FILE), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "DevPilot"
    app_version: str = "0.1.0"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False

    secret_key: str = Field(default="devpilot-insecure-dev-key-change-in-prod")
    token_encryption_key: str = Field(default="")

    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    cors_origins: str = "http://localhost:3000"

    database_url: str = "sqlite:///./devpilot_local.db"
    redis_url: str = "redis://localhost:6379/0"

    github_client_id: str = ""
    github_client_secret: str = ""
    github_redirect_uri: str = "http://localhost:3000/api/auth/callback"
    github_webhook_secret: str = ""

    llm_provider: Literal["openai", "gemini", "openai_compatible"] = "openai"
    llm_model: str = "gpt-4o"
    openai_api_key: str = ""
    openai_base_url: str = ""
    gemini_api_key: str = ""

    sandbox_image: str = "devpilot-sandbox:latest"
    sandbox_runtime: str = ""
    sandbox_timeout_seconds: int = 180
    sandbox_memory_limit: str = "1g"
    sandbox_cpu_limit: float = 1.0
    sandbox_max_repair_attempts: int = 3
    workspace_root: str = "/tmp/devpilot-workspaces"

    log_level: str = "INFO"
    otel_service_name: str = "devpilot-backend"
    otel_exporter_otlp_endpoint: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_github_configured(self) -> bool:
        """Return True when GitHub OAuth credentials are present."""
        return bool(self.github_client_id and self.github_client_secret)

    @property
    def is_llm_configured(self) -> bool:
        """Return True when at least one LLM provider credential is present."""
        if self.llm_provider == "gemini":
            return bool(self.gemini_api_key)
        return bool(self.openai_api_key)


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
