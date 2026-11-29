"""Farmer consent rules (GUARDRAILS.md section 7).

C1 (AgriWise processing of the village and confirmed question) and C3 (local
speech-to-text) are available in this milestone. C2 (satellite) needs an
approved satellite provider and C4 (external speech synthesis) needs an
approved external speech provider; neither exists, so both are unavailable.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.session import Session

C1 = "field_processing"
C2 = "satellite"
C3 = "stt"
C4 = "tts_external"

C1_NOTICE_VERSION = "c1-v4"
C3_NOTICE_VERSION = "c3-v2"
AVAILABLE = {C1: C1_NOTICE_VERSION, C3: C3_NOTICE_VERSION}


@dataclass
class ConsentRecord:
    type: str
    notice_version: str
    granted_at: float
    withdrawn_at: float | None = None


class ConsentError(Exception):
    pass


def grant(session: Session, consent_type: str, notice_version: str, now: float) -> ConsentRecord:
    if consent_type not in AVAILABLE:
        raise ConsentError("CONSENT_TYPE_NOT_AVAILABLE")
    if notice_version != AVAILABLE[consent_type]:
        raise ConsentError("NOTICE_VERSION_MISMATCH")
    record = ConsentRecord(consent_type, notice_version, granted_at=now)
    session.consents[consent_type] = record
    return record


def has_current(session: Session, consent_type: str, notice_version: str | None = None) -> bool:
    record = session.consents.get(consent_type)
    if record is None or record.withdrawn_at is not None:
        return False
    return notice_version is None or record.notice_version == notice_version


def withdraw(session: Session, consent_type: str, now: float) -> bool:
    record = session.consents.get(consent_type)
    if record is None or record.withdrawn_at is not None:
        return False
    record.withdrawn_at = now
    if consent_type == C1:
        # Withdrawing C1 deletes the area and all data derived from it.
        session.areas.clear()
        session.observations.clear()
        session.readbacks.clear()
        session.answers.clear()
    return True
