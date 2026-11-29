"""Read-back and answer routes (proposed contracts, approved for this milestone as D2).

Both require current C1. Question text is used only in request memory: it is
never stored, logged or echoed back.
"""

from __future__ import annotations

import secrets
from typing import Literal

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.domain import consent, intent, quality
from app.explain import checks, template
from app.routes.sessions import error, session_or_error

router = APIRouter()

EVIDENCE_KEYS = ("provenance", "source", "source_id", "label", "observed_at", "metric",
                 "ndvi_mean", "cloud_fraction", "valid_pixel_fraction", "quality_flag",
                 "includes_non_crop_land")


class ReadbackRequest(BaseModel):
    area_id: str
    intent: str
    language: Literal["en", "hi"]


class AnswerRequest(BaseModel):
    area_id: str
    intent: str
    language: Literal["en", "hi"]
    question_text: str = Field(min_length=1, max_length=500)


def _area_and_village(request: Request, authorization: str | None, area_id: str):
    resolved = session_or_error(request, authorization, farmer_action=True)
    if isinstance(resolved, JSONResponse):
        return resolved
    _, session = resolved
    if not consent.has_current(session, consent.C1):
        return error(403, "CONSENT_REQUIRED")
    area = session.areas.get(area_id)
    if area is None:
        return error(404, "AREA_NOT_FOUND")
    adapter = getattr(request.app.state, "demo_adapter", None)
    if adapter is None:
        # Real-data evidence is not built; real-data mode cannot start without an approved provider.
        return error(503, "PROVIDER_UNAVAILABLE")
    return session, area, adapter, adapter.village(area["village_id"])


@router.post("/readback")
def create_readback(body: ReadbackRequest, request: Request,
                    authorization: str | None = Header(default=None)):
    resolved = _area_and_village(request, authorization, body.area_id)
    if isinstance(resolved, JSONResponse):
        return resolved
    session, area, adapter, village = resolved
    if body.intent not in intent.SUPPORTED:
        return {"status": "unsupported", "readback_id": None,
                "text": template.UNSUPPORTED[body.language], "language": body.language}
    text = template.build_readback(village, body.language)
    readback_id = secrets.token_hex(8)
    session.readbacks[readback_id] = {"area_id": body.area_id, "text": text, "language": body.language}
    return {"status": "ok", "readback_id": readback_id, "text": text, "language": body.language}


@router.post("/answers")
def create_answer(body: AnswerRequest, request: Request,
                  authorization: str | None = Header(default=None)):
    resolved = _area_and_village(request, authorization, body.area_id)
    if isinstance(resolved, JSONResponse):
        return resolved
    session, area, adapter, village = resolved

    # The server re-checks the question type against the confirmed text.
    if body.intent not in intent.SUPPORTED or intent.classify(body.question_text) != body.intent:
        return {"status": "unsupported", "answer_id": None, "language": body.language,
                "answer_text": template.UNSUPPORTED[body.language], "evidence": [], "limitations": []}

    observation = adapter.observation_for(area["village_id"])
    if observation is None:
        return {"status": "no_observation", "answer_id": None, "answer_text": None,
                "language": body.language, "evidence": [], "limitations": ["NO_OBSERVATION"]}

    evidence = {k: observation[k] for k in EVIDENCE_KEYS}
    observation_id = secrets.token_hex(8)
    session.observations[observation_id] = {"area_id": body.area_id, **evidence}

    insufficient = quality.insufficiency_reasons(observation)
    text, limitations = template.build_answer(observation, village, body.language, insufficient)
    if not checks.passes(text, observation, limitations, body.language, insufficient):
        return {"status": "not_prepared", "answer_id": None, "answer_text": None,
                "language": body.language, "evidence": [evidence], "limitations": limitations}

    answer_id = secrets.token_hex(8)
    session.answers[answer_id] = {
        "area_id": body.area_id,
        "observation_ids": [observation_id],
        "answer_text": text,
        "limitations": limitations,
        "language": body.language,
    }
    return {"status": "ok", "answer_id": answer_id, "answer_text": text, "language": body.language,
            "evidence": [evidence], "limitations": limitations}
