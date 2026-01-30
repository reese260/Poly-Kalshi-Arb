"""Data models for markets and arbitrage opportunities."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional


class Platform(str, Enum):
    """Supported prediction market platforms."""

    POLYMARKET = "polymarket"
    KALSHI = "kalshi"


@dataclass
class Market:
    """Normalized market representation."""

    id: str
    title: str
    platform: Platform
    category: str
    yes_price: float  # Price in cents (0-100)
    no_price: float  # Price in cents (0-100)
    url: str
    volume: Optional[float] = None
    end_date: Optional[datetime] = None

    @property
    def implied_probability(self) -> float:
        """Return implied probability from yes price."""
        return self.yes_price / 100

    def __str__(self) -> str:
        return f"{self.platform.value}: {self.title} (Yes: {self.yes_price}c, No: {self.no_price}c)"


@dataclass
class MarketPair:
    """A pair of matched markets across platforms."""

    polymarket: Market
    kalshi: Market
    match_confidence: float = 1.0  # 0-1 confidence score for fuzzy matches

    @property
    def id(self) -> str:
        """Unique identifier for this pair."""
        return f"{self.polymarket.id}:{self.kalshi.id}"

    def __str__(self) -> str:
        return f"Pair: {self.polymarket.title}"


@dataclass
class ArbitrageOpportunity:
    """Represents a detected arbitrage opportunity."""

    pair: MarketPair
    profit_percent: float
    strategy: str  # Description of the arbitrage strategy
    poly_action: str  # e.g., "BUY YES @ 45c"
    kalshi_action: str  # e.g., "BUY NO @ 52c"
    timestamp: datetime

    @property
    def is_profitable(self) -> bool:
        """Check if this opportunity has positive expected profit."""
        return self.profit_percent > 0

    def __str__(self) -> str:
        return (
            f"ARB: {self.pair.polymarket.title}\n"
            f"  Profit: {self.profit_percent:.2f}%\n"
            f"  Poly: {self.poly_action}\n"
            f"  Kalshi: {self.kalshi_action}"
        )
