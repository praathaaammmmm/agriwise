"""Irrigation decision support (safe AWD) and three-option crop recommendations. Fixed date; stand-in
weather and market clients; no network."""

import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.domain import data_registry as reg
from app.domain.consent import C1, C1_NOTICE_VERSION
from app.explain import crop_options, grounded, irrigation
from app.main import create_app

T = date(2026, 11, 30)
SOIL = {"source": "SoilGrids (test)", "credit": "c", "resolution_m": 250, "properties": {
    "sand": {"value": 37.5, "unit": "%", "depth": "0-5cm", "statistic": "Q0.5"}, "silt": {"value": 37.4, "unit": "%", "depth": "0-5cm", "statistic": "Q0.5"},
    "clay": {"value": 15.9, "unit": "%", "depth": "0-5cm", "statistic": "Q0.5"}}}
SNAP = {"provenance": "real", "sections": {"soil": SOIL}}
SNAP_NOSOIL = {"provenance": "real", "sections": {}}
Q = "I watered my paddy field five days ago. Should I water it again?"


def field(tube=None, stage="vegetative", tube_date="2026-11-30", applied=50.0, crop="rice"):
    irr = [{"id": "1", "date": "2026-11-25", "amount_mm": applied, "duration_hours": None, "field_water_cm": None, "source": "canal", "crop_stage": stage}]
    if tube is not None:
        irr.append({"id": "2", "date": tube_date, "amount_mm": None, "duration_hours": None, "field_water_cm": tube, "source": "canal", "crop_stage": stage})
    return {"field_id": "f", "name": "Paddy plot", "crop": crop, "irrigation": irr, "soil_tests": [],
            "crop_criteria": {"water": "medium", "labour": "medium", "budget": "low", "risk": "low"}}


class Weather:
    def __init__(self, rain=4.0, chance=60):
        self.rain, self.chance = rain, chance

    def water_inputs(self):
        return {"days": [{"date": (T - timedelta(days=i)).isoformat(), "et0_mm": 2.5, "rain_mm": 0.0} for i in range(10, -1, -1)]}

    def latest(self):
        return {"days": [{"date": (T + timedelta(days=i)).isoformat(), "temperature_2m_max": 22, "temperature_2m_min": 11,
                          "precipitation_sum": self.rain, "precipitation_probability_max": self.chance} for i in range(0, 4)]}


class Market:
    def latest(self):
        rows = [{"district": "Karnal", "market": "Indri APMC", "commodity": "Onion", "variety": "Other", "grade": "FAQ",
                 "arrival_date": "2026-11-30", "age_days": 0, "min_price": 1500, "max_price": 2200, "modal_price": 1900},
                {"district": "Karnal", "market": "Nigdu APMC", "commodity": "Potato", "variety": "Other", "grade": "FAQ",
                 "arrival_date": "2026-11-30", "age_days": 0, "min_price": 900, "max_price": 1300, "modal_price": 1100}]
        return {"rows": rows, "fetched_at": "2026-11-30T10:00:00+00:00"}


def ask(q=Q, lang="en", f=None, snap=SNAP, weather=Weather(), market=None):
    return grounded.answer(q, lang, reg.build("real", snapshot=snap), "Padhāna", field=f, snapshot=snap,
                           forecast=weather, market=market, today=T)


def card(r, kind):
    return next(c for c in r["cards"] if c["type"] == kind)


# --- AWD threshold ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("tube,outcome", [(-17, "irrigate_now"), (-15, "irrigate_now"), (-8, "wait_recheck")])
def test_awd_below_at_above_threshold(tube, outcome):
    r = ask(f=field(tube))
    c = card(r, "irrigation_decision")
    assert c["outcome"] == outcome and c["provenance"] == "real"
    assert any("IRRI" in s["name"] for s in c["sources"])
    assert r["answer_text"].count("confirmed") == 0
    if outcome == "wait_recheck":
        assert "7 cm above the AWD threshold" in r["answer_text"]


def test_flowering_exception_does_not_apply_awd():
    c = card(ask(f=field(-17, stage="flowering")), "irrigation_decision")
    assert c["outcome"] == "not_enough_evidence" and c["reason"] == "FLOWERING_EXCEPTION"
    assert "not verified" in " ".join(c["assumptions"])


def test_days_since_watering_alone_never_decides():
    r = ask(f=field(None, applied=None))
    c = card(r, "irrigation_decision")
    assert c["outcome"] == "not_enough_evidence" and c["reason"] == "NEED_TUBE_READING" and c["follow_up"] == "tube_reading"
    assert "Watering 5 days ago does not tell how much water is left" in r["answer_text"]
    assert "No applied amount was recorded" in " ".join(c["calculation"])


def test_stale_tube_reading_asks_again():
    c = card(ask(f=field(-17, tube_date="2026-11-25")), "irrigation_decision")
    assert c["reason"] == "STALE_TUBE_READING"


def test_no_field_asks_for_field_not_guessing():
    c = card(ask(f=None), "irrigation_decision")
    assert c["outcome"] == "not_enough_evidence" and c["reason"] == "NEED_FIELD"


