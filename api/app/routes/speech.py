"""Speech routes (proposed contracts, approved for the local voice milestone as D2).

Gates:
- /speech/transcribe requires C3. With the local speech engine it accepts raw
  audio (Stage 2); with the stub it accepts a simulated phrase ID (Stage 1 tests).
  Audio and transcripts are handled in memory only: never stored or logged.
  The transcript is returned to the phone; nothing derived from it is kept.
- /speech/synthesize requires spoken replies to be on. Local voices are not
  approved yet, so the local engine returns TTS_UNAVAILABLE. An external engine
  would also require C4 and project-owner approval; none is approved.
"""

from __future__ import annotations

import asyncio
import io
import time
import wave
from typing import Literal

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from app.domain import consent
from app.explain import template
from app.providers.speech.local.stub import TranscriptionError
from app.providers.tts.local import TTSError
from app.routes.sessions import error, session_or_error

router = APIRouter()

MIN_AUDIO_BYTES = 200
MAX_AUDIO_BYTES = 2 * 1024 * 1024
LANGUAGES = ("auto", "hi", "en")


class SynthesisRequest(BaseModel):
    kind: Literal["readback", "answer", "fixed"]
    ref: str
    language: Literal["en", "hi"] | None = None


def _pcm_to_wav(pcm: bytes) -> bytes:
    """Wrap 16 kHz mono 16-bit PCM in an in-memory WAV container (for the Whisper service)."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(pcm)
    return buf.getvalue()


def _timed(fn, *args) -> dict:
    start = time.perf_counter()
    try:
        return {"result": fn(*args), "ms": round((time.perf_counter() - start) * 1000)}
    except TranscriptionError as exc:
        return {"error": str(exc), "ms": round((time.perf_counter() - start) * 1000)}


ORDERS = ("parallel", "sequential", "qwen_first")
QWEN_FIRST_TIMEOUT_SECONDS = 10


async def _qwen_first(whisper, qwen, pcm: bytes, language: str, started: float, read_ms: int):
    """TEMPORARY development-only Qwen-first test: Qwen runs alone (Whisper idle, so no CPU
    contention). Only if Qwen fails or takes longer than 10 s does the same in-memory clip
    go to Whisper. Confirm continues with the words of whichever engine produced them.
    Returned to the phone only; nothing is stored or logged.
    """
    q = await asyncio.to_thread(_timed, qwen.transcribe_pcm, pcm, language, QWEN_FIRST_TIMEOUT_SECONDS)
    if "result" in q:
        qr = q["result"]
        return {
            "transcript": qr["transcript"], "low_confidence": False, "language": language, "simulated": False,
            "compare": {
                "order": "qwen_first", "used": "qwen", "fallback": False,
                "api": {"read_ms": read_ms, "total_ms": round((time.perf_counter() - started) * 1000)},
                "qwen": {"text": qr["transcript"], "low_confidence": None, "ms": q["ms"],
                         "engine": qr.get("timings")},
                "whisper": {"skipped": True},
            },
        }
    t_wav = time.perf_counter()
    wav = _pcm_to_wav(pcm)
    wav_ms = round((time.perf_counter() - t_wav) * 1000)
    w = await asyncio.to_thread(_timed, whisper.transcribe_audio, wav, "audio/wav", language)
    wav = b""
    if "error" in w:
        code = w["error"]
        return error(503 if code == "SPEECH_UNAVAILABLE" else 422, code)
    wr = w["result"]
    return {
        "transcript": wr["transcript"], "low_confidence": wr["low_confidence"],
        "language": wr.get("language"), "simulated": False,
        "compare": {
            "order": "qwen_first", "used": "whisper", "fallback": True,
            "api": {"read_ms": read_ms, "wav_ms": wav_ms,
                    "total_ms": round((time.perf_counter() - started) * 1000)},
            "qwen": {"error": q["error"], "ms": q["ms"]},
            "whisper": {"text": wr["transcript"], "low_confidence": wr["low_confidence"], "ms": w["ms"],
                        "engine": wr.get("timings")},
        },
    }


async def _compare(whisper, qwen, pcm: bytes, language: str, order: str, started: float, read_ms: int):
    """TEMPORARY development-only: the same in-memory clip to both engines.

    order="parallel" runs both at once (they compete for the CPU); order="sequential" runs
    Whisper, then Qwen, so each engine's time is measured without contention.
    Whisper's transcript stays the main one (Confirm continues with it). Transcripts and
    timing numbers are returned to the phone only; nothing is stored or logged.
    """
    if order == "qwen_first":
        return await _qwen_first(whisper, qwen, pcm, language, started, read_ms)
    t_wav = time.perf_counter()
    wav = _pcm_to_wav(pcm)
    wav_ms = round((time.perf_counter() - t_wav) * 1000)
    if order == "sequential":
        w = await asyncio.to_thread(_timed, whisper.transcribe_audio, wav, "audio/wav", language)
        q = await asyncio.to_thread(_timed, qwen.transcribe_pcm, pcm, language)
    else:
        w, q = await asyncio.gather(
            asyncio.to_thread(_timed, whisper.transcribe_audio, wav, "audio/wav", language),
            asyncio.to_thread(_timed, qwen.transcribe_pcm, pcm, language),
        )
    wav = b""
    if "error" in w:
        code = w["error"]
        return error(503 if code == "SPEECH_UNAVAILABLE" else 422, code)
    wr = w["result"]
    qwen_part = ({"text": q["result"]["transcript"], "low_confidence": None, "ms": q["ms"],
                  "engine": q["result"].get("timings")}
                 if "result" in q else {"error": q["error"], "ms": q["ms"]})
    return {
        "transcript": wr["transcript"], "low_confidence": wr["low_confidence"],
        "language": wr.get("language"), "simulated": False,
        "compare": {
            "order": order,
            # Development timing numbers only (milliseconds); never logged or stored.
            "api": {"read_ms": read_ms, "wav_ms": wav_ms,
                    "total_ms": round((time.perf_counter() - started) * 1000)},
            "whisper": {"text": wr["transcript"], "low_confidence": wr["low_confidence"], "ms": w["ms"],
                        "engine": wr.get("timings")},
            "qwen": qwen_part,
        },
    }


@router.get("/speech/compare")
def compare_mode(request: Request):
    """TEMPORARY development-only: tells the app whether comparison mode is on. No session needed."""
    return {"enabled": getattr(request.app.state, "qwen_client", None) is not None}


@router.post("/speech/transcribe")
async def transcribe(request: Request, language: str = "auto", rate: int = 0, order: str = "parallel",
                     authorization: str | None = Header(default=None)):
    started = time.perf_counter()
    resolved = session_or_error(request, authorization, farmer_action=True)
    if isinstance(resolved, JSONResponse):
        return resolved
    _, session = resolved
    if not consent.has_current(session, consent.C3):
        return error(403, "CONSENT_REQUIRED")
    adapter = request.app.state.speech_adapter
    content_type = request.headers.get("content-type", "")

    if content_type.startswith("application/json"):
        # Stage 1 simulated phrase (stub only).
        try:
            body = await request.json()
            phrase_id = str(body["simulated_phrase_id"])
        except (ValueError, KeyError, TypeError):
            return error(422, "TRANSCRIPTION_FAILED")
        try:
            text = adapter.transcribe_simulated(phrase_id)
        except TranscriptionError as exc:
            return error(422, str(exc))
        return {"transcript": text, "simulated": True}

    # Stage 2: real audio, transcribed by the local speech service.
    if not getattr(adapter, "supports_audio", False):
        return error(503, "SPEECH_UNAVAILABLE")
    if language not in LANGUAGES:
        return error(422, "LANGUAGE_UNSUPPORTED")
    if not content_type.startswith("audio/"):
        return error(415, "AUDIO_TYPE_UNSUPPORTED")
    is_pcm = content_type.startswith("audio/pcm")
    qwen = getattr(request.app.state, "qwen_client", None)
    # Qwen as the sole engine accepts only 16 kHz PCM; anything else is refused, never re-routed.
    pcm_engine = getattr(adapter, "audio_format", None) == "pcm16k"
    if pcm_engine and (not is_pcm or rate != 16000):
        return error(415, "AUDIO_TYPE_UNSUPPORTED")
    # Otherwise raw PCM is accepted only in the TEMPORARY development-only comparison mode.
    if is_pcm and not pcm_engine and (qwen is None or rate != 16000):
        return error(415, "AUDIO_TYPE_UNSUPPORTED")
    if is_pcm and not pcm_engine and order not in ORDERS:
        return error(422, "ORDER_UNSUPPORTED")
    # Reject an oversized declared length before reading anything.
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            declared_bytes = int(declared)
        except ValueError:
            return error(400, "BAD_CONTENT_LENGTH")
        if declared_bytes > MAX_AUDIO_BYTES:
            return error(413, "AUDIO_TOO_LARGE")
    # Read in chunks with a hard cap, so chunked uploads are never fully buffered first.
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_AUDIO_BYTES:
            chunks.clear()
            return error(413, "AUDIO_TOO_LARGE")
        chunks.append(chunk)
    audio = b"".join(chunks)
    chunks.clear()
    if len(audio) < MIN_AUDIO_BYTES or (is_pcm and len(audio) % 2):
        return error(422, "AUDIO_TOO_SHORT")
    if pcm_engine:
        try:
            result = await asyncio.to_thread(adapter.transcribe_pcm, audio, language)
        except TranscriptionError as exc:
            status = 503 if str(exc) == "SPEECH_UNAVAILABLE" else 422
            return error(status, str(exc))
        finally:
            audio = b""  # never kept
        # Qwen3-ASR gives no confidence score; the "I heard" screen is always the check.
        # Returned to the phone only; nothing is stored or logged.
        # detected_language: development diagnostic (a language name such as "Hindi", or null), shown on
        # the "I heard" screen only. Like the transcript, it is never logged or stored.
        return {"transcript": result["transcript"], "low_confidence": False,
                "language": language if language in ("hi", "en") else None,
                "detected_language": result.get("detected_language"), "simulated": False}
    if is_pcm:
        read_ms = round((time.perf_counter() - started) * 1000)
        try:
            return await _compare(adapter, qwen, audio, language, order, started, read_ms)
        finally:
            audio = b""  # never kept
    try:
        result = adapter.transcribe_audio(audio, content_type, language)
    except TranscriptionError as exc:
        status = 503 if str(exc) == "SPEECH_UNAVAILABLE" else 422
        return error(status, str(exc))
    finally:
        audio = b""  # never kept
    # Returned to the phone only; nothing is stored or logged.
    return {"transcript": result["transcript"], "low_confidence": result["low_confidence"],
            "language": result.get("language"), "simulated": False}


@router.post("/speech/synthesize")
def synthesize(body: SynthesisRequest, request: Request,
               authorization: str | None = Header(default=None)):
    resolved = session_or_error(request, authorization, farmer_action=True)
    if isinstance(resolved, JSONResponse):
        return resolved
    _, session = resolved
    if session.spoken_replies is not True:
        return error(409, "SPOKEN_REPLIES_OFF")
    adapter = request.app.state.speech_adapter
    if adapter.is_external:
        # No external speech provider is approved; C4 would also be required.
        if not consent.has_current(session, consent.C4):
            return error(403, "CONSENT_REQUIRED")
        return error(403, "PROVIDER_NOT_APPROVED")
    tts = getattr(request.app.state, "tts_client", None)
    if tts is not None:
        # Local Piper (PLAN.md 5e): only AgriWise's own stored answer text is spoken.
        # The WAV is returned once, never stored or cached; the text answer is always shown.
        if body.kind != "answer":
            return error(422, "TTS_ANSWER_ONLY")
        item = session.answers.get(body.ref)
        if item is None or not item.get("answer_text"):
            return error(404, "NOT_FOUND")
        try:
            wav = tts.synthesize(item["answer_text"], item["language"])
        except TTSError:
            return error(503, "TTS_UNAVAILABLE")
        return Response(content=wav, media_type="audio/wav",
                        headers={"Cache-Control": "no-store", "Content-Disposition": "inline"})
    if not getattr(adapter, "supports_synthesis", False):
        # Local voices are awaiting licence review; answers stay text-only.
        return error(503, "TTS_UNAVAILABLE")

    if body.kind == "readback":
        item = session.readbacks.get(body.ref)
    elif body.kind == "answer":
        item = session.answers.get(body.ref)
    else:
        lang = body.language or session.language or "en"
        fixed = template.FIXED.get(body.ref)
        item = {"text": fixed[lang], "language": lang} if fixed else None
    if item is None:
        return error(404, "NOT_FOUND")
    text = item.get("text") or item.get("answer_text")
    return adapter.synthesize(text, item["language"])
