"""Robust date parsing and normalization utility for Hackathon Alert System 2.0.

Normalizes diverse date formats into clean ISO 8601 strings (YYYY-MM-DD).
Handles relative dates, timestamps, date ranges, and common abbreviations.
"""
from __future__ import annotations
import re
from datetime import datetime, timezone, timedelta
from typing import Optional

MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}


def parse_date(date_str: Optional[str | int | float]) -> Optional[str]:
    """Parse various date string representations and return an ISO formatted date string (YYYY-MM-DD).

    Returns None if date cannot be determined. Never fabricates dates.
    """
    if date_str is None:
        return None

    # Handle numeric timestamp (seconds or milliseconds)
    if isinstance(date_str, (int, float)):
        try:
            # If greater than 10^11, it's likely milliseconds
            ts = date_str / 1000.0 if date_str > 1e11 else float(date_str)
            dt = datetime.fromtimestamp(ts, tz=timezone.utc)
            return dt.strftime("%Y-%m-%d")
        except Exception:
            return None

    text = str(date_str).strip()
    if not text:
        return None

    # Remove ordinals: 1st, 2nd, 3rd, 4th -> 1, 2, 3, 4
    cleaned = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", text, flags=re.IGNORECASE)

    # If it's a date range like "Nov 25 - Nov 27, 2026" or "25 - 27 Nov 2026",
    # for start date we want the first date, for end date caller can handle or we take first part
    if " - " in cleaned or " to " in cleaned:
        # Take the end or start depending on context; here we check if year is at the end
        parts = re.split(r"\s+(?:-|to)\s+", cleaned, maxsplit=1)
        # If year was at the end of the range, borrow it for the first part
        year_match = re.search(r"\b(20\d\d)\b", cleaned)
        year_suffix = f" {year_match.group(1)}" if year_match and not re.search(r"\b20\d\d\b", parts[0]) else ""
        res = parse_single_date(parts[0] + year_suffix)
        if res:
            return res
        return parse_single_date(parts[1])

    return parse_single_date(cleaned)


def parse_single_date(text: str) -> Optional[str]:
    """Parse a single date representation."""
    if not text:
        return None

    # Check for relative dates like "in 3 days", "3 days left", "today", "tomorrow"
    now_utc = datetime.now(timezone.utc)
    rel_match = re.search(r"(\d+)\s+days?\s*(?:left|remaining|from now)", text, re.IGNORECASE)
    if rel_match:
        days = int(rel_match.group(1))
        target = now_utc + timedelta(days=days)
        return target.strftime("%Y-%m-%d")

    if re.search(r"\btoday\b", text, re.IGNORECASE):
        return now_utc.strftime("%Y-%m-%d")
    if re.search(r"\btomorrow\b", text, re.IGNORECASE):
        return (now_utc + timedelta(days=1)).strftime("%Y-%m-%d")

    # Common standard formats
    formats = [
        "%Y-%m-%dT%H:%M:%S.%fZ",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
        "%d-%m-%Y",
        "%d/%m/%Y",
        "%m/%d/%Y",
        "%B %d, %Y",
        "%b %d, %Y",
        "%d %B %Y",
        "%d %b %Y",
        "%B %d %Y",
        "%b %d %Y",
        "%Y/%m/%d",
    ]

    for fmt in formats:
        try:
            dt = datetime.strptime(text.strip(), fmt)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue

    # Regex heuristic for Month Day Year (e.g. "November 25, 2026" or "Nov 25 2026")
    m = re.search(r"\b([A-Za-z]{3,9})\s+(\d{1,2}),?\s+(20\d\d)\b", text)
    if m:
        month_str, day_str, year_str = m.groups()
        month = MONTH_MAP.get(month_str.lower()[:3])
        if month:
            try:
                dt = datetime(int(year_str), month, int(day_str))
                return dt.strftime("%Y-%m-%d")
            except ValueError:
                pass

    # Regex heuristic for Day Month Year (e.g. "25 Nov 2026" or "25 November 2026")
    m2 = re.search(r"\b(\d{1,2})\s+([A-Za-z]{3,9})\s+(20\d\d)\b", text)
    if m2:
        day_str, month_str, year_str = m2.groups()
        month = MONTH_MAP.get(month_str.lower()[:3])
        if month:
            try:
                dt = datetime(int(year_str), month, int(day_str))
                return dt.strftime("%Y-%m-%d")
            except ValueError:
                pass

    return None


def is_future_date(date_str: Optional[str]) -> bool:
    """Check if the given ISO date (YYYY-MM-DD) is today or in the future."""
    if not date_str:
        return True  # If unknown, don't discard
    try:
        dt = datetime.strptime(date_str[:10], "%Y-%m-%d").date()
        return dt >= datetime.now(timezone.utc).date()
    except Exception:
        return True