def test_soil_is_area_only_and_never_water_capacity():
    c = card(ask(f=field(-17)), "irrigation_decision")
    assert "top 0–5 cm only" in c["soil_note"] and "not a field test" in c["soil_note"] and "root-zone water capacity" in c["soil_note"]
    assert "mm per m" not in json.dumps(c) and "available water capacity of" not in json.dumps(c)
    assert card(ask(f=field(-17), snap=SNAP_NOSOIL), "irrigation_decision")["soil_note"] is None


def test_water_balance_is_documented_and_bounded():
    b = card(ask(f=field(-17)), "irrigation_decision")["water_balance"]
    assert b["etc_mm"] == [13.1, 15.0] and b["et0_mm"] == 12.5 and b["kc"] == [1.05, 1.2]
    assert any("Seepage and deep percolation are not included" in a for a in b["assumptions"])


def test_forecast_rain_is_not_a_certainty():
    r = ask(f=field(-17), weather=Weather(rain=10, chance=70))
    assert "Forecast (not certain)" in r["answer_text"] and card(r, "irrigation_decision")["outcome"] == "irrigate_now"


def test_hindi_irrigation_answer():
    r = ask("मैंने पाँच दिन पहले धान में पानी दिया, क्या फिर से दूँ?", "hi", f=field(-17))
    assert "अभी सिंचाई करें" in r["answer_text"] and card(r, "irrigation_decision")["outcome"] == "irrigate_now"


def test_non_paddy_is_not_given_an_awd_decision():
    c = card(ask("I watered my wheat five days ago. Should I water it again?", f=field(-17, crop="wheat")), "irrigation_decision")
    assert c["outcome"] == "not_enough_evidence" and c["reason"] == "NOT_PADDY"


# --- crop options -------------------------------------------------------------------------------------------
def test_three_ranked_options_with_explicit_scores():
    r = ask("Which crop should I grow?", f=field(), market=Market())
    c = card(r, "crop_options")
    roles = [o["role"] for o in c["options"]]
    assert roles == ["A", "B", "C"] and all(o.get("crop") for o in c["options"])
    a = c["options"][0]
    assert a["crop"] == "wheat" and a["score_percent"] == 100
    assert "not a chance of success" in a["score_meaning"]
    assert all(r_["met"] in (True, False, None) for r_ in a["criteria"])
    # score reproducible from the criteria rows
    met = sum(1 for r_ in a["criteria"] if r_["met"]); given = sum(1 for r_ in a["criteria"] if r_["met"] is not None)
    assert a["score_percent"] == round(100 * met / given)


def test_market_option_is_a_dated_snapshot_not_a_trend_and_no_scheme_promise():
    c = card(ask("Which crop should I grow?", f=field(), market=Market()), "crop_options")
    o = c["options"][2]
    assert o["market"]["rows"] and "not a multi-year trend" in o["market"]["note"]
    text = json.dumps(c).lower()
    assert "trend upward" not in text and "rising" not in text
    assert "eligib" in o["scheme"] and "no subsidy scheme is named" in o["scheme"].lower()
    assert "you are eligible" not in text and "guarantee" not in text


def test_missing_criteria_are_asked_for():
    f = field(); f["crop_criteria"] = {"water": "medium"}
    r = ask("Which crop should I grow?", f=f)
    assert card(r, "crop_options")["status"] == "need_input" and r["follow_up"] == "crop_criteria"
    assert "labour" in r["answer_text"] and "budget" in r["answer_text"]


def test_crop_options_in_hindi():
    r = ask("मुझे कौन सी फसल लगानी चाहिए?", "hi", f=field(), market=Market())
    assert "परिचित / सबसे आसान: गेहूँ" in r["answer_text"] and "वादा नहीं" in r["answer_text"]


# --- demo scenario separation ---------------------------------------------------------------------------------
def _client(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"schema_version": 1, "provenance": "real", "fetched_on": "2026-11-29",
                             "area": {"geonames_id": 9978709, "name": "Padhāna", "lat": 29.81634, "lon": 76.95709, "square_km": 1.5},
                             "sections": {}}))
    app = create_app(Settings("real", "google_earth_engine", snapshot_path=str(p)), run_purge_loop=False)
    return app, TestClient(app)


def test_demo_scenario_is_labelled_and_never_touches_real_fields(tmp_path):
    app, c = _client(tmp_path)
    d = c.post("/demo/irrigation-scenario", json={"tube_cm": -17, "days_since_watering": 5, "applied_mm": 50, "et0_mm_per_day": 2.5}).json()
    assert d["provenance"] == "demo_scenario" and d["label"].startswith("Demo scenario") and d["outcome"] == "irrigate_now"
    o = c.post("/demo/crop-options", json={}).json()
    assert o["provenance"] == "demo_scenario" and o["label"].startswith("Demo scenario")
    t = c.post("/sessions").json()["token"]; h = {"Authorization": f"Bearer {t}"}
    c.post("/sessions/current/consents", headers=h, json={"type": C1, "notice_version": C1_NOTICE_VERSION})
    assert c.get("/fields", headers=h).json()["fields"] == []          # the demo created no field
    assert app.state.store.get(t).log == []                          # and logged nothing as real activity
    assert c.post("/demo/irrigation-scenario", json={"tube_cm": -99}).status_code == 422


