"""Arbitrage opportunity detection logic."""

import logging
from datetime import datetime, timezone
from typing import Optional

from src.models.market import ArbitrageOpportunity, MarketPair

logger = logging.getLogger(__name__)


class ArbitrageDetector:
    """Detects arbitrage opportunities between matched market pairs."""

    def __init__(self, min_profit_threshold: float = 2.0):
        """Initialize the detector.

        Args:
            min_profit_threshold: Minimum profit percentage to consider an opportunity
        """
        self.min_profit_threshold = min_profit_threshold

    def set_threshold(self, threshold: float) -> None:
        """Update the minimum profit threshold.

        Args:
            threshold: New threshold percentage
        """
        self.min_profit_threshold = threshold
        logger.info(f"Arbitrage threshold set to {threshold}%")

    def analyze_pairs(
        self, pairs: list[MarketPair]
    ) -> list[ArbitrageOpportunity]:
        """Analyze all market pairs for arbitrage opportunities.

        Args:
            pairs: List of matched market pairs

        Returns:
            List of detected arbitrage opportunities above threshold
        """
        opportunities = []

        for pair in pairs:
            opps = self._analyze_pair(pair)
            for opp in opps:
                if opp.profit_percent >= self.min_profit_threshold:
                    opportunities.append(opp)

        # Sort by profit (highest first)
        opportunities.sort(key=lambda x: x.profit_percent, reverse=True)

        logger.info(
            f"Found {len(opportunities)} opportunities above {self.min_profit_threshold}% threshold"
        )
        return opportunities

    def _analyze_pair(self, pair: MarketPair) -> list[ArbitrageOpportunity]:
        """Analyze a single market pair for all arbitrage strategies.

        Args:
            pair: Market pair to analyze

        Returns:
            List of potential arbitrage opportunities
        """
        opportunities = []

        # Strategy 1: Cross-platform YES/NO lock
        # If Poly YES + Kalshi NO < 100, buy both for guaranteed profit
        poly_yes = pair.polymarket.yes_price
        kalshi_no = pair.kalshi.no_price

        cost_yes_no = poly_yes + kalshi_no
        if cost_yes_no < 100:
            profit = 100 - cost_yes_no
            profit_percent = (profit / cost_yes_no) * 100

            opportunities.append(
                ArbitrageOpportunity(
                    pair=pair,
                    profit_percent=profit_percent,
                    strategy="Cross-platform lock: Buy YES on Poly + NO on Kalshi",
                    poly_action=f"BUY YES @ {poly_yes:.1f}c",
                    kalshi_action=f"BUY NO @ {kalshi_no:.1f}c",
                    timestamp=datetime.now(timezone.utc),
                )
            )

        # Strategy 2: Reverse lock (Poly NO + Kalshi YES)
        poly_no = pair.polymarket.no_price
        kalshi_yes = pair.kalshi.yes_price

        cost_no_yes = poly_no + kalshi_yes
        if cost_no_yes < 100:
            profit = 100 - cost_no_yes
            profit_percent = (profit / cost_no_yes) * 100

            opportunities.append(
                ArbitrageOpportunity(
                    pair=pair,
                    profit_percent=profit_percent,
                    strategy="Cross-platform lock: Buy NO on Poly + YES on Kalshi",
                    poly_action=f"BUY NO @ {poly_no:.1f}c",
                    kalshi_action=f"BUY YES @ {kalshi_yes:.1f}c",
                    timestamp=datetime.now(timezone.utc),
                )
            )

        # Strategy 3: Same-side spread (price difference for same outcome)
        # Buy where cheaper, potential to sell where more expensive
        yes_spread = kalshi_yes - poly_yes
        if yes_spread > 2:  # At least 2c spread
            profit_percent = (yes_spread / poly_yes) * 100 if poly_yes > 0 else 0

            opportunities.append(
                ArbitrageOpportunity(
                    pair=pair,
                    profit_percent=profit_percent,
                    strategy=f"YES spread: {yes_spread:.1f}c cheaper on Polymarket",
                    poly_action=f"BUY YES @ {poly_yes:.1f}c",
                    kalshi_action=f"(Kalshi YES @ {kalshi_yes:.1f}c)",
                    timestamp=datetime.now(timezone.utc),
                )
            )
        elif yes_spread < -2:
            profit_percent = (abs(yes_spread) / kalshi_yes) * 100 if kalshi_yes > 0 else 0

            opportunities.append(
                ArbitrageOpportunity(
                    pair=pair,
                    profit_percent=profit_percent,
                    strategy=f"YES spread: {abs(yes_spread):.1f}c cheaper on Kalshi",
                    poly_action=f"(Poly YES @ {poly_yes:.1f}c)",
                    kalshi_action=f"BUY YES @ {kalshi_yes:.1f}c",
                    timestamp=datetime.now(timezone.utc),
                )
            )

        return opportunities

    def get_summary(
        self, opportunities: list[ArbitrageOpportunity]
    ) -> dict:
        """Generate a summary of detected opportunities.

        Args:
            opportunities: List of opportunities

        Returns:
            Summary statistics dict
        """
        if not opportunities:
            return {
                "count": 0,
                "avg_profit": 0.0,
                "max_profit": 0.0,
                "strategies": {},
            }

        profits = [o.profit_percent for o in opportunities]
        strategies = {}
        for o in opportunities:
            key = o.strategy.split(":")[0]
            strategies[key] = strategies.get(key, 0) + 1

        return {
            "count": len(opportunities),
            "avg_profit": sum(profits) / len(profits),
            "max_profit": max(profits),
            "strategies": strategies,
        }
