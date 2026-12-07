"""Curated demo conversation: exact prompts only, deterministic, real data labelled real, demo values labelled demo,
nothing fabricated, English and Hindi. Fixed date; stand-in market and forecast clients; no network."""

import json
import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.domain.consent import C1, C1_NOTICE_VERSION
from app.explain import demo_script as ds
from app.main import create_app

T = date(2026, 11, 30)
NDVI = {"scene_id": "S2_T", "source": "Google Earth Engine: Sentinel-2 (COPERNICUS/S2_SR_HARMONIZED)", "observed_at": "2026-11-29",
        "ndvi_mean": 0.4363, "cloud_fraction": 0.0, "valid_pixel_fraction": 1.0, "pixel_count": 5611, "credit": "Contains modified Copernicus Sentinel data 2026"}
SOIL = {"source": "ISRIC SoilGrids 2.0 (test)", "credit": "CC BY 4.0", "resolution_m": 250, "properties": {
    "sand": {"value": 37.54, "unit": "%", "depth": "0-5cm", "statistic": "Q0.5"}, "silt": {"value": 37.35, "unit": "%", "depth": "0-5cm", "statistic": "Q0.5"},
    "clay": {"value": 15.9, "unit": "%", "depth": "0-5cm", "statistic": "Q0.5"}}}
SNAP = {"provenance": "real", "sections": {"ndvi": NDVI, "soil": SOIL}}
ROW = {"district": "Karnal", "market": "Indri APMC", "commodity": "Onion", "variety": "Other", "grade": "FAQ",
       "arrival_date": "2026-11-30", "age_days": 0, "min_price": 1500, "max_price": 2200, "modal_price": 1900}


class Market:
    def latest(self):
        return {"rows": [ROW], "fetched_at": "2026-11-30T10:00:00+00:00", "source": "Agmarknet via data.gov.in"}


class NoMarket:
    def latest(self):
        raise RuntimeError("down")


class Forecast:
    def latest(self):
        return {"days": [{"date": f"2026-12-0{i}", "temperature_2m_max": 22, "temperature_2m_min": 11, "precipitation_sum": 0.4,
                          "precipitation_probability_max": 8} for i in range(1, 8)],
                "units": {}, "grid_point": {"lat": 29.75, "lon": 77.0}, "source": "Open-Meteo (test)", "credit": "CC BY 4.0", "issued_fetch_utc": "x"}


def ans(pid, lang="en", market=Market(), forecast=Forecast()):
    return ds.answer(pid, lang, today=T, snapshot=SNAP, market=market, forecast=forecast)


def allt(r):
    return r["answer_text"] + " " + " ".join(r["details"]) + " " + json.dumps(r["cards"], ensure_ascii=False)


# --- matching ----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("pid", list(ds.PROMPTS))
@pytest.mark.parametrize("i", [0, 1])
def test_every_prompt_matches_in_english_and_hindi(pid, i):
    assert ds.match(ds.PROMPTS[pid][i]) == pid
    assert ds.match(ds.PROMPTS[pid][i].upper().replace("?", " ? ")) == pid or i == 1


def test_only_exact_prompts_are_scripted():
    assert ds.match("Which crop should I grow?") is None and ds.match("I watered my paddy ten days ago. Should I water again?") is None


# --- the three scopes ------------------------------------------------------------------------------------------
def test_three_scope_recommendation_cards():
    r = ans("recs")
    c = r["cards"][0]
    assert [o["role"] for o in c["options"]] == ["A", "B", "C"]
    a, b, m = c["options"]
    assert a["crop"] == "wheat" and a["basis"] == "local_common" and "not proof of suitability" in a["local_evidence"]
    assert b["group"] == "horticulture" and b["needs"]["labour"] == "high"
    assert m["market"]["rows"][0] == ROW and "not a multi-year trend" in m["market"]["note"]
    assert "No subsidy scheme is named" in m["scheme"]
    assert all("not a chance of success" in o["score_meaning"] for o in c["options"])
    assert c["provenance"] == "demo_scenario" and c["label"].startswith("Demo scenario")
    t = allt(r).lower()
    for bad in ("guarantee", "100% chance", "profit of", "will be profitable", "you are eligible"):
        assert bad not in t


def test_scores_show_criteria_and_calculation():
    a = ans("recs")["cards"][0]["options"][0]
    met = sum(1 for x in a["criteria"] if x["met"]); given = sum(1 for x in a["criteria"] if x["met"] is not None)
    assert a["score_percent"] == round(100 * met / given)
    assert any("Demo criteria:" in d for d in ans("recs")["details"])


def test_without_market_records_the_third_option_is_not_invented():
    c = ans("recs", market=NoMarket())["cards"][0]
    assert c["options"][2]["crop"] is None and "No other option has a recent Agmarknet price" in c["options"][2]["unavailable"]
    assert "1900" not in json.dumps(c)


# --- the ten questions ----------------------------------------------------------------------------------------------
def test_why_wheat_cites_dated_local_statistics():
    t = allt(ans("why_wheat"))
    assert "2012" in t and "data.gov.in" in t and "units not stated" in t and "172,790" in t


def test_higher_value_requirements_without_profit_claims():
    t = ans("higher_value")["answer_text"]
    assert "labour" in t and "investment" in t and "buyer" in t and "perishable" in t and "does not estimate profit" in t
    assert not re.search(r"₹\s?\d", t)


