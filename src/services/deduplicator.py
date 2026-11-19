"""Composite Deduplication and Change Detection Engine for Hackathon Alert System 2.0.

Prevents duplicate alerts across different platforms using multi-factor matching:
- Exact canonical URL matching
- Normalized title matching
- Fuzzy token/similarity matching
- Cross-platform duplicate resolution
- Change detection (updates to deadline, prize pool, or venue)
"""
from __future__ import annotations
import difflib
from typing import List, Tuple, Optional, Dict
from src.database.models import Hackathon
from src.database.db import Database
from src.services.normalizer import normalize_title, sanitize_url
from src.utils.logger import setup_logger

logger = setup_logger("deduplicator")

SIMILARITY_THRESHOLD = 0.85


class Deduplicator:
    """Detects duplicates and changes across platforms."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def is_duplicate(
        self, candidate: Hackathon, existing_records: Optional[List[Tuple[int, str, str, str]]] = None
    ) -> Tuple[bool, Optional[int], str]:
        """Check if candidate hackathon is a duplicate of an existing record.

        Returns: (is_duplicate, matched_id, match_reason)
        """
        candidate_norm_title = normalize_title(candidate.name)
        candidate_url = sanitize_url(candidate.registration_url)

        # 1. Exact URL match
        if existing_records is None:
            existing_records = self.db.get_all_normalized_titles()

        for rec_id, rec_norm_title, rec_organizer, rec_url in existing_records:
            # 1. Check exact registration URL
            if candidate_url and sanitize_url(rec_url) == candidate_url:
                return True, rec_id, "Exact URL match"

            # 2. Check exact normalized title
            if candidate_norm_title and rec_norm_title == candidate_norm_title:
                return True, rec_id, "Exact title match"

            # 3. Check core tokens match (ignoring generic words like 'hackathon', 'event')
            words_cand = set(candidate_norm_title.split())
            words_rec = set(rec_norm_title.split())
            generic_words = {"hackathon", "hackathons", "hack", "challenge", "event", "summit"}
            core_cand = words_cand - generic_words
            core_rec = words_rec - generic_words
            if core_cand and core_rec and core_cand == core_rec:
                return True, rec_id, "Core tokens match"

            # 4. Check fuzzy title similarity
            if candidate_norm_title and rec_norm_title:
                similarity = difflib.SequenceMatcher(
                    None, candidate_norm_title, rec_norm_title
                ).ratio()
                if similarity >= SIMILARITY_THRESHOLD:
                    return True, rec_id, f"Fuzzy title match ({similarity:.2f})"

        return False, None, ""

    def process_scraped_items(
        self, items: List[Hackathon]
    ) -> Tuple[List[Hackathon], List[Hackathon], List[Hackathon]]:
        """Process a list of scraped hackathons.

        Deduplicates within the batch and against the database.
        Detects brand new hackathons and updated existing hackathons.

        Returns: (new_items, updated_items, unchanged_items)
        """
        new_items: List[Hackathon] = []
        updated_items: List[Hackathon] = []
        unchanged_items: List[Hackathon] = []

        # Cache existing records for fast matching
        existing_records = self.db.get_all_normalized_titles()
        batch_seen_titles: Dict[str, Hackathon] = {}

        for item in items:
            # Ensure sanitized URL
            item.registration_url = sanitize_url(item.registration_url)
            norm_title = normalize_title(item.name)

            if not norm_title or not item.registration_url:
                continue

            # In-batch duplicate check
            if norm_title in batch_seen_titles:
                logger.debug(f"In-batch duplicate ignored: '{item.name}' from {item.source_platform}")
                continue
            batch_seen_titles[norm_title] = item

            # Database duplicate & update check
            is_dup, matched_id, reason = self.is_duplicate(item, existing_records)

            saved_item, is_new, is_updated = self.db.upsert_hackathon(item, norm_title)

            if is_new:
                new_items.append(saved_item)
                # Add to existing records in memory so subsequent items in this run see it
                existing_records.append(
                    (saved_item.id or 0, norm_title, saved_item.organizer or "", saved_item.registration_url)
                )
                logger.info(f"✨ NEW Hackathon: [{saved_item.source_platform}] {saved_item.name}")
            elif is_updated:
                updated_items.append(saved_item)
                logger.info(f"🔄 UPDATED Hackathon: [{saved_item.source_platform}] {saved_item.name} (Matched: {reason})")
            else:
                unchanged_items.append(saved_item)
                logger.debug(f"Existing unchanged: [{saved_item.source_platform}] {saved_item.name}")

        return new_items, updated_items, unchanged_items
