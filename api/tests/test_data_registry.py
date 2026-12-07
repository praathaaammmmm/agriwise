"""Stage 1: data registry and area-snapshot loader (synthetic test data only; no network)."""

import copy
import json
import logging

import pytest

from app.domain import area_snapshot as snap
from app.domain import data_registry as reg
from app.providers.demo.adapter import DemoAdapter

# Synthetic values for tests only. They are not real measurements.
GOOD = {
    "schema_version": 1,
    "provenance": "real",
    "fetched_on": "2026-11-29",
    "area": {"geonames_id": 9978709, "name": "Padhāna", "lat": 29.81634, "lon": 76.95709, "square_km": 1.5},
    "sections": {
        "ndvi": {"scene_id": "TEST_SCENE_B", "source": "Google Earth Engine: COPERNICUS/S2_SR_HARMONIZED (test)", "observed_at": "2026-11-20",
                 "ndvi_mean": 0.41, "cloud_fraction": 0.05, "valid_pixel_fraction": 0.93, "pixel_count": 20000,
                 "credit": "Contains modified Copernicus Sentinel data 2026"},
        "ndvi_previous": {"scene_id": "TEST_SCENE_A", "source": "Google Earth Engine: COPERNICUS/S2_SR_HARMONIZED (test)", "observed_at": "2026-10-11",
                          "ndvi_mean": 0.52, "cloud_fraction": 0.02, "valid_pixel_fraction": 0.97, "pixel_count": 21000,
                          "credit": "Contains modified Copernicus Sentinel data 2026"},
        "soil": {"source": "ISRIC SoilGrids 2.0 (test)", "credit": "SoilGrids (test credit)",
                 "properties": {
                     "phh2o": {"value": 7.9, "unit": "pH", "depth": "0-5cm", "statistic": "mean"},
                     "nitrogen": {"value": 0.8, "unit": "g/kg", "depth": "0-5cm", "statistic": "mean"},
                     "potassium": {"value": 99, "unit": "kg/ha", "depth": "0-5cm", "statistic": "mean"},
                 }},
        "land_cover": {"classes_verified": False, "source": "ESA WorldCover (test)", "credit": "test", "map_year": 2021,
                       "shares": [{"class_name": "Cropland", "fraction": 1.0}]},
        "weather": {"parameters_verified": False, "source": "NASA POWER (test)", "credit": "test",
                    "period_start": "2026-10-20", "period_end": "2026-11-18",
                    "values": [{"parameter": "rain", "unit": "mm", "statistic": "total", "value": 3.0}]},
        "market_prices": {"wheat": 2400},
    },
}


def good():
    return copy.deepcopy(GOOD)


def by_type(entries):
    return {e.data_type: e for e in entries}


# --- Snapshot loader -------------------------------------------------------------------

def test_valid_snapshot_keeps_only_checked_sections():
    s = snap.validate(good())
    assert s["provenance"] == "real" and s["area"]["geonames_id"] == 9978709
    assert set(s["sections"]) == {"ndvi", "ndvi_previous", "soil"}  # unverified sections dropped
    assert "market_prices" not in s["sections"]


def test_unverified_land_cover_and_weather_are_dropped_not_inferred():
    s = snap.validate(good())
    assert "land_cover" not in s["sections"] and "weather" not in s["sections"]


def test_verified_land_cover_and_weather_are_accepted_with_names_from_snapshot():
    raw = good()
    raw["sections"]["land_cover"]["classes_verified"] = True
    raw["sections"]["weather"]["parameters_verified"] = True
    s = snap.validate(raw)
    assert s["sections"]["land_cover"]["shares"] == [{"class_name": "Cropland", "fraction": 1.0}]
    assert s["sections"]["weather"]["values"][0]["parameter"] == "rain"


def test_soil_ignores_unknown_properties_including_potassium():
    props = snap.validate(good())["sections"]["soil"]["properties"]
    assert set(props) == {"phh2o", "nitrogen"}


