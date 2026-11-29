"""Hackathon MVP: Qwen3-ASR as the sole engine (SPEECH_ENGINE=qwen), with a fake Qwen service."""

import logging

import pytest
from fastapi.testclient import TestClient

from app.config import ConfigError, Settings, load_settings
from app.domain.consent import C3, C3_NOTICE_VERSION
from app.main import create_app
from app.providers.speech.local import client as whisper_module
from app.providers.speech.local import qwen_client as qc
from app.providers.speech.local.stub import TranscriptionError

PCM = b"\x01\x00" * 16000  # 1 s of 16 kHz mono 16-bit PCM
MARKER = "UNIQUE-QWEN-MARKER"


class FakeQwen(qc.QwenSpeechClient):
    """The real adapter's attributes, with the network call replaced."""

    def __init__(self, fail=None):
        super().__init__("http://speech-qwen:9001")
        self.fail = fail
        self.seen = []

    def transcribe_pcm(self, pcm, language, timeout=qc.TIMEOUT_SECONDS):
        self.seen.append((language, pcm))
        if self.fail:
            raise TranscriptionError(self.fail)
        return {"transcript": f"qwen {MARKER}", "low_confidence": None, "timings": {"generate_ms": 1}}


@pytest.fixture
def no_whisper(monkeypatch):
    """Any attempt to build or call the Whisper client fails the test."""
    def boom(*args, **kwargs):
        raise AssertionError("Whisper must never be called in qwen mode")
    monkeypatch.setattr(whisper_module.LocalSpeechClient, "__init__", boom)
    monkeypatch.setattr(whisper_module.LocalSpeechClient, "transcribe_audio", boom)


def setup(qwen=None):
    app = create_app(Settings("demo", None, speech_engine="qwen"), run_purge_loop=False)
    qwen = qwen or FakeQwen()
    app.state.speech_adapter = qwen
    client = TestClient(app)
    token = client.post("/sessions").json()["token"]
    return client, app, qwen, {"Authorization": f"Bearer {token}"}, token


def grant_c3(client, h):
    assert client.post("/sessions/current/consents", headers=h,
                       json={"type": C3, "notice_version": C3_NOTICE_VERSION}).status_code == 201


def post_pcm(client, h, body=PCM, rate=16000, language="hi", ctype="audio/pcm"):
    return client.post(f"/speech/transcribe?language={language}&rate={rate}",
                       headers={**h, "Content-Type": ctype}, content=body)


def test_setting_and_wiring_build_no_whisper_client(no_whisper):
    s = load_settings({"DATA_MODE": "demo", "SPEECH_ENGINE": "qwen", "QWEN_URL": "http://speech-qwen:9001"})
    assert s.speech_engine == "qwen" and s.speech_compare is False
    app = create_app(s, run_purge_loop=False)  # would raise if a Whisper client were built
    assert isinstance(app.state.speech_adapter, qc.QwenSpeechClient)
    assert app.state.qwen_client is None  # comparison mode off
    client = TestClient(app)
    assert client.get("/speech/compare").json() == {"enabled": False}
    providers = client.get("/health").json()["providers"]
    assert providers["speech_to_text"] == "local_qwen3_asr_0_6b"
    assert providers["text_to_speech"] == "unavailable"


def test_comparison_mode_cannot_be_combined_with_qwen():
    with pytest.raises(ConfigError):
        load_settings({"DATA_MODE": "demo", "SPEECH_ENGINE": "qwen", "SPEECH_COMPARE": "1"})


def test_pcm_transcribed_by_qwen_only(no_whisper):
    client, app, qwen, h, _ = setup()
    grant_c3(client, h)
    body = post_pcm(client, h).json()
    assert body == {"transcript": f"qwen {MARKER}", "low_confidence": False, "language": "hi",
                    "detected_language": None, "simulated": False}
    assert "compare" not in body
    assert qwen.seen == [("hi", PCM)]


def test_requires_c3():
    client, app, qwen, h, _ = setup()
    assert post_pcm(client, h).status_code == 403
    assert qwen.seen == []


@pytest.mark.parametrize("ctype,rate", [("audio/webm", 0), ("audio/wav", 16000), ("audio/pcm", 48000), ("audio/pcm", 0)])
def test_non_pcm_or_wrong_rate_refused_not_rerouted(no_whisper, ctype, rate):
    client, app, qwen, h, _ = setup()
    grant_c3(client, h)
    r = post_pcm(client, h, rate=rate, ctype=ctype)
    assert r.status_code == 415 and r.json() == {"error": "AUDIO_TYPE_UNSUPPORTED"}
    assert qwen.seen == []


