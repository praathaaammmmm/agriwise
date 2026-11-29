"""Stage 1 voice journey with the stub speech adapter (simulated speech only)."""

import logging
import re

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.domain import intent
from app.domain.consent import C1, C1_NOTICE_VERSION, C3, C3_NOTICE_VERSION
from app.explain import checks, template
from app.main import create_app
from app.storage.session_store import SessionStore

MARKER = "UNIQUE-QUESTION-MARKER"


class FakeClock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


def setup():
    clock = FakeClock()
    store = SessionStore(clock=clock)
    client = TestClient(create_app(Settings("demo", None), store=store, run_purge_loop=False))
    token = client.post("/sessions").json()["token"]
    return client, store, clock, {"Authorization": f"Bearer {token}"}, token


def grant(client, h, ctype, version):
    r = client.post("/sessions/current/consents", headers=h, json={"type": ctype, "notice_version": version})
    assert r.status_code == 201, r.json()


def make_area(client, h):
    return client.post("/areas", headers=h, json={
        "village_id": "sample-village", "confirmed_at": "2026-11-28T10:00:00Z",
        "c1_notice_version": C1_NOTICE_VERSION})


def ready():
    client, store, clock, h, token = setup()
    grant(client, h, C1, C1_NOTICE_VERSION)
    area_id = make_area(client, h).json()["area_id"]
    return client, store, h, token, area_id


def ask(client, h, area_id, text="How is my crop growing? " + MARKER, language="en"):
    return client.post("/answers", headers=h, json={
        "area_id": area_id, "intent": intent.VILLAGE_GREENERY, "language": language,
        "question_text": text})


# --- Villages and C1 ---

def test_villages_list_fictional_sample_only():
    client, *_ = setup()
    villages = client.get("/villages").json()["villages"]
    assert [v["name_en"] for v in villages] == ["Sample village (fictional)"]
    assert villages[0]["name_hi"] == "नमूना गाँव (काल्पनिक)"


@pytest.mark.parametrize("path,body", [
    ("/areas", {"village_id": "sample-village", "confirmed_at": "x", "c1_notice_version": C1_NOTICE_VERSION}),
    ("/readback", {"area_id": "x", "intent": "village_greenery", "language": "en"}),
    ("/answers", {"area_id": "x", "intent": "village_greenery", "language": "en", "question_text": "q"}),
])
def test_c1_required(path, body):
    client, *_, h, _ = setup()
    r = client.post(path, headers=h, json=body)
    assert r.status_code == 403 and r.json() == {"error": "CONSENT_REQUIRED"}


def test_area_rejects_old_notice_and_unknown_village():
    client, *_, h, _ = setup()
    grant(client, h, C1, C1_NOTICE_VERSION)
    r = client.post("/areas", headers=h, json={"village_id": "sample-village", "confirmed_at": "x",
                                               "c1_notice_version": "c1-v1"})
    assert r.status_code == 403
    r = client.post("/areas", headers=h, json={"village_id": "nowhere", "confirmed_at": "x",
                                               "c1_notice_version": C1_NOTICE_VERSION})
    assert r.status_code == 404


def test_satellite_and_external_tts_consents_not_available():
    client, *_, h, _ = setup()
    for ctype in ("satellite", "tts_external"):
        r = client.post("/sessions/current/consents", headers=h, json={"type": ctype, "notice_version": "x"})
        assert r.status_code == 400


# --- C3 and simulated transcription ---

def test_transcribe_requires_c3():
    client, *_, h, _ = setup()
    r = client.post("/speech/transcribe", headers=h, json={"simulated_phrase_id": "hi_crop"})
    assert r.status_code == 403


def test_simulated_transcription_after_c3():
    client, *_, h, _ = setup()
    grant(client, h, C3, C3_NOTICE_VERSION)
    body = client.post("/speech/transcribe", headers=h, json={"simulated_phrase_id": "hinglish_crop"}).json()
    assert body == {"transcript": "Meri fasal kaisi badh rahi hai?", "simulated": True}
    r = client.post("/speech/transcribe", headers=h, json={"simulated_phrase_id": "nope"})
    assert r.status_code == 422