@pytest.mark.parametrize("mutate", [
    lambda r: r.update(provenance="demo"),
    lambda r: r.update(schema_version=2),
    lambda r: r["area"].update(geonames_id=9892054),  # the other Padhāna
    lambda r: r["area"].update(square_km=2),
    lambda r: r.update(fetched_on="yesterday"),
])
def test_unusable_snapshot_is_rejected(mutate):
    raw = good()
    mutate(raw)
    with pytest.raises(snap.SnapshotError):
        snap.validate(raw)


@pytest.mark.parametrize("field,value", [
    ("ndvi_mean", 1.5), ("cloud_fraction", -0.1), ("observed_at", "2026-13-01"),
    ("credit", "Copernicus"), ("credit", "Contains modified Copernicus Sentinel data 2025"),
    ("scene_id", ""), ("ndvi_mean", float("nan")), ("pixel_count", 0),
])
def test_bad_ndvi_section_is_dropped(field, value):
    raw = good()
    raw["sections"]["ndvi"][field] = value
    assert "ndvi" not in snap.validate(raw)["sections"]


def test_non_earth_engine_satellite_snapshot_is_dropped():
    raw = good()
    raw["sections"]["ndvi"]["source"] = "Element 84 Earth Search"
    assert "ndvi" not in snap.validate(raw)["sections"]


def test_satellite_image_must_match_the_validated_earth_engine_scene():
    raw = good()
    ndvi = raw["sections"]["ndvi"]
    raw["sections"]["satellite_image"] = {"file": "satellite-padhana.png", "scene_id": ndvi["scene_id"],
                                              "observed_at": ndvi["observed_at"], "source": ndvi["source"],
                                              "credit": ndvi["credit"], "bands": ["B4", "B3", "B2"],
                                              "cloud_shadow_masked": True}
    checked = snap.validate(raw)
    assert checked["sections"]["satellite_image"]["file"] == "satellite-padhana.png"
    raw["sections"]["satellite_image"]["scene_id"] = "another-scene"
    assert "satellite_image" not in snap.validate(raw)["sections"]


def test_previous_image_must_be_earlier():
    raw = good()
    raw["sections"]["ndvi_previous"]["observed_at"] = "2026-11-25"
    assert "ndvi_previous" not in snap.validate(raw)["sections"]


def test_bad_soil_units_or_depth_dropped():
    raw = good()
    raw["sections"]["soil"]["properties"] = {"phh2o": {"value": 79, "unit": "pH*10", "depth": "0-5cm", "statistic": "mean"},
                                             "nitrogen": {"value": 0.8, "unit": "g/kg", "depth": "0-7cm", "statistic": "mean"}}
    assert "soil" not in snap.validate(raw)["sections"]


def test_soilgrids_conversion_uses_verified_factors():
    assert snap.convert_soilgrids("phh2o", 79) == 7.9
    assert snap.convert_soilgrids("nitrogen", 80) == 0.8
    assert snap.convert_soilgrids("soc", 105) == 10.5
    with pytest.raises(ValueError):
        snap.convert_soilgrids("potassium", 10)


def test_load_reads_file_and_errors_carry_no_values(tmp_path):
    p = tmp_path / "snapshot.json"
    p.write_text(json.dumps(good()), encoding="utf-8")
    assert snap.load(p)["area"]["geonames_id"] == 9978709
    bad = good()
    bad["area"]["geonames_id"] = 1
    p.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(snap.SnapshotError) as exc:
        snap.load(p)
    assert "29.8" not in str(exc.value) and "76.9" not in str(exc.value)
    with pytest.raises(snap.SnapshotError):
        snap.load(tmp_path / "missing.json")
    p.write_text("{not json", encoding="utf-8")
    with pytest.raises(snap.SnapshotError):
        snap.load(p)


def test_oversized_snapshot_rejected(tmp_path):
    p = tmp_path / "big.json"
    p.write_text(" " * (snap.MAX_SNAPSHOT_BYTES + 1), encoding="utf-8")
    with pytest.raises(snap.SnapshotError):
        snap.load(p)


# --- Registry ---------------------------------------------------------------------------

