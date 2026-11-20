"""Telegram Notification Service for Hackathon Alert System 2.0.

Delivers individual alerts and daily digest summaries using official Telegram Bot API.
Includes HTML formatting, character limit chunking, rate limiting, and exponential retries.
"""
from __future__ import annotations
import html
import time
from typing import List, Optional, Dict, Any
import requests

from config import (
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHAT_ID,
    TELEGRAM_ENABLE_NOTIFICATIONS,
    TELEGRAM_DIGEST_MODE,
    MAX_ALERTS_PER_RUN,
)
from src.database.models import Hackathon
from src.database.db import Database
from src.utils.logger import setup_logger

logger = setup_logger("telegram_service")

TELEGRAM_API_BASE = "https://api.telegram.org/bot"
MAX_MESSAGE_LENGTH = 4096
MESSAGE_DELAY_SECONDS = 0.6  # Polite delay between messages to respect Telegram rate limits


class TelegramService:
    """Delivers hackathon alerts and digests via Telegram Bot API."""

    def __init__(
        self,
        bot_token: Optional[str] = None,
        chat_id: Optional[str] = None,
        db: Optional[Database] = None,
        dry_run: bool = False,
    ) -> None:
        self.bot_token = bot_token or TELEGRAM_BOT_TOKEN
        self.chat_id = chat_id or TELEGRAM_CHAT_ID
        self.db = db
        self.dry_run = dry_run

    @property
    def is_configured(self) -> bool:
        """Check if Telegram bot credentials are provided."""
        return bool(self.bot_token and self.chat_id and not self.bot_token.startswith("replace_"))

    def send_single_alert(self, hackathon: Hackathon) -> bool:
        """Format and send an alert for a single hackathon.

        Returns True if successful, False otherwise.
        """
        message = self.format_hackathon_alert(hackathon)
        return self._send_message(message, item_id=hackathon.id)

    def send_digest(self, hackathons: List[Hackathon]) -> bool:
        """Format and send a daily summary digest containing all new hackathons."""
        if not hackathons:
            logger.info("No hackathons to include in digest.")
            return True

        chunks = self.format_digest_chunks(hackathons)
        all_success = True
        item_ids = [h.id for h in hackathons if h.id]

        for i, chunk in enumerate(chunks, 1):
            logger.info(f"Sending digest chunk {i}/{len(chunks)}...")
            success = self._send_message(chunk)
            if not success:
                all_success = False
            time.sleep(MESSAGE_DELAY_SECONDS)

        if all_success and self.db and not self.dry_run:
            self.db.mark_as_notified(item_ids)

        return all_success

    def dispatch_alerts(
        self,
        new_hackathons: List[Hackathon],
        digest_mode: Optional[bool] = None,
        max_alerts: Optional[int] = None,
    ) -> int:
        """Dispatch notifications for all new hackathons according to configuration.

        Applies max_alerts capping to prevent notification flood.
        Returns the count of successfully notified hackathons.
        """
        if not new_hackathons:
            logger.info("No new hackathons to notify.")
            return 0

        use_digest = TELEGRAM_DIGEST_MODE if digest_mode is None else digest_mode
        limit = max_alerts if max_alerts is not None else MAX_ALERTS_PER_RUN

        if limit > 0 and len(new_hackathons) > limit:
            logger.info(
                f"Capping alerts to top {limit} (from {len(new_hackathons)} new items) to prevent spam."
            )
            items_to_send = new_hackathons[:limit]
        else:
            items_to_send = new_hackathons

        if self.dry_run or not self.is_configured:
            mode_desc = "DRY RUN" if self.dry_run else "MOCK (Telegram not configured)"
            logger.info(f"[{mode_desc}] Preparing {len(items_to_send)} alerts (digest={use_digest})...")
            for h in items_to_send:
                print("\n" + "=" * 50)
                print(self.format_plain_preview(h))
                print("=" * 50)
            return len(items_to_send)

        if use_digest:
            digest_limit = max_alerts if max_alerts is not None else max(limit, 15)
            items_to_send = new_hackathons[:digest_limit] if digest_limit > 0 else new_hackathons
            logger.info(f"Dispatching daily digest with {len(items_to_send)} hackathons...")
            success = self.send_digest(items_to_send)
            return len(items_to_send) if success else 0

        # Individual alerts capped to prevent flood
        sent_count = 0
        logger.info(f"Dispatching {len(items_to_send)} individual Telegram alerts (max limit: {limit})...")
        for h in items_to_send:
            success = self.send_single_alert(h)
            if success:
                sent_count += 1
                if self.db and h.id:
                    self.db.mark_as_notified([h.id])
            time.sleep(MESSAGE_DELAY_SECONDS)

        logger.info(f"Dispatched {sent_count}/{len(items_to_send)} alerts.")
        return sent_count

    def format_hackathon_alert(self, h: Hackathon) -> str:
        """Format a single hackathon alert with clean, professional HTML formatting."""
        safe_name = html.escape(h.name)
        mode_badge = "🌐 Online" if h.mode == "Online" else ("📍 Offline" if h.mode == "Offline" else f"🔄 {h.mode}")
        lines = [
            "🚀 <b>NEW HACKATHON ANNOUNCED!</b>",
            "",
            f"📌 <b>{safe_name}</b>",
        ]

        if h.organizer:
            lines.append(f"🏛 <b>Organizer:</b> {html.escape(h.organizer)}")
        lines.append(f"🏷 <b>Platform:</b> {html.escape(h.source_platform)}")
        lines.append(f"🌐 <b>Mode:</b> {mode_badge}")
        if h.location and h.location.lower() != "online" and h.mode != "Online":
            lines.append(f"📍 <b>Location:</b> {html.escape(h.location)}")
        if h.registration_deadline:
            lines.append(f"⏰ <b>Registration Deadline:</b> {html.escape(h.registration_deadline)}")
        if h.prize_pool:
            lines.append(f"💰 <b>Prize Pool:</b> {html.escape(h.prize_pool)}")
        if h.eligibility:
            lines.append(f"🎯 <b>Eligibility:</b> {html.escape(h.eligibility)}")
        if h.team_size:
            lines.append(f"👥 <b>Team Size:</b> {html.escape(h.team_size)}")

        lines.append("")
        lines.append(f'👉 <a href="{html.escape(h.registration_url)}"><b>Click here to View & Register</b></a>')

        return "\n".join(lines)

    def format_digest_chunks(self, hackathons: List[Hackathon]) -> List[str]:
        """Format a batch of hackathons into clean, human-readable digest chunks."""
        chunks: List[str] = []
        header = f"📢 <b>HACKATHON ALERT DIGEST ({len(hackathons)} Active Opportunities)</b>\n\n"
        current_chunk = header

        for i, h in enumerate(hackathons, 1):
            safe_name = html.escape(h.name)
            mode_badge = "🌐 Online" if h.mode == "Online" else ("📍 Offline" if h.mode == "Offline" else f"{h.mode}")
            item_text = (
                f"📌 <b>{i}. {safe_name}</b>\n"
                f"🏛 <b>Platform:</b> {html.escape(h.source_platform)} | <b>Mode:</b> {mode_badge}\n"
            )
            if h.location and h.location.lower() != "online" and h.mode != "Online":
                item_text += f"📍 <b>Location:</b> {html.escape(h.location)}\n"
            if h.registration_deadline:
                item_text += f"⏰ <b>Deadline:</b> {html.escape(h.registration_deadline)}\n"
            if h.prize_pool:
                item_text += f"💰 <b>Prize:</b> {html.escape(h.prize_pool)}\n"
            item_text += f'👉 <b>Register:</b> <a href="{html.escape(h.registration_url)}">Click here to Apply</a>\n\n'

            if len(current_chunk) + len(item_text) > (MAX_MESSAGE_LENGTH - 100):
                chunks.append(current_chunk)
                current_chunk = f"📢 <b>HACKATHON ALERT DIGEST (Part {len(chunks) + 1})</b>\n\n" + item_text
            else:
                current_chunk += item_text

        if current_chunk:
            chunks.append(current_chunk)

        return chunks

    def format_plain_preview(self, h: Hackathon) -> str:
        """Format human-readable preview for dry runs and console logs."""
        lines = [
            "🚀 NEW HACKATHON FOUND!",
            "",
            f"Name: {h.name}",
        ]
        if h.organizer:
            lines.append(f"Organizer: {h.organizer}")
        if h.mode:
            lines.append(f"Mode: {h.mode}")
        if h.location:
            lines.append(f"Location: {h.location}")
        if h.registration_deadline:
            lines.append(f"Registration Deadline: {h.registration_deadline}")
        if h.prize_pool:
            lines.append(f"Prize Pool: {h.prize_pool}")
        lines.append(f"Source: {h.source_platform}")
        lines.append(f"Register: {h.registration_url}")
        return "\n".join(lines)

    def _send_message(self, text: str, item_id: Optional[int] = None) -> bool:
        """Send message via Telegram Bot API with retry logic and error handling."""
        if self.dry_run or not self.is_configured:
            logger.info("Message preview generated (Dry run / unconfigured).")
            return True

        url = f"{TELEGRAM_API_BASE}{self.bot_token}/sendMessage"
        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        }

        for attempt in range(1, 4):
            try:
                resp = requests.post(url, json=payload, timeout=20)
                if resp.status_code == 200:
                    data = resp.json()
                    msg_id = data.get("result", {}).get("message_id")
                    logger.info(f"Telegram message sent successfully (ID: {msg_id})")
                    return True

                if resp.status_code == 429:
                    retry_after = resp.json().get("parameters", {}).get("retry_after", 5)
                    logger.warning(f"Telegram rate limited (429). Waiting {retry_after}s...")
                    time.sleep(retry_after)
                    continue

                logger.error(f"Telegram API HTTP {resp.status_code}: {resp.text}")
                return False

            except requests.RequestException as exc:
                logger.error(f"Telegram network attempt {attempt} failed: {exc}")
                time.sleep(attempt * 2)

        return False

