"""Stage 2 audio transcription path, with a fake local engine (no model needed)."""

import logging

from fastapi.testclient import TestClient

from app.config import ConfigError, Settings, load_settings
from app.domain.consent import C3, C3_NOTICE_VERSION
from app.main import create_app
from app.providers.speech.local.stub import TranscriptionError

import pytest

AUDIO = b"\x1aE\xdf\xa3" + b"\x00" * 400  # fake WebM-looking bytes
MARKER = "UNIQUE-SPOKEN-MARKER"


class FakeLocalEngine:
    provider_id = "local_whisper"
    is_external = False
    supports_audio = True
    supports_synthesis = False

    def __init__(self, fail: str | None = None):
        self.fail = fail
        self.calls = 0

    def transcribe_simulated(self, phrase_id):
        raise TranscriptionError("TRANSCRIPTION_FAILED")

    def transcribe_audio(self, audio, content_type, language):
        self.calls += 1
        if self.fail:
            raise TranscriptionError(self.fail)
        return {"transcript": f"Meri fasal kaisi hai {MARKER}", "low_confidence": False, "language": "hi"}


def setup(engine=None):
    app = create_app(Settings("demo", None), run_purge_loop=False)
    engine = engine or FakeLocalEngine()
    app.state.speech_adapter = engine
    client = TestClient(app)
    token = client.post("/sessions").json()["token"]
    return client, app, engine, {"Authorization": f"Bearer {token}"}, token


def grant_c3(client, h):
    assert client.post("/sessions/current/consents", headers=h,
                       json={"type": C3, "notice_version": C3_NOTICE_VERSION}).status_code == 201


def post_audio(client, h, body=AUDIO, ctype="audio/webm;codecs=opus", language="auto"):
    return client.post(f"/speech/transcribe?language={language}", headers={**h, "Content-Type": ctype}, content=body)


def test_audio_requires_c3_and_engine_not_called():
    client, app, engine, h, _ = setup()
    r = post_audio(client, h)
    assert r.status_code == 403 and r.json() == {"error": "CONSENT_REQUIRED"}
    assert engine.calls == 0


def test_audio_transcribed_after_c3():
    client, app, engine, h, _ = setup()
    grant_c3(client, h)
    body = post_audio(client, h).json()
    assert body["simulated"] is False and body["low_confidence"] is False
    assert body["transcript"].startswith("Meri fasal")


def test_old_c3_version_rejected():
    client, app, engine, h, _ = setup()
    r = client.post("/sessions/current/consents", headers=h, json={"type": C3, "notice_version": "c3-v1"})
    assert r.status_code == 400


@pytest.mark.parametrize("body,ctype,status,code", [
    (b"\x00" * 50, "audio/webm", 422, "AUDIO_TOO_SHORT"),
    (b"\x00" * (2 * 1024 * 1024 + 1), "audio/webm", 413, "AUDIO_TOO_LARGE"),
    (AUDIO, "text/plain", 415, "AUDIO_TYPE_UNSUPPORTED"),
])
def test_audio_limits(body, ctype, status, code):
    client, app, engine, h, _ = setup()
    grant_c3(client, h)
    r = post_audio(client, h, body, ctype)
    assert r.status_code == status and r.json() == {"error": code}
    assert engine.calls == 0


def test_bad_language_rejected():
    client, app, engine, h, _ = setup()
    grant_c3(client, h)
    assert post_audio(client, h, language="fr").status_code == 422


def test_speech_service_down_is_503():
    client, app, engine, h, _ = setup(FakeLocalEngine(fail="SPEECH_UNAVAILABLE"))
    grant_c3(client, h)
    r = post_audio(client, h)
    assert r.status_code == 503 and r.json() == {"error": "SPEECH_UNAVAILABLE"}


def test_stub_engine_refuses_real_audio():
    app = create_app(Settings("demo", None), run_purge_loop=False)
    client = TestClient(app)
    h = {"Authorization": f"Bearer {client.post('/sessions').json()['token']}"}
    grant_c3(client, h)
    assert post_audio(client, h).json() == {"error": "SPEECH_UNAVAILABLE"}


def test_audio_and_transcript_not_stored_or_logged(caplog):
    client, app, engine, h, token = setup()
    grant_c3(client, h)
    with caplog.at_level(logging.DEBUG):
        post_audio(client, h)
    session = app.state.store.get(token)
    assert MARKER not in repr(vars(session))
    assert MARKER not in caplog.text


def test_local_engine_has_no_synthesis_yet():
    client, app, engine, h, _ = setup()
    client.put("/sessions/current/preferences", headers=h, json={"spoken_replies": True})
    r = client.post("/speech/synthesize", headers=h, json={"kind": "fixed", "ref": "ask_village"})
    assert r.status_code == 503 and r.json() == {"error": "TTS_UNAVAILABLE"}


def test_speech_engine_setting():
    assert load_settings({"DATA_MODE": "demo"}).speech_engine == "stub"
    s = load_settings({"DATA_MODE": "demo", "SPEECH_ENGINE": "local"})
    assert s.speech_engine == "local" and s.speech_url == "http://speech:9000"
    with pytest.raises(ConfigError):
        load_settings({"DATA_MODE": "demo", "SPEECH_ENGINE": "cloud"})


def test_health_reports_local_engine():
    app = create_app(Settings("demo", None, speech_engine="local"), run_purge_loop=False)
    providers = TestClient(app).get("/health").json()["providers"]
    assert providers["speech_to_text"] == "local_whisper"
