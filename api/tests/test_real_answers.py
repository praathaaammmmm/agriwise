"""Real-data mode answers: grounded LLM wording with checks, template fallback, TTS gate.
Synthetic snapshot values for tests only; fake LLM and TTS (no network)."""

import json
import logging

import pytest
from fastapi.testclient import TestClient

from app.config import ConfigError, Settings, load_settings
from app.domain.consent import C1, C1_NOTICE_VERSION, C3, C3_NOTICE_VERSION
from app.explain import grounded
from app.main import create_app
from app.providers.llm.local import LLMError
from app.providers.tts.local import TTSError

SNAP = {
    "schema_version": 1, "provenance": "real", "fetched_on": "2026-11-29",
    "area": {"geonames_id": 9978709, "name": "Padhāna", "lat": 29.81634, "lon": 76.95709, "square_km": 1.5},
    "sections": {
        "ndvi": {"scene_id": "T_B", "source": "S2 (test)", "observed_at": "2026-11-29", "ndvi_mean": 0.88,
                 "cloud_fraction": 0.0, "valid_pixel_fraction": 0.99, "pixel_count": 23256,
                 "credit": "Contains modified Copernicus Sentinel data 2026"},
        "soil": {"source": "ISRIC SoilGrids 2.0 (test)", "credit": "SoilGrids credit (test)",
                 "properties": {"soc": {"value": 8.36, "unit": "g/kg", "depth": "0-5cm", "statistic": "Q0.5"},
                                "nitrogen": {"value": 0.8, "unit": "g/kg", "depth": "0-5cm", "statistic": "Q0.5"}}},
        "weather": {"parameters_verified": True, "source": "NASA POWER (test)", "credit": "POWER credit (test)",
                    "period_start": "2026-10-28", "period_end": "2026-11-26",
                    "values": [{"parameter": "Precipitation Corrected", "unit": "mm", "statistic": "total over 30 days", "value": 18.6},
                               {"parameter": "Temperature at 2 Meters Maximum", "unit": "°C", "statistic": "mean", "value": 29.9},
                               {"parameter": "Temperature at 2 Meters Minimum", "unit": "°C", "statistic": "mean", "value": 16.0}]},
    },
}
MARKER = "UNIQUE-QUESTION-MARKER"


def written(b: dict) -> str:
    """The full written answer: the short spoken text plus its expandable details (current answer-flow contract)."""
    return b["answer_text"] + "\n" + "\n".join(b.get("details", []))


class FakeLLM:
    provider_id = "fake_llm"

    def __init__(self, types=None, text=None, fail_interpret=False, fail_explain=False):
        self.types, self.text = types, text
        self.fail_interpret, self.fail_explain = fail_interpret, fail_explain
        self.seen_questions, self.seen_facts = [], []

    def interpret(self, question, allowed):
        self.seen_questions.append(question)
        if self.fail_interpret:
            raise LLMError("LLM_UNAVAILABLE")
        return self.types

    def explain(self, facts, language):
        self.seen_facts.append(facts)
        if self.fail_explain:
            raise LLMError("LLM_UNAVAILABLE")
        return self.text


class FakeTTS:
    provider_id = "fake_tts"

    def __init__(self, fail=False):
        self.fail, self.calls = fail, []

    def synthesize(self, text, language):
        self.calls.append((text, language))
        if self.fail:
            raise TTSError("TTS_UNAVAILABLE")
        return b"RIFF....WAVEfmt fake"


def make(tmp_path, llm=None, tts=None, snap=SNAP):
    p = tmp_path / "snapshot.json"
    p.write_text(json.dumps(snap), encoding="utf-8")
    app = create_app(Settings("real", "google_earth_engine", snapshot_path=str(p)), run_purge_loop=False)
    app.state.llm_client = llm
    app.state.tts_client = tts
    client = TestClient(app)
    token = client.post("/sessions").json()["token"]
    return client, app, {"Authorization": f"Bearer {token}"}, token


