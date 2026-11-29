"""AgriWise Qwen3-ASR comparison service (TEMPORARY, local test only).

- Development-only second speech-to-text engine, used only when the API runs
  with SPEECH_COMPARE=1. Not part of the normal flow.
- Input: raw 16 kHz mono 16-bit little-endian PCM (no FFmpeg/PyAV needed).
- Loads Qwen/Qwen3-ASR-0.6B-hf from the read-only /models folder with offline
  settings; never downloads. Hub kernels are disabled (USE_HUB_KERNELS=0).
- Runs only on the internal-only Compose network. Audio and transcripts are
  processed in memory: never stored, cached or logged.
- Qwen3-ASR returns no confidence score.
"""

from __future__ import annotations

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("USE_HUB_KERNELS", "0")

MODEL_DIR = os.environ.get("QWEN_MODEL_DIR", "/models/qwen3-asr-0.6b-hf")
PORT = int(os.environ.get("SPEECH_PORT", "9001"))
RATE = 16000
MAX_BYTES = 2 * 1024 * 1024
MIN_BYTES = 200
MAX_SECONDS = 30

_model = None
_processor = None
_error: str | None = None
_load_lock = threading.Lock()
_run_lock = threading.Lock()  # one transcription at a time


def _load():
    global _model, _processor, _error
    with _load_lock:
        if _model is not None or _error is not None:
            return _model
        if not os.path.isfile(os.path.join(MODEL_DIR, "model.safetensors")):
            _error = "MODEL_MISSING"
            return None
        try:
            import torch
            from transformers import AutoModelForMultimodalLM, AutoProcessor
            _processor = AutoProcessor.from_pretrained(MODEL_DIR, local_files_only=True)
            _model = AutoModelForMultimodalLM.from_pretrained(MODEL_DIR, local_files_only=True, dtype=torch.float32)
            _model.eval()
        except Exception:  # noqa: BLE001 - report a code only
            _error = "MODEL_LOAD_FAILED"
        return _model


def transcribe(pcm: bytes, language: str) -> dict:
    import time

    import numpy as np
    import torch

    audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
    if len(audio) > MAX_SECONDS * RATE:
        raise ValueError("AUDIO_TOO_LONG")
    lang = language if language in ("hi", "en") else None  # None: automatic detection
    with _run_lock:
        t0 = time.perf_counter()
        inputs = _processor.apply_transcription_request(audio=audio, language=lang).to(_model.device, _model.dtype)
        t1 = time.perf_counter()
        with torch.inference_mode():
            out = _model.generate(**inputs, max_new_tokens=256, do_sample=False)
        t2 = time.perf_counter()
        new_tokens = out[:, inputs["input_ids"].shape[1]:]
        # "parsed" gives the same transcription as "transcription_only" (both use the same parser)
        # plus the language Qwen detected, read from its "language <NAME><asr_text>" output prefix.
        parsed = _processor.decode(new_tokens, return_format="parsed")
        t3 = time.perf_counter()
    item = parsed[0] if isinstance(parsed, list) else parsed
    text = str(item.get("transcription") or "")
    # Development diagnostic only: a supported language name, never free text. Not logged or stored.
    # None when a language was forced (no prefix is generated) or nothing was detected.
    detected = item.get("language")
    detected = detected if detected in _language_names() else None
    # Development timing numbers only (no audio or text); returned, never logged.
    timings = {"prepare_ms": round((t1 - t0) * 1000), "generate_ms": round((t2 - t1) * 1000),
               "decode_ms": round((t3 - t2) * 1000), "new_tokens": int(new_tokens.shape[1]),
               "audio_s": round(len(audio) / RATE, 2)}
    return {"text": text.strip()[:500], "low_confidence": None, "language": lang,
            "detected_language": detected, "timings": timings}


def _language_names() -> frozenset:
    """The model's supported language names (e.g. "Hindi"), from the installed processor's table."""
    from transformers.models.qwen3_asr import processing_qwen3_asr as qp
    return frozenset(qp.LANGUAGE_CODE_TO_NAME.values())


_warmup: dict | None = None  # timing numbers only


def warm_up() -> None:
    """Load the model and run one synthetic clip (a 1 s 440 Hz tone, generated in memory)
    so the first real attempt does not pay the loading cost. No real audio is involved;
    the output text is discarded."""
    global _warmup
    import math
    import struct
    import time

    t0 = time.perf_counter()
    if _load() is None:
        return
    load_ms = round((time.perf_counter() - t0) * 1000)
    tone = b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / RATE))) for i in range(RATE))
    try:
        result = transcribe(tone, "en")
    except Exception:  # noqa: BLE001 - warm-up is best effort
        _warmup = {"load_ms": load_ms, "failed": 1}
        return
    _warmup = {"load_ms": load_ms, **result["timings"]}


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
        present = os.path.isfile(os.path.join(MODEL_DIR, "model.safetensors"))
        self._send(200, {"status": "ok", "model": "qwen3-asr-0.6b-hf", "model_present": present, "error": _error,
                          "warmed_up": _warmup is not None and "failed" not in _warmup, "warmup": _warmup})

    def do_POST(self):  # noqa: N802
        url = urlparse(self.path)
        if url.path != "/transcribe":
            return self._send(404, {"error": "NOT_FOUND"})
        if not (self.headers.get("Content-Type") or "").startswith("audio/pcm"):
            return self._send(415, {"error": "AUDIO_TYPE_UNSUPPORTED"})
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BYTES:
            return self._send(413, {"error": "AUDIO_TOO_LARGE"})
        if length < MIN_BYTES or length % 2:
            return self._send(422, {"error": "AUDIO_TOO_SHORT"})
        pcm = self.rfile.read(length)
        language = parse_qs(url.query).get("language", ["auto"])[0]
        if _load() is None:
            return self._send(503, {"error": _error or "MODEL_UNAVAILABLE"})
        try:
            result = transcribe(pcm, language)
        except ValueError as exc:
            return self._send(422, {"error": str(exc) if str(exc) == "AUDIO_TOO_LONG" else "AUDIO_UNREADABLE"})
        except Exception:  # noqa: BLE001 - report a code only
            return self._send(422, {"error": "AUDIO_UNREADABLE"})
        finally:
            pcm = b""  # dropped; never stored
        self._send(200, result)


if __name__ == "__main__":
    # Warm up in the background so /health answers while the model loads.
    threading.Thread(target=warm_up, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
