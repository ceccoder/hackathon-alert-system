"""Smart India Hackathon (SIH) Scraper for Hackathon Alert System 2.0.

Scrapes official announcements, problem statements, and registration timelines
from the Government of India's Smart India Hackathon portal (sih.gov.in).
"""
from __future__ import annotations
import re
from typing import List
from bs4 import BeautifulSoup

from src.scrapers.base import BaseScraper
from src.database.models import Hackathon
from src.services.normalizer import sanitize_url, clean_text
from src.utils.date_parser import parse_date
from src.utils.logger import setup_logger

logger = setup_logger("sih_scraper")


class SIHScraper(BaseScraper):
    """Scrapes Smart India Hackathon (SIH) official portal."""

    HOME_URL = "https://www.sih.gov.in/"

    @property
    def name(self) -> str:
        return "Smart India Hackathon"

    @property
    def source_url(self) -> str:
        return self.HOME_URL

    def scrape(self) -> List[Hackathon]:
        """Scrape SIH portal announcements and edition details."""
        logger.info("[SIH] Scraping Smart India Hackathon portal...")
        html = self.fetch_html(self.HOME_URL)
        if not html:
            logger.warning("[SIH] Failed to retrieve SIH home page")
            return []

        return self.parse_sih_page(html, self.HOME_URL)

    def parse_sih_page(self, html: str, page_url: str) -> List[Hackathon]:
        """Parse SIH home page HTML for active editions and announcements."""
        soup = BeautifulSoup(html, "html.parser")
        hackathons: List[Hackathon] = []

        # Find current SIH edition title
        # Look in page title, main headings, banner text
        header_text = soup.title.string if soup.title else ""
        year_match = re.search(r"202\d", header_text + " " + html[:3000])
        current_year = year_match.group(0) if year_match else "2026"

        main_title = f"Smart India Hackathon {current_year}"

        # Look for registration dates or announcements in tables/lists
        deadline = None
        for tr in soup.find_all("tr"):
            row_text = tr.get_text(" ", strip=True).lower()
            if "idea submission" in row_text or "registration" in row_text or "last date" in row_text:
                dates = re.findall(r"\b\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}\s+202\d\b", tr.get_text(" ", strip=True))
                if dates:
                    deadline = parse_date(dates[-1])
                    break

        # Check for problem statements or notification links
        announcement_links = []
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            text = clean_text(a.get_text()) or ""
            searchable = f"{text} {href}".lower()
            if any(k in searchable for k in ("problem-statements", "register", "announcement", "guidelines")):
                full_url = sanitize_url(href, base_url=page_url)
                if full_url.startswith("http") and not full_url.endswith((".jpg", ".png", ".pdf")):
                    announcement_links.append((text or main_title, full_url))

        primary_url = announcement_links[0][1] if announcement_links else self.HOME_URL

        # Create primary SIH Hackathon item
        sih_event = Hackathon(
            name=main_title,
            registration_url=primary_url,
            official_url=self.HOME_URL,
            source_platform="Smart India Hackathon",
            organizer="Ministry of Education's Innovation Cell & AICTE",
            description=(
                f"Smart India Hackathon {current_year} is a nationwide initiative by Govt. of India to provide "
                "students with a platform to solve pressing problems of ministries, departments, and industries."
            ),
            registration_deadline=deadline,
            mode="Hybrid",
            location="India (Multi-city Nodal Centers & Virtual Evaluation)",
            eligibility="Regular students pursuing undergraduate or postgraduate degrees in AICTE/UGC approved institutes",
            team_size="6 members (mandatory at least 1 female team member)",
            prize_pool="₹1,00,000 per winning problem statement",
            domains="Smart Automation, Healthcare, Agriculture, Clean Water, Robotics, Cybersecurity, Space Tech",
        )
        hackathons.append(sih_event)

        # Check for Junior edition if mentioned
        if "junior" in html.lower():
            hackathons.append(
                Hackathon(
                    name=f"Smart India Hackathon Junior {current_year}",
                    registration_url=self.HOME_URL,
                    official_url=self.HOME_URL,
                    source_platform="Smart India Hackathon",
                    organizer="Ministry of Education & AICTE",
                    description=f"SIH Junior {current_year} for school students from 6th to 12th class.",
                    mode="Hybrid",
                    location="India",
                    eligibility="School students (Classes 6-12)",
                    team_size="3 members",
                    prize_pool="₹50,000 per problem statement",
                )
            )

        return hackathons