def ask(client, h, text, lang="en", c1=True):
    if c1:
        assert client.post("/sessions/current/consents", headers=h,
                           json={"type": C1, "notice_version": C1_NOTICE_VERSION}).status_code == 201
    vid = client.get("/villages").json()["villages"][0]["village_id"]
    area = client.post("/areas", headers=h, json={"village_id": vid, "confirmed_at": "2026-11-29T10:00:00Z",
                                                   "c1_notice_version": C1_NOTICE_VERSION})
    if area.status_code != 201:
        return area
    return client.post("/answers", headers=h, json={"area_id": area.json()["area_id"], "intent": "village_greenery",
                                                    "language": lang, "question_text": text})


# --- startup and config ----------------------------------------------------------------------

def test_real_mode_config_accepts_google_earth_engine():
    s = load_settings({"DATA_MODE": "real", "SATELLITE_PROVIDER": "google_earth_engine",
                       "LLM_URL": "http://llm:8080", "TTS_URL": "http://tts:9002"})
    assert s.llm_url == "http://llm:8080" and s.tts_url == "http://tts:9002"
    with pytest.raises(ConfigError):
        load_settings({"DATA_MODE": "real", "SATELLITE_PROVIDER": "other"})


def test_real_mode_refuses_bad_snapshot(tmp_path):
    bad = dict(SNAP, area=dict(SNAP["area"], geonames_id=9892054))
    with pytest.raises(Exception):
        make(tmp_path, snap=bad)


def test_villages_list_padhana_area_and_health(tmp_path):
    client, *_ = make(tmp_path, llm=FakeLLM(), tts=FakeTTS())
    v = client.get("/villages").json()["villages"]
    assert [x["village_id"] for x in v] == ["padhana-9978709"]
    assert "not an official boundary" in v[0]["area_note"] and "9978709" in v[0]["area_credit"]
    p = client.get("/health").json()["providers"]
    assert p["satellite"] == "google_earth_engine" and p["llm"] == "fake_llm" and p["text_to_speech"] == "fake_tts"


# --- consent ---------------------------------------------------------------------------------

def test_llm_never_sees_question_without_c1(tmp_path):
    llm = FakeLLM(types=["soil_modelled"], text="x")
    client, app, h, _ = make(tmp_path, llm=llm)
    r = ask(client, h, "soil?", c1=False)
    assert r.status_code == 403 and llm.seen_questions == []


# --- grounded answers ------------------------------------------------------------------------

def test_keyword_match_uses_grounded_template_without_llm_wording(tmp_path):
    llm = FakeLLM(types=["soil_modelled"], text="LLM WORDING MUST NEVER APPEAR 9.99")
    client, app, h, _ = make(tmp_path, llm=llm)
    b = ask(client, h, "what about my soil?").json()
    assert b["method"] == "keywords" and llm.seen_facts == []           # answer uses only validated facts
    assert "LLM WORDING" not in b["answer_text"]
    assert "250 m grid" in written(b) and "depth" not in written(b)
    assert "organic carbon 8.36 g/kg" in b["answer_text"] and "not a field test" in b["answer_text"]
    assert "not a soil test" in written(b)
    assert [d["data_type"] for d in b["data_used"]] == ["soil_modelled"]


def test_no_unrelated_data_in_answers(tmp_path):
    client, app, h, _ = make(tmp_path, llm=FakeLLM(types=["soil_modelled"]))
    soil = ask(client, h, "soil?").json()["answer_text"]
    assert "rain" not in soil and "weather" not in soil.lower() and "°C" not in soil
    client, app, h, _ = make(tmp_path, llm=FakeLLM(types=["weather_past"]))
    weather = ask(client, h, "rain?").json()["answer_text"]
    assert "soil" not in weather.lower() and "carbon" not in weather and "g/kg" not in weather


