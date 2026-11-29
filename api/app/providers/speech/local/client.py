"""Client for the internal AgriWise speech service (Stage 2, speech-to-text only).

The speech service runs on the AgriWise PC on an internal-only Compose network.
It is an internal component, not an external provider. Audio bytes are passed
through in memory: never stored, cached or logged here. Text-to-speech is not
available until local voices clear their licence review.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from app.providers.speech.local.stub import TranscriptionError

TIMEOUT_SECONDS = 60


class SynthesisUnavailable(Exception):
    pass


class LocalSpeechClient:
    provider_id = "local_whisper"
    is_external = False
    supports_audio = True
    supports_synthesis = False

    def __init__(self, base_url: str) -> None:
        self._base = base_url.rstrip("/")

    def transcribe_simulated(self, phrase_id: str) -> str:
        # Simulated phrases are a Stage 1 feature only.
        raise TranscriptionError("TRANSCRIPTION_FAILED")

    def transcribe_audio(self, audio: bytes, content_type: str, language: str) -> dict:
        query = urllib.parse.urlencode({"language": language})
        req = urllib.request.Request(
            f"{self._base}/transcribe?{query}", data=audio, method="POST",
            headers={"Content-Type": content_type or "application/octet-stream"},
        )
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            code = "AUDIO_UNREADABLE" if exc.code == 422 else "SPEECH_UNAVAILABLE"
            raise TranscriptionError(code) from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            raise TranscriptionError("SPEECH_UNAVAILABLE") from None
        finally:
            audio = b""  # drop the reference; nothing is kept
        return {
            "transcript": str(body.get("text", ""))[:500],
            "low_confidence": bool(body.get("low_confidence", True)),
            "language": body.get("language"),
            # Development timing numbers from the speech service (no content); never logged.
            "timings": body.get("timings") if isinstance(body.get("timings"), dict) else None,
        }

    def synthesize(self, text: str, language: str) -> dict:
        raise SynthesisUnavailable("TTS_UNAVAILABLE")
