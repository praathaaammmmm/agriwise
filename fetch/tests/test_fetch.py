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


@pytest.fixture(autouse=True)
def _ee_project(monkeypatch):
    monkeypatch.setenv(f.EE_PROJECT_ENV, "test-project")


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


def test_earth_engine_result_is_validated_and_attributed():
    got = f._ee_candidate({"scene_id": "20261120T052111_foo", "observed_at": "2026-11-20",
                           "ndvi_mean": 0.4, "cloud_fraction": 0.1,
                           "valid_pixel_fraction": 0.9, "pixel_count": 22500})
    assert got["credit"] == "Contains modified Copernicus Sentinel data 2026"
    assert "Google Earth Engine" in got["source"] and f.EE_COLLECTION in got["source"]


@pytest.mark.parametrize("result", [None, {}, {"scene_id": "x"},
                                      {"scene_id": "x", "observed_at": "bad", "ndvi_mean": 0,
                                       "cloud_fraction": 0, "valid_pixel_fraction": 1, "pixel_count": 1},
                                      {"scene_id": "x", "observed_at": "2026-11-20", "ndvi_mean": 2,
                                       "cloud_fraction": 0, "valid_pixel_fraction": 1, "pixel_count": 1}])
def test_earth_engine_malformed_results_are_rejected(result):
    assert f._ee_candidate(result) is None


def test_earth_engine_fetch_with_no_imagery_is_unavailable(monkeypatch):
    class EmptyCollection:
        def filterBounds(self, *_): return self
        def filterDate(self, *_): return self
        def filter(self, *_): return self
        def sort(self, *_): return self
        def limit(self, *_): return self
        def size(self): return self
        def getInfo(self): return 0
        def toList(self, *_): return self
    class FakeEE:
        ImageCollection = lambda *_: EmptyCollection()
        Geometry = type("Geometry", (), {"Rectangle": staticmethod(lambda *_a, **_k: object())})
        Filter = type("Filter", (), {"lte": staticmethod(lambda *_: object())})
        Initialize = staticmethod(lambda **_: None)
    newest, earlier, report = f.fetch_ndvi(f.square_bounds(), date(2026, 11, 29), FakeEE)
    assert (newest, earlier) == (None, None)
    assert report == {"scenes_found": 0, "dates_read": 0, "provider": "google_earth_engine", "footprint_fraction": {}}


def test_true_color_export_rejects_non_png_without_writing(monkeypatch, tmp_path):
    class Band:
        def neq(self, *_): return self
        def And(self, *_): return self
    class Image:
        def select(self, *_): return self
        def neq(self, *_): return self
        def And(self, *_): return self
        def updateMask(self, *_): return self
        def clip(self, *_): return self
        def visualize(self, **_): return self
        def getThumbURL(self, *_): return "https://example.invalid/thumb"
    class FakeEE:
        Initialize = staticmethod(lambda **_: None)
        Image = staticmethod(lambda *_: Image())
        Geometry = type("Geometry", (), {"Rectangle": staticmethod(lambda *_a, **_k: object())})
    monkeypatch.setattr(f, "_http", lambda *_a, **_k: b"not a png")
    out = tmp_path / "satellite-padhana.png"
    assert f.export_true_color("scene", f.square_bounds(), out, FakeEE) is False
    assert not out.exists()


def test_earth_engine_requires_an_explicit_project(monkeypatch):
    monkeypatch.delenv(f.EE_PROJECT_ENV, raising=False)
    calls = []
    class FakeEE:
        Initialize = staticmethod(lambda **k: calls.append(k))
    with pytest.raises(f.EEConfigError) as e:
        f.fetch_ndvi(f.square_bounds(), date(2026, 11, 29), FakeEE)
    assert calls == [] and f.EE_PROJECT_ENV in str(e.value)


def test_earth_engine_initialises_with_the_configured_project(monkeypatch):
    seen = {}
    class FakeEE:
        @staticmethod
        def Initialize(**k):
            seen.update(k)
            raise RuntimeError("stop here")
    with pytest.raises(RuntimeError):
        f.fetch_ndvi(f.square_bounds(), date(2026, 11, 29), FakeEE)
    assert seen == {"project": "test-project"}


def test_preflight_is_offline_and_prints_no_values(monkeypatch, tmp_path):
    key = tmp_path / "key.json"
    key.write_text("{}")
    monkeypatch.setenv(f.EE_PROJECT_ENV, "secret-project-id")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(key))
    out = f.preflight()
    text = json.dumps(out)
    assert out["project_configured"] is True and out["service_account_key_file_present"] is True
    assert out["contacted_google"] is False
    assert "secret-project-id" not in text and str(key) not in text and str(tmp_path) not in text


def test_preflight_reports_missing_setup(monkeypatch):
    monkeypatch.delenv(f.EE_PROJECT_ENV, raising=False)
    monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)
    out = f.preflight()
    assert out["project_configured"] is False and out["service_account_key_file_present"] is False


def test_service_account_key_is_used_when_configured(monkeypatch, tmp_path):
    key = tmp_path / "k.json"
    key.write_text("{}")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(key))
    seen = {}
    class FakeEE:
        @staticmethod
        def ServiceAccountCredentials(email, key_file):
            seen["key_file"] = key_file
            return "creds"
        @staticmethod
        def Initialize(**k):
            seen.update(k)
    f.init_ee(FakeEE)
    assert seen == {"key_file": str(key), "credentials": "creds", "project": "test-project"}
