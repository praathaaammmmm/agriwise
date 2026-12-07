"""Farmer profile, fields and the field dashboard (session memory only).

Privacy (GUARDRAILS §7): profile and field data live only in the session and are deleted with it
(two hours after the last farmer action, or on Delete). Field geometry is optional, is never
logged and is never sent to any provider. Every observation shown on a field dashboard is for the
approved village area (demo: the fictional Sample village; real: the approximate 1.5 km square
around GeoNames 9978709), never for the field itself, and the dashboard says so.

Demo and real data are never mixed: demo dashboards read only the fictional fixture and are
labelled simulated; real dashboards read only the validated operator snapshot and show each
missing item as unavailable with its reason. There is no fallback from real to demo.
"""

from __future__ import annotations

import math
import re

from app.domain import data_registry as reg

MAX_FIELDS = 5
FIELD_WATER = ("canal", "tubewell", "both", "rainfed", "other", "not_sure")
CROPS = ("rice", "wheat", "maize", "mustard", "sugarcane", "cotton", "vegetables", "other", "not_sure")
LANGUAGES = ("en", "hi")
REPLY_MODES = ("auto", "en", "hi")
_NAME = re.compile(r"^[\wऀ-ॿ .,'()-]{1,40}$")
MAX_FIELD_HA = 500.0
VILLAGE_SQUARE_HA = 225.0  # approximate 1.5 km x 1.5 km demo square (real mode)


class FarmError(ValueError):
    """Validation failure; the message is a short code, never user data."""


def clean_name(v, required: bool = True) -> str | None:
    if v is None or (isinstance(v, str) and not v.strip()):
        if required:
            raise FarmError("NAME_REQUIRED")
        return None
    if not isinstance(v, str) or not _NAME.match(v.strip()):
        raise FarmError("NAME_INVALID")
    return v.strip()


def validate_profile(body: dict) -> dict:
    lang = body.get("language", "en")
    mode = body.get("reply_mode", "auto")
    if lang not in LANGUAGES or mode not in REPLY_MODES:
        raise FarmError("PROFILE_INVALID")
    # Location is the farmer's own words (e.g. "Padhāna, Karnal"); kept in this session only, never sent anywhere.
    return {"display_name": clean_name(body.get("display_name"), required=False), "language": lang, "reply_mode": mode,
            "location": clean_name(body.get("location"), required=False)}


def polygon_area_ha(ring: list) -> float:
    """Geodesic-enough area for a small polygon: local equal-area projection + shoelace."""
    lat0 = math.radians(sum(p[1] for p in ring) / len(ring))
    r = 6371008.8
    pts = [(math.radians(lon) * r * math.cos(lat0), math.radians(lat) * r) for lon, lat in ring]
    a = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        a += x1 * y2 - x2 * y1
    return abs(a) / 2 / 10000


def validate_boundary(geo) -> dict:
    """A farmer-confirmed GeoJSON Polygon (WGS84), one closed outer ring, small and simple."""
    if not isinstance(geo, dict) or geo.get("type") != "Polygon" or not isinstance(geo.get("coordinates"), list):
        raise FarmError("BOUNDARY_INVALID")
    rings = geo["coordinates"]
    if len(rings) != 1 or not isinstance(rings[0], list) or not 4 <= len(rings[0]) <= 200:
        raise FarmError("BOUNDARY_INVALID")
    ring = rings[0]
    for p in ring:
        if not (isinstance(p, list) and len(p) == 2 and all(isinstance(c, (int, float)) and not isinstance(c, bool)
                                                            and math.isfinite(c) for c in p)
                and -180 <= p[0] <= 180 and -90 <= p[1] <= 90):
            raise FarmError("BOUNDARY_INVALID")
    if ring[0] != ring[-1] or len({tuple(p) for p in ring[:-1]}) < 3:
        raise FarmError("BOUNDARY_INVALID")
    ha = polygon_area_ha(ring)
    if not 0 < ha <= MAX_FIELD_HA:
        raise FarmError("BOUNDARY_AREA")
    return {"type": "Polygon", "coordinates": [[[float(x), float(y)] for x, y in ring]], "area_ha": round(ha, 2)}


