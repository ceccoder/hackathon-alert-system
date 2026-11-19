"""Generic and College/University Scraper for Hackathon Alert System 2.0.

Extensible scraper that monitors college, university, and community hackathon portals
configured in sources.json without modifying code.
Extracts Schema.org JSON-LD, OpenGraph data, and semantic HTML links.
"""
from __future__ import annotations
import json
import re
from typing import List, Optional, Dict, Any
from urllib.parse import urlparse
from bs4 import BeautifulSoup

from src.scrapers.base import BaseScraper
from src.database.models import Hackathon
from src.services.normalizer import sanitize_url, detect_mode, clean_text
from src.utils.date_parser import parse_date
from src.utils.logger import setup_logger

logger = setup_logger("generic_scraper")

KEYWORDS = (
    "hackathon",
    "hackathons",
    "hackfest",
    "ideathon",
    "coding challenge",
    "innovation challenge",
    "hack-",
    "devpost",
    "hack sprint",
)

IGNORED_URL_PATTERNS = (
    "about", "contact", "login", "signup", "terms", "privacy", "faq",
    "blog", "careers", "jobs", "team", "gallery", "sponsor"
)


class GenericCollegeScraper(BaseScraper):
    """Extensible scraper for college and university hackathon pages."""

    def __init__(self, name: str, url: str, organizer: Optional[str] = None) -> None:
        super().__init__()
        self._name = name
        self._url = url
        self._organizer = organizer or name

    @property
    def name(self) -> str:
        return self._name

    @property
    def source_url(self) -> str:
        return self._url

    def scrape(self) -> List[Hackathon]:
        """Scrape configured page for hackathon announcements."""
        logger.info(f"[{self.name}] Scraping page at {self.source_url}...")
        html = self.fetch_html(self.source_url)
        if not html:
            return []

        return self.parse_generic_page(html, self.source_url, self.name, self._organizer)

    @classmethod
    def parse_generic_page(
        cls, html: str, base_url: str, source_name: str, organizer: Optional[str] = None
    ) -> List[Hackathon]:
        """Parse generic HTML page extracting JSON-LD events and relevant hackathon links."""
        soup = BeautifulSoup(html, "html.parser")
        discovered: Dict[str, Hackathon] = {}

        # 1. Parse JSON-LD structured Event data
        for node in soup.select('script[type="application/ld+json"]'):
            try:
                raw = json.loads(node.string or node.get_text())
            except (json.JSONDecodeError, TypeError):
                continue

            objects = raw if isinstance(raw, list) else raw.get("@graph", [raw]) if isinstance(raw, dict) else []
            for obj in objects:
                if not isinstance(obj, dict):
                    continue
                types = obj.get("@type", [])
                types = [types] if isinstance(types, str) else types
                if not any("event" in str(t).lower() for t in types):
                    continue

                name = clean_text(obj.get("name"))
                url = obj.get("url") or obj.get("offers", {}).get("url")
                if not name or not url:
                    continue

                canonical_url = sanitize_url(str(url), base_url=base_url)
                start_date = parse_date(obj.get("startDate"))
                deadline = parse_date(obj.get("endDate") or start_date)
                loc_data = obj.get("location", {})
                loc_name = loc_data.get("name") if isinstance(loc_data, dict) else str(loc_data)
                mode = detect_mode(loc_name or "", default="Unknown")

                discovered[canonical_url] = Hackathon(
                    name=name,
                    registration_url=canonical_url,
                    official_url=canonical_url,
                    source_platform=source_name,
                    organizer=organizer or clean_text(obj.get("organizer", {}).get("name") if isinstance(obj.get("organizer"), dict) else source_name),
                    description=clean_text(obj.get("description")),
                    start_date=start_date,
                    registration_deadline=deadline,
                    mode=mode,
                    location=loc_name if mode != "Online" else "Online",
                    eligibility="Open to university / college students",
                )

        # 2. Heuristic search through anchor tags
        base_domain = urlparse(base_url).netloc.lower().removeprefix("www.")
        for a in soup.find_all("a", href=True):
            raw_href = a["href"].strip()
            title = clean_text(a.get_text()) or ""
            searchable = f"{title} {raw_href}".lower()

            # Must contain relevant keyword
            if not any(k in searchable for k in KEYWORDS):
                continue

            # Must not be an administrative/navigation link
            if any(ign in raw_href.lower() for ign in IGNORED_URL_PATTERNS):
                continue

            if raw_href.startswith(("mailto:", "javascript:", "tel:", "#")):
                continue

            canonical_url = sanitize_url(raw_href, base_url=base_url)
            if not canonical_url.startswith("http"):
                continue

            # Check if domain is external or internal
            href_domain = urlparse(canonical_url).netloc.lower().removeprefix("www.")
            if href_domain != base_domain and not any(k in title.lower() for k in KEYWORDS):
                # Skip external links unless anchor explicitly describes the hackathon
                continue

            if canonical_url not in discovered and len(title) >= 5:
                # Extract surrounding context for dates if available
                parent_text = a.parent.get_text(" ", strip=True) if a.parent else ""
                date_match = re.search(r"\b\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}\s+202\d\b", parent_text)
                deadline = parse_date(date_match.group(0)) if date_match else None
                mode = detect_mode(parent_text, default="Offline")

                discovered[canonical_url] = Hackathon(
                    name=title,
                    registration_url=canonical_url,
                    official_url=canonical_url,
                    source_platform=source_name,
                    organizer=organizer or source_name,
                    description=f"{title} - Announced by {source_name}",
                    registration_deadline=deadline,
                    mode=mode,
                    location=source_name if mode == "Offline" else "Online",
                    eligibility="Students and open participants",
                )

        return list(discovered.values())

