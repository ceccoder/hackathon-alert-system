"""Major League Hacking (MLH) Scraper for Hackathon Alert System 2.0.

Scrapes official MLH season event listings for student hackathons.
"""
from __future__ import annotations
import re
from typing import List, Optional
from bs4 import BeautifulSoup
from urllib.parse import urljoin

from src.scrapers.base import BaseScraper
from src.database.models import Hackathon
from src.services.normalizer import sanitize_url, detect_mode, clean_text
from src.utils.date_parser import parse_date
from src.utils.logger import setup_logger

logger = setup_logger("mlh_scraper")


class MLHScraper(BaseScraper):
    """Scrapes Major League Hacking (MLH) official season hackathons."""

    SEASONS = ["2026", "2025"]

    @property
    def name(self) -> str:
        return "MLH"

    @property
    def source_url(self) -> str:
        return "https://mlh.io/seasons/2026/events"

    def scrape(self) -> List[Hackathon]:
        """Scrape hackathons from MLH current and upcoming season pages."""
        discovered: List[Hackathon] = []

        for season in self.SEASONS:
            season_url = f"https://mlh.io/seasons/{season}/events"
            logger.info(f"[MLH] Checking season listings at {season_url}...")
            html = self.fetch_html(season_url)
            if not html:
                continue

            items = self.parse_mlh_page(html, season_url, season)
            logger.info(f"[MLH] Found {len(items)} hackathons for season {season}")
            discovered.extend(items)

        return discovered

    def parse_mlh_page(self, html: str, page_url: str, season: str = "2026") -> List[Hackathon]:
        """Parse MLH season events page HTML into Hackathon objects."""
        soup = BeautifulSoup(html, "html.parser")
        hackathons: List[Hackathon] = []

        # MLH cards typically have class 'event-wrapper' or 'event'
        cards = soup.select(".event-wrapper, .event")
        if not cards:
            # Fallback for alternative MLH HTML markup
            cards = soup.select('div[itemtype*="Event"], .event-card')

        for card in cards:
            try:
                # Name
                name_elem = card.select_one(".event-name, h3, .title")
                if not name_elem:
                    continue
                name = clean_text(name_elem.get_text())
                if not name or len(name) < 3:
                    continue

                # Registration / Website link
                link_elem = card.select_one("a.event-link, a[href*='http'], a")
                raw_url = link_elem["href"] if link_elem and link_elem.get("href") else ""
                if not raw_url or raw_url.startswith(("javascript:", "#", "mailto:")):
                    continue
                reg_url = sanitize_url(raw_url, base_url=page_url)

                # Date parsing
                date_elem = card.select_one(".event-date, .date")
                raw_date = clean_text(date_elem.get_text()) if date_elem else ""
                # Append season year if missing in text
                if raw_date and not re.search(r"\b20\d\d\b", raw_date):
                    raw_date = f"{raw_date} {season}"
                start_date = parse_date(raw_date)

                # Location & Mode
                loc_elem = card.select_one(".event-location, .location")
                raw_loc = clean_text(loc_elem.get_text()) if loc_elem else "Online"
                mode = detect_mode(raw_loc, default="Offline")
                if "digital" in raw_loc.lower() or "worldwide" in raw_loc.lower():
                    mode = "Online"

                # Description & Organizer
                organizer = "Major League Hacking (MLH)"

                hackathon = Hackathon(
                    name=name,
                    registration_url=reg_url,
                    official_url=reg_url,
                    source_platform="MLH",
                    organizer=organizer,
                    description=f"{name} - MLH {season} Season Hackathon",
                    registration_deadline=start_date,  # MLH deadlines typically align with event start
                    start_date=start_date,
                    mode=mode,
                    location=raw_loc,
                    eligibility="Open to all students & recent graduates worldwide",
                    prize_pool=None,
                    domains="Software, Hardware, AI, Web3, Open Track",
                )
                hackathons.append(hackathon)

            except Exception as exc:
                logger.debug(f"[MLH] Failed to parse card: {exc}")
                continue

        return hackathons

