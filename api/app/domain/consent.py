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
C5 = "question_history"   # opt-in: keep my questions and answers in this session's history
C5_NOTICE_VERSION = "c5-v1"
C6 = "external_map_tiles"
C6_NOTICE_VERSION = "c6-v1"

C1_NOTICE_VERSION = "c1-v6"  # distinguishes farmer-data processing from the voice-question flow
C3_NOTICE_VERSION = "c3-v2"
AVAILABLE = {C1: C1_NOTICE_VERSION, C3: C3_NOTICE_VERSION, C5: C5_NOTICE_VERSION, C6: C6_NOTICE_VERSION}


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
    if consent_type == C5:
        # Withdrawing question saving deletes every saved question and answer for every farmer.
        session.saved.clear()
        for f in session.farmers.values():
            f.get("saved", []).clear()
    if consent_type == C1:
        # Withdrawing C1 deletes the area and all data derived from it.
        session.areas.clear()
        session.observations.clear()
        session.readbacks.clear()
        session.answers.clear()
        # Farm data was given under C1: profiles, fields, readings, logs and saved questions go too.
        session.farmers.clear(); session.fields.clear(); session.profile.clear()
        session.log.clear(); session.saved.clear(); session.active_farmer = None
    return True
