"""Configuration management for Hackathon Alert System 2.0.

Loads settings from environment variables and provides sensible defaults.
Zero third-party paid services or APIs.
"""
from __future__ import annotations
import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env file if present
load_dotenv()

# Base directories
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Database
DB_PATH = Path(os.getenv("DATABASE_PATH", str(DATA_DIR / "hackathons.db")))
JSON_EXPORT_PATH = DATA_DIR / "hackathons.json"

# Telegram Bot API Configuration
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
TELEGRAM_ENABLE_NOTIFICATIONS = os.getenv("TELEGRAM_ENABLE_NOTIFICATIONS", "false").lower() in ("true", "1", "yes")
# Default to Digest Mode (true) to prevent bulk message spam; set to false for individual alerts
TELEGRAM_DIGEST_MODE = os.getenv("TELEGRAM_DIGEST_MODE", "true").lower() in ("true", "1", "yes")
# Maximum alerts dispatched in a single scan (prevents phone notification flood)
MAX_ALERTS_PER_RUN = int(os.getenv("MAX_ALERTS_PER_RUN", "10"))

# HTTP & Scraping Settings
DEFAULT_TIMEOUT = int(os.getenv("SCRAPE_TIMEOUT", "25"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
USER_AGENT = os.getenv(
    "USER_AGENT",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 (StudentHackathonMonitor/2.0)"
)
REQUEST_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Cache-Control": "no-cache",
}

# Sources configuration file
SOURCES_FILE = BASE_DIR / "sources.json"

# Logging
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_FILE = DATA_DIR / "hackathon_alert.log"

