"""Unstop Scraper for Hackathon Alert System 2.0.

Scrapes hackathon opportunities from Unstop (formerly Dare2Compete)
using public API endpoints, Next.js hydration data, and HTML fallbacks.
"""
from __future__ import annotations
import json
from typing import List, Optional, Dict, Any
from bs4 import BeautifulSoup

from src.scrapers.base import BaseScraper
from src.database.models import Hackathon
from src.services.normalizer import sanitize_url, detect_mode, clean_text, normalize_prize
from src.utils.date_parser import parse_date
from src.utils.logger import setup_logger

logger = setup_logger("unstop_scraper")


class UnstopScraper(BaseScraper):
    """Scrapes hackathons from Unstop platform."""

    API_URL = "https://unstop.com/api/public/opportunity/search-result"
    WEB_URL = "https://unstop.com/hackathons"

    @property
    def name(self) -> str:
        return "Unstop"

    @property
    def source_url(self) -> str:
        return self.WEB_URL

    def scrape(self) -> List[Hackathon]:
        """Scrape Unstop hackathons via public search API or HTML."""
        logger.info("[Unstop] Scraping hackathons...")

        # 1. Try public search API
        params = {"opportunity": "hackathons", "per_page": 25, "page": 1}
        api_data = self.fetch_json(self.API_URL, params=params)
        if api_data:
            results = self.parse_api_response(api_data)
            if results:
                logger.info(f"[Unstop] Extracted {len(results)} hackathons via API")
                return results

        # 2. Try HTML page parsing
        html = self.fetch_html(self.WEB_URL)
        if html:
            results = self.parse_html_page(html)
            if results:
                logger.info(f"[Unstop] Extracted {len(results)} hackathons via HTML")
                return results

        logger.warning("[Unstop] No hackathons extracted from Unstop")
        return []

    def parse_api_response(self, data: Any) -> List[Hackathon]:
        """Parse Unstop search result API response."""
        hackathons: List[Hackathon] = []
        items = []

        if isinstance(data, dict):
            # API structure usually: {"data": {"data": [...]}} or {"data": [...]}
            d = data.get("data", {})
            if isinstance(d, dict) and "data" in d and isinstance(d["data"], list):
                items = d["data"]
            elif isinstance(d, list):
                items = d
            elif "opportunities" in data:
                items = data["opportunities"]

        for item in items:
            try:
                h = self._build_hackathon_from_dict(item)
                if h:
                    hackathons.append(h)
            except Exception as exc:
                logger.debug(f"[Unstop] Failed to parse API item: {exc}")
                continue

        return hackathons

    def parse_html_page(self, html: str) -> List[Hackathon]:
        """Parse Unstop web page HTML for JSON-LD or Next.js state."""
        soup = BeautifulSoup(html, "html.parser")
        hackathons: List[Hackathon] = []

        # Check __NEXT_DATA__
        next_script = soup.find("script", id="__NEXT_DATA__")
        if next_script and next_script.string:
            try:
                next_json = json.loads(next_script.string)
                props = next_json.get("props", {}).get("pageProps", {})
                opps = props.get("opportunities", {}).get("data", []) or props.get("initialData", {}).get("data", [])
                for item in opps:
                    h = self._build_hackathon_from_dict(item)
                    if h:
                        hackathons.append(h)
                if hackathons:
                    return hackathons
            except Exception as e:
                logger.debug(f"[Unstop] Next.js parse error: {e}")

        # JSON-LD fallback
        for node in soup.select('script[type="application/ld+json"]'):
            try:
                raw = json.loads(node.string or node.get_text())
                objects = raw if isinstance(raw, list) else raw.get("@graph", [raw]) if isinstance(raw, dict) else []
                for obj in objects:
                    if isinstance(obj, dict) and any("event" in str(t).lower() for t in (obj.get("@type") or [])):
                        name = clean_text(obj.get("name"))
                        url = obj.get("url") or obj.get("offers", {}).get("url")
                        if name and url:
                            hackathons.append(
                                Hackathon(
                                    name=name,
                                    registration_url=sanitize_url(url, base_url=self.WEB_URL),
                                    source_platform="Unstop",
                                    start_date=parse_date(obj.get("startDate")),
                                    registration_deadline=parse_date(obj.get("endDate")),
                                    description=clean_text(obj.get("description")),
                                )
                            )
            except Exception:
                continue

        return hackathons

    def _build_hackathon_from_dict(self, item: Dict[str, Any]) -> Optional[Hackathon]:
        """Convert an Unstop item dictionary into a Hackathon object."""
        title = clean_text(item.get("title"))
        if not title:
            return None

        seo_url = item.get("seo_url") or item.get("public_url")
        if seo_url:
            reg_url = f"https://unstop.com/{seo_url}" if not seo_url.startswith("http") else seo_url
        else:
            reg_url = item.get("url")
        if not reg_url:
            return None

        reg_url = sanitize_url(reg_url)

        # Dates
        deadline = parse_date(
            item.get("end_regn_dt")
            or item.get("regnRequirements", {}).get("end_regn_dt")
            or item.get("registration_end_date")
        )
        start_date = parse_date(item.get("start_date") or item.get("start_dt"))
        end_date = parse_date(item.get("end_date") or item.get("end_dt"))

        # Organizer
        org = item.get("organisation", {})
        organizer = clean_text(org.get("name") if isinstance(org, dict) else item.get("organisation"))

        # Mode & Location
        region = item.get("region", "")
        mode = detect_mode(str(region) + " " + str(item.get("filters", "")), default="Unknown")
        location = clean_text(region) if mode == "Offline" else ("Online" if mode == "Online" else None)

        # Prizes
        prizes = item.get("prizes") or item.get("prizes_total") or item.get("reward")
        prize_pool = normalize_prize(str(prizes)) if prizes else None

        desc = clean_text(item.get("seo_description") or item.get("short_desc"), max_len=500)
        eligibility = clean_text(item.get("eligibility") or item.get("eligible_to"))

        return Hackathon(
            name=title,
            registration_url=reg_url,
            official_url=reg_url,
            source_platform="Unstop",
            organizer=organizer or "Unstop Partner",
            description=desc,
            registration_deadline=deadline,
            start_date=start_date,
            end_date=end_date,
            mode=mode,
            location=location,
            eligibility=eligibility or "Engineering and college students",
            prize_pool=prize_pool,
        )

