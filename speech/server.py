"""AgriWise local speech service: speech-to-text only (Stage 2).

- Runs on the AgriWise PC, on an internal-only Compose network with no internet.
- Loads the Whisper "small" model (CTranslate2 format, for faster-whisper) from the
  read-only /models folder. It never downloads anything (local_files_only, HF offline).
- Audio is decoded and transcribed in memory. Nothing is written to disk, cached
  or logged: no audio, no transcript text.
- Text-to-speech is not included until local voices clear their licence review.

Patterns (in-memory decoding, VAD, low-confidence flags, one transcription at a
time) are adapted from the project owner's receptionist_demo; no clinic code is used.
"""

from __future__ import annotations

import io
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

os.environ.setdefault("HF_HUB_OFFLINE", "1")

MODEL_DIR = os.environ.get("STT_MODEL_DIR", "/models/faster-whisper-small")
DEVICE = os.environ.get("STT_DEVICE", "cpu")
COMPUTE_TYPE = os.environ.get("STT_COMPUTE_TYPE", "int8")
PORT = int(os.environ.get("SPEECH_PORT", "9000"))
MAX_BYTES = 2 * 1024 * 1024
MIN_BYTES = 200
MAX_SECONDS = 30
MAX_CHARS = 500

# No vocabulary prompt: a keyword list leaked its words into transcripts
# (e.g. "गाँव" replacing a spoken "क्या"). Whisper hears only the audio.

_model = None
_model_error: str | None = None
_load_lock = threading.Lock()
_run_lock = threading.Lock()  # one transcription at a time


def _load_model():
    global _model, _model_error
    with _load_lock:
        if _model is not None or _model_error is not None:
            return _model
        if not os.path.isfile(os.path.join(MODEL_DIR, "model.bin")):
            _model_error = "MODEL_MISSING"
            return None
        try:
            from faster_whisper import WhisperModel
            _model = WhisperModel(MODEL_DIR, device=DEVICE, compute_type=COMPUTE_TYPE, local_files_only=True)
        except Exception:  # noqa: BLE001 - report a code only, never details that could include data
            _model_error = "MODEL_LOAD_FAILED"
        return _model


def transcribe(audio: bytes, language: str) -> dict:
    import time

    from faster_whisper import decode_audio

    t0 = time.perf_counter()
    samples = decode_audio(io.BytesIO(audio), sampling_rate=16000)
    t1 = time.perf_counter()
    if len(samples) > MAX_SECONDS * 16000:
        raise ValueError("AUDIO_TOO_LONG")
    # The app sends its selected language ("hi" or "en"); "auto" falls back to Whisper's own detection.
    lang = language if language in ("hi", "en") else None
    with _run_lock:
        segments, info = _model.transcribe(
            samples, language=lang, task="transcribe", beam_size=1, temperature=0.0,
            # Softer voice detection so soft word edges and short pauses are not cut out
            # (the browser already trims leading and trailing silence).
            vad_filter=True, vad_parameters={"min_silence_duration_ms": 1000, "speech_pad_ms": 400},
            condition_on_previous_text=False, without_timestamps=True, initial_prompt=None,
        )
        segments = list(segments)
    t2 = time.perf_counter()
    text = " ".join(seg.text.strip() for seg in segments).strip()[:MAX_CHARS]
    low = (not text) or any(
        seg.avg_logprob < -0.9 or seg.no_speech_prob > 0.6 or seg.compression_ratio > 2.4 for seg in segments
    )
    # Development timing numbers only (no audio or text); returned, never logged.
    timings = {"decode_ms": round((t1 - t0) * 1000), "inference_ms": round((t2 - t1) * 1000),
               "audio_s": round(len(samples) / 16000, 2)}
    return {"text": text, "low_confidence": low, "language": info.language, "timings": timings}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002 - never log requests
        return

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        if urlparse(self.path).path != "/health":
            return self._send(404, {"error": "NOT_FOUND"})
        model_ready = os.path.isfile(os.path.join(MODEL_DIR, "model.bin"))
        self._send(200, {"status": "ok", "model": "small", "model_present": model_ready,
                         "error": _model_error})

    def do_POST(self):  # noqa: N802
        url = urlparse(self.path)
        if url.path != "/transcribe":
            return self._send(404, {"error": "NOT_FOUND"})
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BYTES:
            return self._send(413, {"error": "AUDIO_TOO_LARGE"})
        if length < MIN_BYTES:
            return self._send(422, {"error": "AUDIO_TOO_SHORT"})
        audio = self.rfile.read(length)
        language = parse_qs(url.query).get("language", ["auto"])[0]
        if _load_model() is None:
            return self._send(503, {"error": _model_error or "MODEL_UNAVAILABLE"})
        try:
            result = transcribe(audio, language)
        except ValueError as exc:
            return self._send(422, {"error": str(exc) if str(exc) == "AUDIO_TOO_LONG" else "AUDIO_UNREADABLE"})
        except Exception:  # noqa: BLE001 - decoding errors; report a code only
            return self._send(422, {"error": "AUDIO_UNREADABLE"})
        finally:
            audio = b""  # dropped; never stored
        self._send(200, result)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
