"""Profile, fields and the field dashboard: session memory only, demo and real never mixed,
village-area coverage stated, real satellite data only from a validated Earth Engine snapshot.
Synthetic snapshot values for tests only (no network)."""

import json
import logging

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.domain import farm
from app.domain.consent import C1, C1_NOTICE_VERSION, C6, C6_NOTICE_VERSION
from app.main import create_app

EE_SOURCE = "Google Earth Engine COPERNICUS/S2_SR_HARMONIZED (test)"
NDVI = {"scene_id": "T_NEW", "source": EE_SOURCE, "observed_at": "2026-11-20", "ndvi_mean": 0.41,
        "cloud_fraction": 0.05, "valid_pixel_fraction": 0.9, "pixel_count": 22000,
        "credit": "Contains modified Copernicus Sentinel data 2026"}
PREV = {**NDVI, "scene_id": "T_OLD", "observed_at": "2026-10-25", "ndvi_mean": 0.52}
SOIL = {"source": "ISRIC SoilGrids 2.0 (test)", "credit": "SoilGrids credit (test)",
        "properties": {"soc": {"value": 8.36, "unit": "g/kg", "depth": "0-5cm", "statistic": "Q0.5"}}}
AREA = {"geonames_id": 9978709, "name": "Padhāna", "lat": 29.81634, "lon": 76.95709, "square_km": 1.5}
BOUNDARY = {"type": "Polygon", "coordinates": [[[76.957, 29.816], [76.959, 29.816], [76.959, 29.818],
                                                 [76.957, 29.818], [76.957, 29.816]]]}


