"""Devfolio Scraper for Hackathon Alert System 2.0.

Collects hackathons from Devfolio using public API endpoints,
embedded Next.js state (__NEXT_DATA__), and HTML fallback.
"""
from __future__ import annotations
import json
import re
from typing import List, Optional, Dict, Any
from bs4 import BeautifulSoup

from src.scrapers.base import BaseScraper
from src.database.models import Hackathon
from src.services.normalizer import sanitize_url, detect_mode, clean_text, normalize_prize
from src.utils.date_parser import parse_date
from src.utils.logger import setup_logger

logger = setup_logger("devfolio_scraper")


class DevfolioScraper(BaseScraper):
    """Scrapes hackathons from Devfolio platform."""

    API_URL = "https://api.devfolio.co/api/hackathons"
    WEB_URL = "https://devfolio.co/hackathons"

    @property
    def name(self) -> str:
        return "Devfolio"

    @property
    def source_url(self) -> str:
        return self.WEB_URL

    def scrape(self) -> List[Hackathon]:
        """Scrape Devfolio hackathons using public API or Next.js state extraction."""
        logger.info("[Devfolio] Scraping hackathons...")
        
        # 1. Try public JSON API
        api_data = self.fetch_json(self.API_URL)
        if api_data:
            results = self.parse_api_response(api_data)
            if results:
                logger.info(f"[Devfolio] Extracted {len(results)} hackathons via API")
                return results

        # 2. Try fetching web page and extracting Next.js hydration data
        html = self.fetch_html(self.WEB_URL)
        if html:
            results = self.parse_next_data_or_html(html)
            if results:
                logger.info(f"[Devfolio] Extracted {len(results)} hackathons via HTML/Next.js")
                return results

        logger.warning("[Devfolio] No hackathons extracted from Devfolio")
        return []

    def parse_api_response(self, data: Any) -> List[Hackathon]:
        """Parse Devfolio REST API response."""
        hackathons: List[Hackathon] = []
        raw_items: List[Dict[str, Any]] = []

        if isinstance(data, list):
            raw_items = data
        elif isinstance(data, dict):
            # Typical structures: {"result": [...]}, {"hackathons": [...]}, or dict of slug: data
            if "result" in data and isinstance(data["result"], list):
                raw_items = data["result"]
            elif "hackathons" in data and isinstance(data["hackathons"], list):
                raw_items = data["hackathons"]
            elif "open_hackathons" in data and isinstance(data["open_hackathons"], list):
                raw_items.extend(data["open_hackathons"])
                raw_items.extend(data.get("upcoming_hackathons", []))

        for item in raw_items:
            try:
                hackathon = self._build_hackathon_from_dict(item)
                if hackathon:
                    hackathons.append(hackathon)
            except Exception as exc:
                logger.debug(f"[Devfolio] Failed to parse API item: {exc}")
                continue

        return hackathons

    def parse_next_data_or_html(self, html: str) -> List[Hackathon]:
        """Parse Devfolio page HTML looking for __NEXT_DATA__ or markup."""
        soup = BeautifulSoup(html, "html.parser")
        hackathons: List[Hackathon] = []

        # Check for __NEXT_DATA__ script
        next_script = soup.find("script", id="__NEXT_DATA__")
        if next_script and next_script.string:
            try:
                next_json = json.loads(next_script.string)
                page_props = next_json.get("props", {}).get("pageProps", {})
                hackathons_data = (
                    page_props.get("hackathons")
                    or page_props.get("dehydratedState", {}).get("queries", [{}])[0].get("state", {}).get("data")
                    or []
                )
                if isinstance(hackathons_data, list):
                    for item in hackathons_data:
                        h = self._build_hackathon_from_dict(item)
                        if h:
                            hackathons.append(h)
                    if hackathons:
                        return hackathons
            except Exception as e:
                logger.debug(f"[Devfolio] Next.js parsing error: {e}")

        # Fallback to HTML anchor search
        for a in soup.select("a[href*='.devfolio.co'], a[href*='/hackathons/']"):
            href = a.get("href", "")
            title = clean_text(a.get_text())
            if not title or len(title) < 4:
                continue
            reg_url = sanitize_url(href, base_url=self.WEB_URL)
            if not reg_url.endswith("/hackathons"):
                hackathons.append(
                    Hackathon(
                        name=title,
                        registration_url=reg_url,
                        source_platform="Devfolio",
                        mode="Unknown",
                        description=f"{title} on Devfolio",
                    )
                )

        return hackathons

    def _build_hackathon_from_dict(self, item: Dict[str, Any]) -> Optional[Hackathon]:
        """Convert a Devfolio dictionary to a Hackathon instance."""
        name = clean_text(item.get("name") or item.get("title"))
        if not name:
            return None

        slug = item.get("slug") or ""
        reg_url = item.get("hackathon_setting", {}).get("reg_url")
        if not reg_url:
            reg_url = f"https://{slug}.devfolio.co" if slug else item.get("url")
        if not reg_url:
            return None

        reg_url = sanitize_url(reg_url)

        # Dates
        starts_at = parse_date(item.get("starts_at") or item.get("start_date"))
        ends_at = parse_date(item.get("ends_at") or item.get("end_date"))
        reg_ends_at = parse_date(
            item.get("reg_ends_at")
            or item.get("registration_end_date")
            or starts_at
        )

        # Mode & Location
        is_online = item.get("is_online", False)
        location = clean_text(item.get("location") or item.get("city"))
        mode = "Online" if is_online else ("Offline" if location else detect_mode(str(item), default="Unknown"))

        # Prize & Organizer
        prizes = clean_text(item.get("prizes") or item.get("prize_pool") or item.get("total_prizes"))
        prize_pool = normalize_prize(prizes)

        desc = clean_text(item.get("tagline") or item.get("desc") or item.get("description"), max_len=500)
        organizer = clean_text(item.get("organizer_name") or item.get("organizer", {}).get("name") if isinstance(item.get("organizer"), dict) else item.get("organizer"))

        return Hackathon(
            name=name,
            registration_url=reg_url,
            official_url=reg_url,
            source_platform="Devfolio",
            organizer=organizer or "Devfolio Community",
            description=desc,
            registration_deadline=reg_ends_at,
            start_date=starts_at,
            end_date=ends_at,
            mode=mode,
            location=location or ("Online" if mode == "Online" else None),
            prize_pool=prize_pool,
            eligibility="Students and developers",
        )

