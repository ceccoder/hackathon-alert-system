"""Unit tests for composite deduplication and cross-platform matching."""
import pytest
from pathlib import Path
from src.database.db import Database
from src.database.models import Hackathon
from src.services.deduplicator import Deduplicator


@pytest.fixture
def db_and_dedup(tmp_path: Path):
    db_file = tmp_path / "test_dedup.db"
    db = Database(db_path=db_file)
    dedup = Deduplicator(db)
    return db, dedup


def test_exact_url_and_normalized_title_match(db_and_dedup):
    db, dedup = db_and_dedup

    h1 = Hackathon(
        name="HackMIT 2026",
        registration_url="https://hackmit.org",
        source_platform="MLH",
        organizer="MIT",
    )
    new_items, updated_items, unchanged = dedup.process_scraped_items([h1])
    assert len(new_items) == 1
    assert len(updated_items) == 0

    # Same URL with tracking parameters should be detected as duplicate
    h2 = Hackathon(
        name="HackMIT 2026",
        registration_url="https://hackmit.org?utm_source=twitter&ref=newsletter",
        source_platform="MLH",
        organizer="MIT",
    )
    new_items2, updated_items2, unchanged2 = dedup.process_scraped_items([h2])
    assert len(new_items2) == 0
    assert len(unchanged2) == 1


def test_cross_platform_duplicate_detection(db_and_dedup):
    db, dedup = db_and_dedup

    # Step 1: Discovered on Devfolio
    h_devfolio = Hackathon(
        name="ETHIndia 2026",
        registration_url="https://ethindia.devfolio.co",
        source_platform="Devfolio",
        organizer="Devfolio",
        prize_pool="₹25,00,000",
    )
    new1, _, _ = dedup.process_scraped_items([h_devfolio])
    assert len(new1) == 1

    # Step 2: Discovered on College portal with slightly different URL
    h_college = Hackathon(
        name="ETHIndia 2026 - Hackathon",  # Very high similarity
        registration_url="https://ethindia.devfolio.co/",
        source_platform="College Website",
        organizer="Devfolio Community",
    )
    is_dup, matched_id, reason = dedup.is_duplicate(h_college)
    assert is_dup is True
    assert "Exact URL match" in reason or "match" in reason.lower()


def test_in_batch_duplicate_prevention(db_and_dedup):
    db, dedup = db_and_dedup

    # Two items in the same batch with identical normalized title
    item1 = Hackathon(
        name="National AI Summit 2026",
        registration_url="https://ai-summit.org/register",
        source_platform="Unstop",
    )
    item2 = Hackathon(
        name="National AI Summit 2026!",
        registration_url="https://ai-summit.org/apply",
        source_platform="College Site",
    )

    new_items, _, _ = dedup.process_scraped_items([item1, item2])
    # Only one should be inserted
    assert len(new_items) == 1


def test_change_detection_on_deadline_update(db_and_dedup):
    db, dedup = db_and_dedup

    orig = Hackathon(
        name="Smart India Hackathon 2026",
        registration_url="https://www.sih.gov.in/register",
        source_platform="Smart India Hackathon",
        registration_deadline="2026-09-30",
        prize_pool="₹1,00,000",
    )
    new1, _, _ = dedup.process_scraped_items([orig])
    assert len(new1) == 1

    # Later scan discovers deadline was extended
    extended = Hackathon(
        name="Smart India Hackathon 2026",
        registration_url="https://www.sih.gov.in/register",
        source_platform="Smart India Hackathon",
        registration_deadline="2026-10-15",  # Extended!
        prize_pool="₹1,00,000",
    )
    new2, updated2, unchanged2 = dedup.process_scraped_items([extended])
    assert len(new2) == 0
    assert len(updated2) == 1
    assert updated2[0].registration_deadline == "2026-10-15"

