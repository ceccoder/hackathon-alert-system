"""Unit tests for Telegram notification service, message formatting, and retry logic."""
from unittest.mock import patch, MagicMock
import pytest
from src.database.models import Hackathon
from src.database.db import Database
from src.services.telegram import TelegramService


@pytest.fixture
def sample_hackathon():
    return Hackathon(
        id=42,
        name="AI Innovation Challenge 2026",
        organizer="ABC University",
        mode="Online",
        location="India",
        registration_deadline="2026-11-25",
        prize_pool="₹1,00,000",
        source_platform="Unstop",
        registration_url="https://unstop.com/hackathons/ai-innovation",
    )


def test_format_hackathon_alert(sample_hackathon):
    service = TelegramService(bot_token="test_token", chat_id="test_chat")
    text = service.format_hackathon_alert(sample_hackathon)

    assert "🚀 <b>NEW HACKATHON FOUND!</b>" in text
    assert "<b>Name:</b> AI Innovation Challenge 2026" in text
    assert "<b>Organizer:</b> ABC University" in text
    assert "<b>Mode:</b> Online" in text
    assert "<b>Location:</b> India" in text
    assert "<b>Registration Deadline:</b> 2026-11-25" in text
    assert "<b>Prize Pool:</b> ₹1,00,000" in text
    assert "<b>Source:</b> Unstop" in text
    assert '🔗 <b>Register:</b> <a href="https://unstop.com/hackathons/ai-innovation">' in text


def test_format_does_not_fabricate_missing_fields():
    # Only minimal fields provided
    minimal = Hackathon(
        name="Minimal Hack",
        registration_url="https://example.com/minimal",
        source_platform="MLH",
    )
    service = TelegramService()
    text = service.format_hackathon_alert(minimal)

    assert "<b>Name:</b> Minimal Hack" in text
    assert "Organizer:" not in text
    assert "Prize Pool:" not in text
    assert "Registration Deadline:" not in text


def test_digest_chunking():
    # Create 40 hackathons to test message length chunking
    hackathons = [
        Hackathon(
            id=i,
            name=f"Massive Hackathon Number {i:03d} with Detailed Long Description",
            registration_url=f"https://example.com/hack/{i}",
            source_platform="Devfolio",
            registration_deadline="2026-12-01",
            prize_pool="₹5,00,000",
            mode="Online",
        )
        for i in range(1, 41)
    ]
    service = TelegramService()
    chunks = service.format_digest_chunks(hackathons)

    assert len(chunks) >= 1
    for chunk in chunks:
        assert len(chunk) <= 4096


def test_telegram_dry_run_dispatch(sample_hackathon):
    service = TelegramService(bot_token="fake_token", chat_id="fake_chat", dry_run=True)
    count = service.dispatch_alerts([sample_hackathon])
    assert count == 1  # Processed without making HTTP calls


@patch("requests.post")
def test_telegram_live_send_mock(mock_post, sample_hackathon, tmp_path):
    mock_post.return_value = MagicMock(
        status_code=200,
        json=lambda: {"ok": True, "result": {"message_id": 999}},
    )
    db = Database(db_path=tmp_path / "test_tg.db")
    db.upsert_hackathon(sample_hackathon, "ai innovation challenge 2026")

    service = TelegramService(bot_token="12345:TOKEN", chat_id="123456", db=db, dry_run=False)
    count = service.dispatch_alerts([sample_hackathon])

    assert count == 1
    assert mock_post.called
    assert mock_post.call_args[1]["json"]["chat_id"] == "123456"

    # Verify marked as notified in DB
    unnotified = db.get_unnotified_hackathons()
    assert len(unnotified) == 0


@patch("requests.post")
def test_telegram_retry_on_429(mock_post):
    # First response: 429 rate limit with retry_after: 0.1
    # Second response: 200 OK
    resp_429 = MagicMock(
        status_code=429,
        json=lambda: {"parameters": {"retry_after": 0.05}},
    )
    resp_200 = MagicMock(
        status_code=200,
        json=lambda: {"ok": True, "result": {"message_id": 1001}},
    )
    mock_post.side_effect = [resp_429, resp_200]

    service = TelegramService(bot_token="12345:TOKEN", chat_id="123456")
    success = service._send_message("Test message")

    assert success is True
    assert mock_post.call_count == 2

