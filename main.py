#!/usr/bin/env python3
"""Entry point for the Polymarket-Kalshi Arbitrage Bot."""

import asyncio
import logging
import sys
from pathlib import Path

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv

from config.settings import get_settings
from src.discord_bot.bot import ArbitrageBot


def setup_logging() -> None:
    """Configure logging for the application."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("bot.log"),
        ],
    )

    # Reduce noise from discord.py
    logging.getLogger("discord").setLevel(logging.WARNING)
    logging.getLogger("discord.http").setLevel(logging.WARNING)

    # Enable debug for Kalshi client to troubleshoot
    logging.getLogger("src.clients.kalshi").setLevel(logging.DEBUG)


def main() -> None:
    """Main entry point."""
    # Load environment variables from .env file
    load_dotenv()

    # Setup logging
    setup_logging()
    logger = logging.getLogger(__name__)

    logger.info("Starting Polymarket-Kalshi Arbitrage Bot")

    try:
        # Load settings
        settings = get_settings()
        logger.info(f"Monitoring categories: {settings.categories_list}")
        logger.info(f"Scan interval: {settings.scan_interval_seconds}s")
        logger.info(f"Alert threshold: {settings.min_arb_threshold_percent}%")

        # Create and run bot
        bot = ArbitrageBot(settings)
        bot.run(settings.discord_bot_token)

    except Exception as e:
        logger.exception(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