def test_crop_health_is_one_focused_answer_and_uses_area_evidence_without_field(tmp_path):
    snap = json.loads(json.dumps(SNAP))
    snap["sections"]["ndvi"].update({
        "scene_id": "20261129T053201_053940_T43RFN",
        "source": "Google Earth Engine: Sentinel-2 MSI Level-2A Harmonized surface reflectance (COPERNICUS/S2_SR_HARMONIZED)",
        "credit": "Contains modified Copernicus Sentinel data 2026",
    })
    client, _, h, _ = make(tmp_path, llm=FakeLLM(types=["weather_past", "soil_tests_npk", "irrigation_water", "crop_type"]), snap=snap)
    body = ask(client, h, "How is the health of my crop in the field?").json()
    text = body["answer_text"].lower()
    assert len(body["parts"]) == 1 and body["parts"][0]["type"] == "crop_health"
    assert "determine your crop health" in text and "2026-11-29" in text and "0.88" in text and "not your field" in text
    assert "which field" not in text and "you asked about" not in text
    assert not any(x in text for x in ("past weather", "soil test", "irrigation", "crop type", "crop calendar"))
    assert [d["data_type"] for d in body["data_used"]] == ["satellite_ndvi"]
    assert body["not_available"] == []


def test_crop_health_without_satellite_still_answers_without_empty_satellite_claim(tmp_path):
    snap = json.loads(json.dumps(SNAP))
    snap["sections"].pop("ndvi")
    client, _, h, _ = make(tmp_path, llm=FakeLLM(types=["crop_type", "irrigation_water"]), snap=snap)
    body = ask(client, h, "How is my crop health?").json()
    assert len(body["parts"]) == 1 and body["parts"][0]["type"] == "crop_health"
    assert "rate the crop as healthy or unhealthy" in body["answer_text"].lower()
    assert "which field" not in body["answer_text"].lower()
    assert body["data_used"] == []


def test_unmatched_question_uses_local_general_answer_when_available(tmp_path):
    class GeneralLLM(FakeLLM):
        def __init__(self):
            super().__init__(types=[])
            self.system = ""

        def _chat(self, system, user, timeout, schema=None, max_tokens=300):
            self.system = system
            return "Crop rotation means changing the crop grown in a field between seasons."

    llm = GeneralLLM()
    client, _, h, _ = make(tmp_path, llm=llm)
    body = ask(client, h, "What does crop rotation mean?").json()
    assert body["answer_text"] == "Crop rotation means changing the crop grown in a field between seasons."
    assert body["method"].endswith("llm_general")
    assert not body["data_used"] and not body["not_available"]
    assert "general knowledge" in llm.system.lower()


def test_area_name_not_repeated(tmp_path):
    client, app, h, _ = make(tmp_path, llm=FakeLLM(types=["soil_modelled"]))
    en = written(ask(client, h, "soil?").json())
    assert "an approximate area around Padhāna, Karnāl, not your field" in en and "area (approximate)" not in en
    client, app, h, _ = make(tmp_path, llm=FakeLLM(types=["soil_modelled"]))
    hi = written(ask(client, h, "मिट्टी?", lang="hi").json())
    assert "Padhāna (करनाल) के आसपास" in hi and "इलाका (अनुमानित)" not in hi


@pytest.mark.parametrize("q,advice", [
    ("How much rain fell last month?", False),
    ("पिछले महीने कितनी बारिश हुई?", False),
    ("What is the soil like?", False),
    ("Should I add urea?", True),
    ("मुझे कितनी खाद डालनी चाहिए?", True),
    ("what to do about my soil", True),
])
def test_no_advice_notice_only_for_advice_requests(tmp_path, q, advice):
    # Even if the LLM flags advice, the notice depends only on explicit advice phrases.
    client, app, h, _ = make(tmp_path, llm=FakeLLM(types=["weather_past", "_advice"]))
    t = ask(client, h, q).json()["answer_text"]
    # Fertilizer questions get the specific "no doses" answer with a next step; other advice requests the general notice.
    no_advice = any(p in t for p in ("AgriWise does not give advice", "AgriWise does not give fertilizer doses",
                                     "AgriWise सलाह नहीं देता", "AgriWise खाद की मात्रा नहीं बताता"))
    assert no_advice is advice