def new_field(field_id: str, body: dict, village: dict) -> dict:
    crop = body.get("crop") or "not_sure"
    if crop not in CROPS:
        raise FarmError("CROP_INVALID")
    water = body.get("water_source") or "not_sure"
    if water not in FIELD_WATER:
        raise FarmError("SOURCE_INVALID")
    boundary = None
    if body.get("boundary") is not None:
        if body.get("boundary_confirmed") is not True:
            raise FarmError("BOUNDARY_NOT_CONFIRMED")
        boundary = validate_boundary(body["boundary"])
    return {
        "field_id": field_id,
        "name": clean_name(body.get("name")),
        "crop": crop,  # reported by the farmer; never inferred from data
        "sowing_date": sowing_date(body.get("sowing_date")),  # farmer-reported, optional
        "water_source": water,
        "created_at": _now(), "updated_at": _now(),
        "village_id": village["village_id"],
        "boundary": boundary,
    }


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sowing_date(v) -> str | None:
    """Optional farmer-reported sowing/transplanting date (ISO), not in the future."""
    if v in (None, ""):
        return None
    from datetime import date as _d
    try:
        d = _d.fromisoformat(str(v))
    except ValueError:
        raise FarmError("DATE_INVALID") from None
    if d > _d.today() or d.year < 2000:
        raise FarmError("DATE_INVALID")
    return d.isoformat()


def public_field(f: dict, village: dict | None, mode: str) -> dict:
    """What the browser sees. Geometry itself is returned only to its owner session."""
    b = f.get("boundary")
    return {
        "field_id": f["field_id"], "name": f["name"], "crop": f["crop"], "sowing_date": f.get("sowing_date"),
        "water_source": f.get("water_source", "not_sure"),
        "created_at": f.get("created_at"), "updated_at": f.get("updated_at"),
        "village_id": f["village_id"],
        "village_name_en": (village or {}).get("name_en"), "village_name_hi": (village or {}).get("name_hi"),
        "location": "farmer_boundary" if b else "approximate_village_area",
        "area_ha": b["area_ha"] if b else None,
        "area_label": ("Field area from your confirmed outline (approximate)" if b else
                       "No outline drawn: this field is placed in the approximate village area"),
        "has_boundary": bool(b),
    }


# --- dashboard ---------------------------------------------------------------------------------

REASONS = {
    "NO_VERIFIED_SOURCE": "no verified source is connected yet",
    "NO_OPEN_SOURCE": "no open source exists at this level",
    "NO_INTEGRATED_SOURCE": "no source is connected yet",
    "OUT_OF_SCOPE": "AgriWise reports past data only, not forecasts",
    "NOT_IN_SNAPSHOT": "it is not in the validated area snapshot",
    "NOT_IN_DEMO": "it is not part of this demo",
    "UNDER_REVIEW": "its processing is still being checked",
    "NEEDS_FIELD_DATA": "it can only come from your own field: add your readings or lab report below",
    "SOURCE_OUTDATED": "the official district dataset found (data.gov.in) ends in 2012 and does not state its units",
    "NO_VERIFIED_SOURCE_CALENDAR": "no official Haryana crop calendar could be verified; ask your Krishi Vigyan Kendra",
    "NO_EE_OBSERVATION": ("no validated Google Earth Engine Sentinel-2 observation has been saved for this area; "
                          "the operator fetch needs an authorised, Earth Engine-registered Cloud project and sign-in"),
}
NAMES = {
    "satellite_ndvi": "Satellite greenness (NDVI)", "ndvi_dates_side_by_side": "Greenness on two dates",
    "land_cover": "Land cover", "soil_modelled": "Modelled soil estimates", "weather_past": "Past weather",
    "market_prices": "Mandi prices", "district_yield": "District yield", "crop_type": "Crop type map",
    "irrigation_water": "Irrigation / water readings", "soil_tests_npk": "Soil tests (N, P, K)",
    "weather_forecast": "Weather forecast", "crop_calendar": "Crop calendar",
}


def ndvi_words(v: float) -> str:
    """Plain description of greenness only (never health)."""
    if v < 0.2:
        return "little green cover (bare soil, water, buildings or harvested fields)"
    if v < 0.5:
        return "moderate green cover"
    return "dense green cover"


NDVI_EXPLAIN = ("NDVI is a greenness score from -1 to 1 calculated from red and near-infrared light. Higher values mean "
                "more green plant cover over the whole area, including trees and grass. It does not show crop health, "
                "disease or yield.")
FIELD_NOTE = "These readings describe the whole {area}, not this field."


