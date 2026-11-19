"""SQLite Database Manager for Hackathon Alert System 2.0.

Provides persistent, ACID-compliant storage for hackathons and scan logs.
Includes schema migration, duplicate detection support, and JSON export.
"""
from __future__ import annotations
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator, List, Optional, Tuple, Dict, Any
from config import DB_PATH, JSON_EXPORT_PATH
from src.database.models import Hackathon
from src.utils.logger import setup_logger

logger = setup_logger("database")


class Database:
    """Manages SQLite persistent storage for hackathon data."""

    def __init__(self, db_path: Optional[Path | str] = None) -> None:
        self.db_path = Path(db_path) if db_path else DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    @contextmanager
    def get_connection(self) -> Generator[sqlite3.Connection, None, None]:
        """Context manager for SQLite database connection with row factory and WAL mode."""
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self) -> None:
        """Initialize database tables, indexes, and run integrity check."""
        with self.get_connection() as conn:
            # Check database integrity
            cursor = conn.execute("PRAGMA integrity_check;")
            integrity_result = cursor.fetchone()[0]
            if integrity_result != "ok":
                logger.error(f"SQLite integrity check failed: {integrity_result}")
                raise RuntimeError(f"Database corruption detected: {integrity_result}")

            # Main hackathons table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS hackathons (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    normalized_title TEXT NOT NULL,
                    registration_url TEXT NOT NULL UNIQUE,
                    official_url TEXT,
                    source_platform TEXT NOT NULL,
                    organizer TEXT,
                    description TEXT,
                    registration_deadline TEXT,
                    start_date TEXT,
                    end_date TEXT,
                    mode TEXT DEFAULT 'Unknown',
                    location TEXT,
                    eligibility TEXT,
                    team_size TEXT,
                    prize_pool TEXT,
                    domains TEXT,
                    date_discovered TEXT NOT NULL,
                    last_updated TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    notification_sent INTEGER DEFAULT 0,
                    notification_date TEXT
                );
                """
            )

            # Indexes for fast querying & deduplication
            conn.execute("CREATE INDEX IF NOT EXISTS idx_reg_url ON hackathons (registration_url);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_norm_title ON hackathons (normalized_title);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_notif_sent ON hackathons (notification_sent);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_date_disc ON hackathons (date_discovered);")

            # Scan logs table for observability
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS scan_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scan_time TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    status TEXT NOT NULL,
                    items_found INTEGER DEFAULT 0,
                    new_items INTEGER DEFAULT 0,
                    error_message TEXT
                );
                """
            )
        logger.debug(f"Database initialized at {self.db_path}")

    def upsert_hackathon(
        self, hackathon: Hackathon, normalized_title: str
    ) -> Tuple[Hackathon, bool, bool]:
        """Insert a new hackathon or update an existing one if content changed.

        Returns: (saved_hackathon, is_new, is_updated)
        """
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        current_hash = hackathon.compute_content_hash()

        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT id, content_hash, date_discovered, notification_sent FROM hackathons WHERE registration_url = ?",
                (hackathon.registration_url,),
            )
            existing = cursor.fetchone()

            if existing is None:
                # Brand new hackathon
                cursor = conn.execute(
                    """
                    INSERT INTO hackathons (
                        name, normalized_title, registration_url, official_url,
                        source_platform, organizer, description, registration_deadline,
                        start_date, end_date, mode, location, eligibility,
                        team_size, prize_pool, domains, date_discovered,
                        last_updated, content_hash, notification_sent
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                    """,
                    (
                        hackathon.name,
                        normalized_title,
                        hackathon.registration_url,
                        hackathon.official_url,
                        hackathon.source_platform,
                        hackathon.organizer,
                        hackathon.description,
                        hackathon.registration_deadline,
                        hackathon.start_date,
                        hackathon.end_date,
                        hackathon.mode,
                        hackathon.location,
                        hackathon.eligibility,
                        hackathon.team_size,
                        hackathon.prize_pool,
                        hackathon.domains,
                        hackathon.date_discovered or now_iso,
                        now_iso,
                        current_hash,
                    ),
                )
                hackathon.id = cursor.lastrowid
                return hackathon, True, False

            existing_id = existing["id"]
            existing_hash = existing["content_hash"]
            existing_discovered = existing["date_discovered"]
            existing_notified = bool(existing["notification_sent"])

            hackathon.id = existing_id
            hackathon.date_discovered = existing_discovered
            hackathon.notification_sent = existing_notified

            if existing_hash != current_hash:
                # Meaningful update detected (e.g. deadline extended, prize pool changed)
                conn.execute(
                    """
                    UPDATE hackathons SET
                        name = ?,
                        normalized_title = ?,
                        official_url = ?,
                        organizer = COALESCE(?, organizer),
                        description = COALESCE(?, description),
                        registration_deadline = COALESCE(?, registration_deadline),
                        start_date = COALESCE(?, start_date),
                        end_date = COALESCE(?, end_date),
                        mode = ?,
                        location = COALESCE(?, location),
                        eligibility = COALESCE(?, eligibility),
                        team_size = COALESCE(?, team_size),
                        prize_pool = COALESCE(?, prize_pool),
                        domains = COALESCE(?, domains),
                        last_updated = ?,
                        content_hash = ?
                    WHERE id = ?
                    """,
                    (
                        hackathon.name,
                        normalized_title,
                        hackathon.official_url,
                        hackathon.organizer,
                        hackathon.description,
                        hackathon.registration_deadline,
                        hackathon.start_date,
                        hackathon.end_date,
                        hackathon.mode,
                        hackathon.location,
                        hackathon.eligibility,
                        hackathon.team_size,
                        hackathon.prize_pool,
                        hackathon.domains,
                        now_iso,
                        current_hash,
                        existing_id,
                    ),
                )
                hackathon.last_updated = now_iso
                return hackathon, False, True

            # Unchanged existing item
            return hackathon, False, False

    def get_unnotified_hackathons(self) -> List[Hackathon]:
        """Fetch all hackathons that have not yet been notified via Telegram."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                """
                SELECT * FROM hackathons
                WHERE notification_sent = 0
                ORDER BY registration_deadline ASC NULLS LAST, id ASC
                """
            )
            rows = cursor.fetchall()
            return [self._row_to_hackathon(row) for row in rows]

    def mark_as_notified(self, hackathon_ids: List[int]) -> None:
        """Mark hackathons as notified in the database."""
        if not hackathon_ids:
            return
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self.get_connection() as conn:
            placeholders = ",".join("?" for _ in hackathon_ids)
            conn.execute(
                f"""
                UPDATE hackathons
                SET notification_sent = 1, notification_date = ?
                WHERE id IN ({placeholders})
                """,
                [now_iso] + hackathon_ids,
            )
        logger.debug(f"Marked {len(hackathon_ids)} hackathons as notified")

    def find_by_normalized_title(self, normalized_title: str) -> Optional[Hackathon]:
        """Find a hackathon by its normalized title."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM hackathons WHERE normalized_title = ? LIMIT 1",
                (normalized_title,),
            )
            row = cursor.fetchone()
            return self._row_to_hackathon(row) if row else None

    def get_all_normalized_titles(self) -> List[Tuple[int, str, str, str]]:
        """Return list of (id, normalized_title, organizer, registration_url) for similarity matching."""
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT id, normalized_title, organizer, registration_url FROM hackathons")
            rows = cursor.fetchall()
            return [
                (r["id"], r["normalized_title"], r["organizer"] or "", r["registration_url"])
                for r in rows
            ]

    def get_all_hackathons(self) -> List[Hackathon]:
        """Return all hackathons stored in the database."""
        with self.get_connection() as conn:
            cursor = conn.execute("SELECT * FROM hackathons ORDER BY id DESC")
            return [self._row_to_hackathon(r) for r in cursor.fetchall()]

    def log_scan(
        self,
        platform: str,
        status: str,
        items_found: int = 0,
        new_items: int = 0,
        error_message: Optional[str] = None,
    ) -> None:
        """Record scraper execution log entry."""
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO scan_logs (scan_time, platform, status, items_found, new_items, error_message)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (now_iso, platform, status, items_found, new_items, error_message),
            )

    def get_stats(self) -> Dict[str, Any]:
        """Return statistical metrics for the database."""
        with self.get_connection() as conn:
            total = conn.execute("SELECT COUNT(*) FROM hackathons").fetchone()[0]
            unnotified = conn.execute("SELECT COUNT(*) FROM hackathons WHERE notification_sent = 0").fetchone()[0]
            platforms = conn.execute(
                "SELECT source_platform, COUNT(*) as cnt FROM hackathons GROUP BY source_platform"
            ).fetchall()
            return {
                "total_hackathons": total,
                "unnotified_hackathons": unnotified,
                "platforms": {row["source_platform"]: row["cnt"] for row in platforms},
            }

    def export_to_json(self, export_path: Optional[Path | str] = None) -> Path:
        """Export all hackathon records to a human-readable JSON file for backup and repo tracking."""
        target_path = Path(export_path) if export_path else JSON_EXPORT_PATH
        target_path.parent.mkdir(parents=True, exist_ok=True)
        all_items = self.get_all_hackathons()
        data = [item.to_dict() for item in all_items]
        target_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        logger.info(f"Exported {len(all_items)} records to {target_path}")
        return target_path

    @staticmethod
    def _row_to_hackathon(row: sqlite3.Row) -> Hackathon:
        """Convert a sqlite3.Row to a Hackathon instance."""
        return Hackathon(
            id=row["id"],
            name=row["name"],
            registration_url=row["registration_url"],
            official_url=row["official_url"],
            source_platform=row["source_platform"],
            organizer=row["organizer"],
            description=row["description"],
            registration_deadline=row["registration_deadline"],
            start_date=row["start_date"],
            end_date=row["end_date"],
            mode=row["mode"] or "Unknown",
            location=row["location"],
            eligibility=row["eligibility"],
            team_size=row["team_size"],
            prize_pool=row["prize_pool"],
            domains=row["domains"],
            date_discovered=row["date_discovered"],
            last_updated=row["last_updated"],
            notification_sent=bool(row["notification_sent"]),
            notification_date=row["notification_date"],
        )