# --- Read-back ---

@pytest.mark.parametrize("lang,expected", [
    ("en", "You are asking about the greenery seen in the Sample village (fictional) area. I will reply in English."),
    ("hi", "आप नमूना गाँव (काल्पनिक) के इलाके में दिखी हरियाली के बारे में पूछ रहे हैं। मैं हिंदी में जवाब दूँगा।"),
])
def test_readback_states_village_and_language(lang, expected):
    client, store, h, token, area_id = ready()
    body = client.post("/readback", headers=h, json={"area_id": area_id, "intent": "village_greenery",
                                                     "language": lang}).json()
    assert body["status"] == "ok" and body["text"].startswith(expected)


# --- Answers ---

def test_english_answer_wording_and_details():
    client, store, h, token, area_id = ready()
    body = ask(client, h, area_id).json()
    text = body["answer_text"]
    assert body["status"] == "ok"
    assert text.startswith("This is fictional sample information, not from a satellite.")
    assert "sample date 2026-11-01" in text
    assert template.NOT_FIELD["en"] in text and template.NOT_GROWTH["en"] in text
    assert "0.62" not in text and "0.05" not in text and "0.95" not in text
    for banned in ("moderate", "healthy", "greener", "live", "real-time"):
        assert not re.search(rf"\b{banned}\b", text.lower())
    ev = body["evidence"][0]
    assert ev["ndvi_mean"] == 0.62 and ev["provenance"] == "demo"
    assert ev["label"] == "Fictional sample value – not from satellite imagery"
    assert body["limitations"] == ["FICTIONAL_SAMPLE", "VILLAGE_AREA_NOT_FIELD", "INCLUDES_NON_CROP_LAND",
                                   "NOT_GROWTH_OR_HEALTH", "SINGLE_IMAGE_ONLY"]


@pytest.mark.parametrize("question", ["मेरी फसल कैसी बढ़ रही है?", "Meri fasal kaisi badh rahi hai?"])
def test_hindi_and_mixed_questions_answered_in_hindi(question):
    client, store, h, token, area_id = ready()
    body = ask(client, h, area_id, question, "hi").json()
    assert body["status"] == "ok"
    assert body["answer_text"].startswith("यह काल्पनिक नमूना जानकारी है, उपग्रह से नहीं।")


@pytest.mark.parametrize("question", ["आज मंडी में गेहूँ का भाव क्या है?",
                                      "Is there standing water in my field?",
                                      "Is my crop healthy?", "Kya fasal mein bimari hai?"])
def test_out_of_scope_questions_get_fixed_reply(question):
    client, store, h, token, area_id = ready()
    body = ask(client, h, area_id, question).json()
    assert body["status"] == "unsupported"
    assert body["answer_text"] == template.UNSUPPORTED["en"]
    assert store.get(token).observations == {}


def test_insufficient_evidence_gives_no_measurement(monkeypatch):
    client, store, h, token, area_id = ready()
    adapter = client.app.state.demo_adapter
    original = adapter.observation_for

    def cloudy(village_id):
        obs = original(village_id)
        obs["cloud_fraction"] = 0.8
        return obs

    monkeypatch.setattr(adapter, "observation_for", cloudy)
    body = ask(client, h, area_id).json()
    assert body["status"] == "ok"
    assert "no clear reading" in body["answer_text"] and "too cloudy" in body["answer_text"]
    assert "was measured" not in body["answer_text"]
    assert "CLOUDY" in body["limitations"]


def test_failed_check_returns_no_answer_text(monkeypatch):
    client, store, h, token, area_id = ready()
    monkeypatch.setattr(checks, "passes", lambda *a, **k: False)
    body = ask(client, h, area_id).json()
    assert body["status"] == "not_prepared" and body["answer_text"] is None


