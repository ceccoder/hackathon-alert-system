"""Services module for Hackathon Alert System 2.0."""
from src.services.normalizer import normalize_title, sanitize_url, detect_mode, clean_text, normalize_prize
from src.services.deduplicator import Deduplicator
from src.services.telegram import TelegramService

__all__ = [
    "normalize_title",
    "sanitize_url",
    "detect_mode",
    "clean_text",
    "normalize_prize",
    "Deduplicator",
    "TelegramService",
]