def test_order_parameter_ignored_no_comparison(no_whisper):
    client, app, qwen, h, _ = setup()
    grant_c3(client, h)
    r = client.post("/speech/transcribe?language=en&rate=16000&order=parallel",
                    headers={**h, "Content-Type": "audio/pcm"}, content=PCM)
    assert r.status_code == 200 and "compare" not in r.json()


def test_short_or_odd_audio_rejected():
    client, app, qwen, h, _ = setup()
    grant_c3(client, h)
    assert post_pcm(client, h, body=b"\x00" * 100).status_code == 422
    assert post_pcm(client, h, body=PCM + b"\x00").status_code == 422
    assert qwen.seen == []


@pytest.mark.parametrize("code,status", [("SPEECH_UNAVAILABLE", 503), ("AUDIO_UNREADABLE", 422)])
def test_qwen_failure_is_an_error_with_no_whisper_fallback(no_whisper, code, status):
    client, app, qwen, h, _ = setup(FakeQwen(fail=code))
    grant_c3(client, h)
    r = post_pcm(client, h)
    assert r.status_code == status and r.json() == {"error": code}


def test_simulated_phrases_and_synthesis_unavailable():
    client, app, qwen, h, _ = setup()
    grant_c3(client, h)
    r = client.post("/speech/transcribe", headers=h, json={"simulated_phrase_id": "hi_crop"})
    assert r.status_code == 422
    client.put("/sessions/current/preferences", headers=h, json={"spoken_replies": True})
    r = client.post("/speech/synthesize", headers=h, json={"kind": "fixed", "ref": "ask_village"})
    assert r.json() == {"error": "TTS_UNAVAILABLE"}


def test_nothing_stored_or_logged(caplog):
    client, app, qwen, h, token = setup()
    grant_c3(client, h)
    with caplog.at_level(logging.DEBUG):
        assert post_pcm(client, h).status_code == 200
    assert MARKER not in repr(vars(app.state.store.get(token)))
    assert MARKER not in caplog.text


def test_auto_language_passed_to_qwen_for_detection(no_whisper):
    """The app sends language=auto for Qwen, whatever the interface language; Qwen detects it."""
    client, app, qwen, h, _ = setup()
    grant_c3(client, h)
    body = post_pcm(client, h, language="auto").json()
    assert qwen.seen == [("auto", PCM)]  # no forced language reaches the Qwen service
    assert body["language"] is None and body["transcript"].startswith("qwen")


class DetectingQwen(FakeQwen):
    def transcribe_pcm(self, pcm, language, timeout=qc.TIMEOUT_SECONDS):
        result = super().transcribe_pcm(pcm, language, timeout)
        return {**result, "detected_language": "Hindi"}


def test_detected_language_passed_through_not_stored_or_logged(caplog):
    client, app, qwen, h, token = setup(DetectingQwen())
    grant_c3(client, h)
    with caplog.at_level(logging.DEBUG):
        body = post_pcm(client, h, language="auto").json()
    assert body["detected_language"] == "Hindi"
    assert body["transcript"] == f"qwen {MARKER}"  # transcription unchanged
    session = repr(vars(app.state.store.get(token)))
    assert "Hindi" not in session and MARKER not in session
    assert "Hindi" not in caplog.text and MARKER not in caplog.text


class _Resp:
    def __init__(self, payload):
        import json
        self._data = json.dumps(payload).encode()

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.mark.parametrize("raw,expected", [
    ("Hindi", "Hindi"), ("English", "English"), (None, None),
    ("फसल कैसी है", None), ("Hindi; drop table", None), ("x" * 30, None), (42, None),
])
def test_client_keeps_only_a_short_language_name(monkeypatch, raw, expected):
    """The real client passes through a plain language name only, never free text."""
    monkeypatch.setattr(qc.urllib.request, "urlopen",
                        lambda req, timeout: _Resp({"text": "words", "detected_language": raw}))
    result = qc.QwenSpeechClient("http://speech-qwen:9001").transcribe_pcm(PCM, "auto")
    assert result["detected_language"] == expected and result["transcript"] == "words"