def test_real_field_decision_route_is_real_provenance(tmp_path):
    app, c = _client(tmp_path)
    t = c.post("/sessions").json()["token"]; h = {"Authorization": f"Bearer {t}"}
    c.post("/sessions/current/consents", headers=h, json={"type": C1, "notice_version": C1_NOTICE_VERSION})
    v = c.get("/villages").json()["villages"][0]["village_id"]
    fid = c.post("/fields", headers=h, json={"name": "Paddy plot", "crop": "rice", "village_id": v}).json()["field_id"]
    d = c.get(f"/fields/{fid}/irrigation-decision", headers=h).json()
    assert d["provenance"] == "real" and d["label"] is None and d["outcome"] == "not_enough_evidence"
    assert c.put(f"/fields/{fid}/crop-criteria", headers=h, json={"water": "low", "labour": "low", "budget": "low", "risk": "low", "x": 1}).json()["criteria"] == \
        {"water": "low", "labour": "low", "budget": "low", "risk": "low"}
    assert c.get(f"/fields/{fid}/crop-options", headers=h).json()["provenance"] == "real"


# --- multi-part order -------------------------------------------------------------------------------------------
def test_multi_part_keeps_order():
    r = ask("Should I water my paddy again, and which crop should I grow next?", f=field(-17), market=Market())
    types = [p["type"] for p in r["parts"]]
    assert types.index("irrigation_plan") < types.index("crop_choice")


# --- familiar option: verified local commonness, recorded history only, no alphabetical choice ----------------
KARNAL = ("Haryana", "Karnal")
ALL_MEDIUM = {"water": "medium", "labour": "medium", "budget": "medium", "risk": "medium"}


def test_new_haryana_rabi_field_without_history_gets_wheat_from_verified_local_data():
    r = crop_options.recommend("en", ALL_MEDIUM, T, previous_crop="not_sure", district=KARNAL)
    a = r["options"][0]
    assert a["crop"] == "wheat" and a["basis"] == "local_common"
    # wheat and chickpea tie on these criteria; alphabetical order would have chosen chickpea
    chick = crop_options.score(crop_options.CANDIDATES["rabi"]["chickpea"], crop_options.clean_criteria(ALL_MEDIUM))
    assert chick["percent"] == a["score_percent"] == 100
    assert "Ranked #1 by area among Rabi crops in Karnal district" in a["local_evidence"]
    assert "not proof of suitability" in a["local_evidence"]
    assert a["local_source"]["year"] == 2012 and "data.gov.in" in a["local_source"]["name"]
    assert "not a chance of success" in a["score_meaning"]


def test_real_field_in_padhana_uses_the_district_mapping():
    f = field(); f.update(crop="not_sure", village_id="padhana-9978709", crop_criteria=ALL_MEDIUM)
    c = card(ask("Which crop should I grow?", f=f), "crop_options")
    assert c["options"][0]["crop"] == "wheat" and c["options"][0]["basis"] == "local_common"


def test_recorded_previous_crop_is_preferred_and_unrecorded_is_not():
    assert crop_options.recommend("en", ALL_MEDIUM, T, previous_crop="mustard", district=KARNAL)["options"][0]["crop"] == "mustard"
    for none in (None, "", "not_sure", "other"):
        assert crop_options.recommend("en", ALL_MEDIUM, T, previous_crop=none, district=KARNAL)["options"][0]["basis"] != "previous_crop"


def test_local_commonness_never_overrides_a_higher_criteria_score():
    low_water = {"water": "low", "labour": "low", "budget": "low", "risk": "medium"}   # wheat needs medium water
    a = crop_options.recommend("en", low_water, T, previous_crop=None, district=KARNAL)["options"][0]
    assert a["crop"] != "wheat" and a["score_percent"] == 100
    wheat = crop_options.score(crop_options.CANDIDATES["rabi"]["wheat"], crop_options.clean_criteria(low_water))
    assert wheat["percent"] < 100


def test_without_verified_local_data_a_tie_is_stated_not_alphabetical():
    a = crop_options.recommend("en", ALL_MEDIUM, T, previous_crop=None, district=None)["options"][0]
    assert a["basis"] in ("tie_lower_needs", "score") and a["local_evidence"] is None


def test_kharif_familiar_option_is_paddy_from_local_data():
    k = crop_options.recommend("en", {"water": "high", "labour": "medium", "budget": "medium", "risk": "medium"}, date(2026, 7, 1),
                               previous_crop=None, district=KARNAL)
    assert k["options"][0]["crop"] == "paddy" and k["options"][0]["basis"] == "local_common"


def test_hindi_local_evidence():
    a = crop_options.recommend("hi", ALL_MEDIUM, T, previous_crop=None, district=KARNAL)["options"][0]
    assert a["crop_name"] == "गेहूँ" and "Karnal ज़िले में रबी फसलों में रकबे के हिसाब से 1 नंबर" in a["local_evidence"]
