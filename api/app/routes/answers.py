"""Read-back and answer routes (proposed contracts, approved for this milestone as D2).

Both require current C1. Question text is used only in request memory: it is
never stored, logged or echoed back.
"""

from __future__ import annotations

import secrets
from typing import Literal

from fastapi import APIRouter, Header, Request
from fastapi.responses import FileResponse
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.domain import consent, data_registry, intent, quality
from app.explain import checks, demo_answers, grounded, template
from app.routes.sessions import error, session_or_error

router = APIRouter()


@router.get("/satellite-image")
def satellite_image(request: Request):
    """Serve only the validated, operator-produced local static image; never a map tile."""
    adapter = getattr(request.app.state, "snapshot_adapter", None)
    path = adapter.satellite_image_path() if adapter else None
    if path is None:
        return error(404, "SATELLITE_IMAGE_UNAVAILABLE")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "no-store"})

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
    # Demo conversation context held in browser memory only: validated topic IDs and structured details.
    # Validated and filtered in demo_answers.parse_context (unknown fields ignored); never stored here.
    context: dict | None = None
    # Optional: the farmer's selected field (session memory) for questions about their own measurements.
    field_id: str | None = Field(default=None, max_length=32)
    # Opt-in: keep this question and answer in the session's history. Only honoured with current C5.
    save_question: bool = False
    # The recorded demo conversation: answered deterministically only for its exact prompts (real mode).
    demo_script: bool = False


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
    adapter = getattr(request.app.state, "village_adapter", None)
    if adapter is None:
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

    from app.explain import demo_script
    pid = demo_script.match(body.question_text) if body.demo_script else None
    if pid and request.app.state.settings.data_mode == "real":
        out = _scripted_answer(pid, body, request, session, adapter)
    elif request.app.state.settings.data_mode == "real":
        out = _real_answer(body, request, session, adapter, village)
    else:
        out = _demo_answer(body, request, session)
    if isinstance(out, dict):
        out["saved"] = _maybe_save(body, session, out)
    return out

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


def _scripted_answer(pid: str, body: AnswerRequest, request: Request, session, adapter) -> dict:
    """Curated, deterministic demo answer (no LLM). Stored like any answer so it can be spoken."""
    from app.explain import demo_script
    st = request.app.state
    r = demo_script.answer(pid, body.language, snapshot=adapter.snapshot, market=getattr(st, "market_client", None),
                           forecast=getattr(st, "forecast_client", None))
    answer_id = secrets.token_hex(8)
    session.answers[answer_id] = {"area_id": body.area_id, "observation_ids": [], "answer_text": r["answer_text"],
                                  "limitations": [], "language": body.language}
    return {"status": "ok", "answer_id": answer_id, "answer_text": r["answer_text"], "language": body.language,
            "evidence": [], "limitations": [], "data_used": r["data_used"], "not_available": [], "method": "demo_script",
            "follow_up": None, "context": {"topics": [], "reply_language": body.language}, "details": r["details"],
            "parts": r["parts"], "suggestions": r["suggestions"], "cards": r["cards"], "demo_script": True, "prompt_id": pid}


@router.get("/demo/prompts")
def demo_prompts(language: str = "en"):
    from app.explain import demo_script
    return demo_script.prompt_list("hi" if language == "hi" else "en")


def _maybe_save(body: AnswerRequest, session, out: dict) -> bool:
    """Store the question and answer ONLY when the farmer asked to and has current C5 consent.
    Session memory only (deleted with the session; withdrawing C5 deletes all saved items). Never logged."""
    if not body.save_question or not consent.has_current(session, consent.C5) or not isinstance(out, dict):
        return False
    text = out.get("answer_text")
    if not text:
        return False
    from datetime import datetime, timezone
    field = session.fields.get(body.field_id) if body.field_id else None
    session.saved.append({"id": secrets.token_hex(6), "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                          "question": body.question_text, "answer": text, "language": body.language,
                          "field": field["name"] if field else None})
    del session.saved[:-50]
    return True


def _real_answer(body: AnswerRequest, request: Request, session, adapter, village):
    """Real-data mode (PLAN.md 5e): the question is interpreted only now, after C1, by the local
    LLM (or keywords), and answered only from the verified operator snapshot. The question text
    is used in request memory only: never stored, logged or echoed."""
    entries = data_registry.build("real", snapshot=adapter.snapshot)
    name = village.get("short_hi" if body.language == "hi" else "short_en") or template.village_name(village, body.language)
    result = grounded.answer(body.question_text, body.language, entries, name,
                             llm=getattr(request.app.state, "llm_client", None),
                             market=getattr(request.app.state, "market_client", None),
                             forecast=getattr(request.app.state, "forecast_client", None),
                             field=session.fields.get(body.field_id) if body.field_id else None,
                             snapshot=adapter.snapshot, context=body.context)
    answer_id = secrets.token_hex(8)
    session.answers[answer_id] = {"area_id": body.area_id, "observation_ids": [],
                                  "answer_text": result["answer_text"], "limitations": [],
                                  "language": body.language}
    # Only a question the farmer can answer by voice (which crop?) keeps the microphone open.
    status = "follow_up" if result.get("follow_up") in ("commodity", "sowing_date", "crop_stage") else "ok"
    return {"status": status, "answer_id": answer_id, "answer_text": result["answer_text"],
            "language": body.language, "evidence": [], "limitations": [],
            "data_used": result["data_used"], "not_available": result["not_available"],
            "method": result["method"], "follow_up": result.get("follow_up"),
            "context": result.get("context"), "details": result.get("details", []), "parts": result.get("parts", []),
            "suggestions": result.get("suggestions", []), "cards": result.get("cards", []),
            "area": {"note": village.get("area_note"), "credit": village.get("area_credit")}}


def _demo_answer(body: AnswerRequest, request: Request, session):
    """Demo mode: answers only from the simulated dataset for the fictional Sample village.
    The local LLM (if present) only picks topics; all wording is template text. The question
    text is used in request memory only: never stored, logged or echoed."""
    result = demo_answers.answer(body.question_text, body.language,
                                 llm=getattr(request.app.state, "llm_client", None), context=body.context)
    answer_id = secrets.token_hex(8)
    session.answers[answer_id] = {"area_id": body.area_id, "observation_ids": [],
                                  "answer_text": result["answer_text"], "limitations": ["FICTIONAL_SAMPLE"],
                                  "language": body.language}
    # status "follow_up": a short question asking for missing context (spoken like an answer).
    return {"status": result["status"], "answer_id": answer_id, "answer_text": result["answer_text"],
            "language": body.language, "evidence": [], "limitations": ["FICTIONAL_SAMPLE"],
            "data_used": result["data_used"], "not_available": [], "method": result["method"],
            "topics": result["topics"], "details": result["details"], "follow_up": result["follow_up"],
            "suggestions": result.get("suggestions", []), "context": result.get("context")}
