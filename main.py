"""Hackathon Alert System 2.0 - Main CLI Entry Point.

Discovers hackathons across platforms and college sites, deduplicates records,
stores state in SQLite, and delivers notifications via Telegram.
"""
from __future__ import annotations
import argparse
import sys
from typing import Optional

from config import (
    TELEGRAM_ENABLE_NOTIFICATIONS,
    TELEGRAM_DIGEST_MODE,
    DB_PATH,
    JSON_EXPORT_PATH,
)
from src.database.db import Database
from src.database.models import Hackathon
from src.scrapers import run_scrapers
from src.services.deduplicator import Deduplicator
from src.services.telegram import TelegramService
from src.utils.logger import setup_logger

logger = setup_logger("main")


def parse_arguments() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Hackathon Alert System 2.0 - Automated multi-platform hackathon monitor."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run scraper and database operations without sending live Telegram messages.",
    )
    parser.add_argument(
        "--digest",
        action="store_true",
        help="Send a combined summary digest instead of individual alerts.",
    )
    parser.add_argument(
        "--individual",
        action="store_true",
        help="Send separate individual messages for each hackathon instead of a digest.",
    )
    parser.add_argument(
        "--max-alerts",
        type=int,
        default=None,
        help="Maximum number of alerts to dispatch in a single run (default: 10).",
    )
    parser.add_argument(
        "--resend-latest",
        type=int,
        default=0,
        help="Force send the top N upcoming hackathons to verify Telegram connection.",
    )
    parser.add_argument(
        "--platform",
        type=str,
        default=None,
        help="Filter and run only a specific platform scraper (e.g. 'mlh', 'devfolio', 'unstop').",
    )
    parser.add_argument(
        "--test-telegram",
        action="store_true",
        help="Send a test message to verify Telegram bot credentials and connection.",
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Display stored hackathon statistics from the SQLite database.",
    )
    parser.add_argument(
        "--export-json",
        action="store_true",
        help="Export all database records to data/hackathons.json.",
    )
    return parser.parse_args()


def handle_test_telegram() -> None:
    """Send a test message to verify Telegram configuration."""
    telegram = TelegramService()
    if not telegram.is_configured:
        print("\n❌ Telegram credentials are not configured in .env or environment!")
        print("Please set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.")
        sys.exit(1)

    print("\n📡 Sending test message to Telegram...")
    test_msg = (
        "🤖 <b>Hackathon Alert System 2.0</b>\n\n"
        "✅ <b>Telegram connection verified successfully!</b>\n"
        "Your bot is ready to send hackathon alerts."
    )
    success = telegram._send_message(test_msg)
    if success:
        print("✔ Test message sent successfully! Check your Telegram chat.")
    else:
        print("❌ Failed to send test message. Check bot token and chat ID.")
        sys.exit(1)


def display_stats(db: Database) -> None:
    """Display summary metrics from the SQLite database."""
    stats = db.get_stats()
    print("\n📊 === HACKATHON ALERT SYSTEM 2.0 DATABASE STATS ===")
    print(f"Total Hackathons Stored: {stats['total_hackathons']}")
    print(f"Pending Notifications:   {stats['unnotified_hackathons']}")
    print("\nBreakdown by Platform:")
    for platform, count in stats.get("platforms", {}).items():
        print(f"  • {platform:<25}: {count} records")
    print("=" * 51 + "\n")


def main() -> None:
    """Main application execution pipeline."""
    args = parse_arguments()

    print("=" * 60)
    print("🚀 HACKATHON ALERT SYSTEM 2.0")
    print("=" * 60)

    # Initialize Database
    db = Database(DB_PATH)

    # Handle standalone utility flags
    if args.stats:
        display_stats(db)
        return

    if args.test_telegram:
        handle_test_telegram()
        return

    if args.export_json:
        export_path = db.export_to_json(JSON_EXPORT_PATH)
        print(f"✔ Exported database to {export_path}")
        return

    if args.resend_latest > 0:
        telegram = TelegramService(db=db, dry_run=args.dry_run)
        all_h = db.get_all_hackathons()
        from src.utils.date_parser import is_future_date
        active = [h for h in all_h if not h.registration_deadline or is_future_date(h.registration_deadline)]
        active.sort(key=lambda h: h.registration_deadline or "9999-99-99")
        sample = active[:args.resend_latest]
        if sample:
            logger.info(f"Posting top {len(sample)} active hackathons to Telegram...")
            telegram.dispatch_alerts(sample, digest_mode=True)
            print(f"✔ Successfully sent top {len(sample)} hackathons to Telegram.")
        else:
            print("No active hackathons found in database.")
        return

    # Determine execution mode
    dry_run = args.dry_run or not TELEGRAM_ENABLE_NOTIFICATIONS
    if args.individual:
        digest_mode = False
    elif args.digest:
        digest_mode = True
    else:
        digest_mode = TELEGRAM_DIGEST_MODE

    if dry_run:
        logger.info("ℹ️ Running in DRY-RUN mode. No actual Telegram messages will be sent.")

    # Step 1: Execute Scrapers
    logger.info("Starting scraper execution...")
    scraped_items, report = run_scrapers(target_platform=args.platform)

    # Step 2: Deduplication and Database Upsert
    logger.info(f"Processing {len(scraped_items)} raw scraped items...")
    deduplicator = Deduplicator(db)
    new_items, updated_items, unchanged_items = deduplicator.process_scraped_items(scraped_items)

    # Log scan results into database for observability
    for platform_name, p_stat in report.items():
        db.log_scan(
            platform=platform_name,
            status=p_stat["status"],
            items_found=p_stat["items_found"],
            new_items=len([h for h in new_items if h.source_platform == platform_name]),
            error_message=p_stat.get("error"),
        )

    # Step 3: Notifications
    telegram = TelegramService(db=db, dry_run=dry_run)
    from src.utils.date_parser import is_future_date

    # Fetch all unnotified hackathons from database (includes newly discovered + pending items)
    unnotified_items = db.get_unnotified_hackathons()

    # Filter out expired deadlines from active notifications (still recorded in DB)
    active_alerts = [
        h for h in unnotified_items
        if not h.registration_deadline or is_future_date(h.registration_deadline)
    ]
    # Prioritize upcoming deadlines
    active_alerts.sort(key=lambda h: h.registration_deadline or "9999-99-99")

    # Optionally include meaningful updates in alerts
    if updated_items:
        logger.info(f"{len(updated_items)} existing hackathons were updated with new details.")

    if active_alerts:
        logger.info(
            f"Dispatching alerts for {len(active_alerts)} upcoming opportunities (digest={digest_mode})..."
        )
        sent_count = telegram.dispatch_alerts(
            active_alerts, digest_mode=digest_mode, max_alerts=args.max_alerts
        )
        logger.info(f"Completed dispatch: {sent_count} notifications processed.")
    else:
        logger.info("No new upcoming hackathons to alert in this run.")

    # Step 4: Export to JSON for human readability and git persistence tracking
    db.export_to_json(JSON_EXPORT_PATH)

    # Step 5: Final Execution Summary
    print("\n" + "=" * 60)
    print("📋 SCAN SUMMARY")
    print("=" * 60)
    print(f"Total Candidates Scraped: {len(scraped_items)}")
    print(f"New Hackathons Found:     {len(new_items)}")
    print(f"Updated Hackathons:       {len(updated_items)}")
    print(f"Unchanged Records:        {len(unchanged_items)}")
    print(f"Database Path:            {db.db_path}")
    print(f"JSON Export:              {JSON_EXPORT_PATH}")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    main()