def _satellite_block(ndvi: dict | None, quality_src: dict | None, *, provenance: str, area: str,
                     image_url: str | None, missing_reason: str | None) -> dict:
    if not ndvi:
        return {"status": "unavailable", "provenance": provenance, "reason": missing_reason,
                "reason_text": REASONS.get(missing_reason or "", missing_reason)}
    v = ndvi["ndvi_mean"]
    cloud, valid = ndvi["cloud_fraction"], ndvi["valid_pixel_fraction"]
    return {
        "status": "available", "provenance": provenance,
        "observed_at": ndvi["observed_at"], "scene_id": ndvi.get("scene_id"),
        "indicator": {"name": "NDVI", "value": v, "unit": "index (-1 to 1)", "plain": f"{ndvi_words(v)} over the {area}"},
        "quality": {"cloud_fraction": cloud, "valid_pixel_fraction": valid, "pixel_count": ndvi.get("pixel_count"),
                    "plain": f"{round(valid * 100)}% of the area was clearly visible; {round(cloud * 100)}% was cloud."},
        "coverage": area, "source": ndvi.get("source"), "credit": ndvi.get("credit"),
        "image_url": image_url,
        "limitations": [FIELD_NOTE.format(area=area), NDVI_EXPLAIN],
    }


def demo_dashboard(field: dict, village: dict, d: dict) -> dict:
    """Fictional fixture only; every value is labelled simulated."""
    sat = d["satellite"]
    imgs = sat["images"]
    area = "fictional Sample village area"
    newest = imgs[-1]
    ndvi = {"ndvi_mean": newest["ndvi"], "cloud_fraction": newest["cloud_pct"] / 100,
            "valid_pixel_fraction": newest["coverage_pct"] / 100, "observed_at": newest["date"],
            "source": "AgriWise simulated example (not a satellite)", "credit": None, "scene_id": None}
    lc = sat["land_cover_pct"]
    return {
        "mode": "demo",
        "label": "Simulated example data — not real measurements",
        "field": public_field(field, village, "demo"),
        "coverage_note": FIELD_NOTE.format(area=area),
        "satellite": _satellite_block(ndvi, None, provenance="demo", area=area, image_url=None, missing_reason=None),
        "history": [{"observed_at": i["date"], "ndvi": i["ndvi"], "cloud_fraction": i["cloud_pct"] / 100,
                     "valid_pixel_fraction": i["coverage_pct"] / 100, "provenance": "demo"} for i in imgs],
        "history_note": "Simulated values side by side; not a trend.",
        "trend": {"trend_supported": False, "points": len(imgs), "span_days": 0, "text": "Simulated examples: no trend is shown."},
        "report": [
            {"title": "Satellite greenness (simulated)", "text": f"NDVI {newest['ndvi']}: {ndvi_words(newest['ndvi'])}.",
             "provenance": "demo"},
            {"title": "Land cover (simulated)", "provenance": "demo",
             "text": ", ".join(f"{k.replace('_', ' ')} {v}%" for k, v in lc.items()) + "."},
        ],
        "unavailable": [],
        "credits": [],
        "field_data": field_measurements(field),
    }


