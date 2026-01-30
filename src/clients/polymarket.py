"""Polymarket API client for fetching market data."""

import json
import logging
from typing import Optional

import aiohttp

from src.models.market import Market, Platform

logger = logging.getLogger(__name__)

# Polymarket Gamma API base URL (public, no auth required for read-only)
GAMMA_API_BASE = "https://gamma-api.polymarket.com"

# Category mappings from our categories to Polymarket tags
CATEGORY_MAPPINGS = {
    "politics": ["politics", "elections", "us-elections"],
    "crypto": ["crypto", "bitcoin", "ethereum", "cryptocurrency"],
    "sports": ["sports", "nfl", "nba", "mlb", "soccer"],
    "entertainment": ["entertainment", "movies", "music"],
}


class PolymarketClient:
    """Async client for Polymarket Gamma API."""

    def __init__(self, api_key: Optional[str] = None):
        """Initialize the client.

        Args:
            api_key: Optional API key (not required for read-only access)
        """
        self.api_key = api_key
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create the aiohttp session."""
        if self._session is None or self._session.closed:
            headers = {"Accept": "application/json"}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            self._session = aiohttp.ClientSession(headers=headers)
        return self._session

    async def close(self) -> None:
        """Close the client session."""
        if self._session and not self._session.closed:
            await self._session.close()

    async def _request(self, endpoint: str, params: Optional[dict] = None) -> dict:
        """Make a GET request to the API."""
        session = await self._get_session()
        url = f"{GAMMA_API_BASE}{endpoint}"

        try:
            async with session.get(url, params=params) as response:
                response.raise_for_status()
                return await response.json()
        except aiohttp.ClientError as e:
            logger.error(f"Polymarket API error: {e}")
            raise

    async def get_markets(
        self, category: Optional[str] = None, active_only: bool = True
    ) -> list[Market]:
        """Fetch markets from Polymarket.

        Args:
            category: Optional category filter (politics, crypto, sports, etc.)
            active_only: If True, only return active markets

        Returns:
            List of normalized Market objects
        """
        params = {"active": str(active_only).lower(), "limit": 100}

        # Add tag filter if category specified
        if category and category in CATEGORY_MAPPINGS:
            params["tag"] = CATEGORY_MAPPINGS[category][0]

        data = await self._request("/markets", params)
        markets = []

        for item in data:
            try:
                market = self._parse_market(item)
                if market:
                    markets.append(market)
            except Exception as e:
                logger.warning(f"Failed to parse Polymarket market: {e}")
                continue

        logger.info(f"Fetched {len(markets)} markets from Polymarket")
        return markets

    async def get_market_by_id(self, market_id: str) -> Optional[Market]:
        """Fetch a specific market by ID."""
        try:
            data = await self._request(f"/markets/{market_id}")
            return self._parse_market(data)
        except Exception as e:
            logger.error(f"Failed to fetch market {market_id}: {e}")
            return None

    def _parse_market(self, data: dict) -> Optional[Market]:
        """Parse API response into Market object."""
        # Extract prices - Polymarket uses outcome prices
        outcomes = data.get("outcomes", [])
        tokens = data.get("tokens", [])

        yes_price = 50.0  # Default to 50c if not found
        no_price = 50.0

        # Try to get prices from tokens (CLOB format)
        if tokens:
            for token in tokens:
                outcome = token.get("outcome", "").lower()
                price = token.get("price")
                if price is not None:
                    price_cents = float(price) * 100
                    if outcome == "yes":
                        yes_price = price_cents
                    elif outcome == "no":
                        no_price = price_cents

        # If tokens don't have prices, try outcomePrices
        if yes_price == 50.0 and outcomes:
            outcome_prices = data.get("outcomePrices")

            # outcomePrices can be a JSON string like '["0.45", "0.55"]'
            if isinstance(outcome_prices, str):
                try:
                    outcome_prices = json.loads(outcome_prices)
                except json.JSONDecodeError:
                    outcome_prices = None

            if outcome_prices and isinstance(outcome_prices, list):
                for i, outcome in enumerate(outcomes):
                    if i < len(outcome_prices):
                        try:
                            price_val = float(outcome_prices[i]) * 100
                            if outcome.lower() == "yes" or i == 0:
                                yes_price = price_val
                            else:
                                no_price = price_val
                        except (ValueError, TypeError):
                            continue

        # Ensure prices sum to approximately 100 (accounting for spread)
        if yes_price + no_price < 90:
            no_price = 100 - yes_price

        condition_id = data.get("conditionId", data.get("id", ""))
        slug = data.get("slug", condition_id)

        return Market(
            id=condition_id,
            title=data.get("question", data.get("title", "Unknown")),
            platform=Platform.POLYMARKET,
            category=self._extract_category(data),
            yes_price=yes_price,
            no_price=no_price,
            url=f"https://polymarket.com/event/{slug}",
            volume=data.get("volume"),
            end_date=None,  # Parse endDate if needed
        )

    def _extract_category(self, data: dict) -> str:
        """Extract category from market data."""
        tags = data.get("tags", [])
        if not tags:
            return "other"

        # Map first matching tag to our category
        for category, keywords in CATEGORY_MAPPINGS.items():
            for tag in tags:
                if tag.lower() in keywords:
                    return category

        return tags[0].lower() if tags else "other"

    async def __aenter__(self):
        """Async context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