def snapshot(tmp_path, sections, image=False):
    p = tmp_path / "snap.json"
    if image:
        sections = {**sections, "satellite_image": {"file": "satellite-padhana.png", "scene_id": NDVI["scene_id"],
                                                    "observed_at": NDVI["observed_at"], "source": EE_SOURCE,
                                                    "credit": NDVI["credit"], "bands": ["B4", "B3", "B2"],
                                                    "cloud_shadow_masked": True}}
        (tmp_path / "satellite-padhana.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 32)
    p.write_text(json.dumps({"schema_version": 1, "provenance": "real", "fetched_on": "2026-11-29",
                             "area": AREA, "sections": sections}))
    return str(p)


def client(mode="demo", snap=None, consent=True):
    settings = Settings("demo", None) if mode == "demo" else Settings("real", "google_earth_engine", snapshot_path=snap)
    app = create_app(settings, run_purge_loop=False)
    c = TestClient(app)
    token = c.post("/sessions").json()["token"]
    h = {"Authorization": f"Bearer {token}"}
    if consent:
        assert c.post("/sessions/current/consents", headers=h, json={"type": C1, "notice_version": C1_NOTICE_VERSION}).status_code == 201
    village = c.get("/villages").json()["villages"][0]["village_id"]
    return app, c, h, token, village


# --- consent, profile, fields --------------------------------------------------------------

def test_everything_needs_c1():
    _, c, h, _, v = client(consent=False)
    assert c.get("/profile", headers=h).status_code == 403
    assert c.post("/fields", headers=h, json={"name": "North plot", "village_id": v}).status_code == 403


def test_map_tile_consent_is_separate_and_readable():
    _, c, h, _, _ = client()
    before = c.get("/sessions/current/consents", headers=h)
    assert before.status_code == 200 and C6 not in before.json()
    granted = c.post("/sessions/current/consents", headers=h, json={"type": C6, "notice_version": C6_NOTICE_VERSION})
    assert granted.status_code == 201
    assert c.get("/sessions/current/consents", headers=h).json()[C6] == {"notice_version": C6_NOTICE_VERSION, "current": True}
    assert c.get("/sessions/current/consents").status_code == 401


def test_sowing_event_keeps_crop_at_time_of_sowing():
    _, c, h, _, v = client()
    f = c.post("/fields", headers=h, json={"name": "North plot", "crop": "wheat", "sowing_date": "2026-11-10", "village_id": v}).json()
    c.patch(f"/fields/{f['field_id']}", headers=h, json={"crop": "mustard"})
    events = c.get("/activity", headers=h).json()["events"]
    sowing = next(e for e in events if e["kind"] == "sowing")
    assert sowing["field"] == "North plot"
    assert "wheat sown on 2026-11-10" == sowing["text"]
    assert "mustard" not in sowing["text"]


def test_profile_language_and_reply_mode():
    _, c, h, _, _ = client()
    r = c.put("/profile", headers=h, json={"display_name": "Ramesh", "language": "hi", "reply_mode": "auto"})
    assert r.status_code == 200 and r.json()["language"] == "hi"
    assert c.get("/profile", headers=h).json()["display_name"] == "Ramesh"
    assert c.put("/profile", headers=h, json={"language": "fr"}).status_code == 422
    assert c.put("/profile", headers=h, json={"display_name": "<script>", "language": "en"}).status_code == 422


def test_fields_crud_and_limits():
    _, c, h, _, v = client()
    r = c.post("/fields", headers=h, json={"name": "North plot", "crop": "wheat", "village_id": v})
    assert r.status_code == 201
    f = r.json()
    assert f["location"] == "approximate_village_area" and f["area_ha"] is None and not f["has_boundary"]
    assert c.patch(f"/fields/{f['field_id']}", headers=h, json={"crop": "mustard"}).json()["crop"] == "mustard"
    assert c.post("/fields", headers=h, json={"name": "x", "crop": "opium", "village_id": v}).status_code == 422
    assert c.post("/fields", headers=h, json={"name": "x", "village_id": "nowhere"}).status_code == 404
    for i in range(farm.MAX_FIELDS - 1):
        assert c.post("/fields", headers=h, json={"name": f"Plot {i}", "village_id": v}).status_code == 201
    assert c.post("/fields", headers=h, json={"name": "One too many", "village_id": v}).status_code == 409
    assert len(c.get("/fields", headers=h).json()["fields"]) == farm.MAX_FIELDS
    assert c.delete(f"/fields/{f['field_id']}", headers=h).status_code == 204
    assert c.get(f"/fields/{f['field_id']}/dashboard", headers=h).status_code == 404


def test_boundary_needs_confirmation_and_is_validated():
    _, c, h, _, v = client()
    assert c.post("/fields", headers=h, json={"name": "A", "village_id": v, "boundary": BOUNDARY}).status_code == 422
    r = c.post("/fields", headers=h, json={"name": "A", "village_id": v, "boundary": BOUNDARY, "boundary_confirmed": True})
    assert r.status_code == 201 and r.json()["has_boundary"] and 3 < r.json()["area_ha"] < 6
    open_ring = {"type": "Polygon", "coordinates": [BOUNDARY["coordinates"][0][:-1]]}
    assert c.post("/fields", headers=h, json={"name": "B", "village_id": v, "boundary": open_ring, "boundary_confirmed": True}).status_code == 422
    huge = {"type": "Polygon", "coordinates": [[[76, 29], [77, 29], [77, 30], [76, 30], [76, 29]]]}
    assert c.post("/fields", headers=h, json={"name": "C", "village_id": v, "boundary": huge, "boundary_confirmed": True}).status_code == 422


def test_field_data_is_session_memory_and_deleted_with_the_session(caplog):
    app, c, h, token, v = client()
    with caplog.at_level(logging.DEBUG):
        c.post("/fields", headers=h, json={"name": "MARKERPLOT", "village_id": v, "boundary": BOUNDARY, "boundary_confirmed": True})
    assert "MARKERPLOT" not in caplog.text and "76.957" not in caplog.text
    assert c.delete("/sessions/current", headers=h).status_code == 204
    assert app.state.store.get(token) is None


def test_fields_are_private_to_their_session():
    app, c, h, _, v = client()
    fid = c.post("/fields", headers=h, json={"name": "Mine", "village_id": v}).json()["field_id"]
    other = c.post("/sessions").json()["token"]
    h2 = {"Authorization": f"Bearer {other}"}
    c.post("/sessions/current/consents", headers=h2, json={"type": C1, "notice_version": C1_NOTICE_VERSION})
    assert c.get(f"/fields/{fid}/dashboard", headers=h2).status_code == 404
    assert c.get(f"/fields/{fid}/boundary", headers=h2).status_code == 404


# --- dashboards ------------------------------------------------------------------------------

def test_demo_dashboard_is_labelled_simulated_and_village_area_only():
    _, c, h, _, v = client()
    fid = c.post("/fields", headers=h, json={"name": "North plot", "village_id": v}).json()["field_id"]
    d = c.get(f"/fields/{fid}/dashboard", headers=h).json()
    assert d["mode"] == "demo" and "Simulated" in d["label"]
    assert d["satellite"]["provenance"] == "demo" and d["satellite"]["image_url"] is None
    assert "not this field" in d["coverage_note"]
    assert all(x["provenance"] == "demo" for x in d["history"] + d["report"])
    assert "health" not in d["satellite"]["indicator"]["plain"]


def test_real_dashboard_without_earth_engine_says_unavailable_and_never_uses_demo(tmp_path):
    _, c, h, _, v = client("real", snapshot(tmp_path, {"soil": SOIL}))
    fid = c.post("/fields", headers=h, json={"name": "North plot", "village_id": v}).json()["field_id"]
    d = c.get(f"/fields/{fid}/dashboard", headers=h).json()
    assert d["mode"] == "real" and d["satellite"]["status"] == "unavailable"
    assert d["satellite"]["reason"] == "NO_EE_OBSERVATION" and "Earth Engine" in d["satellite"]["reason_text"]
    assert d["history"] == [] and all(x["provenance"] == "real" for x in d["report"])
    text = json.dumps(d)
    assert "0.55" not in text and "Simulated" not in text and "simulated" not in text
    names = {u["data_type"] for u in d["unavailable"]}
    assert {"satellite_ndvi", "market_prices", "district_yield", "crop_type", "soil_tests_npk", "irrigation_water"} <= names


def test_real_dashboard_with_validated_earth_engine_observation(tmp_path):
    _, c, h, _, v = client("real", snapshot(tmp_path, {"ndvi": NDVI, "ndvi_previous": PREV, "soil": SOIL}, image=True))
    fid = c.post("/fields", headers=h, json={"name": "North plot", "village_id": v}).json()["field_id"]
    d = c.get(f"/fields/{fid}/dashboard", headers=h).json()
    sat = d["satellite"]
    assert sat["status"] == "available" and sat["provenance"] == "real"
    assert sat["observed_at"] == "2026-11-20" and sat["indicator"]["value"] == 0.41
    assert sat["quality"]["plain"].startswith("90% of the area was clearly visible; 5% was cloud")
    assert sat["credit"] == "Contains modified Copernicus Sentinel data 2026" and sat["image_url"] == "/api/satellite-image"
    assert "not this field" in sat["limitations"][0] and "does not show crop health" in sat["limitations"][1]
    assert [x["observed_at"] for x in d["history"]] == ["2026-10-25", "2026-11-20"] and "not a validated trend" in d["history_note"]
    assert "Contains modified Copernicus Sentinel data 2026" in d["credits"] and any("GeoNames" in x for x in d["credits"])
    assert c.get("/satellite-image").status_code == 200


def test_non_earth_engine_satellite_is_never_shown_as_real(tmp_path):
    bad = {**NDVI, "source": "Some other catalogue"}
    _, c, h, _, v = client("real", snapshot(tmp_path, {"ndvi": bad, "soil": SOIL}))
    fid = c.post("/fields", headers=h, json={"name": "P", "village_id": v}).json()["field_id"]
    assert c.get(f"/fields/{fid}/dashboard", headers=h).json()["satellite"]["status"] == "unavailable"


def test_satellite_status_has_no_secrets(tmp_path):
    _, c, _, _, _ = client()
    assert c.get("/satellite/status").json()["mode"] == "demo"
    _, c2, _, _, _ = client("real", snapshot(tmp_path, {"soil": SOIL}))
    st = c2.get("/satellite/status").json()
    assert st["observation"] == "unavailable" and st["image"] is False and "project" in st["text"]
    assert not any(k in json.dumps(st).lower() for k in ("key", "token", "password", "credentials_path"))


def test_ndvi_words_describe_cover_not_health():
    for v in (-0.1, 0.1, 0.3, 0.7):
        assert "health" not in farm.ndvi_words(v)


WEATHER = {"source": "NASA POWER (test)", "credit": "POWER credit (test)", "parameters_verified": True,
           "period_start": "2026-10-29", "period_end": "2026-11-27",
           "values": [{"parameter": "Precipitation Corrected", "unit": "mm", "statistic": "total over 30 days", "value": 18.5}]}


def test_area_summary_real_shows_only_validated_sections_and_unavailable_states(tmp_path):
    _, c, _, _, _ = client("real", snapshot(tmp_path, {"ndvi": NDVI, "ndvi_previous": PREV, "soil": SOIL, "weather": WEATHER}))
    a = c.get("/area/summary").json()
    assert a["mode"] == "real" and set(a["sections"]) == {"ndvi", "soil", "weather"}
    assert [d["observed_at"] for d in a["sections"]["ndvi"]["dates"]] == ["2026-10-25", "2026-11-20"]
    assert any("not a trend" in n for n in a["sections"]["ndvi"]["notes"])
    assert a["sections"]["ndvi"]["credit"] == "Contains modified Copernicus Sentinel data 2026"
    p = a["sections"]["soil"]["properties"][0]
    assert p["unit"] == "g/kg" and p["depth"] == "0-5cm" and p["statistic"] == "Q0.5"
    assert any("not a soil test" in n for n in a["sections"]["soil"]["notes"])
    assert any("not a forecast" in n for n in a["sections"]["weather"]["notes"])
    missing = {u["data_type"] for u in a["unavailable"]}
    assert {"satellite_image", "land_cover"} <= missing   # never substituted
    assert "0.55" not in json.dumps(a) and "imulated" not in json.dumps(a)


def test_area_summary_demo_has_no_real_sections():
    _, c, _, _, _ = client()
    a = c.get("/area/summary").json()
    assert a["mode"] == "demo" and a["sections"] == {}
