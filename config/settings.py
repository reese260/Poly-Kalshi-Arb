"""Configuration management for the arbitrage bot."""

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Discord
    discord_bot_token: str = Field(..., description="Discord bot token")
    discord_channel_id: int = Field(..., description="Channel ID for alerts")

    # Kalshi
    kalshi_api_key_id: str = Field(..., description="Kalshi API key ID")
    kalshi_private_key_path: Path = Field(
        default=Path("./kalshi_private_key.pem"),
        description="Path to Kalshi private key PEM file",
    )

    # Polymarket (optional for read-only)
    polymarket_api_key: Optional[str] = Field(
        default=None, description="Polymarket API key (optional)"
    )

    # Bot settings
    scan_interval_seconds: int = Field(
        default=300, description="Interval between market scans in seconds"
    )
    min_arb_threshold_percent: float = Field(
        default=2.0, description="Minimum arbitrage percentage to trigger alert"
    )

    # Categories
    monitor_categories: str = Field(
        default="politics,crypto,sports",
        description="Comma-separated list of categories to monitor",
    )

    @property
    def categories_list(self) -> list[str]:
        """Return categories as a list."""
        return [c.strip().lower() for c in self.monitor_categories.split(",")]

    def get_kalshi_private_key(self) -> str:
        """Read and return the Kalshi private key."""
        return self.kalshi_private_key_path.read_text()


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
