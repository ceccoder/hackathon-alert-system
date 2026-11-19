"""Hack2skill Scraper for Hackathon Alert System 2.0.

Scrapes tech challenges, university hackathons, and corporate competitions
from Hack2skill (hack2skill.com).
"""
from __future__ import annotations
import re
from typing import List
from bs4 import BeautifulSoup

from src.scrapers.base import BaseScraper
from src.database.models import Hackathon
from src.services.normalizer import sanitize_url, detect_mode, clean_text, normalize_prize
from src.utils.date_parser import parse_date
from src.utils.logger import setup_logger

logger = setup_logger("hack2skill_scraper")


class Hack2skillScraper(BaseScraper):
    """Scrapes hackathons from Hack2skill platform."""

    HOME_URL = "https://hack2skill.com/"

    @property
    def name(self) -> str:
        return "Hack2skill"

    @property
    def source_url(self) -> str:
        return self.HOME_URL

    def scrape(self) -> List[Hackathon]:
        """Scrape hackathons from Hack2skill."""
        logger.info("[Hack2skill] Scraping Hack2skill events...")
        html = self.fetch_html(self.HOME_URL)
        if not html:
            logger.warning("[Hack2skill] Failed to fetch Hack2skill home page")
            return []

        return self.parse_hack2skill_page(html, self.HOME_URL)

    def parse_hack2skill_page(self, html: str, base_url: str) -> List[Hackathon]:
        """Parse Hack2skill HTML content for hackathon cards."""
        soup = BeautifulSoup(html, "html.parser")
        hackathons: List[Hackathon] = []

        # Find event cards or event links
        cards = soup.select(".hackathon-card, .event-card, div[class*='card'], .challenge-box")

        for card in cards:
            try:
                title_elem = card.select_one("h3, h4, .title, .event-title")
                if not title_elem:
                    continue
                title = clean_text(title_elem.get_text())
                if not title or len(title) < 4:
                    continue

                link_elem = card.select_one("a[href*='hackathon'], a[href*='event'], a[href]")
                if not link_elem:
                    continue
                href = link_elem.get("href", "")
                reg_url = sanitize_url(href, base_url=base_url)
                if not reg_url.startswith("http") or reg_url.endswith("/"):
                    continue

                # Details: date, prize, mode
                card_text = card.get_text(" ", strip=True)
                date_match = re.search(r"\b\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}(?:\s+202\d)?\b", card_text)
                deadline = parse_date(date_match.group(0)) if date_match else None

                prize_match = re.search(r"(?:₹|Rs\.?|INR|\$)\s*[\d,]+(?:\s*(?:Lakh|Crore|k))?", card_text, re.IGNORECASE)
                prize_pool = normalize_prize(prize_match.group(0)) if prize_match else None

                mode = detect_mode(card_text, default="Online")

                hackathon = Hackathon(
                    name=title,
                    registration_url=reg_url,
                    official_url=reg_url,
                    source_platform="Hack2skill",
                    organizer="Hack2skill Community Partner",
                    description=f"{title} organized via Hack2skill",
                    registration_deadline=deadline,
                    mode=mode,
                    prize_pool=prize_pool,
                    eligibility="Open to students and developers",
                )
                hackathons.append(hackathon)

            except Exception as exc:
                logger.debug(f"[Hack2skill] Error parsing card: {exc}")
                continue

        # If specific cards were not found, search for generic anchor links matching keywords
        if not hackathons:
            for a in soup.find_all("a", href=True):
                href = a["href"].strip()
                title = clean_text(a.get_text())
                if not title or len(title) < 5:
                    continue
                if any(k in f"{title} {href}".lower() for k in ("hackathon", "innovation challenge", "hackathon-detail")):
                    reg_url = sanitize_url(href, base_url=base_url)
                    if reg_url.startswith("http"):
                        hackathons.append(
                            Hackathon(
                                name=title,
                                registration_url=reg_url,
                                source_platform="Hack2skill",
                                mode="Online",
                            )
                        )

        return hackathons

