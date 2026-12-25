"""Environment-based configuration. No secret has a default value."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    database_url: str
    port: int = 8000
    public_url: str = "http://localhost:8000"

    # Rate limits count by client address. `trusted_proxies` is how many proxies of the host stand
    # in front of this server and add to X-Forwarded-For. The web app sends the address of its own
    # visitor, which is believed only with this shared secret.
    trusted_proxies: int = Field(default=0, ge=0)
    proxy_secret: SecretStr | None = None

    # Commerce rules
    enforce_open_hours: bool = True
    high_value_threshold: int = Field(default=2000, gt=0)
    confirmation_ttl_minutes: int = Field(default=10, gt=0)
    delivery_radius_km: float = Field(default=20, gt=0)
    delivery_fee: int = Field(default=0, ge=0)
    platform_fee: int = Field(default=0, ge=0)

    # Pre-orders. A restaurant receives one this many minutes before it has to start cooking.
    preorder_days: int = Field(default=7, ge=1, le=30)  # today counts as the first
    preorder_slot_minutes: Literal[5, 10, 15, 20, 30, 60] = 15
    preorder_lead_minutes: int = Field(default=5, ge=1)
    preorders_per_slot: int = Field(default=10, gt=0)  # for one restaurant
    # How late the server may hand over a pre-order, after being down, before it is cancelled.
    preorder_grace_minutes: int = Field(default=30, ge=0)

    # Order-status service. A scale of 1 follows the quoted delivery time.
    order_status_enabled: bool = True
    # For hosts that stop the server between requests: due orders move at each request instead of on
    # a thread, and the host's scheduler calls /api/internal/advance-orders with this secret.
    order_status_on_request: bool = False
    cron_secret: SecretStr | None = None
    order_status_interval_seconds: float = Field(default=2, gt=0)
    order_time_scale: float = Field(default=1, gt=0)

    # Authentication
    session_token_hours: int = Field(default=24 * 7, gt=0)
    evaluation_token_hours: int = Field(default=72, gt=0)
    evaluation_tokens_per_minute: int = Field(default=120, gt=0)
    login_attempts_per_minute: int = Field(default=10, gt=0)

    # Current weather for suggestions. Empty turns it off.
    weather_url: str = "https://api.open-meteo.com/v1/forecast"

    # Genie
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    # Used in this order while the first is overloaded or over its limit. Comma-separated.
    gemini_fallback_models: str = "gemini-3.8-flash,gemini-3.6-flash"
    # Where Genie reaches the MCP server. It connects over HTTP like any other client.
    internal_mcp_url: str = ""  # empty means this server, on `port`
    agent_max_steps: int = Field(default=8, gt=0)
    chat_messages_per_minute: int = Field(default=20, gt=0)

    log_level: str = "INFO"

    @field_validator("database_url")
    @classmethod
    def _use_psycopg(cls, url: str) -> str:
        """Hosts hand out postgres:// or postgresql://, which would select a missing driver."""
        scheme, separator, rest = url.partition("://")
        known = scheme in ("postgres", "postgresql")
        return f"postgresql+psycopg{separator}{rest}" if known else url

    @model_validator(mode="after")
    def _own_mcp_server(self) -> "Settings":
        self.internal_mcp_url = self.internal_mcp_url or f"http://127.0.0.1:{self.port}/mcp"
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