def test_checks_reject_raw_values_categories_and_missing_label():
    obs = {"provenance": "demo", "observed_at": "2026-11-01", "ndvi_mean": 0.62,
           "cloud_fraction": 0.05, "valid_pixel_fraction": 0.95}
    village = {"name_en": "Sample village (fictional)", "name_hi": "नमूना गाँव (काल्पनिक)"}
    text, lims = template.build_answer(obs, village, "en", [])
    assert checks.passes(text, obs, lims, "en", [])
    assert not checks.passes(text + " NDVI 0.62.", obs, lims, "en", [])
    assert not checks.passes(text + " Greenery is moderate.", obs, lims, "en", [])
    assert not checks.passes(text.replace(template.FICTIONAL_PREFIX["en"], ""), obs, lims, "en", [])


# --- Spoken replies gate ---

def test_synthesis_refused_unless_spoken_replies_on():
    client, store, h, token, area_id = ready()
    rb = client.post("/readback", headers=h, json={"area_id": area_id, "intent": "village_greenery",
                                                   "language": "en"}).json()
    ref = {"kind": "readback", "ref": rb["readback_id"]}
    assert client.post("/speech/synthesize", headers=h, json=ref).json() == {"error": "SPOKEN_REPLIES_OFF"}
    client.put("/sessions/current/preferences", headers=h, json={"spoken_replies": False})
    assert client.post("/speech/synthesize", headers=h, json=ref).status_code == 409
    client.put("/sessions/current/preferences", headers=h, json={"spoken_replies": True})
    body = client.post("/speech/synthesize", headers=h, json=ref).json()
    assert body["simulated"] is True and body["audio"] is None


def test_external_engine_would_need_c4(monkeypatch):
    client, store, h, token, area_id = ready()
    client.put("/sessions/current/preferences", headers=h, json={"spoken_replies": True})
    monkeypatch.setattr(client.app.state.speech_adapter, "is_external", True)
    r = client.post("/speech/synthesize", headers=h, json={"kind": "fixed", "ref": "ask_village"})
    assert r.status_code == 403 and r.json() == {"error": "CONSENT_REQUIRED"}


# --- Privacy and withdrawal ---

def test_question_text_not_stored_or_logged(caplog):
    client, store, h, token, area_id = ready()
    with caplog.at_level(logging.DEBUG):
        ask(client, h, area_id)
    assert MARKER not in repr(vars(store.get(token)))
    assert MARKER not in caplog.text


def test_withdrawing_c1_deletes_area_data():
    client, store, h, token, area_id = ready()
    client.post("/readback", headers=h, json={"area_id": area_id, "intent": "village_greenery", "language": "en"})
    ask(client, h, area_id)
    assert client.delete(f"/sessions/current/consents/{C1}", headers=h).status_code == 204
    s = store.get(token)
    assert s.areas == {} and s.observations == {} and s.readbacks == {} and s.answers == {}
    assert make_area(client, h).status_code == 403


def test_delete_area_removes_derived_data():
    client, store, h, token, area_id = ready()
    ask(client, h, area_id)
    assert client.delete(f"/areas/{area_id}", headers=h).status_code == 204
    s = store.get(token)
    assert s.areas == {} and s.observations == {} and s.answers == {}


def test_other_session_cannot_use_area():
    client, store, h, token, area_id = ready()
    other = {"Authorization": f"Bearer {client.post('/sessions').json()['token']}"}
    grant(client, other, C1, C1_NOTICE_VERSION)
    assert ask(client, other, area_id).status_code == 404


def test_listing_villages_does_not_reset_timer():
    client, store, clock, h, token = setup()
    clock.now += 100
    client.get("/villages")
    assert store.get(token).last_farmer_action_at == 1_000_000.0


def test_intent_classifier():
    assert intent.classify("मेरी फसल कैसी बढ़ रही है?") == "village_greenery"
    assert intent.classify("Meri fasal kaisi badh rahi hai?") == "village_greenery"
    assert intent.classify("How is my crop growing?") == "village_greenery"
    assert intent.classify("Is there standing water in my field?") == "unsupported"
    assert intent.classify("What is the weather today?") == "unsupported"
