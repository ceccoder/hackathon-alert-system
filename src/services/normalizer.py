"""Data normalization service for Hackathon Alert System 2.0.

Cleans and standardizes titles, URLs, descriptions, event modes, and prizes.
Removes marketing tracking parameters (UTMs) and normalizes whitespace.
"""
from __future__ import annotations
import html
import re
from typing import Optional
from urllib.parse import urlparse, urlunparse, parse_qs, urlencode, urljoin


def normalize_title(title: Optional[str]) -> str:
    """Normalize a hackathon title for robust deduplication.

    Converts to lowercase, removes punctuation, unescapes entities, and collapses spaces.
    Example: 'AI Innovation Challenge 2026!' -> 'ai innovation challenge 2026'
    """
    if not title:
        return ""
    text = html.unescape(title)
    # Remove emojis and symbols, keep alphanumeric and spaces
    text = re.sub(r"[^\w\s-]", " ", text, flags=re.UNICODE)
    # Replace hyphens and underscores with spaces
    text = re.sub(r"[-_]+", " ", text)
    # Collapse whitespace and convert to lowercase
    text = re.sub(r"\s+", " ", text).strip().lower()
    return text


def sanitize_url(raw_url: str, base_url: str = "") -> str:
    """Sanitize and canonicalize a URL.

    - Resolves relative URLs against base_url
    - Strips marketing tracking parameters (utm_*, ref, etc.)
    - Removes fragments (#section) and trailing slashes
    - Lowercases scheme and hostname
    """
    if not raw_url:
        return ""

    raw_url = raw_url.strip()
    if base_url:
        raw_url = urljoin(base_url, raw_url)

    parsed = urlparse(raw_url)
    if not parsed.scheme or not parsed.netloc:
        return raw_url

    # Lowercase scheme and netloc (strip default port 80/443 if present)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()

    # Filter out tracking query parameters
    forbidden_params = {
        "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
        "ref", "source", "fbclid", "gclid", "yclid", "_ga", "_gl", "mc_cid", "mc_eid"
    }

    query_dict = parse_qs(parsed.query, keep_blank_values=False)
    filtered_query = {
        k: v for k, v in query_dict.items() if k.lower() not in forbidden_params
    }
    new_query = urlencode(filtered_query, doseq=True)

    # Normalize path: strip trailing slash so root and paths are consistent
    path = parsed.path.rstrip("/")

    # Build canonical URL without fragment
    canonical = urlunparse((scheme, netloc, path, parsed.params, new_query, ""))
    return canonical


def detect_mode(text: Optional[str], default: str = "Unknown") -> str:
    """Detect event mode (Online, Offline, Hybrid) from text description or metadata."""
    if not text:
        return default

    lower = text.lower()
    if any(k in lower for k in ("hybrid", "online & offline", "in-person and online")):
        return "Hybrid"
    if any(k in lower for k in ("online", "virtual", "remote", "digital", "from anywhere")):
        return "Online"
    if any(k in lower for k in ("offline", "in-person", "on-site", "in person", "physical", "campus", "venue")):
        return "Offline"

    return default


def clean_text(text: Optional[str], max_len: int = 1500) -> Optional[str]:
    """Clean arbitrary string: strip HTML tags, unescape entities, and truncate."""
    if not text:
        return None
    # Strip HTML tags
    cleaned = re.sub(r"<[^>]+>", " ", str(text))
    # Unescape HTML entities (&amp; -> &)
    cleaned = html.unescape(cleaned)
    # Collapse multiple whitespaces
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return None
    if len(cleaned) > max_len:
        return cleaned[:max_len].rsplit(" ", 1)[0] + "..."
    return cleaned


def normalize_prize(prize_str: Optional[str]) -> Optional[str]:
    """Clean and normalize prize pool strings.

    Examples: 'INR 1,00,000' -> '₹1,00,000', '100000' -> '₹1,00,000'
    """
    if not prize_str:
        return None
    text = clean_text(prize_str, max_len=100)
    if not text:
        return None
    # Normalize INR mentions (e.g. INR, Rs., Rs, Rupees)
    text = re.sub(r"\b(?:INR|Rupees)\b|Rs\.?", "₹", text, flags=re.IGNORECASE)
    # Clean whitespace around currency symbol
    text = re.sub(r"₹\s+", "₹", text)
    return text.strip()
