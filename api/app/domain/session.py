"""Session lifecycle rules (Approved: PLAN.md decision log).

Session data is deleted two hours after the farmer's last action, or when they
tap Delete, whichever comes first. Only farmer-initiated actions reset the
timer; background checks and polling never do.
"""

from __future__ import annotations

from dataclasses import dataclass, field

EXPIRY_SECONDS = 2 * 60 * 60


@dataclass
class Session:
    id: str
    created_at: float
    last_farmer_action_at: float
    # Farmer preferences. None means "not asked yet".
    spoken_replies: bool | None = None
    language: str | None = None
    # Session data in scope for deletion. Never holds audio or question text.
    consents: dict = field(default_factory=dict)
    areas: dict = field(default_factory=dict)
    observations: dict = field(default_factory=dict)
    readbacks: dict = field(default_factory=dict)
    answers: dict = field(default_factory=dict)


def is_expired(session: Session, now: float, expiry_seconds: int = EXPIRY_SECONDS) -> bool:
    return now - session.last_farmer_action_at >= expiry_seconds


def record_farmer_action(session: Session, now: float) -> None:
    """Reset the timer. Call only for farmer-initiated actions."""
    session.last_farmer_action_at = now