def test_llm_down_uses_keywords_and_template(tmp_path):
    client, app, h, _ = make(tmp_path, llm=FakeLLM(fail_interpret=True, fail_explain=True))
    b = ask(client, h, "How much rain fell recently?").json()
    assert b["method"] == "keywords" and "18.6 mm rain" in b["answer_text"] and "rain 18.6 mm in total" in written(b)
    assert "coarse regional estimate" in written(b) and "not a forecast" in written(b)


def test_no_llm_configured_still_answers(tmp_path):
    client, app, h, _ = make(tmp_path, llm=None)
    b = ask(client, h, "मिट्टी कैसी है?", lang="hi").json()
    assert b["status"] == "ok" and "8.36" in b["answer_text"] and "मॉडल" in b["answer_text"]


def test_non_earth_engine_ndvi_is_dropped_and_stated_unavailable(tmp_path):
    # SNAP's NDVI source is "S2 (test)", not Google Earth Engine COPERNICUS/S2_SR_HARMONIZED, so snapshot
    # validation drops it (area_snapshot._ndvi). Real mode must then say plainly that no real Sentinel-2
    # observation exists, never show the dropped value, and never let the LLM word anything.
    llm = FakeLLM(types=["satellite_ndvi"], text="Greenery NDVI is 0.88.")
    client, app, h, _ = make(tmp_path, llm=llm)
    b = ask(client, h, "how is the greenery?").json()
    assert "0.88" not in b["answer_text"]
    assert "No real Sentinel-2 observation is available yet for the approximate" in b["answer_text"]
    assert b["not_available"] == [{"data_type": "satellite_ndvi", "reason": "NOT_IN_SNAPSHOT"}] and b["data_used"] == []
    assert llm.seen_facts == []  # nothing available, so the LLM never writes text


def test_satellite_question_uses_only_a_validated_earth_engine_snapshot(tmp_path):
    snap = json.loads(json.dumps(SNAP))
    snap["sections"]["ndvi"]["source"] = "Google Earth Engine: COPERNICUS/S2_SR_HARMONIZED (test)"
    client, _, h, _ = make(tmp_path, llm=None, snap=snap)
    body = ask(client, h, "Google Earth Engine satellite data") .json()
    assert body["data_used"][0]["data_type"] == "satellite_ndvi"
    assert "29 November 2026" in body["answer_text"] and "not your field" in body["answer_text"]
    assert "2026-11-29" in written(body) and "Copernicus" in written(body)
    assert "does not prove crop health" in written(body)


def test_satellite_question_says_no_real_observation_when_snapshot_has_none(tmp_path):
    snap = json.loads(json.dumps(SNAP))
    snap["sections"].pop("ndvi")
    client, _, h, _ = make(tmp_path, llm=None, snap=snap)
    body = ask(client, h, "satellite data") .json()
    assert body["data_used"] == []
    assert "No real Sentinel-2 observation is available yet" in body["answer_text"]


@pytest.mark.parametrize("types,name", [
    (["market_prices"], "mandi prices"),
    (["district_yield"], "district yield"),
    (["weather_forecast"], "weather forecasts"),
    (["land_cover"], "land-cover share"),
])
def test_unavailable_types_stated_plainly(tmp_path, types, name):
    client, app, h, _ = make(tmp_path, llm=FakeLLM(types=types, text="should never be used 999"))
    b = ask(client, h, "question").json()
    assert f"Not available yet: {name}" in b["answer_text"]              # short, spoken
    assert f"Not available: {name}, because" in written(b)              # full reason in the details
    assert "999" not in written(b) and b["data_used"] == []


@pytest.mark.parametrize("types", [["soil_tests_npk"], ["irrigation_water"]])
def test_field_measurements_need_a_field_and_are_never_estimated(tmp_path, types):
    # Lab soil tests and irrigation readings only come from the farmer's own field records.
    client, app, h, _ = make(tmp_path, llm=FakeLLM(types=types, text="should never be used 999"))
    b = ask(client, h, "question").json()
    assert "Which field do you mean?" in b["answer_text"] and "999" not in written(b) and b["data_used"] == []
    assert b["not_available"] == [{"data_type": types[0], "reason": "NEEDS_FIELD_DATA"}]


