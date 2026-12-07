"""AgriWise local TTS service (Piper; PLAN.md 5e). Internal network only, offline.

- POST /synthesize {"text", "language": "hi"|"en"} -> audio/wav (in memory, Cache-Control: no-store)
- GET /health -> voice availability
Voices (read-only from /models/piper): hi_IN-priyamvada-medium (CC BY-NC-SA 4.0, educational,
non-commercial use, credited) and en_GB-cori-medium (CC BY 4.0, voice of a named LibriVox reader,
credited). No voice cloning. Generated audio is never written to disk, cached or logged.
The piper-tts engine is GPL-3.0-or-later: this image is for local use only; do not publish it.
"""

from __future__ import annotations

import io
import json
import os
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VOICE_DIR = os.environ.get("PIPER_VOICE_DIR", "/models/piper")
VOICES = {"hi": "hi_IN-priyamvada-medium", "en": "en_GB-cori-medium"}
PORT = int(os.environ.get("TTS_PORT", "9002"))
MAX_CHARS = 4000
MAX_BODY = 48 * 1024

_voices: dict = {}
_errors: dict = {}
_lock = threading.Lock()  # one synthesis at a time


def load_voices() -> None:
    from piper import PiperVoice

    for lang, name in VOICES.items():
        path = os.path.join(VOICE_DIR, f"{name}.onnx")
        if not (os.path.isfile(path) and os.path.isfile(path + ".json")):
            _errors[lang] = "VOICE_MISSING"
            continue
        try:
            _voices[lang] = PiperVoice.load(path)
        except Exception:  # noqa: BLE001 - report a code only
            _errors[lang] = "VOICE_LOAD_FAILED"


def synthesize(text: str, language: str) -> bytes:
    buf = io.BytesIO()
    with _lock, wave.open(buf, "wb") as wav:
        _voices[language].synthesize_wav(text, wav)
    return buf.getvalue()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002 - never log requests
        return

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        if self.path != "/health":
            return self._json(404, {"error": "NOT_FOUND"})
        self._json(200, {"status": "ok", "voices": {k: k in _voices for k in VOICES}, "errors": _errors})

    def do_POST(self):  # noqa: N802
        if self.path != "/synthesize":
            return self._json(404, {"error": "NOT_FOUND"})
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            return self._json(413, {"error": "BAD_LENGTH"})
        try:
            req = json.loads(self.rfile.read(length).decode("utf-8"))
            text, language = str(req["text"]).strip(), req["language"]
        except (ValueError, KeyError, TypeError):
            return self._json(422, {"error": "BAD_REQUEST"})
        if not text or len(text) > MAX_CHARS or language not in VOICES:
            return self._json(422, {"error": "BAD_REQUEST"})
        if language not in _voices:
            return self._json(503, {"error": _errors.get(language, "VOICE_UNAVAILABLE")})
        try:
            audio = synthesize(text, language)
        except Exception:  # noqa: BLE001
            return self._json(500, {"error": "SYNTHESIS_FAILED"})
        finally:
            text = ""
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(audio)))
        self.end_headers()
        self.wfile.write(audio)


if __name__ == "__main__":
    load_voices()
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
