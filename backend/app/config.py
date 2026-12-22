"""Environment-based configuration. No secret has a default value."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    database_url: str
    public_url: str = "http://localhost:8000"

    # Commerce rules
    enforce_open_hours: bool = True
    high_value_threshold: int = Field(default=2000, gt=0)
    confirmation_ttl_minutes: int = Field(default=10, gt=0)
    delivery_radius_km: float = Field(default=20, gt=0)
    delivery_fee: int = Field(default=0, ge=0)
    platform_fee: int = Field(default=0, ge=0)

    # Order-status service. A scale of 1 follows the quoted delivery time.
    order_status_enabled: bool = True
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
    internal_mcp_url: str = "http://127.0.0.1:8000/mcp"
    agent_max_steps: int = Field(default=8, gt=0)
    chat_messages_per_minute: int = Field(default=20, gt=0)

    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
