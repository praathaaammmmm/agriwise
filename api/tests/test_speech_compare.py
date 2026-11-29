"""TEMPORARY development-only Whisper vs Qwen comparison, with fake engines (no models)."""

import io
import logging
import wave

import pytest
from fastapi.testclient import TestClient

from app.config import ConfigError, Settings, load_settings
from app.domain.consent import C3, C3_NOTICE_VERSION
from app.main import create_app
from app.providers.speech.local.stub import TranscriptionError

PCM = b"\x01\x00" * 16000  # 1 s of 16 kHz mono 16-bit PCM
MARKER = "UNIQUE-COMPARE-MARKER"


class FakeWhisper:
    provider_id = "local_whisper"
    is_external = False
    supports_audio = True
    supports_synthesis = False

    def __init__(self):
        self.seen = []

    def transcribe_simulated(self, phrase_id):
        raise TranscriptionError("TRANSCRIPTION_FAILED")

    def transcribe_audio(self, audio, content_type, language):
        self.seen.append((content_type, language, audio))
        return {"transcript": f"whisper {MARKER}", "low_confidence": False, "language": language}


class FakeQwen:
    def __init__(self, fail=None):
        self.fail = fail
        self.seen = []

    def transcribe_pcm(self, pcm, language, timeout=120):
        self.seen.append((language, pcm))
        self.timeout = timeout
        if self.fail:
            raise TranscriptionError(self.fail)
        return {"transcript": f"qwen {MARKER}", "low_confidence": None}


def setup(compare=True, qwen=None):
    app = create_app(Settings("demo", None, speech_engine="local", speech_compare=compare), run_purge_loop=False)
    whisper = FakeWhisper()
    app.state.speech_adapter = whisper
    qwen = qwen or FakeQwen()
    app.state.qwen_client = qwen if compare else None
    client = TestClient(app)
    token = client.post("/sessions").json()["token"]
    h = {"Authorization": f"Bearer {token}"}
    return client, app, whisper, qwen, h, token


def grant_c3(client, h):
    assert client.post("/sessions/current/consents", headers=h,
                       json={"type": C3, "notice_version": C3_NOTICE_VERSION}).status_code == 201


def post_pcm(client, h, body=PCM, rate=16000, language="hi"):
    return client.post(f"/speech/transcribe?language={language}&rate={rate}",
                       headers={**h, "Content-Type": "audio/pcm"}, content=body)


def test_compare_endpoint_reports_mode():
    client, *_ = setup(compare=True)
    assert client.get("/speech/compare").json() == {"enabled": True}
    client, *_ = setup(compare=False)
    assert client.get("/speech/compare").json() == {"enabled": False}


def test_pcm_requires_c3():
    client, app, whisper, qwen, h, _ = setup()
    assert post_pcm(client, h).status_code == 403
    assert whisper.seen == [] and qwen.seen == []


def test_same_clip_to_both_engines_whisper_stays_main():
    client, app, whisper, qwen, h, _ = setup()
    grant_c3(client, h)
    body = post_pcm(client, h).json()
    assert body["transcript"].startswith("whisper")  # Confirm continues with Whisper
    assert body["compare"]["whisper"]["text"].startswith("whisper")
    assert body["compare"]["qwen"]["text"].startswith("qwen")
    assert body["compare"]["qwen"]["low_confidence"] is None
    ctype, lang, wav_bytes = whisper.seen[0]
    assert ctype == "audio/wav" and lang == "hi"
    with wave.open(io.BytesIO(wav_bytes)) as w:  # Whisper got the same samples, wrapped as WAV
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)
        assert w.readframes(w.getnframes()) == PCM
    assert qwen.seen == [("hi", PCM)]  # Qwen got the identical PCM


def test_pcm_rejected_when_compare_off():
    client, app, whisper, qwen, h, _ = setup(compare=False)
    grant_c3(client, h)
    assert post_pcm(client, h).json() == {"error": "AUDIO_TYPE_UNSUPPORTED"}
    assert whisper.seen == []


def test_pcm_wrong_rate_or_odd_length_rejected():
    client, app, whisper, qwen, h, _ = setup()
    grant_c3(client, h)
    assert post_pcm(client, h, rate=48000).status_code == 415
    assert post_pcm(client, h, body=PCM + b"\x00").status_code == 422


def test_qwen_failure_keeps_whisper_result():
    client, app, whisper, qwen, h, _ = setup(qwen=FakeQwen(fail="SPEECH_UNAVAILABLE"))
    grant_c3(client, h)
    body = post_pcm(client, h).json()
    assert body["transcript"].startswith("whisper")
    assert body["compare"]["qwen"]["error"] == "SPEECH_UNAVAILABLE"


def test_normal_webm_path_unchanged_in_compare_mode():
    client, app, whisper, qwen, h, _ = setup()
    grant_c3(client, h)
    r = client.post("/speech/transcribe?language=hi", headers={**h, "Content-Type": "audio/webm"},
                    content=b"\x1aE\xdf\xa3" + b"\x00" * 400)
    assert "compare" not in r.json() and qwen.seen == []


def test_nothing_stored_or_logged(caplog):
    client, app, whisper, qwen, h, token = setup()
    grant_c3(client, h)
    with caplog.at_level(logging.DEBUG):
        post_pcm(client, h)
    assert MARKER not in repr(vars(app.state.store.get(token)))
    assert MARKER not in caplog.text


