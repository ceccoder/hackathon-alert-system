"""Data models for Hackathon Alert System 2.0."""
from __future__ import annotations
import hashlib
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Optional, Dict, Any


@dataclass
class Hackathon:
    """Represents a discovered hackathon event with structured attributes."""
    name: str
    registration_url: str
    source_platform: str
    organizer: Optional[str] = None
    description: Optional[str] = None
    official_url: Optional[str] = None
    registration_deadline: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    mode: str = "Unknown"  # "Online", "Offline", "Hybrid", "Unknown"
    location: Optional[str] = None
    eligibility: Optional[str] = None
    team_size: Optional[str] = None
    prize_pool: Optional[str] = None
    domains: Optional[str] = None
    date_discovered: str = field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    )
    last_updated: str = field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    )
    notification_sent: bool = False
    notification_date: Optional[str] = None
    id: Optional[int] = None

    def compute_content_hash(self) -> str:
        """Compute SHA256 hash of core content fields to detect meaningful updates."""
        key_data = (
            f"{self.name.strip().lower()}|"
            f"{(self.organizer or '').strip().lower()}|"
            f"{(self.registration_deadline or '').strip()}|"
            f"{(self.prize_pool or '').strip().lower()}|"
            f"{self.mode.strip().lower()}|"
            f"{(self.location or '').strip().lower()}|"
            f"{self.registration_url.strip()}"
        )
        return hashlib.sha256(key_data.encode("utf-8")).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        """Convert dataclass to dictionary."""
        d = asdict(self)
        d["content_hash"] = self.compute_content_hash()
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Hackathon:
        """Create a Hackathon instance from a dictionary."""
        valid_keys = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        # Cast notification_sent to bool if needed
        if "notification_sent" in filtered:
            filtered["notification_sent"] = bool(filtered["notification_sent"])
        return cls(**filtered)

