"""Client for the internal Qwen3-ASR service: the sole engine when SPEECH_ENGINE=qwen
(hackathon MVP), and the second engine in the development-only comparison mode.

Sends raw 16 kHz mono 16-bit PCM in memory. Nothing is stored, cached or logged.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from app.providers.speech.local.stub import TranscriptionError

TIMEOUT_SECONDS = 120


class QwenSpeechClient:
    provider_id = "local_qwen3_asr_0_6b"
    is_external = False
    supports_audio = True
    audio_format = "pcm16k"  # accepts only 16 kHz mono 16-bit PCM (converted in the browser)
    supports_synthesis = False

    def __init__(self, base_url: str) -> None:
        self._base = base_url.rstrip("/")

    def transcribe_pcm(self, pcm: bytes, language: str, timeout: float = TIMEOUT_SECONDS) -> dict:
        query = urllib.parse.urlencode({"language": language})
        req = urllib.request.Request(
            f"{self._base}/transcribe?{query}", data=pcm, method="POST",
            headers={"Content-Type": "audio/pcm;rate=16000;channels=1;bits=16"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise TranscriptionError("AUDIO_UNREADABLE" if exc.code == 422 else "SPEECH_UNAVAILABLE") from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            raise TranscriptionError("SPEECH_UNAVAILABLE") from None
        timings = body.get("timings") if isinstance(body.get("timings"), dict) else None
        return {"transcript": str(body.get("text", ""))[:500], "low_confidence": None, "timings": timings,
                "detected_language": _detected(body.get("detected_language"))}

    def transcribe_simulated(self, phrase_id: str) -> str:
        # Simulated phrases are a Stage 1 feature only.
        raise TranscriptionError("TRANSCRIPTION_FAILED")

    def synthesize(self, text: str, language: str) -> dict:
        raise TranscriptionError("TTS_UNAVAILABLE")  # never reached: supports_synthesis is False


def _detected(value) -> str | None:
    """Development diagnostic: a short language name such as "Hindi", or None. Never free text."""
    if isinstance(value, str) and value.isascii() and value.isalpha() and len(value) <= 20:
        return value
    return None