def test_advice_question_gets_no_advice(tmp_path):
    client, app, h, _ = make(tmp_path, llm=FakeLLM(types=["soil_tests_npk", "_advice"], text="x"))
    b = ask(client, h, "how much urea should I apply?").json()
    t = b["answer_text"]
    assert "AgriWise does not give fertilizer doses" in t and "Soil Health Card" in t
    assert not any(u in written(b) for u in ("kg/acre", "kg per acre", "bags", "kg/ha of urea"))


def test_unrelated_question_lists_what_is_available(tmp_path):
    client, app, h, _ = make(tmp_path, llm=FakeLLM(types=[], text="x"))
    b = ask(client, h, "tell me a joke").json()
    assert "modelled soil estimates and recent past weather" in b["answer_text"]


def test_keyword_fallback_examples():
    k = grounded.interpret_keywords
    assert "soil_modelled" in k("meri mitti kaisi hai") and "weather_past" in k("पिछले महीने बारिश कितनी हुई")
    # A fertilizer question is about the farmer's own soil test, not the modelled area estimate.
    assert {"soil_tests_npk", "_advice"} <= set(k("kitna urea daalna chahiye, how much should I"))
    assert "soil_modelled" not in k("kitna urea daalna chahiye, how much should I")
    assert "market_prices" in k("गेहूं का मंडी भाव") and k("hello") == []


def test_question_text_never_stored_or_logged(tmp_path, caplog):
    client, app, h, token = make(tmp_path, llm=FakeLLM(types=["soil_modelled"], text="Organic carbon 8.36 g/kg."))
    with caplog.at_level(logging.DEBUG):
        ask(client, h, f"soil {MARKER}")
    assert MARKER not in repr(vars(app.state.store.get(token))) and MARKER not in caplog.text


# --- TTS -------------------------------------------------------------------------------------

def test_tts_requires_spoken_replies_and_returns_uncached_wav(tmp_path):
    tts = FakeTTS()
    client, app, h, _ = make(tmp_path, llm=None, tts=tts)
    b = ask(client, h, "soil").json()
    ref = {"kind": "answer", "ref": b["answer_id"]}
    assert client.post("/speech/synthesize", headers=h, json=ref).json() == {"error": "SPOKEN_REPLIES_OFF"}
    client.put("/sessions/current/preferences", headers=h, json={"spoken_replies": True})
    r = client.post("/speech/synthesize", headers=h, json=ref)
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"
    assert r.headers["cache-control"] == "no-store" and r.content.startswith(b"RIFF")
    assert tts.calls == [(b["answer_text"], "en")]  # only AgriWise's own stored answer text
    assert client.post("/speech/synthesize", headers=h, json={"kind": "fixed", "ref": "ask_village"}).status_code == 422


def test_tts_failure_keeps_text_answer(tmp_path):
    client, app, h, _ = make(tmp_path, llm=None, tts=FakeTTS(fail=True))
    b = ask(client, h, "soil").json()
    assert b["answer_text"]
    client.put("/sessions/current/preferences", headers=h, json={"spoken_replies": True})
    r = client.post("/speech/synthesize", headers=h, json={"kind": "answer", "ref": b["answer_id"]})
    assert r.status_code == 503 and r.json() == {"error": "TTS_UNAVAILABLE"}


def test_tts_unknown_answer_404(tmp_path):
    client, app, h, _ = make(tmp_path, tts=FakeTTS())
    client.put("/sessions/current/preferences", headers=h, json={"spoken_replies": True})
    assert client.post("/speech/synthesize", headers=h, json={"kind": "answer", "ref": "nope"}).status_code == 404


def test_c3_still_required_for_transcription(tmp_path):
    client, app, h, _ = make(tmp_path)
    r = client.post("/speech/transcribe?language=auto&rate=16000", headers={**h, "Content-Type": "audio/pcm"},
                    content=b"\x01\x00" * 16000)
    assert r.status_code == 403
    assert C3 and C3_NOTICE_VERSION  # gate unchanged
