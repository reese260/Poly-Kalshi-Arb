"""Discord bot for arbitrage alerts and commands."""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from config.settings import Settings
from src.arbitrage.detector import ArbitrageDetector
from src.arbitrage.matcher import MarketMatcher
from src.clients.kalshi import KalshiClient
from src.clients.polymarket import PolymarketClient
from src.models.market import ArbitrageOpportunity, MarketPair

logger = logging.getLogger(__name__)


class ArbitrageBot(commands.Bot):
    """Discord bot for Polymarket-Kalshi arbitrage detection."""

    def __init__(self, settings: Settings):
        """Initialize the bot.

        Args:
            settings: Application settings
        """
        intents = discord.Intents.default()

        super().__init__(command_prefix="!", intents=intents)

        self.settings = settings
        self.alert_channel_id = settings.discord_channel_id

        # Initialize components
        self.poly_client: Optional[PolymarketClient] = None
        self.kalshi_client: Optional[KalshiClient] = None
        self.matcher = MarketMatcher()
        self.detector = ArbitrageDetector(settings.min_arb_threshold_percent)

        # State
        self.last_scan_time: Optional[datetime] = None
        self.cached_pairs: list[MarketPair] = []
        self.scan_task: Optional[asyncio.Task] = None

    async def setup_hook(self) -> None:
        """Called when the bot is starting up."""
        # Initialize API clients
        self.poly_client = PolymarketClient(self.settings.polymarket_api_key)

        try:
            private_key = self.settings.get_kalshi_private_key()
            self.kalshi_client = KalshiClient(
                self.settings.kalshi_api_key_id, private_key
            )
        except Exception as e:
            logger.warning(f"Failed to initialize Kalshi client: {e}")
            logger.warning("Kalshi features will be disabled")

        # Register commands
        await self._setup_commands()

        # Sync slash commands
        await self.tree.sync()
        logger.info("Slash commands synced")

    async def _setup_commands(self) -> None:
        """Set up slash commands."""

        @self.tree.command(name="status", description="Show bot status and last scan time")
        async def status_command(interaction: discord.Interaction):
            await self._handle_status(interaction)

        @self.tree.command(name="scan", description="Trigger an immediate market scan")
        async def scan_command(interaction: discord.Interaction):
            await self._handle_scan(interaction)

        @self.tree.command(name="watchlist", description="Show currently monitored market pairs")
        async def watchlist_command(interaction: discord.Interaction):
            await self._handle_watchlist(interaction)

        @self.tree.command(
            name="set-threshold", description="Set minimum arbitrage alert threshold"
        )
        @app_commands.describe(percent="Minimum profit percentage (e.g., 2.0)")
        async def set_threshold_command(
            interaction: discord.Interaction, percent: float
        ):
            await self._handle_set_threshold(interaction, percent)

        @self.tree.command(
            name="add-pair", description="Manually add a market pair mapping"
        )
        @app_commands.describe(
            poly_id="Polymarket market ID", kalshi_id="Kalshi market ticker"
        )
        async def add_pair_command(
            interaction: discord.Interaction, poly_id: str, kalshi_id: str
        ):
            await self._handle_add_pair(interaction, poly_id, kalshi_id)

    async def on_ready(self) -> None:
        """Called when the bot is ready."""
        logger.info(f"Logged in as {self.user} (ID: {self.user.id})")
        logger.info(f"Alert channel ID: {self.alert_channel_id}")

        # Start the scan loop
        self.scan_task = asyncio.create_task(self._scan_loop())

    async def close(self) -> None:
        """Clean up resources when shutting down."""
        if self.scan_task:
            self.scan_task.cancel()

        if self.poly_client:
            await self.poly_client.close()

        if self.kalshi_client:
            await self.kalshi_client.close()

        await super().close()

    async def _scan_loop(self) -> None:
        """Background task that periodically scans for arbitrage."""
        await self.wait_until_ready()

        while not self.is_closed():
            try:
                opportunities = await self._run_scan()
                if opportunities:
                    await self._send_alerts(opportunities)
            except Exception as e:
                logger.error(f"Error in scan loop: {e}")

            await asyncio.sleep(self.settings.scan_interval_seconds)

    async def _run_scan(self) -> list[ArbitrageOpportunity]:
        """Run a market scan and return opportunities."""
        logger.info("Starting market scan...")

        if not self.poly_client or not self.kalshi_client:
            logger.warning("API clients not initialized")
            return []

        all_poly_markets = []
        all_kalshi_markets = []

        # Fetch markets for each category
        for category in self.settings.categories_list:
            try:
                poly_markets = await self.poly_client.get_markets(category=category)
                all_poly_markets.extend(poly_markets)
            except Exception as e:
                logger.error(f"Failed to fetch Polymarket {category} markets: {e}")

            try:
                kalshi_markets = await self.kalshi_client.get_markets(category=category)
                all_kalshi_markets.extend(kalshi_markets)
            except Exception as e:
                logger.error(f"Failed to fetch Kalshi {category} markets: {e}")

        # Match markets
        self.cached_pairs = self.matcher.find_pairs(all_poly_markets, all_kalshi_markets)

        # Detect arbitrage
        opportunities = self.detector.analyze_pairs(self.cached_pairs)

        self.last_scan_time = datetime.now(timezone.utc)
        logger.info(
            f"Scan complete: {len(all_poly_markets)} Poly, {len(all_kalshi_markets)} Kalshi, "
            f"{len(self.cached_pairs)} pairs, {len(opportunities)} opportunities"
        )

        return opportunities

    async def _send_alerts(self, opportunities: list[ArbitrageOpportunity]) -> None:
        """Send Discord alerts for arbitrage opportunities."""
        channel = self.get_channel(self.alert_channel_id)
        if not channel:
            logger.error(f"Could not find alert channel {self.alert_channel_id}")
            return

        for opp in opportunities[:5]:  # Limit to top 5
            embed = self._create_opportunity_embed(opp)
            await channel.send(embed=embed)

    def _create_opportunity_embed(self, opp: ArbitrageOpportunity) -> discord.Embed:
        """Create a Discord embed for an arbitrage opportunity."""
        # Color based on profit (green gradient)
        if opp.profit_percent >= 5:
            color = discord.Color.green()
        elif opp.profit_percent >= 3:
            color = discord.Color.from_rgb(144, 238, 144)  # Light green
        else:
            color = discord.Color.from_rgb(255, 255, 0)  # Yellow

        embed = discord.Embed(
            title=f"Arbitrage Opportunity: {opp.profit_percent:.2f}% Profit",
            description=opp.pair.polymarket.title,
            color=color,
            timestamp=opp.timestamp,
        )

        embed.add_field(
            name="Strategy",
            value=opp.strategy,
            inline=False,
        )

        embed.add_field(
            name="Polymarket",
            value=f"{opp.poly_action}\n[View Market]({opp.pair.polymarket.url})",
            inline=True,
        )

        embed.add_field(
            name="Kalshi",
            value=f"{opp.kalshi_action}\n[View Market]({opp.pair.kalshi.url})",
            inline=True,
        )

        if opp.pair.match_confidence < 1.0:
            embed.set_footer(
                text=f"Match confidence: {opp.pair.match_confidence:.0%}"
            )

        return embed

    async def _handle_status(self, interaction: discord.Interaction) -> None:
        """Handle /status command."""
        embed = discord.Embed(
            title="Arbitrage Bot Status",
            color=discord.Color.blue(),
        )

        embed.add_field(
            name="Status",
            value="Online" if self.is_ready() else "Starting...",
            inline=True,
        )

        embed.add_field(
            name="Threshold",
            value=f"{self.detector.min_profit_threshold:.1f}%",
            inline=True,
        )

        if self.last_scan_time:
            embed.add_field(
                name="Last Scan",
                value=f"<t:{int(self.last_scan_time.timestamp())}:R>",
                inline=True,
            )

        embed.add_field(
            name="Monitored Pairs",
            value=str(len(self.cached_pairs)),
            inline=True,
        )

        embed.add_field(
            name="Categories",
            value=", ".join(self.settings.categories_list),
            inline=True,
        )

        embed.add_field(
            name="Scan Interval",
            value=f"{self.settings.scan_interval_seconds}s",
            inline=True,
        )

        await interaction.response.send_message(embed=embed)

    async def _handle_scan(self, interaction: discord.Interaction) -> None:
        """Handle /scan command."""
        await interaction.response.defer()

        opportunities = await self._run_scan()

        if opportunities:
            embed = discord.Embed(
                title=f"Scan Complete: {len(opportunities)} Opportunities Found",
                color=discord.Color.green(),
            )

            for opp in opportunities[:5]:
                embed.add_field(
                    name=f"{opp.profit_percent:.2f}% - {opp.pair.polymarket.title[:50]}",
                    value=f"{opp.poly_action} | {opp.kalshi_action}",
                    inline=False,
                )

            await interaction.followup.send(embed=embed)
        else:
            await interaction.followup.send(
                f"Scan complete. No opportunities above {self.detector.min_profit_threshold}% threshold."
            )

    async def _handle_watchlist(self, interaction: discord.Interaction) -> None:
        """Handle /watchlist command."""
        if not self.cached_pairs:
            await interaction.response.send_message(
                "No market pairs are currently being monitored. Run /scan first."
            )
            return

        embed = discord.Embed(
            title=f"Monitored Market Pairs ({len(self.cached_pairs)})",
            color=discord.Color.blue(),
        )

        for pair in self.cached_pairs[:10]:  # Limit to 10
            conf = f" ({pair.match_confidence:.0%})" if pair.match_confidence < 1.0 else ""
            embed.add_field(
                name=pair.polymarket.title[:60],
                value=(
                    f"Poly YES: {pair.polymarket.yes_price:.1f}c | "
                    f"Kalshi YES: {pair.kalshi.yes_price:.1f}c{conf}"
                ),
                inline=False,
            )

        if len(self.cached_pairs) > 10:
            embed.set_footer(text=f"Showing 10 of {len(self.cached_pairs)} pairs")

        await interaction.response.send_message(embed=embed)

    async def _handle_set_threshold(
        self, interaction: discord.Interaction, percent: float
    ) -> None:
        """Handle /set-threshold command."""
        if percent < 0 or percent > 100:
            await interaction.response.send_message(
                "Threshold must be between 0 and 100 percent."
            )
            return

        self.detector.set_threshold(percent)
        await interaction.response.send_message(
            f"Arbitrage alert threshold set to {percent:.1f}%"
        )

    async def _handle_add_pair(
        self, interaction: discord.Interaction, poly_id: str, kalshi_id: str
    ) -> None:
        """Handle /add-pair command."""
        self.matcher.add_mapping(poly_id, kalshi_id)
        await interaction.response.send_message(
            f"Added market pair mapping:\n"
            f"Polymarket: `{poly_id}`\n"
            f"Kalshi: `{kalshi_id}`"
        )