def test_every_type_listed_once_in_order():
    for entries in (reg.build("real", snapshot=snap.validate(good()), held={}), reg.build("demo"), reg.build("real")):
        assert [e.data_type for e in entries] == list(reg.DATA_TYPES)


def test_real_registry_available_and_unavailable():
    e = by_type(reg.build("real", snapshot=snap.validate(good()), held={}))
    for t in ("satellite_ndvi", "ndvi_dates_side_by_side", "soil_modelled"):
        assert e[t].status == "available" and e[t].provenance == "real" and e[t].source and e[t].credit
    # Unverified sources stay unavailable rather than inferred.
    assert e["land_cover"].status == "unavailable" and e["weather_past"].status == "unavailable"
    for t, reason in reg.ALWAYS_UNAVAILABLE.items():
        assert e[t].status == "unavailable" and e[t].reason == reason and e[t].values == {}


def test_always_unavailable_even_if_snapshot_contains_them():
    raw = good()
    raw["sections"]["market_prices"] = {"modal_price": 2400}
    e = by_type(reg.build("real", snapshot=snap.validate(raw), held={}))
    assert e["market_prices"].status == "unavailable" and e["market_prices"].values == {}
    assert e["soil_tests_npk"].status == "unavailable"


def test_side_by_side_is_arithmetic_and_labelled_not_a_trend():
    e = by_type(reg.build("real", snapshot=snap.validate(good()), held={}))["ndvi_dates_side_by_side"]
    assert e.values["earlier"]["observed_at"] == "2026-10-11" and e.values["later"]["observed_at"] == "2026-11-20"
    assert e.values["difference"] == -0.11
    assert "not a validated trend" in e.label
    for word in ("decline", "improve", "trend up", "trend down", "because"):
        assert word not in (e.label or "").lower()


def test_labels_state_nature_of_data():
    raw = good()
    raw["sections"]["land_cover"]["classes_verified"] = True
    raw["sections"]["weather"]["parameters_verified"] = True
    e = by_type(reg.build("real", snapshot=snap.validate(raw), held={}))
    assert "2021" in e["land_cover"].label and "not current" in e["land_cover"].label
    assert "modelled estimate" in e["soil_modelled"].label and "no phosphorus or potassium" in e["soil_modelled"].label
    assert "coarse regional past weather" in e["weather_past"].label and "not a forecast" in e["weather_past"].label


def test_real_mode_without_snapshot_everything_unavailable():
    assert all(e.status == "unavailable" for e in reg.build("real"))


def test_demo_mode_uses_only_fictional_fixture_and_never_real_snapshot():
    obs = DemoAdapter().observation_for("sample-village")
    e = by_type(reg.build("demo", demo_observation=obs, snapshot=snap.validate(good())))
    assert e["satellite_ndvi"].status == "available" and e["satellite_ndvi"].provenance == "demo"
    assert "Fictional" in e["satellite_ndvi"].label and e["satellite_ndvi"].credit is None
    assert all(x.status == "unavailable" for t, x in e.items() if t != "satellite_ndvi")
    assert all(x.provenance != "real" for x in e.values())


def test_demo_fixture_never_shown_as_real():
    obs = dict(DemoAdapter().observation_for("sample-village"), provenance="real")
    e = by_type(reg.build("demo", demo_observation=obs))
    assert e["satellite_ndvi"].status == "unavailable"


def test_invalid_mode_rejected():
    with pytest.raises(ValueError):
        reg.build("live")


def test_nothing_logged(caplog, tmp_path):
    p = tmp_path / "snapshot.json"
    p.write_text(json.dumps(good()), encoding="utf-8")
    with caplog.at_level(logging.DEBUG):
        reg.build("real", snapshot=snap.load(p))
    assert caplog.text == ""


def test_validated_earth_engine_ndvi_is_active_by_default_in_real_mode():
    e = by_type(reg.build("real", snapshot=snap.validate(good())))
    for t in ("satellite_ndvi", "ndvi_dates_side_by_side"):
        assert e[t].status == "available" and e[t].source.startswith("Google Earth Engine")
    assert e["soil_modelled"].status == "available"