@pytest.mark.parametrize("pid,phrase", [("mandi_plant", "one day's price"), ("fu_trend", "not a trend")])
def test_market_answers_use_real_rows_and_no_trend(pid, phrase):
    r = ans(pid)
    assert phrase in r["answer_text"]
    d = r["data_used"][0]
    assert d["provenance"] == "real" and d["values"]["rows"][0]["arrival_date"] == "2026-11-30"
    if pid == "mandi_plant":
        assert "₹1900" in r["answer_text"] and "Indri APMC" in r["answer_text"] and "not proof" in r["answer_text"]


def test_market_unavailable_says_so():
    assert "No current mandi record" in ans("mandi_plant", market=NoMarket())["answer_text"]


def test_water_limited_changes_the_ranking():
    a = ans("water_limited")["cards"][0]["options"][0]
    assert a["crop"] != "wheat"


def test_low_budget_follow_up():
    r = ans("fu_budget")
    assert "budget" in ans("fu_budget")["details"][1] and "not chances of success" in r["answer_text"]


def test_irrigation_five_days_alone_is_not_enough_then_tube_decides():
    first = ans("irrigate")["cards"][0]
    assert first["outcome"] == "not_enough_evidence" and first["reason"] == "NEED_TUBE_READING"
    second = ans("tube")
    c = second["cards"][0]
    assert c["outcome"] == "irrigate_now" and c["provenance"] == "demo_scenario" and c["label"].startswith("Demo scenario")
    assert any("Tube level -17.0 cm vs threshold -15 cm" in x for x in c["calculation"])
    assert "Five days alone did not decide it" in second["answer_text"] and "demo scenario values" in second["answer_text"]


def test_tomorrow_follow_up_names_the_measurement():
    assert "field-water tube" in ans("fu_tomorrow")["answer_text"]


def test_satellite_area_level_not_health():
    r = ans("satellite")
    assert r["answer_text"].startswith("No.") and "not your field" in r["answer_text"] and "does not prove crop health" in r["answer_text"]
    assert r["data_used"][0]["data_type"] == "satellite_ndvi" and r["data_used"][0]["provenance"] == "real"


def test_symptoms_follow_up_does_not_diagnose():
    t = ans("fu_symptoms")["answer_text"]
    assert "does not identify diseases" in t and "Krishi Vigyan Kendra" in t


def test_soil_shallow_model_not_root_zone():
    r = ans("soil")
    t = allt(r)
    assert "top 0–5 cm" in r["answer_text"] and "not a field test" in r["answer_text"] and "whole root zone" in r["answer_text"]
    assert "No numeric root-zone water capacity" in t and r["data_used"][0]["provenance"] == "real"


def test_forecast_is_uncertain_not_observed():
    r = ans("forecast")
    assert "not certain" in r["answer_text"] and "tube" in r["answer_text"]
    assert "Forecast, not observed weather" in " ".join(r["details"])


def test_wheat_age():
    assert "29 days ago" in ans("wheat_age")["answer_text"]


# --- language, follow-ups, focus ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("pid", list(ds.PROMPTS))
def test_hindi_answers(pid):
    t = ans(pid, "hi")["answer_text"]
    assert any("ऀ" <= ch <= "ॿ" for ch in t)


@pytest.mark.parametrize("pid", list(ds.PROMPTS))
def test_suggestions_are_demo_prompts_in_the_same_language(pid):
    for lang, i in (("en", 0), ("hi", 1)):
        for s in ans(pid, lang)["suggestions"]:
            assert ds.match(s["text"]) == s["id"] and s["text"] == ds.PROMPTS[s["id"]][i]


@pytest.mark.parametrize("pid,forbidden", [("satellite", ["SoilGrids", "mandi", "forecast"]), ("soil", ["NDVI", "mandi"]),
                                           ("wheat_age", ["NDVI", "mandi", "calendar"]), ("forecast", ["NDVI", "SoilGrids"])])
def test_answers_stay_on_the_question(pid, forbidden):
    t = ans(pid)["answer_text"]
    assert not any(f in t for f in forbidden), t


# --- route: flag + exact match only; demo never touches real records ------------------------------------------
def _client(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"schema_version": 1, "provenance": "real", "fetched_on": "2026-11-30",
                             "area": {"geonames_id": 9978709, "name": "Padhāna", "lat": 29.81634, "lon": 76.95709, "square_km": 1.5}, "sections": {}}))
    app = create_app(Settings("real", "google_earth_engine", snapshot_path=str(p)), run_purge_loop=False)
    c = TestClient(app)
    t = c.post("/sessions").json()["token"]; h = {"Authorization": f"Bearer {t}"}
    c.post("/sessions/current/consents", headers=h, json={"type": C1, "notice_version": C1_NOTICE_VERSION})
    v = c.get("/villages").json()["villages"][0]["village_id"]
    area = c.post("/areas", headers=h, json={"village_id": v, "confirmed_at": "x", "c1_notice_version": C1_NOTICE_VERSION}).json()["area_id"]
    return app, c, h, t, area


def test_route_scripts_only_with_flag_and_never_writes_records(tmp_path):
    app, c, h, t, area = _client(tmp_path)
    body = {"area_id": area, "intent": "village_greenery", "language": "en", "question_text": ds.PROMPTS["tube"][0]}
    scripted = c.post("/answers", headers=h, json={**body, "demo_script": True}).json()
    assert scripted["method"] == "demo_script" and scripted["demo_script"] is True and scripted["answer_id"]
    normal = c.post("/answers", headers=h, json=body).json()
    assert normal["method"] != "demo_script"
    s = app.state.store.get(t)
    assert s.fields == {} and s.log == [] and s.saved == []
    assert c.get("/demo/prompts?language=hi").json()["main"][0]["text"] == ds.PROMPTS["recs"][1]
