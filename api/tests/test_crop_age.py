"""Crop age from a sowing date (real-data mode): date in the question wins, no field required, no growth
stage inferred, clarification for missing/future/ambiguous dates, and no unrelated parts leak in.
Fixed date 2026-11-30 so nothing depends on the clock."""

from datetime import date

import pytest

from app.domain import data_registry as reg
from app.explain import crop_age, grounded

TODAY = date(2026, 11, 30)
NDVI = {"scene_id": "T", "source": "Google Earth Engine: Sentinel-2 (COPERNICUS/S2_SR_HARMONIZED)", "observed_at": "2026-11-29",
        "ndvi_mean": 0.4363, "cloud_fraction": 0.0, "valid_pixel_fraction": 1.0, "pixel_count": 5611,
        "credit": "Contains modified Copernicus Sentinel data 2026"}
SNAP = {"provenance": "real", "fetched_on": "2026-11-30", "area": {}, "sections": {"ndvi": NDVI}}
ENTRIES = reg.build("real", snapshot=SNAP)
FIELD = {"field_id": "f1", "name": "North plot", "crop": "wheat", "sowing_date": "2026-10-15", "irrigation": [], "soil_tests": []}
UNRELATED = ["calendar", "crop type", "NDVI", "satellite", "Satellite", "Which field", "My farm", "कैलेंडर", "उपग्रह"]
STAGE_WORDS = ["tillering", "crown root", "jointing", "flowering", "heading", "vegetative", "stage is", "अवस्था में है"]


def ask(q, lang="en", field=None):
    return grounded.answer(q, lang, ENTRIES, "Padhāna", field=field, snapshot=SNAP, today=TODAY)


def test_reported_bug_no_field():
    r = ask("I sowed wheat on 1 November. How old is it?")
    t = r["answer_text"]
    assert "Your wheat was sown 29 days ago" in t and "day 30" in t
    assert "counted from the date you gave" in t and "not a verified growth stage" in t
    assert [p["type"] for p in r["parts"]] == ["growth_stage"] and r["not_available"] == []
    assert not any(w in t for w in UNRELATED), t
    assert r.get("follow_up") is None


def test_explicit_date_beats_saved_field_date():
    r = ask("I sowed wheat on 1 November. How old is it?", field=FIELD)
    assert "29 days ago" in r["answer_text"] and "46 days" not in r["answer_text"]


def test_saved_field_date_used_when_question_has_none():
    r = ask("How old is my wheat?", field=FIELD)
    assert "46 days ago" in r["answer_text"] and "saved for 'North plot'" in r["answer_text"]


def test_no_date_asks_only_for_the_date():
    r = ask("How old is my wheat?")
    assert r["follow_up"] == "sowing_date"
    assert r["answer_text"].startswith("When did you sow the wheat?")
    assert not any(w in r["answer_text"] for w in UNRELATED + ["days ago"])


@pytest.mark.parametrize("q,expect", [
    ("I sowed wheat on 5 December 2026, how old is it?", "is in the future"),
    ("I sowed it on 1 December, how old is it?", "Do you mean 1 December 2025?"),
])
def test_future_or_ambiguous_date_asks_instead_of_negative_age(q, expect):
    r = ask(q)
    assert expect in r["answer_text"] and r["follow_up"] == "sowing_date"
    assert "-" not in r["answer_text"].split("?")[0].replace("2025", "").replace("2026", "")  # no negative number
    assert "Calculated from your date" not in r["answer_text"]   # a question, not a calculated value


@pytest.mark.parametrize("q,lang,expect", [
    ("मैंने 1 नवंबर को गेहूँ बोया, यह कितने दिन का हो गया?", "hi", "आपका गेहूँ 29 दिन पहले बोया गया था"),
    ("मैंने १ नवंबर को गेहूँ बोया, कितने दिन का हुआ?", "hi", "29 दिन पहले"),
    ("Maine November 1 ko gehun boya tha, kitne din ka hua?", "en", "Your wheat was sown 29 days ago"),
    ("Maine 1 Nov ko gehun boya, kitne din ka hua?", "hi", "आपका गेहूँ 29 दिन पहले"),
])
def test_hindi_and_mixed(q, lang, expect):
    r = ask(q, lang)
    assert expect in r["answer_text"]
    assert ("30वाँ दिन" in r["answer_text"]) if lang == "hi" else ("day 30" in r["answer_text"])
    assert not any(w in r["answer_text"] for w in UNRELATED)


@pytest.mark.parametrize("phrase", ["1 November", "1 Nov", "November 1", "1st November", "Nov 1, 2026", "01/11/2026", "2026-11-01"])
def test_date_forms(phrase):
    assert crop_age.parse_sowing_date(f"I sowed on {phrase}", TODAY) == (date(2026, 11, 1), "ok")


def test_year_omitted_resolves_to_most_recent_past():
    assert crop_age.parse_sowing_date("sowed on 10 October", TODAY) == (date(2026, 10, 10), "ok")
    assert crop_age.parse_sowing_date("sowed on 15 March", TODAY) == (date(2026, 3, 15), "ok")


def test_multi_part_age_and_ndvi_only_in_order():
    r = ask("I sowed wheat on 1 November. How old is it, and what is the latest NDVI?")
    assert [p["type"] for p in r["parts"]] == ["growth_stage", "satellite_ndvi"]
    t = r["answer_text"]
    assert t.index("29 days ago") < t.index("NDVI 0.44")
    assert "calendar" not in t and "crop type" not in t.lower() and r["not_available"] == []


@pytest.mark.parametrize("q", ["I sowed wheat on 1 November.", "My wheat crop was sown on 1 November", "मैंने 1 नवंबर को गेहूँ बोया।"])
def test_crop_and_date_wording_alone_adds_no_unrelated_parts(q):
    r = ask(q, "hi" if "गेहूँ" in q else "en")
    types = {p["type"] for p in r["parts"]} | {n["data_type"] for n in r["not_available"]}
    assert not types & {"crop_calendar", "crop_type", "satellite_ndvi", "ndvi_dates_side_by_side", "crop_choice"}


@pytest.mark.parametrize("q", ["I sowed wheat on 1 November. How old is it?", "I sowed wheat on 1 November. What growth stage is it?"])
def test_no_growth_stage_inferred(q):
    t = ask(q)["answer_text"].lower()
    assert not any(w in t for w in STAGE_WORDS)


def test_sown_today_is_day_one():
    r = ask("I sowed wheat on 30 November. How old is it?")
    assert "sown today (day 1)" in r["answer_text"]
