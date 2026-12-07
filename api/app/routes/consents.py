"""Consent routes (proposed contract). Only C1 is available in this milestone."""

from __future__ import annotations

import time

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.domain import consent
from app.routes.sessions import error, session_or_error

router = APIRouter()


class ConsentRequest(BaseModel):
    type: str
    notice_version: str


@router.get("/sessions/current/consents")
def current_consents(request: Request, authorization: str | None = Header(default=None)):
    resolved = session_or_error(request, authorization, farmer_action=False)
    if isinstance(resolved, JSONResponse):
        return resolved
    _, session = resolved
    return {key: {"notice_version": value.notice_version, "current": consent.has_current(session, key, value.notice_version)}
            for key, value in session.consents.items()}


@router.post("/sessions/current/consents", status_code=201)
def grant_consent(body: ConsentRequest, request: Request,
                  authorization: str | None = Header(default=None)):
    resolved = session_or_error(request, authorization, farmer_action=True)
    if isinstance(resolved, JSONResponse):
        return resolved
    _, session = resolved
    try:
        record = consent.grant(session, body.type, body.notice_version, time.time())
    except consent.ConsentError as exc:
        return error(400, str(exc))
    return {"type": record.type, "notice_version": record.notice_version}


@router.delete("/sessions/current/consents/{consent_type}", status_code=204)
def withdraw_consent(consent_type: str, request: Request,
                     authorization: str | None = Header(default=None)):
    resolved = session_or_error(request, authorization, farmer_action=True)
    if isinstance(resolved, JSONResponse):
        return resolved
    _, session = resolved
    if not consent.withdraw(session, consent_type, time.time()):
        return error(404, "CONSENT_NOT_FOUND")
    return None
