"""Unit tests for platform scrapers using fixtures and failure isolation."""
import json
from pathlib import Path
import pytest
from src.scrapers.mlh import MLHScraper
from src.scrapers.devfolio import DevfolioScraper
from src.scrapers.unstop import UnstopScraper
from src.scrapers.sih import SIHScraper
from src.scrapers.hack2skill import Hack2skillScraper
from src.scrapers.generic import GenericCollegeScraper
from src.scrapers import run_scrapers

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def test_mlh_scraper_fixture():
    html = (FIXTURES_DIR / "mlh_sample.html").read_text(encoding="utf-8")
    scraper = MLHScraper()
    items = scraper.parse_mlh_page(html, "https://mlh.io/seasons/2026/events", season="2026")

    assert len(items) == 2
    # Verify in-person hackathon
    mit = items[0]
    assert mit.name == "HackMIT 2026"
    assert mit.registration_url == "https://hackmit.org"
    assert mit.mode == "Offline"
    assert mit.location == "Cambridge, MA"
    assert mit.source_platform == "MLH"

    # Verify online hackathon
    ghw = items[1]
    assert ghw.name == "Global Hack Week: AI 2026"
    assert ghw.mode == "Online"


def test_devfolio_scraper_fixture():
    data = json.loads((FIXTURES_DIR / "devfolio_sample.json").read_text(encoding="utf-8"))
    scraper = DevfolioScraper()
    items = scraper.parse_api_response(data)

    assert len(items) == 2
    eth = items[0]
    assert eth.name == "ETHIndia 2026"
    assert eth.registration_url == "https://ethindia2026.devfolio.co"
    assert eth.mode == "Offline"
    assert eth.prize_pool == "₹25,00,000"
    assert eth.registration_deadline == "2026-11-20"

    web3 = items[1]
    assert web3.mode == "Online"
    assert web3.prize_pool == "$10,000"


def test_unstop_scraper_fixture():
    data = json.loads((FIXTURES_DIR / "unstop_sample.json").read_text(encoding="utf-8"))
    scraper = UnstopScraper()
    items = scraper.parse_api_response(data)

    assert len(items) == 2
    genai = items[0]
    assert genai.name == "National GenAI Hackathon 2026"
    assert "unstop.com/hackathons/national-genai-hackathon-2026-unstop" in genai.registration_url
    assert genai.mode == "Online"
    assert genai.prize_pool == "₹1,50,000"
    assert genai.registration_deadline == "2026-11-18"


def test_sih_scraper_fixture():
    html = (FIXTURES_DIR / "sih_sample.html").read_text(encoding="utf-8")
    scraper = SIHScraper()
    items = scraper.parse_sih_page(html, "https://www.sih.gov.in/")

    assert len(items) >= 1
    sih = items[0]
    assert sih.name == "Smart India Hackathon 2026"
    assert sih.mode == "Hybrid"
    assert sih.prize_pool == "₹1,00,000 per winning problem statement"
    assert sih.registration_deadline == "2026-09-30"


def test_hack2skill_scraper_fixture():
    html = (FIXTURES_DIR / "hack2skill_sample.html").read_text(encoding="utf-8")
    scraper = Hack2skillScraper()
    items = scraper.parse_hack2skill_page(html, "https://hack2skill.com/")

    assert len(items) == 1
    h = items[0]
    assert h.name == "Cloud Innovation Hackathon 2026"
    assert h.registration_url == "https://hack2skill.com/hackathons/cloud-innovate-2026"
    assert h.prize_pool == "₹2,00,000"
    assert h.registration_deadline == "2026-12-10"


def test_college_generic_scraper_fixture():
    html = (FIXTURES_DIR / "college_sample.html").read_text(encoding="utf-8")
    items = GenericCollegeScraper.parse_generic_page(
        html, base_url="https://college.edu/events", source_name="University Tech Society"
    )

    assert len(items) >= 1
    # Check Schema.org JSON-LD event extracted
    hackfest = next((x for x in items if "Hackfest" in x.name), None)
    assert hackfest is not None
    assert hackfest.registration_url == "https://college.edu/hackfest-2026"
    assert hackfest.start_date == "2026-11-28"
    assert hackfest.registration_deadline == "2026-11-29"

    # Check anchor heuristic fallback extracted
    ai_sprint = next((x for x in items if "AI Sprint" in x.name), None)
    assert ai_sprint is not None
    assert ai_sprint.registration_url == "https://college.edu/hackathons/ai-sprint"


def test_scraper_failure_isolation(monkeypatch, tmp_path):
    # If one scraper raises an exception, the pipeline must catch it, report it, and continue
    from src.database.models import Hackathon
    from src.scrapers.base import BaseScraper
    import src.scrapers as scrapers_module

    class BrokenScraper(BaseScraper):
        @property
        def name(self):
            return "BrokenPlatform"
        @property
        def source_url(self):
            return "https://broken.test"
        def scrape(self):
            raise ConnectionResetError("Simulated network crash")

    class WorkingScraper(BaseScraper):
        @property
        def name(self):
            return "WorkingPlatform"
        @property
        def source_url(self):
            return "https://working.test"
        def scrape(self):
            return [Hackathon(name="Test Hack", registration_url="https://working.test/1", source_platform="WorkingPlatform")]

    monkeypatch.setattr(scrapers_module, "get_standard_scrapers", lambda: [BrokenScraper(), WorkingScraper()])
    monkeypatch.setattr(scrapers_module, "load_custom_sources", lambda sources_file: [])

    all_items, report = run_scrapers()

    assert "BrokenPlatform" in report
    assert report["BrokenPlatform"]["status"] == "FAILED"
    assert "Simulated network crash" in report["BrokenPlatform"]["error"]

    assert "WorkingPlatform" in report
    assert report["WorkingPlatform"]["status"] == "SUCCESS"
    assert len(all_items) == 1
    assert all_items[0].name == "Test Hack"
