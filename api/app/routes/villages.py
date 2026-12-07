"""Village list and confirmed areas (proposed contracts, approved for this milestone as D2).

Only villages from bundled or approved data exist. The client never sends geometry.
"""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.domain import consent
from app.routes.sessions import error, session_or_error

router = APIRouter()


class AreaRequest(BaseModel):
    village_id: str
    confirmed_at: str
    c1_notice_version: str


@router.get("/villages")
def list_villages(request: Request):
    adapter = getattr(request.app.state, "village_adapter", None)
    return {"villages": adapter.villages() if adapter else []}


@router.post("/areas", status_code=201)
def create_area(body: AreaRequest, request: Request,
                authorization: str | None = Header(default=None)):
    resolved = session_or_error(request, authorization, farmer_action=True)
    if isinstance(resolved, JSONResponse):
        return resolved
    _, session = resolved
    if not consent.has_current(session, consent.C1, body.c1_notice_version):
        return error(403, "CONSENT_REQUIRED")
    adapter = getattr(request.app.state, "village_adapter", None)
    if adapter is None or adapter.village(body.village_id) is None:
        return error(404, "VILLAGE_NOT_FOUND")
    area_id = secrets.token_hex(8)
    session.areas[area_id] = {
        "village_id": body.village_id,
        "level": "village_area",
        "confirmed_at": body.confirmed_at,
        "c1_notice_version": body.c1_notice_version,
    }
    return {"area_id": area_id, "level": "village_area"}


@router.delete("/areas/{area_id}", status_code=204)
def delete_area(area_id: str, request: Request,
                authorization: str | None = Header(default=None)):
    resolved = session_or_error(request, authorization, farmer_action=True)
    if isinstance(resolved, JSONResponse):
        return resolved
    _, session = resolved
    if session.areas.pop(area_id, None) is None:
        return error(404, "AREA_NOT_FOUND")
    for store in (session.observations, session.readbacks, session.answers):
        for key in [k for k, v in store.items() if v["area_id"] == area_id]:
            del store[key]
    return None
