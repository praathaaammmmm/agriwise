"""In-memory, session-scoped store. A restart deletes everything.

Lifecycle and expiry rules live in app.domain.session; this module only holds
sessions, looks them up and purges expired ones.
"""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
from typing import Callable

from app.domain import session as session_rules
from app.domain.session import EXPIRY_SECONDS, Session


def _token_key(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class SessionStore:
    def __init__(self, clock: Callable[[], float] = time.time,
                 expiry_seconds: int = EXPIRY_SECONDS) -> None:
        self._clock = clock
        self._expiry = expiry_seconds
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def create(self) -> tuple[str, Session]:
        """Farmer action: start a session. Returns (token, session)."""
        token = secrets.token_urlsafe(32)
        now = self._clock()
        session = Session(id=secrets.token_hex(16), created_at=now, last_farmer_action_at=now)
        with self._lock:
            self._sessions[_token_key(token)] = session
        return token, session

    def get(self, token: str) -> Session | None:
        """Look up a session without resetting its timer. Expired sessions are purged."""
        key = _token_key(token)
        with self._lock:
            session = self._sessions.get(key)
            if session is None:
                return None
            if session_rules.is_expired(session, self._clock(), self._expiry):
                del self._sessions[key]
                return None
            return session

    def record_farmer_action(self, token: str) -> Session | None:
        """Reset the 2-hour timer. Call only for farmer-initiated actions."""
        session = self.get(token)
        if session is not None:
            session_rules.record_farmer_action(session, self._clock())
        return session

    def delete(self, token: str) -> bool:
        """Farmer action: delete the session and all its data immediately."""
        with self._lock:
            return self._sessions.pop(_token_key(token), None) is not None

    def purge_expired(self) -> int:
        """Delete every session whose last farmer action is two or more hours old."""
        now = self._clock()
        with self._lock:
            expired = [k for k, s in self._sessions.items()
                       if session_rules.is_expired(s, now, self._expiry)]
            for key in expired:
                del self._sessions[key]
            return len(expired)

    def count(self) -> int:
        with self._lock:
            return len(self._sessions)
