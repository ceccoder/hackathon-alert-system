"""Scraper registry and coordinator for Hackathon Alert System 2.0.

Provides failure-isolated execution across all configured platforms and custom sources.
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import List, Dict, Optional, Tuple

from config import SOURCES_FILE
from src.database.models import Hackathon
from src.scrapers.base import BaseScraper
from src.scrapers.mlh import MLHScraper
from src.scrapers.devfolio import DevfolioScraper
from src.scrapers.unstop import UnstopScraper
from src.scrapers.sih import SIHScraper
from src.scrapers.hack2skill import Hack2skillScraper
from src.scrapers.generic import GenericCollegeScraper
from src.utils.logger import setup_logger

logger = setup_logger("scrapers")


def get_standard_scrapers() -> List[BaseScraper]:
    """Instantiate built-in standard platform scrapers."""
    return [
        DevfolioScraper(),
        UnstopScraper(),
        MLHScraper(),
        SIHScraper(),
        Hack2skillScraper(),
    ]


def load_custom_sources(sources_path: Path = SOURCES_FILE) -> List[GenericCollegeScraper]:
    """Load additional college, university, and community sources from sources.json."""
    if not sources_path.exists():
        return []

    try:
        data = json.loads(sources_path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.error(f"Failed to load sources from {sources_path}: {exc}")
        return []

    custom_scrapers: List[GenericCollegeScraper] = []
    # Identify standard platform names to prevent duplicate scrapers
    standard_names = {"devfolio", "unstop", "mlh", "smart india hackathon", "hack2skill"}

    for entry in data:
        name = entry.get("name", "").strip()
        url = entry.get("url", "").strip()
        category = entry.get("category", "").lower()

        if not name or not url:
            continue

        # If it's a custom college or website, wrap with GenericCollegeScraper
        if name.lower() not in standard_names or category in ("college", "university", "custom"):
            custom_scrapers.append(
                GenericCollegeScraper(
                    name=name,
                    url=url,
                    organizer=entry.get("organizer", name),
                )
            )

    return custom_scrapers


def run_scrapers(
    target_platform: Optional[str] = None, sources_file: Path = SOURCES_FILE
) -> Tuple[List[Hackathon], Dict[str, Dict[str, Any]]]:
    """Execute all registered scrapers with strict failure isolation.

    Returns:
        (all_discovered_hackathons, status_report_dict)
    """
    scrapers: List[BaseScraper] = get_standard_scrapers()
    scrapers.extend(load_custom_sources(sources_file))

    # Filter by specific platform if requested
    if target_platform:
        scrapers = [
            s for s in scrapers if target_platform.lower() in s.name.lower()
        ]
        if not scrapers:
            logger.warning(f"No scraper found matching '{target_platform}'")
            return [], {}

    all_items: List[Hackathon] = []
    report: Dict[str, Dict[str, Any]] = {}

    logger.info(f"🚀 Starting scan across {len(scrapers)} scrapers...")

    for scraper in scrapers:
        try:
            logger.info(f"▶ Scanning [{scraper.name}]...")
            items = scraper.scrape()
            all_items.extend(items)
            report[scraper.name] = {
                "status": "SUCCESS",
                "items_found": len(items),
                "error": None,
            }
            logger.info(f"✔ [{scraper.name}] Discovered {len(items)} items")
        except Exception as exc:
            logger.error(f"❌ [{scraper.name}] Scraper failed: {exc}", exc_info=True)
            report[scraper.name] = {
                "status": "FAILED",
                "items_found": 0,
                "error": str(exc),
            }

    return all_items, report

