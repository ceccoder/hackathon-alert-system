"""Unit tests for normalizer and date parser services."""
from src.services.normalizer import (
    normalize_title,
    sanitize_url,
    detect_mode,
    clean_text,
    normalize_prize,
)
from src.utils.date_parser import parse_date, is_future_date


def test_normalize_title():
    assert normalize_title("HackMIT 2026!") == "hackmit 2026"
    assert normalize_title("  AI_Innovation-Challenge   2026  ") == "ai innovation challenge 2026"
    assert normalize_title("ETHIndia & Friends: 2026") == "ethindia friends 2026"
    assert normalize_title("") == ""
    assert normalize_title(None) == ""


def test_sanitize_url():
    # Strips UTM params and tracking
    raw = "https://example.com/hackathon/?utm_source=twitter&utm_medium=social&utm_campaign=launch"
    assert sanitize_url(raw) == "https://example.com/hackathon"

    # Resolves relative URLs
    assert sanitize_url("/events/ai-hack", base_url="https://college.edu/") == "https://college.edu/events/ai-hack"

    # Strips trailing slash on non-root paths and fragments
    assert sanitize_url("https://devfolio.co/hackathons/#overview") == "https://devfolio.co/hackathons"

    # Preserves non-tracking query parameters
    assert sanitize_url("https://example.com/search?category=ai&utm_source=mlh") == "https://example.com/search?category=ai"


def test_detect_mode():
    assert detect_mode("Fully virtual online hackathon from home") == "Online"
    assert detect_mode("In-person offline hackathon at Main Campus venue") == "Offline"
    assert detect_mode("Hybrid event: attend online or in-person") == "Hybrid"
    assert detect_mode("Unspecified modality", default="Unknown") == "Unknown"


def test_clean_text():
    html_input = "<p>Join <b>Hackathon 2026</b> &amp; build AI &gt; apps.</p>"
    cleaned = clean_text(html_input)
    assert cleaned == "Join Hackathon 2026 & build AI > apps."
    assert clean_text(None) is None
    assert clean_text("   ") is None


def test_normalize_prize():
    assert normalize_prize("INR 1,00,000") == "₹1,00,000"
    assert normalize_prize("Rs. 50,000 Cash") == "₹50,000 Cash"
    assert normalize_prize("$10,000 USD") == "$10,000 USD"
    assert normalize_prize(None) is None

    # Structured Unstop prize dictionary / list
    unstop_raw = [{'id': 3889188, 'rank': 'Prize pool', 'cash': 40000, 'currency': 'fa-rupee', 'certificate': 0}]
    assert normalize_prize(unstop_raw) == "₹40,000"

    # Stringified list of dicts (like CircuitX case)
    unstop_str = "[{'id': 3889188, 'rank': 'Prize pool', 'cash': 40000, 'currency': 'fa-rupee', 'certificate': 0}]"
    assert normalize_prize(unstop_str) == "₹40,000"

    # Multiple prizes sum up
    multi_prizes = "[{'rank': '1st', 'cash': 30000}, {'rank': '2nd', 'cash': 20000}]"
    assert normalize_prize(multi_prizes) == "₹50,000"

    # Plain digits
    assert normalize_prize("175000") == "₹1,75,000"


def test_parse_date():
    # Standard ISO formats
    assert parse_date("2026-11-25") == "2026-11-25"
    assert parse_date("2026-11-25T18:30:00Z") == "2026-11-25"

    # Common readable formats
    assert parse_date("25 Nov 2026") == "2026-11-25"
    assert parse_date("November 25, 2026") == "2026-11-25"
    assert parse_date("25th November 2026") == "2026-11-25"

    # Date ranges (picks first date)
    assert parse_date("Nov 25 - Nov 27, 2026") == "2026-11-25"

    # Timestamps (milliseconds)
    # 1795564800000 -> 2026-11-25 in UTC
    assert parse_date(1795564800000) is not None

    # Invalid returns None without raising exception
    assert parse_date("Not a date") is None
    assert parse_date(None) is None

