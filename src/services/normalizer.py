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


def format_inr(number: int | float) -> str:
    """Format an integer in Indian numbering system: 1,75,000 or 40,000."""
    try:
        val = int(number)
    except (ValueError, TypeError):
        return str(number)

    s = str(abs(val))
    if len(s) <= 3:
        formatted = s
    else:
        last3 = s[-3:]
        rest = s[:-3]
        parts = []
        while len(rest) > 2:
            parts.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            parts.insert(0, rest)
        formatted = ",".join(parts) + "," + last3

    return f"-{formatted}" if val < 0 else formatted


def _extract_from_structured_prizes(data: Any) -> Optional[str]:
    """Extract clean human-readable prize text from Unstop/platform prize lists or dicts."""
    items = data if isinstance(data, list) else [data]
    total_cash = 0
    has_certificates = False

    for item in items:
        if not isinstance(item, dict):
            continue
        cash = item.get("cash") or item.get("amount") or item.get("prize")
        if cash:
            try:
                total_cash += int(float(cash))
            except (ValueError, TypeError):
                pass
        if item.get("certificate"):
            has_certificates = True

    if total_cash > 0:
        return f"₹{format_inr(total_cash)}"
    if has_certificates:
        return "Certificates & Swags"
    return None


def normalize_prize(prize_input: Any) -> Optional[str]:
    """Clean and normalize prize pool into a human-readable string.

    Handles:
    - Lists of dicts: [{'cash': 40000, 'rank': 'Prize pool'}] -> '₹40,000'
    - Stringified JSON/dicts: "[{'id': 3889188, 'cash': 40000}]" -> '₹40,000'
    - Raw numeric amounts: 40000 or '40000' -> '₹40,000'
    - Text: 'INR 1,00,000' -> '₹1,00,000', '$10,000' -> '$10,000'
    """
    if not prize_input:
        return None

    # Handle Python list / dict directly
    if isinstance(prize_input, (list, dict)):
        return _extract_from_structured_prizes(prize_input)

    text = str(prize_input).strip()
    if not text or text.lower() in ("null", "none", "[]", "{}"):
        return None

    # Check if text is stringified Python list or JSON (like Unstop API response)
    if text.startswith(("[", "{")) and any(k in text for k in ("'cash'", '"cash"', "'rank'", '"rank"')):
        import ast
        try:
            parsed = ast.literal_eval(text)
            res = _extract_from_structured_prizes(parsed)
            if res:
                return res
        except Exception:
            pass

    # If pure digits: '40000'
    if text.isdigit():
        return f"₹{format_inr(int(text))}"

    cleaned = clean_text(text, max_len=120)
    if not cleaned:
        return None

    # If still contains raw dict/list artifacts, regex extract cash
    if cleaned.startswith(("[", "{")) and ("'id'" in cleaned or '"id"' in cleaned):
        cash_matches = re.findall(r"['\"]cash['\"]\s*:\s*(\d+)", cleaned)
        if cash_matches:
            total_cash = sum(int(c) for c in cash_matches)
            if total_cash > 0:
                return f"₹{format_inr(total_cash)}"
        return "Prize Pool Available"

    # Normalize INR mentions (e.g. INR, Rs., Rs, Rupees)
    cleaned = re.sub(r"\b(?:INR|Rupees)\b|Rs\.?", "₹", cleaned, flags=re.IGNORECASE)
    # Clean whitespace around currency symbol
    cleaned = re.sub(r"₹\s+", "₹", cleaned)
    return cleaned.strip()
