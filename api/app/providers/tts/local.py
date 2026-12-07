"""Client for the local Piper TTS service (internal network only; PLAN.md 5e).

Sends only AgriWise's own stored answer text; receives WAV bytes, held in memory for this
response only. Nothing is cached, stored or logged.
"""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
import wave

from app.providers.tts.speech_text import to_spoken

TIMEOUT = 60
MAX_CHARS = 1500
SPOKEN_MAX_CHARS = 4000  # spelled-out numbers make the spoken form longer (tts/server.py limit)
# Silence added around Piper's speech (fix 2026-11-29): Piper starts speaking 0–90 ms into the WAV and
# stops ~100–300 ms before its end, so output-device wake-up (Bluetooth/USB) or the next action could
# clip the first/last word. Padding makes those cut silence instead of words.
# Raised 250 -> 800 ms (2026-11-30): "Demo", the first word of "Demo example for Rabi…", sits 100–380 ms
# into Piper's WAV and was still not heard, while "example" (~600 ms in) was. The output device
# was dropping roughly the first half second, so speech now starts after 800 ms of silence.
LEAD_SILENCE_MS = 800
TAIL_SILENCE_MS = 400


def pad_wav(data: bytes, lead_ms: int = LEAD_SILENCE_MS, tail_ms: int = TAIL_SILENCE_MS) -> bytes:
    """Return the same WAV with silence before and after; the speech samples are unchanged."""
    try:
        with wave.open(io.BytesIO(data)) as w:
            params = w.getparams()
            frames = w.readframes(w.getnframes())
    except (wave.Error, EOFError):
        raise TTSError("TTS_UNAVAILABLE") from None
    silence = lambda ms: b"\x00" * (int(params.framerate * ms / 1000) * params.sampwidth * params.nchannels)
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(params.nchannels)
        w.setsampwidth(params.sampwidth)
        w.setframerate(params.framerate)
        w.writeframes(silence(lead_ms) + frames + silence(tail_ms))
    return out.getvalue()


class TTSError(Exception):
    pass


class LocalTTSClient:
    provider_id = "local_piper"

    def __init__(self, base_url: str) -> None:
        self._base = base_url.rstrip("/")

    def synthesize(self, text: str, language: str) -> bytes:
        if not text or len(text) > MAX_CHARS or language not in ("hi", "en"):
            raise TTSError("TTS_BAD_INPUT")
        # Spoken form in the same language (numbers, dates, units, abbreviations spelled out).
        spoken = to_spoken(text, language)
        if len(spoken) > SPOKEN_MAX_CHARS:
            raise TTSError("TTS_BAD_INPUT")
        req = urllib.request.Request(f"{self._base}/synthesize", method="POST",
                                     data=json.dumps({"text": spoken, "language": language}).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                if not (r.headers.get("Content-Type") or "").startswith("audio/wav"):
                    raise TTSError("TTS_UNAVAILABLE")
                return pad_wav(r.read())
        except (urllib.error.URLError, TimeoutError, OSError):
            raise TTSError("TTS_UNAVAILABLE") from None