def real_dashboard(field: dict, village: dict, snapshot: dict, image_available: bool, market_live: bool = False,
                   forecast_live: bool = False) -> dict:
    """Validated operator snapshot only. Missing sections are listed as unavailable, never filled."""
    sec = snapshot.get("sections", {})
    area = "approximate 1.5 km square around Padhāna (GeoNames 9978709), not an official boundary"
    ndvi, prev = sec.get("ndvi"), sec.get("ndvi_previous")
    entries = {e.data_type: e for e in reg.build("real", snapshot=snapshot)}
    report, credits = [], []
    if ndvi:
        report.append({"title": "Satellite greenness (Sentinel-2)", "provenance": "real",
                       "text": f"NDVI {ndvi['ndvi_mean']} on {ndvi['observed_at']}: {ndvi_words(ndvi['ndvi_mean'])}."})
        credits.append(ndvi["credit"])
    lc = sec.get("land_cover")
    if lc:
        report.append({"title": f"Land cover (ESA WorldCover {lc['map_year']})", "provenance": "real",
                       "text": ", ".join(f"{s['class_name']} {round(s['fraction'] * 100)}%" for s in lc["shares"]) + ". Not current."})
        credits.append(lc["credit"])
    so = sec.get("soil")
    if so:
        report.append({"title": "Modelled soil estimates (SoilGrids, 250 m)", "provenance": "real",
                       "text": "; ".join(f"{k} {p['value']} {p['unit']} ({p['depth']}, {p['statistic']})"
                                         for k, p in so["properties"].items()) + ". Model estimates, not a soil test."})
        credits.append(so["credit"])
    w = sec.get("weather")
    if w:
        report.append({"title": f"Past weather {w['period_start']} to {w['period_end']} (NASA POWER)", "provenance": "real",
                       "text": "; ".join(f"{v['parameter']} {v['value']} {v['unit']} ({v['statistic']})" for v in w["values"])
                               + ". Coarse regional grid; not a forecast."})
        credits.append(w["credit"])
    unavailable = []
    for t, e in entries.items():
        if e.status == "available" or (t == "market_prices" and market_live) or (t == "weather_forecast" and forecast_live):
            continue  # live mandi prices and the forecast are shown from their own sources
        if t in ("irrigation_water", "soil_tests_npk"):
            if (t == "irrigation_water" and field.get("irrigation")) or (t == "soil_tests_npk" and field.get("soil_tests")):
                continue
            e = reg.Entry(t, "unavailable", reason="NEEDS_FIELD_DATA")
        reason = ("NO_EE_OBSERVATION" if t in ("satellite_ndvi", "ndvi_dates_side_by_side") and e.reason == "NOT_IN_SNAPSHOT"
                  else "NO_VERIFIED_SOURCE_CALENDAR" if t == "crop_calendar" else e.reason)
        unavailable.append({"data_type": t, "name": NAMES.get(t, t), "reason": reason, "reason_text": REASONS.get(reason, reason)})
    history = [{"observed_at": x["observed_at"], "ndvi": x["ndvi_mean"], "cloud_fraction": x["cloud_fraction"],
                "valid_pixel_fraction": x["valid_pixel_fraction"], "provenance": "real"} for x in (prev, ndvi) if x]
    credits.append(snapshot.get("area_credit") or "Village location: GeoNames (https://www.geonames.org/9978709/padhana.html), CC BY 4.0")
    return {
        "mode": "real",
        "label": f"Real data from a validated snapshot fetched on {snapshot.get('fetched_on')}",
        "field": public_field(field, village, "real"),
        "coverage_note": FIELD_NOTE.format(area=area),
        "satellite": _satellite_block(ndvi, None, provenance="real", area=area,
                                      image_url="/api/satellite-image" if (ndvi and image_available) else None,
                                      missing_reason=None if ndvi else "NO_EE_OBSERVATION"),
        "history": history,
        "history_note": "Dated values side by side; not a validated trend." if history else "No validated satellite observations yet.",
        "trend": trend_note(history),
        "report": report,
        "unavailable": unavailable,
        "credits": list(dict.fromkeys(c for c in credits if c)),
        "area_data": area_summary("real", snapshot, image_available),
        "field_data": field_measurements(field),
    }


def satellite_status(mode: str, snapshot: dict | None, image_available: bool) -> dict:
    """What the farmer-facing app may show about satellite readiness. No credentials exist in the API."""
    if mode == "demo":
        return {"mode": "demo", "provider": "simulated", "observation": "simulated", "image": False,
                "text": "Demo mode shows simulated satellite examples only. It does not connect to Google Earth Engine."}
    ndvi = (snapshot or {}).get("sections", {}).get("ndvi")
    return {
        "mode": "real", "provider": "google_earth_engine", "dataset": "COPERNICUS/S2_SR_HARMONIZED",
        "observation": "available" if ndvi else "unavailable", "image": bool(ndvi and image_available),
        "fetched_on": (snapshot or {}).get("fetched_on"), "observed_at": ndvi["observed_at"] if ndvi else None,
        "text": ("A validated Sentinel-2 observation from Google Earth Engine is available." if ndvi else
                 "No validated Earth Engine observation is saved yet. The operator fetch needs an authorised, "
                 "Earth Engine-registered Cloud project and sign-in; the app itself never calls Earth Engine."),
    }


# --- area data summary (landing page, dashboard, charts) ---------------------------------------------
# Operator area data only (no farmer data), read from the validated snapshot. Display scales below are
# chart axes only; they are not thresholds, ratings or recommendations.
SOIL_INFO = {
    "phh2o": ("pH (in water)", 0, 14), "soc": ("Organic carbon", 0, 30), "nitrogen": ("Total nitrogen", 0, 3),
    "clay": ("Clay", 0, 100), "sand": ("Sand", 0, 100), "silt": ("Silt", 0, 100), "cec": ("Cation exchange capacity (CEC)", 0, 40),
}
AREA_LABEL = "Approximate 1.5 km × 1.5 km square around the GeoNames point for Padhāna (ID 9978709); not an official boundary"
AREA_CREDIT = "Village location: GeoNames (https://www.geonames.org/9978709/padhana.html), CC BY 4.0"


