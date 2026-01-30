"""Kalshi API client for fetching market data."""

import base64
import logging
import time
from typing import Optional

import aiohttp
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

from src.models.market import Market, Platform

logger = logging.getLogger(__name__)

# Kalshi API base URL
KALSHI_API_BASE = "https://api.elections.kalshi.com/trade-api/v2"

# Category mappings from our categories to Kalshi categories
CATEGORY_MAPPINGS = {
    "politics": ["Politics"],
    "crypto": ["Crypto", "Financial"],
    "sports": ["Sports"],
    "entertainment": ["Entertainment", "Culture"],
}


class KalshiClient:
    """Async client for Kalshi Trading API with per-request signing."""

    def __init__(self, api_key_id: str, private_key_pem: str):
        """Initialize the client.

        Args:
            api_key_id: Kalshi API key ID
            private_key_pem: RSA private key in PEM format
        """
        self.api_key_id = api_key_id
        self.private_key = serialization.load_pem_private_key(
            private_key_pem.encode(), password=None
        )
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create the aiohttp session."""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers={
                    "User-Agent": "PolyKalshiArbBot/1.0",
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                }
            )
        return self._session

    async def close(self) -> None:
        """Close the client session."""
        if self._session and not self._session.closed:
            await self._session.close()

    def _sign_request(self, timestamp: int, method: str, path: str) -> str:
        """Sign a request using RSA-PSS with SHA-256.

        Args:
            timestamp: Unix timestamp in milliseconds
            method: HTTP method (GET, POST, etc.)
            path: Full API path (e.g., /trade-api/v2/markets)

        Returns:
            Base64-encoded signature
        """
        message = f"{timestamp}{method}{path}".encode()
        signature = self.private_key.sign(
            message,
            padding.PSS(
                mgf=padding.MGF1(hashes.SHA256()),
                salt_length=padding.PSS.DIGEST_LENGTH,
            ),
            hashes.SHA256(),
        )
        return base64.b64encode(signature).decode()

    def _get_auth_headers(self, method: str, path: str) -> dict:
        """Generate authentication headers for a request.

        Args:
            method: HTTP method
            path: API endpoint path (without base URL)

        Returns:
            Dict of authentication headers
        """
        timestamp = int(time.time() * 1000)
        # Sign with the full path including /trade-api/v2
        full_path = f"/trade-api/v2{path}"
        signature = self._sign_request(timestamp, method, full_path)

        return {
            "KALSHI-ACCESS-KEY": self.api_key_id,
            "KALSHI-ACCESS-SIGNATURE": signature,
            "KALSHI-ACCESS-TIMESTAMP": str(timestamp),
        }

    async def _request(
        self, method: str, endpoint: str, params: Optional[dict] = None
    ) -> dict:
        """Make a signed request to the API.

        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint (e.g., /markets)
            params: Optional query parameters

        Returns:
            JSON response as dict
        """
        session = await self._get_session()
        url = f"{KALSHI_API_BASE}{endpoint}"
        headers = self._get_auth_headers(method, endpoint)

        try:
            async with session.request(
                method, url, headers=headers, params=params
            ) as response:
                if response.status != 200:
                    text = await response.text()
                    logger.error(f"Kalshi API error {response.status}: {text[:200]}")
                    raise Exception(f"API request failed: {response.status}")

                return await response.json()

        except aiohttp.ClientError as e:
            logger.error(f"Kalshi request error: {e}")
            raise

    async def get_events(self, category: Optional[str] = None) -> list[dict]:
        """Fetch events from Kalshi.

        Args:
            category: Optional category filter

        Returns:
            List of event data dicts
        """
        params = {"status": "open", "limit": 100}

        if category and category in CATEGORY_MAPPINGS:
            params["category"] = CATEGORY_MAPPINGS[category][0]

        data = await self._request("GET", "/events", params)
        return data.get("events", [])

    async def get_markets(
        self, category: Optional[str] = None, active_only: bool = True
    ) -> list[Market]:
        """Fetch markets from Kalshi.

        Args:
            category: Optional category filter
            active_only: If True, only return active markets

        Returns:
            List of normalized Market objects
        """
        params = {"limit": 100}
        if active_only:
            params["status"] = "open"

        data = await self._request("GET", "/markets", params)
        logger.debug(f"Kalshi API response keys: {data.keys()}")
        logger.debug(f"Kalshi API full response: {str(data)[:500]}")
        markets_data = data.get("markets", [])
        logger.info(f"Kalshi raw markets count: {len(markets_data)}")
        if markets_data:
            logger.debug(f"First market sample: {markets_data[0]}")
        markets = []

        for item in markets_data:
            try:
                market = self._parse_market(item)
                if market:
                    # Filter by category if specified (based on parsed category)
                    if category and category not in market.category:
                        continue
                    markets.append(market)
            except Exception as e:
                logger.warning(f"Failed to parse Kalshi market: {e}")
                continue

        logger.info(f"Fetched {len(markets)} markets from Kalshi")
        return markets

    async def get_orderbook(self, ticker: str) -> dict:
        """Fetch orderbook for a specific market.

        Args:
            ticker: Market ticker

        Returns:
            Orderbook data with bids and asks
        """
        data = await self._request("GET", f"/markets/{ticker}/orderbook")
        return data.get("orderbook", {})

    def _parse_market(self, data: dict) -> Optional[Market]:
        """Parse API response into Market object."""
        ticker = data.get("ticker", "")
        event_ticker = data.get("event_ticker", "")

        # Get prices from yes/no bid/ask
        yes_bid = data.get("yes_bid", 0) or 0
        yes_ask = data.get("yes_ask", 100) or 100
        no_bid = data.get("no_bid", 0) or 0
        no_ask = data.get("no_ask", 100) or 100

        # Use mid-price for yes and no
        yes_price = (yes_bid + yes_ask) / 2
        no_price = (no_bid + no_ask) / 2

        # If we don't have good price data, use last price
        if yes_price == 50 and no_price == 50:
            last_price = data.get("last_price")
            if last_price:
                yes_price = last_price
                no_price = 100 - last_price

        # Extract category from ticker/event_ticker
        category = self._extract_category_from_ticker(event_ticker or ticker)

        return Market(
            id=ticker,
            title=data.get("title", data.get("subtitle", "Unknown")),
            platform=Platform.KALSHI,
            category=category,
            yes_price=yes_price,
            no_price=no_price,
            url=f"https://kalshi.com/markets/{ticker}",
            volume=data.get("volume"),
            end_date=None,
        )

    def _extract_category_from_ticker(self, ticker: str) -> str:
        """Extract category from Kalshi ticker prefix."""
        ticker_upper = ticker.upper()

        # Sports patterns
        sports_patterns = [
            "NBA", "NFL", "MLB", "NHL", "SOCCER", "SPORT", "GAME",
            "NCAA", "CFB", "CBB", "PGA", "UFC", "BOXING", "TENNIS"
        ]
        for pattern in sports_patterns:
            if pattern in ticker_upper:
                return "sports"

        # Crypto/Finance patterns
        crypto_patterns = ["BTC", "BITCOIN", "ETH", "CRYPTO", "COIN"]
        for pattern in crypto_patterns:
            if pattern in ticker_upper:
                return "crypto"

        # Politics patterns
        politics_patterns = [
            "PRES", "POTUS", "CONGRESS", "SENATE", "HOUSE", "GOV",
            "ELECT", "VOTE", "TRUMP", "BIDEN", "HARRIS", "POLITICAL"
        ]
        for pattern in politics_patterns:
            if pattern in ticker_upper:
                return "politics"

        return "other"

    async def __aenter__(self):
        """Async context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
