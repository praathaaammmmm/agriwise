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
    # Farmer profile and fields (session memory only; deleted with the session).
    profile: dict = field(default_factory=dict)
    fields: dict = field(default_factory=dict)
    # Several farmer profiles on one device/session (e.g. a family phone). `profile`, `fields`, `log` and
    # `saved` always hold the ACTIVE farmer's data; `farmers` keeps every farmer's data by id.
    farmers: dict = field(default_factory=dict)
    active_farmer: str | None = None
    log: list = field(default_factory=list)
    saved: list = field(default_factory=list)   # opt-in saved questions (consent C5 only)


def is_expired(session: Session, now: float, expiry_seconds: int = EXPIRY_SECONDS) -> bool:
    return now - session.last_farmer_action_at >= expiry_seconds


def record_farmer_action(session: Session, now: float) -> None:
    """Reset the timer. Call only for farmer-initiated actions."""
    session.last_farmer_action_at = now
