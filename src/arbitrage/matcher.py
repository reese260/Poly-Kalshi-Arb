"""Market matching logic to pair similar markets across platforms."""

import json
import logging
import re
from pathlib import Path
from typing import Optional

from src.models.market import Market, MarketPair, Platform

logger = logging.getLogger(__name__)

# Path to manual market pair mappings
MAPPINGS_FILE = Path("market_mappings.json")


class MarketMatcher:
    """Matches markets across Polymarket and Kalshi."""

    def __init__(self, mappings_file: Optional[Path] = None):
        """Initialize the matcher.

        Args:
            mappings_file: Optional path to JSON file with manual market mappings
        """
        self.mappings_file = mappings_file or MAPPINGS_FILE
        self.manual_mappings: dict[str, str] = {}  # poly_id -> kalshi_id
        self._load_mappings()

    def _load_mappings(self) -> None:
        """Load manual market mappings from file."""
        if self.mappings_file.exists():
            try:
                with open(self.mappings_file) as f:
                    data = json.load(f)
                    self.manual_mappings = data.get("mappings", {})
                    logger.info(f"Loaded {len(self.manual_mappings)} manual mappings")
            except Exception as e:
                logger.warning(f"Failed to load mappings file: {e}")

    def save_mappings(self) -> None:
        """Save current mappings to file."""
        try:
            with open(self.mappings_file, "w") as f:
                json.dump({"mappings": self.manual_mappings}, f, indent=2)
            logger.info(f"Saved {len(self.manual_mappings)} mappings")
        except Exception as e:
            logger.error(f"Failed to save mappings: {e}")

    def add_mapping(self, poly_id: str, kalshi_id: str) -> None:
        """Add a manual market pair mapping.

        Args:
            poly_id: Polymarket market ID
            kalshi_id: Kalshi market ticker
        """
        self.manual_mappings[poly_id] = kalshi_id
        self.save_mappings()

    def remove_mapping(self, poly_id: str) -> bool:
        """Remove a manual mapping.

        Args:
            poly_id: Polymarket market ID

        Returns:
            True if mapping was removed, False if not found
        """
        if poly_id in self.manual_mappings:
            del self.manual_mappings[poly_id]
            self.save_mappings()
            return True
        return False

    def find_pairs(
        self, poly_markets: list[Market], kalshi_markets: list[Market]
    ) -> list[MarketPair]:
        """Find matching market pairs across platforms.

        Args:
            poly_markets: List of Polymarket markets
            kalshi_markets: List of Kalshi markets

        Returns:
            List of matched MarketPair objects
        """
        pairs = []

        # Index Kalshi markets by ID for quick lookup
        kalshi_by_id = {m.id: m for m in kalshi_markets}

        # First, match using manual mappings
        for poly in poly_markets:
            if poly.id in self.manual_mappings:
                kalshi_id = self.manual_mappings[poly.id]
                if kalshi_id in kalshi_by_id:
                    pairs.append(
                        MarketPair(
                            polymarket=poly,
                            kalshi=kalshi_by_id[kalshi_id],
                            match_confidence=1.0,
                        )
                    )

        # Track matched markets to avoid duplicates
        matched_poly_ids = {p.polymarket.id for p in pairs}
        matched_kalshi_ids = {p.kalshi.id for p in pairs}

        # Then, try fuzzy matching for remaining markets
        for poly in poly_markets:
            if poly.id in matched_poly_ids:
                continue

            best_match = None
            best_score = 0.0

            for kalshi in kalshi_markets:
                if kalshi.id in matched_kalshi_ids:
                    continue

                # Only match within same category
                if poly.category != kalshi.category:
                    continue

                score = self._calculate_similarity(poly.title, kalshi.title)
                if score > best_score and score >= 0.7:  # 70% threshold
                    best_score = score
                    best_match = kalshi

            if best_match:
                pairs.append(
                    MarketPair(
                        polymarket=poly,
                        kalshi=best_match,
                        match_confidence=best_score,
                    )
                )
                matched_kalshi_ids.add(best_match.id)

        logger.info(f"Found {len(pairs)} market pairs")
        return pairs

    def _calculate_similarity(self, title1: str, title2: str) -> float:
        """Calculate similarity score between two market titles.

        Args:
            title1: First title
            title2: Second title

        Returns:
            Similarity score from 0 to 1
        """
        # Normalize titles
        t1 = self._normalize_title(title1)
        t2 = self._normalize_title(title2)

        # Extract key tokens
        tokens1 = set(t1.split())
        tokens2 = set(t2.split())

        # Remove common stop words
        stop_words = {
            "will",
            "the",
            "a",
            "an",
            "to",
            "in",
            "on",
            "at",
            "by",
            "for",
            "of",
            "be",
            "is",
            "are",
            "was",
            "were",
            "win",
            "wins",
            "winning",
        }
        tokens1 = tokens1 - stop_words
        tokens2 = tokens2 - stop_words

        if not tokens1 or not tokens2:
            return 0.0

        # Jaccard similarity
        intersection = len(tokens1 & tokens2)
        union = len(tokens1 | tokens2)

        base_score = intersection / union if union > 0 else 0.0

        # Boost score if key entities match (names, numbers, dates)
        entity_boost = self._entity_match_boost(t1, t2)

        return min(1.0, base_score + entity_boost)

    def _normalize_title(self, title: str) -> str:
        """Normalize a market title for comparison."""
        # Convert to lowercase
        title = title.lower()

        # Remove punctuation except numbers
        title = re.sub(r"[^\w\s]", " ", title)

        # Normalize whitespace
        title = " ".join(title.split())

        return title

    def _entity_match_boost(self, t1: str, t2: str) -> float:
        """Calculate boost based on matching key entities."""
        boost = 0.0

        # Extract numbers
        nums1 = set(re.findall(r"\d+", t1))
        nums2 = set(re.findall(r"\d+", t2))
        if nums1 and nums2 and nums1 == nums2:
            boost += 0.15

        # Common political figures (expand as needed)
        political_names = [
            "trump",
            "biden",
            "harris",
            "desantis",
            "newsom",
            "obama",
            "pelosi",
            "mcconnell",
        ]
        for name in political_names:
            if name in t1 and name in t2:
                boost += 0.2
                break

        # Common crypto terms
        crypto_terms = ["bitcoin", "btc", "ethereum", "eth", "solana", "sol"]
        for term in crypto_terms:
            if term in t1 and term in t2:
                boost += 0.15
                break

        # Sports teams (expand as needed)
        team_patterns = [
            "chiefs",
            "eagles",
            "49ers",
            "cowboys",
            "lakers",
            "celtics",
            "yankees",
            "dodgers",
        ]
        for team in team_patterns:
            if team in t1 and team in t2:
                boost += 0.2
                break

        return boost
