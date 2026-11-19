"""Unit tests for SQLite database operations and integrity."""
import json
import sqlite3
import pytest
from pathlib import Path
from src.database.db import Database
from src.database.models import Hackathon


@pytest.fixture
def temp_db(tmp_path: Path):
    db_file = tmp_path / "test_hackathons.db"
    return Database(db_path=db_file)


def test_database_initialization(temp_db: Database):
    assert temp_db.db_path.exists()
    with temp_db.get_connection() as conn:
        cursor = conn.execute("PRAGMA integrity_check;")
        assert cursor.fetchone()[0] == "ok"
        cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = {row[0] for row in cursor.fetchall()}
        assert "hackathons" in tables
        assert "scan_logs" in tables


def test_upsert_new_and_duplicate(temp_db: Database):
    h = Hackathon(
        name="AI Global Hackathon 2026",
        registration_url="https://example.com/ai-hack",
        source_platform="Devfolio",
        organizer="Tech Org",
        registration_deadline="2026-11-25",
        prize_pool="₹1,00,000",
    )
    # 1. Insert new
    saved, is_new, is_updated = temp_db.upsert_hackathon(h, "ai global hackathon 2026")
    assert is_new is True
    assert is_updated is False
    assert saved.id is not None
    assert saved.notification_sent is False

    # 2. Duplicate exact insert (no changes)
    saved2, is_new2, is_updated2 = temp_db.upsert_hackathon(h, "ai global hackathon 2026")
    assert is_new2 is False
    assert is_updated2 is False
    assert saved2.id == saved.id

    # 3. Update existing item (extended deadline)
    h_updated = Hackathon(
        name="AI Global Hackathon 2026",
        registration_url="https://example.com/ai-hack",
        source_platform="Devfolio",
        organizer="Tech Org",
        registration_deadline="2026-12-05",  # Changed!
        prize_pool="₹1,50,000",             # Changed!
    )
    saved3, is_new3, is_updated3 = temp_db.upsert_hackathon(h_updated, "ai global hackathon 2026")
    assert is_new3 is False
    assert is_updated3 is True
    assert saved3.registration_deadline == "2026-12-05"


def test_notifications_tracking(temp_db: Database):
    h1 = Hackathon(
        name="Hackathon 1",
        registration_url="https://example.com/h1",
        source_platform="MLH",
    )
    h2 = Hackathon(
        name="Hackathon 2",
        registration_url="https://example.com/h2",
        source_platform="Unstop",
    )
    temp_db.upsert_hackathon(h1, "hackathon 1")
    temp_db.upsert_hackathon(h2, "hackathon 2")

    unnotified = temp_db.get_unnotified_hackathons()
    assert len(unnotified) == 2

    # Mark h1 as notified
    temp_db.mark_as_notified([unnotified[0].id])
    remaining = temp_db.get_unnotified_hackathons()
    assert len(remaining) == 1
    assert remaining[0].name == "Hackathon 2"


def test_export_to_json(temp_db: Database, tmp_path: Path):
    h = Hackathon(
        name="JSON Export Test Hackathon",
        registration_url="https://example.com/export-test",
        source_platform="Hack2skill",
    )
    temp_db.upsert_hackathon(h, "json export test hackathon")

    export_file = tmp_path / "export.json"
    temp_db.export_to_json(export_file)

    assert export_file.exists()
    data = json.loads(export_file.read_text(encoding="utf-8"))
    assert len(data) == 1
    assert data[0]["name"] == "JSON Export Test Hackathon"
    assert data[0]["content_hash"] is not None


def test_log_scan(temp_db: Database):
    temp_db.log_scan(
        platform="MLH",
        status="SUCCESS",
        items_found=15,
        new_items=3,
        error_message=None,
    )
    with temp_db.get_connection() as conn:
        cursor = conn.execute("SELECT * FROM scan_logs")
        row = cursor.fetchone()
        assert row["platform"] == "MLH"
        assert row["status"] == "SUCCESS"
        assert row["items_found"] == 15
        assert row["new_items"] == 3