def area_summary(mode: str, snapshot: dict | None, image_available: bool) -> dict:
    if mode == "demo":
        return {"mode": "demo", "label": "Demo mode: simulated examples only. Real area data appears in real-data mode.",
                "sections": {}}
    sec = (snapshot or {}).get("sections", {})
    ndvi, prev = sec.get("ndvi"), sec.get("ndvi_previous")
    a = (snapshot or {}).get("area", {})
    out: dict = {
        "mode": "real", "fetched_on": (snapshot or {}).get("fetched_on"),
        "area": {"name": "Padhāna area, Karnāl", "label": AREA_LABEL, "credit": AREA_CREDIT, "square_km": 1.5,
                 # Same square the operator fetch used (public GeoNames point); the satellite image covers exactly this.
                 "bounds": square_bounds(a["lat"], a["lon"], 1.5) if "lat" in a and "lon" in a else None},
        "sections": {}, "unavailable": [],
    }
    if ndvi:
        out["sections"]["ndvi"] = {
            "dates": [{k: x[k] for k in ("observed_at", "scene_id", "ndvi_mean", "cloud_fraction", "valid_pixel_fraction", "pixel_count")}
                      for x in (prev, ndvi) if x],
            "source": ndvi["source"], "credit": ndvi["credit"],
            "notes": ["Average over the whole approximate square, including trees, roads and buildings; not a field.",
                      "Dates are shown side by side; this is not a trend.",
                      "NDVI shows green cover only; it does not show crop health, disease or yield."],
        }
    else:
        out["unavailable"].append({"data_type": "satellite_ndvi", "text": REASONS["NO_EE_OBSERVATION"]})
    if not (ndvi and image_available):
        out["unavailable"].append({"data_type": "satellite_image",
                                   "text": "No validated satellite picture is saved for this area, so none is shown."})
    so = sec.get("soil")
    if so:
        out["sections"]["soil"] = {
            "source": so["source"], "credit": so["credit"], "resolution_m": so["resolution_m"],
            "properties": [{"key": k, "name": SOIL_INFO.get(k, (k, 0, 1))[0], "value": p["value"], "unit": p["unit"],
                            "depth": p["depth"], "statistic": p["statistic"],
                            "axis_min": SOIL_INFO.get(k, (k, 0, 1))[1], "axis_max": SOIL_INFO.get(k, (k, 0, max(1, p["value"] * 2)))[2]}
                           for k, p in so["properties"].items()],
            "notes": ["Model estimates on a 250 m grid, not a soil test of any field.",
                      "SoilGrids has no phosphorus or potassium values."],
        }
    else:
        out["unavailable"].append({"data_type": "soil_modelled", "text": REASONS["NOT_IN_SNAPSHOT"]})
    w = sec.get("weather")
    if w:
        out["sections"]["weather"] = {
            "source": w["source"], "credit": w["credit"], "period_start": w["period_start"], "period_end": w["period_end"],
            "values": w["values"],
            "notes": ["Coarse regional historical data (about a 50 km grid), not a forecast and not measured at a field."],
        }
    else:
        out["unavailable"].append({"data_type": "weather_past", "text": REASONS["NOT_IN_SNAPSHOT"]})
    lc = sec.get("land_cover")
    if lc:
        out["sections"]["land_cover"] = {
            "source": lc["source"], "credit": lc["credit"], "map_year": lc["map_year"], "shares": lc["shares"],
            "notes": [f"ESA WorldCover {lc['map_year']} map at 10 m; class names read from the map's own metadata.",
                      f"The map shows {lc['map_year']}, not today; it has some classification errors."],
        }
    else:
        out["unavailable"].append({"data_type": "land_cover",
                                   "text": "Land cover is not in the validated snapshot (the map's class names could not be verified)."})
    out["unavailable"] += [
        {"data_type": "crop_calendar",
         "text": ("No official crop calendar for Haryana could be verified (CCS HAU Package of Practices / Agriculture "
                  "Department pages were not reachable or citable on 2026-11-30). Ask your Krishi Vigyan Kendra for sowing dates.")},
        {"data_type": "district_yield",
         "text": ("Official district yield is not shown: the district crop production dataset on data.gov.in ends in 2012 "
                  "and does not state its units.")},
    ]
    return out


# --- farmer-provided field measurements (session memory only; never mixed with area data) ---------
from datetime import date as _date

