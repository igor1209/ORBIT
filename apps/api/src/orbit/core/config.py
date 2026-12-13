from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, PostgresDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration. Every value comes from the environment (prefix ORBIT_)."""

    model_config = SettingsConfigDict(env_prefix="ORBIT_", env_file=".env", extra="ignore")

    environment: Literal["development", "test", "staging", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_json: bool = True

    database_url: PostgresDsn
    database_pool_size: int = Field(default=10, ge=1, le=100)
    database_connect_timeout_s: float = Field(default=5.0, gt=0)
    # Server-side guards so one slow query or lock wait cannot pin a connection forever.
    database_statement_timeout_ms: int = Field(default=15_000, ge=0)
    database_lock_timeout_ms: int = Field(default=5_000, ge=0)

    cors_origins: list[str] = Field(default_factory=list)

    # Execution worker (ADR-0005).
    worker_concurrency: int = Field(default=10, ge=1, le=200)
    worker_lease_s: float = Field(default=30.0, ge=1)
    worker_poll_min_s: float = Field(default=0.5, gt=0)
    worker_poll_max_s: float = Field(default=2.0, gt=0)
    worker_sweep_interval_s: float = Field(default=5.0, gt=0)
    worker_shutdown_grace_s: float = Field(default=25.0, ge=0)
    # Fairness: one organization never holds more than this many running steps platform-wide.
    worker_org_max_running: int = Field(default=50, ge=1, le=10_000)
    execution_default_deadline_s: int = Field(default=3600, ge=1, le=7 * 24 * 3600)

    # Base64 of 32 random bytes; encrypts stored credentials (AES-256-GCM). Unset: the
    # credentials vault and AI agents are unavailable.
    secret_key: SecretStr | None = None

    # Every API request needs `Authorization: Bearer <API key>`. Off: development requests
    # without a key act as an anonymous owner. Staging and production refuse to start off.
    auth_required: bool = False

    # Requests per minute per API key (or client IP without one) and per webhook token, per
    # API process. 0 disables.
    rate_limit_per_minute: int = Field(default=600, ge=0)
    webhook_rate_limit_per_minute: int = Field(default=120, ge=0)

    # Lets the HTTP Request node reach private/loopback addresses. Tests and local demos only.
    http_allow_private: bool = False

    @model_validator(mode="after")
    def _no_private_http_in_deployed_envs(self) -> Self:
        if self.http_allow_private and self.environment in {"staging", "production"}:
            raise ValueError("ORBIT_HTTP_ALLOW_PRIVATE is refused in staging/production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
