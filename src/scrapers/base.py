"""Base Scraper Architecture for Hackathon Alert System 2.0.

Provides robust HTTP session management, exponential backoff retries,
failure isolation, and standardized parsing interfaces.
"""
from __future__ import annotations
import abc
import requests
from typing import List, Optional, Any, Dict
from urllib3.util.retry import Retry
from requests.adapters import HTTPAdapter

from config import DEFAULT_TIMEOUT, MAX_RETRIES, REQUEST_HEADERS
from src.database.models import Hackathon
from src.utils.logger import setup_logger

logger = setup_logger("scraper_base")


class BaseScraper(abc.ABC):
    """Abstract base class for all platform scrapers."""

    def __init__(self, timeout: int = DEFAULT_TIMEOUT) -> None:
        self.timeout = timeout
        self.session = self._create_resilient_session()

    @property
    @abc.abstractmethod
    def name(self) -> str:
        """Name of the platform being scraped."""
        pass

    @property
    @abc.abstractmethod
    def source_url(self) -> str:
        """Base URL or entry point for the scraper."""
        pass

    @abc.abstractmethod
    def scrape(self) -> List[Hackathon]:
        """Execute the scraper and return a list of discovered Hackathon objects.

        Must never raise unhandled exceptions that crash the pipeline.
        """
        pass

    def _create_resilient_session(self) -> requests.Session:
        """Create a requests session with automated retries and standard headers."""
        session = requests.Session()
        session.headers.update(REQUEST_HEADERS)

        retries = Retry(
            total=MAX_RETRIES,
            backoff_factor=1.5,
            status_forcelist=[429, 500, 502, 503, 504],
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retries)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    def fetch_html(self, url: str, params: Optional[Dict[str, Any]] = None) -> Optional[str]:
        """Fetch URL content as HTML string with timeout and error isolation."""
        try:
            resp = self.session.get(url, params=params, timeout=self.timeout)
            if resp.status_code == 200:
                return resp.text
            logger.warning(f"[{self.name}] GET {url} returned HTTP {resp.status_code}")
            return None
        except requests.RequestException as exc:
            logger.error(f"[{self.name}] Network error requesting {url}: {exc}")
            return None

    def fetch_json(self, url: str, params: Optional[Dict[str, Any]] = None) -> Optional[Any]:
        """Fetch URL content as parsed JSON with timeout and error isolation."""
        try:
            resp = self.session.get(url, params=params, timeout=self.timeout)
            if resp.status_code == 200:
                return resp.json()
            logger.warning(f"[{self.name}] GET {url} returned HTTP {resp.status_code}")
            return None
        except (requests.RequestException, ValueError) as exc:
            logger.error(f"[{self.name}] Error fetching JSON from {url}: {exc}")
            return None