MAX_IRRIGATION = 200
MAX_SOIL_TESTS = 50
WATER_SOURCES = ("canal", "tubewell", "both", "other")
SOIL_TEST_FIELDS = {  # key: (label, unit, lo, hi)
    "ph": ("pH", "pH", 0, 14), "ec_ds_m": ("Electrical conductivity (EC)", "dS/m", 0, 20),
    "organic_carbon_pct": ("Organic carbon", "%", 0, 10), "n_kg_ha": ("Available nitrogen (N)", "kg/ha", 0, 2000),
    "p_kg_ha": ("Available phosphorus (P)", "kg/ha", 0, 500), "k_kg_ha": ("Available potassium (K)", "kg/ha", 0, 3000),
    "zn_ppm": ("Zinc (Zn)", "ppm", 0, 100),
}


def _past_date(v) -> str:
    try:
        d = _date.fromisoformat(str(v))
    except ValueError:
        raise FarmError("DATE_INVALID") from None
    if d > _date.today() or d.year < 2000:
        raise FarmError("DATE_INVALID")
    return d.isoformat()


def _opt_num(body: dict, key: str, lo: float, hi: float):
    v = body.get(key)
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        raise FarmError("VALUE_INVALID")
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise FarmError("VALUE_INVALID") from None
    if not lo <= f <= hi:
        raise FarmError("VALUE_OUT_OF_RANGE")
    return round(f, 3)


CROP_STAGES = ("vegetative", "flowering", "grain_filling", "maturity", "not_sure")


def _stage(v):
    if v in (None, ""):
        return None
    if v not in CROP_STAGES:
        raise FarmError("STAGE_INVALID")
    return v


def irrigation_reading(body: dict, rid: str) -> dict:
    src = body.get("source") or "other"
    if src not in WATER_SOURCES:
        raise FarmError("SOURCE_INVALID")
    r = {"id": rid, "date": _past_date(body.get("date")), "source": src,
         "amount_mm": _opt_num(body, "amount_mm", 0, 300), "duration_hours": _opt_num(body, "duration_hours", 0, 48),
         "field_water_cm": _opt_num(body, "field_water_cm", -40, 30), "provenance": "farmer",
         # Crop stage as the farmer reports it with this reading (needed to know whether AWD applies).
         "crop_stage": _stage(body.get("crop_stage"))}
    if r["amount_mm"] is None and r["duration_hours"] is None and r["field_water_cm"] is None:
        raise FarmError("VALUE_REQUIRED")
    return r


def soil_test(body: dict, sid: str) -> dict:
    vals = {k: _opt_num(body, k, lo, hi) for k, (_, _, lo, hi) in SOIL_TEST_FIELDS.items()}
    if all(v is None for v in vals.values()):
        raise FarmError("VALUE_REQUIRED")
    return {"id": sid, "sample_date": _past_date(body.get("sample_date")),
            "depth_cm": _opt_num(body, "depth_cm", 0, 100) or 15.0, "lab": clean_name(body.get("lab"), required=False),
            "values": {k: v for k, v in vals.items() if v is not None}, "provenance": "farmer"}


def field_measurements(f: dict) -> dict:
    irr = sorted(f.get("irrigation", []), key=lambda r: r["date"])
    tests = sorted(f.get("soil_tests", []), key=lambda r: r["sample_date"])
    return {
        "label": "Entered by you for this field — your own measurements, not checked by AgriWise",
        "irrigation": irr, "soil_tests": tests,
        "soil_test_fields": {k: {"label": a, "unit": u, "min": lo, "max": hi} for k, (a, u, lo, hi) in SOIL_TEST_FIELDS.items()},
        "water_sources": list(WATER_SOURCES), "crop_stages": list(CROP_STAGES),
    }


def square_bounds(lat: float, lon: float, km: float) -> list[float]:
    """[west, south, east, north] of the approximate km x km square (identical formula to fetch.square_bounds)."""
    half = km / 2
    dlat = half / 111.32
    dlon = half / (111.32 * math.cos(math.radians(lat)))
    return [round(lon - dlon, 6), round(lat - dlat, 6), round(lon + dlon, 6), round(lat + dlat, 6)]


