"""GET /health. Reports status, mode, provider states and version only.

No secrets, settings values, session data or coordinates. Does not touch any
session, so it never resets the farmer-action timer.
"""

from fastapi import APIRouter, Request

from app import VERSION

router = APIRouter()


@router.get("/health")
def health(request: Request) -> dict:
    state = request.app.state
    return {
        "status": "ok",
        "data_mode": state.settings.data_mode,
        "providers": {
            "satellite": state.satellite_provider_id,
            "speech_to_text": state.speech_adapter.provider_id,
            "text_to_speech": (state.tts_client.provider_id if getattr(state, "tts_client", None)
                               else state.speech_adapter.provider_id
                               if getattr(state.speech_adapter, "supports_synthesis", False) else "unavailable"),
            "llm": state.llm_client.provider_id if getattr(state, "llm_client", None) else "unavailable",
        },
        "version": VERSION,
    }
