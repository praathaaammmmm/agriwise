"""Offline tests for the operator fetch (synthetic data and mocked network only)."""

import json
import math
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fetch_snapshot as f  # noqa: E402


def test_square_is_about_1_5_km():
    w, s, e, n = f.square_bounds()
    assert math.isclose((n - s) * 111.32, 1.5, rel_tol=1e-6)
    assert math.isclose((e - w) * 111.32 * math.cos(math.radians(f.LAT)), 1.5, rel_tol=1e-6)
    assert w < f.LON < e and s < f.LAT < n


def test_ndvi_stats_masks_clouds_and_scales():
    red = np.full((2, 2), 2000)      # reflectance 0.1 with scale 1e-4, offset -0.1
    nir = np.full((2, 2), 4000)      # reflectance 0.3
    scl = np.array([[4, 4], [9, 0]])  # 2 clear, 1 cloud, 1 no-data
    st = f.ndvi_stats(red, nir, scl, 1e-4, -0.1, 1e-4, -0.1)
    assert st["pixel_count"] == 4 and st["valid_pixel_fraction"] == 0.5 and st["cloud_fraction"] == 0.25
    assert st["ndvi_mean"] == pytest.approx(0.5)  # (0.3-0.1)/(0.3+0.1)


def test_ndvi_stats_all_cloudy_gives_no_value():
    st = f.ndvi_stats(np.ones((2, 2)), np.ones((2, 2)), np.full((2, 2), 9), 1, 0, 1, 0)
    assert st["ndvi_mean"] is None and st["valid_pixel_fraction"] == 0


def test_pick_images_rules():
    c = lambda d, v, n=0.4: {"observed_at": d, "valid_pixel_fraction": v, "ndvi_mean": n}
    newest, earlier = f.pick_images([c("2026-11-25", 0.5), c("2026-11-20", 0.9), c("2026-11-10", 0.95),
                                     c("2026-10-25", 0.85), c("2026-10-01", 0.99)])
    assert newest["observed_at"] == "2026-11-20"           # newest with >= 80% valid
    assert earlier["observed_at"] == "2026-10-25"          # newest qualifying one >= 20 days earlier
    assert f.pick_images([c("2026-11-25", 0.79)]) == (None, None)
    assert f.pick_images([c("2026-11-20", 0.9), c("2026-11-15", 0.9)])[1] is None


def test_worldcover_key_and_listing():
    key = f.worldcover_tile_key(29.81634, 76.95709)
    assert key == "v200/2021/map/ESA_WorldCover_10m_2021_v200_N27E075_Map.tif"
    xml = f"<ListBucketResult><Contents><Key>{key}</Key></Contents></ListBucketResult>"
    assert f.s3_list_has_key(xml, key) and not f.s3_list_has_key("<ListBucketResult/>", key)


def test_class_names_only_from_metadata():
    assert f.class_names_from_metadata({"AREA_OR_POINT": "Area"}) is None
    assert f.class_names_from_metadata({"CLASS_40": "Cropland", "CLASS_10": "Tree cover"}) == {40: "Cropland", 10: "Tree cover"}
    assert f.class_names_from_metadata({"legend": json.dumps({"40": "Cropland"})}) == {40: "Cropland"}


def test_land_cover_shares_refuses_unnamed_codes():
    vals = np.array([[40, 40], [10, 50]])
    assert f.land_cover_shares(vals, {40: "A", 10: "B"}) is None
    shares = f.land_cover_shares(vals, {40: "A", 10: "B", 50: "C"})
    assert {s["class_name"]: s["fraction"] for s in shares} == {"A": 0.5, "B": 0.25, "C": 0.25}


def _power(units=("mm/day", "C", "C"), days=30, fill_day=None):
    ds = [f"202611{d:02d}" for d in range(1, days + 1)]
    series = {p: {d: 1.0 for d in ds} for p in f.POWER_PARAMS}
    if fill_day:
        series["T2M_MAX"][fill_day] = -999.0
    return {"header": {"fill_value": -999.0},
            "parameters": {p: {"units": u, "longname": f"name {p}"} for p, u in zip(f.POWER_PARAMS, units)},
            "properties": {"parameter": series}}


def test_power_summary_verified_from_response():
    s = f.power_summary(_power(fill_day="20261130"))
    assert s["parameters_verified"] is True and s["period_end"] == "2026-11-29"
    assert s["values"][0] == {"parameter": "name PRECTOTCORR", "unit": "mm", "statistic": "total over 29 days", "value": 29.0}


@pytest.mark.parametrize("body", [_power(units=("mm", "C", "C")), {"parameters": {}}, {}, _power(days=5)])
def test_power_summary_unverified(body):
    assert f.power_summary(body) == {"parameters_verified": False}


def test_fetch_land_cover_unverified_when_no_class_metadata(monkeypatch):
    key = f.worldcover_tile_key()
    monkeypatch.setattr(f, "_http", lambda url, *a, **k: f"<R><Key>{key}</Key></R>".encode())
    monkeypatch.setattr(f, "_read_window", lambda *a, **k: (np.array([[40, 10]]), {"AREA_OR_POINT": "Area"}, {}))
    section, report = f.fetch_land_cover(f.square_bounds())
    assert section["classes_verified"] is False and section["shares"] == []
    assert report == {"tile_key_confirmed": True, "class_names_in_metadata": False}


def test_fetch_land_cover_tile_missing(monkeypatch):
    monkeypatch.setattr(f, "_http", lambda url, *a, **k: b"<R></R>")
    section, report = f.fetch_land_cover(f.square_bounds())
    assert section["classes_verified"] is False and report["tile_key_confirmed"] is False


def test_fetch_weather_mocked(monkeypatch):
    monkeypatch.setattr(f, "_http", lambda url, *a, **k: json.dumps(_power()).encode())
    section, report = f.fetch_weather(date(2026, 11, 30))
    assert report["parameters_verified"] is True and "NASA" in section["credit"]


def test_fetch_ndvi_mocked(monkeypatch):
    asset = lambda: {"href": "x.tif", "raster:bands": [{"scale": 1e-4, "offset": -0.1}]}
    items = {"features": [
        {"id": "S2_B", "properties": {"datetime": "2026-11-20T05:30:00Z"}, "assets": {"red": asset(), "nir": asset(), "scl": asset()}},
        {"id": "S2_A", "properties": {"datetime": "2026-10-20T05:30:00Z"}, "assets": {"red": asset(), "nir": asset(), "scl": asset()}},
    ]}
    monkeypatch.setattr(f, "_http", lambda url, *a, **k: json.dumps(items).encode())
    reads = iter([np.full((3, 3), 2000), np.full((3, 3), 4000), np.full((3, 3), 4)] * 2)
    monkeypatch.setattr(f, "_read_window", lambda *a, **k: (next(reads), {}, {}))
    newest, earlier, report = f.fetch_ndvi(f.square_bounds(), date(2026, 11, 29))
    assert newest["scene_id"] == "S2_B" and earlier["scene_id"] == "S2_A"
    assert newest["credit"] == "Contains modified Copernicus Sentinel data 2026"
    assert report == {"scenes_found": 2, "scenes_read": 2}


def test_band_scale_required():
    with pytest.raises(ValueError):
        f._band_scale({"raster:bands": [{}]})