def activity(fields: dict, mode: str, snapshot: dict | None, limit: int = 60, log: list | None = None) -> list[dict]:
    """Recent activity from real events only: the farmer's field records and the dated area observations.
    Area observations are labelled area-level (never a field observation)."""
    # Field changes come from the change log (added, edited, boundary saved/removed, field removed).
    ev = [dict(e) for e in (log or [])]
    for f in fields.values():
        for r in f.get("irrigation", []):
            amt = " ".join(x for x in [f"{r['amount_mm']:g} mm" if r.get("amount_mm") is not None else "",
                                      f"{r['duration_hours']:g} h" if r.get("duration_hours") is not None else ""] if x)
            ev.append({"date": r["date"], "kind": "irrigation", "field_id": f["field_id"], "field": f["name"],
                       "title": "Irrigation (your entry)", "text": f"{amt} · {r['source']}".strip(" ·"), "provenance": "farmer"})
        for t in f.get("soil_tests", []):
            vals = ", ".join(f"{k} {v:g}" for k, v in t["values"].items())
            ev.append({"date": t["sample_date"], "kind": "soil_test", "field_id": f["field_id"], "field": f["name"],
                       "title": "Lab soil test (your entry)", "text": vals, "provenance": "farmer"})
    if mode == "real":
        sec = (snapshot or {}).get("sections", {})
        for key in ("ndvi_previous", "ndvi"):
            x = sec.get(key)
            if x:
                ev.append({"date": x["observed_at"], "kind": "satellite", "field_id": None, "field": None,
                           "title": "Sentinel-2 area observation",
                           "text": f"NDVI {round(x['ndvi_mean'], 2)} for the approximate Padhāna square (area-level, not a field); "
                                   f"{round(x['valid_pixel_fraction'] * 100)}% clear",
                           "provenance": "real", "source": x["source"], "credit": x["credit"]})
    return sorted((e for e in ev if e["date"]), key=lambda e: (e["date"], e.get("at", "")), reverse=True)[:limit]


# --- farmers on one session, change log, backup/restore ------------------------------------------------
MAX_FARMERS = 5
MAX_LOG = 300


def ensure_farmer(s) -> str:
    """Make sure the session has an active farmer; the existing single profile becomes the first one."""
    import secrets
    if not s.active_farmer:
        fid = secrets.token_hex(6)
        s.farmers[fid] = {"profile": s.profile, "fields": s.fields, "log": s.log, "saved": s.saved}
        s.active_farmer = fid
    return s.active_farmer


def switch_farmer(s, fid: str) -> None:
    ensure_farmer(s)
    if fid not in s.farmers:
        raise FarmError("FARMER_NOT_FOUND")
    s.farmers[s.active_farmer].update(profile=s.profile, fields=s.fields, log=s.log, saved=s.saved)
    d = s.farmers[fid]
    s.active_farmer, s.profile, s.fields, s.log, s.saved = fid, d["profile"], d["fields"], d["log"], d["saved"]


def add_farmer(s, profile: dict) -> str:
    import secrets
    ensure_farmer(s)
    if len(s.farmers) >= MAX_FARMERS:
        raise FarmError("TOO_MANY_FARMERS")
    fid = secrets.token_hex(6)
    s.farmers[fid] = {"profile": profile, "fields": {}, "log": [], "saved": []}
    switch_farmer(s, fid)
    return fid


def remove_farmer(s, fid: str) -> None:
    ensure_farmer(s)
    if fid not in s.farmers:
        raise FarmError("FARMER_NOT_FOUND")
    if len(s.farmers) == 1:
        raise FarmError("LAST_FARMER")
    if fid == s.active_farmer:
        switch_farmer(s, next(k for k in s.farmers if k != fid))
    del s.farmers[fid]


def farmers_list(s) -> list[dict]:
    ensure_farmer(s)
    s.farmers[s.active_farmer]["profile"] = s.profile
    return [{"farmer_id": k, "display_name": v["profile"].get("display_name"), "location": v["profile"].get("location"),
             "language": v["profile"].get("language", "en"), "fields": len(v["fields"]), "active": k == s.active_farmer}
            for k, v in s.farmers.items()]


def log_event(s, kind: str, field: dict | None, title: str, text: str) -> None:
    s.log.append({"date": _now()[:10], "at": _now(), "kind": kind, "field_id": field["field_id"] if field else None,
                  "field": field["name"] if field else None, "title": title, "text": text, "provenance": "farmer"})
    del s.log[:-MAX_LOG]


def describe_changes(before: dict, after: dict) -> str:
    names = {"name": "name", "crop": "crop", "sowing_date": "sowing date", "water_source": "irrigation source"}
    out = [f"{label}: {before.get(k) or '—'} → {after.get(k) or '—'}" for k, label in names.items() if before.get(k) != after.get(k)]
    return "; ".join(out)