def test_sequential_order_and_timings():
    client, app, whisper, qwen, h, _ = setup()
    grant_c3(client, h)
    r = client.post("/speech/transcribe?language=en&rate=16000&order=sequential",
                    headers={**h, "Content-Type": "audio/pcm"}, content=PCM)
    cmp = r.json()["compare"]
    assert cmp["order"] == "sequential"
    assert set(cmp["api"]) == {"read_ms", "wav_ms", "total_ms"}
    assert all(isinstance(v, int) for v in cmp["api"].values())
    assert isinstance(cmp["whisper"]["ms"], int) and isinstance(cmp["qwen"]["ms"], int)
    assert len(whisper.seen) == 1 and len(qwen.seen) == 1  # each engine ran once on the same clip
    assert post_pcm(client, h).json()["compare"]["order"] == "parallel"  # default


def test_bad_order_rejected():
    client, app, whisper, qwen, h, _ = setup()
    grant_c3(client, h)
    r = client.post("/speech/transcribe?language=en&rate=16000&order=fast",
                    headers={**h, "Content-Type": "audio/pcm"}, content=PCM)
    assert r.status_code == 422 and whisper.seen == []


def test_compare_setting():
    assert load_settings({"DATA_MODE": "demo"}).speech_compare is False
    s = load_settings({"DATA_MODE": "demo", "SPEECH_ENGINE": "local", "SPEECH_COMPARE": "1"})
    assert s.speech_compare and s.qwen_url == "http://speech-qwen:9001"
    with pytest.raises(ConfigError):
        load_settings({"DATA_MODE": "demo", "SPEECH_COMPARE": "1"})  # needs the local engine


def post_qwen_first(client, h, language="hi"):
    return client.post(f"/speech/transcribe?language={language}&rate=16000&order=qwen_first",
                       headers={**h, "Content-Type": "audio/pcm"}, content=PCM)


def test_qwen_first_runs_qwen_alone():
    client, app, whisper, qwen, h, _ = setup()
    grant_c3(client, h)
    body = post_qwen_first(client, h).json()
    assert body["transcript"].startswith("qwen")  # Confirm continues with Qwen's words
    cmp = body["compare"]
    assert cmp["order"] == "qwen_first" and cmp["used"] == "qwen" and cmp["fallback"] is False
    assert cmp["whisper"] == {"skipped": True}
    assert whisper.seen == []  # Whisper idle
    assert qwen.seen == [("hi", PCM)] and qwen.timeout == 10
    assert isinstance(cmp["qwen"]["ms"], int) and isinstance(cmp["api"]["total_ms"], int)


@pytest.mark.parametrize("code", ["SPEECH_UNAVAILABLE", "AUDIO_UNREADABLE"])
def test_qwen_first_falls_back_to_whisper_on_same_clip(code):
    client, app, whisper, qwen, h, _ = setup(qwen=FakeQwen(fail=code))
    grant_c3(client, h)
    body = post_qwen_first(client, h).json()
    assert body["transcript"].startswith("whisper")
    cmp = body["compare"]
    assert cmp["used"] == "whisper" and cmp["fallback"] is True and cmp["qwen"]["error"] == code
    _, _, wav_bytes = whisper.seen[0]
    with wave.open(io.BytesIO(wav_bytes)) as w:
        assert w.readframes(w.getnframes()) == PCM


def test_qwen_first_both_fail_returns_error():
    client, app, whisper, qwen, h, _ = setup(qwen=FakeQwen(fail="SPEECH_UNAVAILABLE"))
    whisper.transcribe_audio = lambda *a: (_ for _ in ()).throw(TranscriptionError("SPEECH_UNAVAILABLE"))
    grant_c3(client, h)
    assert post_qwen_first(client, h).status_code == 503


def test_qwen_first_requires_c3_and_compare_mode():
    client, app, whisper, qwen, h, _ = setup()
    assert post_qwen_first(client, h).status_code == 403
    client, app, whisper, qwen, h, _ = setup(compare=False)
    grant_c3(client, h)
    assert post_qwen_first(client, h).status_code == 415
    assert whisper.seen == [] and qwen.seen == []


def test_qwen_first_nothing_stored_or_logged(caplog):
    client, app, whisper, qwen, h, token = setup()
    grant_c3(client, h)
    with caplog.at_level(logging.DEBUG):
        post_qwen_first(client, h)
    assert MARKER not in repr(vars(app.state.store.get(token)))
    assert MARKER not in caplog.text


def test_qwen_first_timeout_falls_back_to_whisper(monkeypatch):
    """The real Qwen client, with urlopen mocked to time out: the 10 s limit is passed
    and the timeout leads to Whisper on the same clip."""
    import urllib.request

    from app.providers.speech.local import qwen_client as qc

    seen = {}

    def fake_urlopen(req, timeout):
        seen["timeout"] = timeout
        raise TimeoutError("timed out")

    monkeypatch.setattr(qc.urllib.request, "urlopen", fake_urlopen)
    assert urllib.request.urlopen is fake_urlopen  # patched for the client module
    client, app, whisper, _, h, _ = setup()
    app.state.qwen_client = qc.QwenSpeechClient("http://speech-qwen:9001")
    grant_c3(client, h)
    body = post_qwen_first(client, h).json()
    assert seen["timeout"] == 10
    assert body["transcript"].startswith("whisper")
    assert body["compare"]["fallback"] is True and body["compare"]["qwen"]["error"] == "SPEECH_UNAVAILABLE"
    _, _, wav_bytes = whisper.seen[0]
    with wave.open(io.BytesIO(wav_bytes)) as w:
        assert w.readframes(w.getnframes()) == PCM
