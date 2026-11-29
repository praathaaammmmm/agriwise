"""Session routes (endpoint names are proposed in ARCHITECTURE.md section 5).

The session token is sent as `Authorization: Bearer <token>` and is never logged.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.domain.session import Session

router = APIRouter()


def error(status: int, code: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": code})


def _token(authorization: str | None) -> str | None:
    if authorization and authorization.startswith("Bearer "):
        return authorization[len("Bearer "):]
    return None


def session_or_error(request: Request, authorization: str | None,
                     farmer_action: bool) -> tuple[str, Session] | JSONResponse:
    """Resolve the caller's session. Only farmer actions reset the 2-hour timer."""
    token = _token(authorization)
    store = request.app.state.store
    session = None
    if token is not None:
        session = store.record_farmer_action(token) if farmer_action else store.get(token)
    if session is None:
        return error(401, "SESSION_EXPIRED")
    return token, session


@router.post("/sessions", status_code=201)
def create_session(request: Request) -> dict:
    token, _ = request.app.state.store.create()
    return {"token": token}


class Preferences(BaseModel):
    spoken_replies: bool | None = None
    language: Literal["en", "hi"] | None = None


@router.put("/sessions/current/preferences")
def set_preferences(body: Preferences, request: Request,
                    authorization: str | None = Header(default=None)):
    resolved = session_or_error(request, authorization, farmer_action=True)
    if isinstance(resolved, JSONResponse):
        return resolved
    _, session = resolved
    if body.spoken_replies is not None:
        session.spoken_replies = body.spoken_replies
    if body.language is not None:
        session.language = body.language
    return {"spoken_replies": session.spoken_replies, "language": session.language}


@router.delete("/sessions/current", status_code=204)
def delete_session(request: Request, authorization: str | None = Header(default=None)):
    token = _token(authorization)
    if token is None or not request.app.state.store.delete(token):
        return error(401, "SESSION_EXPIRED")
    return None