TREND_MIN_POINTS, TREND_MIN_DAYS = 6, 60


def trend_note(history: list[dict]) -> dict:
    """A trend is shown only when the data supports it; otherwise dates stay side by side."""
    from datetime import date as _d
    pts = [h for h in history if h.get("valid_pixel_fraction", 0) >= 0.8]
    span = ((_d.fromisoformat(pts[-1]["observed_at"]) - _d.fromisoformat(pts[0]["observed_at"])).days if len(pts) >= 2 else 0)
    ok = len(pts) >= TREND_MIN_POINTS and span >= TREND_MIN_DAYS
    return {"trend_supported": ok, "points": len(pts), "span_days": span,
            "text": ("Enough clear observations to show a trend line." if ok else
                     f"No trend shown: a trend needs at least {TREND_MIN_POINTS} clear observations over {TREND_MIN_DAYS}+ days; "
                     f"there are {len(pts)} over {span} days. Dates are shown side by side.")}


def export_data(s, include_saved: bool) -> dict:
    """Everything the farmer entered in this session, for a file kept on their own device."""
    ensure_farmer(s)
    s.farmers[s.active_farmer].update(profile=s.profile, fields=s.fields, log=s.log, saved=s.saved)
    return {"format": "agriwise-farm-backup", "version": 1, "exported_at": _now(),
            "note": "Your own entries only. No satellite, weather or price data is included.",
            "farmers": [{"profile": v["profile"],
                         "fields": [{k: f.get(k) for k in ("name", "crop", "sowing_date", "water_source", "village_id",
                                                            "boundary", "irrigation", "soil_tests")} for f in v["fields"].values()],
                         "saved": v["saved"] if include_saved else []} for v in s.farmers.values()]}


def import_data(s, body: dict, village_ok, include_saved: bool) -> dict:
    """Restore a backup file: every value is validated again exactly as if typed; all-or-nothing."""
    import secrets
    if not isinstance(body, dict) or body.get("format") != "agriwise-farm-backup" or body.get("version") != 1:
        raise FarmError("BACKUP_INVALID")
    farmers = body.get("farmers")
    if not isinstance(farmers, list) or not 1 <= len(farmers) <= MAX_FARMERS:
        raise FarmError("BACKUP_INVALID")
    built = {}
    for fr in farmers:
        prof = validate_profile(fr.get("profile") or {})
        fields = {}
        for raw in (fr.get("fields") or [])[:MAX_FIELDS]:
            vid = raw.get("village_id")
            village = village_ok(vid)
            if village is None:
                raise FarmError("BACKUP_VILLAGE_NOT_FOUND")
            fid = secrets.token_hex(8)
            body2 = {k: raw.get(k) for k in ("name", "crop", "sowing_date", "water_source")}
            if raw.get("boundary"):
                b = raw["boundary"]
                body2.update(boundary={"type": "Polygon", "coordinates": b.get("coordinates")}, boundary_confirmed=True)
            f = new_field(fid, body2, village)
            f["irrigation"] = [irrigation_reading(r, secrets.token_hex(6)) for r in (raw.get("irrigation") or [])[:MAX_IRRIGATION]]
            f["soil_tests"] = [soil_test(t, secrets.token_hex(6)) for t in (raw.get("soil_tests") or [])[:MAX_SOIL_TESTS]]
            fields[fid] = f
        saved = []
        if include_saved:
            for q in (fr.get("saved") or [])[:50]:
                if isinstance(q, dict) and isinstance(q.get("question"), str) and isinstance(q.get("answer"), str):
                    saved.append({"id": secrets.token_hex(6), "at": str(q.get("at", ""))[:25], "question": q["question"][:500],
                                  "answer": q["answer"][:4000], "language": q.get("language") if q.get("language") in LANGUAGES else "en",
                                  "field": clean_name(q.get("field"), required=False) if q.get("field") else None})
        built[secrets.token_hex(6)] = {"profile": prof, "fields": fields, "log": [], "saved": saved}
    s.farmers = built
    first = next(iter(built))
    d = built[first]
    s.active_farmer, s.profile, s.fields, s.log, s.saved = first, d["profile"], d["fields"], d["log"], d["saved"]
    log_event(s, "restore", None, "Restored from your backup file", f"{sum(len(v['fields']) for v in built.values())} field(s)")
    return {"farmers": len(built), "fields": sum(len(v["fields"]) for v in built.values())}
