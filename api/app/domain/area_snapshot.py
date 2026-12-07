"""Loader and validator for the operator area snapshot (real-data mode; PLAN.md section 5e).

The operator's one-off fetch (Stage 2, not built yet) writes one small JSON file for the
approved demo area. This module only reads and validates it: no network, no imagery.
Anything that fails validation is dropped from the snapshot (that data type then shows as
unavailable); nothing is repaired or guessed. Coordinates are never logged.

Verified facts used here (read-only checks, 2026-11-29):
- Demo area: GeoNames ID 9978709 (Padhāna, Nilokheri, Karnāl District, Haryana).
- SoilGrids 2.0 stored units and conversion factors (divide by the factor), depths and statistics.
- Copernicus modified-data credit wording.
Deliberately NOT hard-coded (unverified): WorldCover class codes and NASA POWER parameter
names/units. Those sections count only if the snapshot itself marks them verified and
carries the class names / parameter names and units read from the source.
"""

from __future__ import annotations

import json
import math
import re
from datetime import date
from pathlib import Path

SCHEMA_VERSION = 1
APPROVED_GEONAMES_ID = 9978709
MAX_SNAPSHOT_BYTES = 256 * 1024

# SoilGrids 2.0: stored value / factor = conventional value (verified 2026-11-29).
SOILGRIDS_FACTORS = {"phh2o": 10, "soc": 10, "nitrogen": 100, "clay": 10, "sand": 10, "silt": 10, "cec": 10}
SOILGRIDS_UNITS = {"phh2o": "pH", "soc": "g/kg", "nitrogen": "g/kg", "clay": "%", "sand": "%", "silt": "%",
                   "cec": "cmol(c)/kg"}
SOILGRIDS_DEPTHS = ("0-5cm", "5-15cm", "15-30cm", "30-60cm", "60-100cm", "100-200cm")
SOILGRIDS_STATS = ("mean", "Q0.05", "Q0.5", "Q0.95")

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_IMAGE_FILE = re.compile(r"^satellite-[a-z0-9-]+\.png$")


class SnapshotError(Exception):
    """The snapshot as a whole is unusable. The message never contains coordinates or values."""


def convert_soilgrids(prop: str, stored: float) -> float:
    """Convert a SoilGrids stored value to conventional units using the verified factor."""
    if prop not in SOILGRIDS_FACTORS:
        raise ValueError("unsupported SoilGrids property")
    return stored / SOILGRIDS_FACTORS[prop]


def copernicus_credit(year: int) -> str:
    return f"Contains modified Copernicus Sentinel data {year}"


def _num(v, lo: float | None = None, hi: float | None = None) -> bool:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return False
    return (lo is None or v >= lo) and (hi is None or v <= hi)


def _date(v) -> date | None:
    if not isinstance(v, str) or not _DATE.match(v):
        return None
    try:
        return date.fromisoformat(v)
    except ValueError:
        return None


def _text(v, max_len: int = 300) -> bool:
    return isinstance(v, str) and 0 < len(v.strip()) <= max_len


def _ndvi(sec) -> dict | None:
    if not isinstance(sec, dict):
        return None
    observed = _date(sec.get("observed_at"))
    # Real satellite observations are accepted only from the operator's Earth Engine path.
    # This prevents an older Earth Search snapshot becoming an active real-data source.
    ok = (observed is not None and _text(sec.get("scene_id"))
          and isinstance(sec.get("source"), str) and "Google Earth Engine" in sec["source"]
          and "COPERNICUS/S2_SR_HARMONIZED" in sec["source"]
          and _num(sec.get("ndvi_mean"), -1, 1) and _num(sec.get("cloud_fraction"), 0, 1)
          and _num(sec.get("valid_pixel_fraction"), 0, 1) and _num(sec.get("pixel_count"), 1)
          and sec.get("credit") == copernicus_credit(observed.year))
    if not ok:
        return None
    return {k: sec[k] for k in ("scene_id", "source", "observed_at", "ndvi_mean", "cloud_fraction",
                                 "valid_pixel_fraction", "pixel_count", "credit")}


def _satellite_image(sec, ndvi: dict | None) -> dict | None:
    """Accept only the static image generated from the same validated EE scene as NDVI.

    The filename is deliberately relative and tightly constrained. The API resolves it next to
    the snapshot; no URL, browser-side Earth Engine call, or arbitrary local path is accepted.
    """
    if not isinstance(sec, dict) or not ndvi:
        return None
    file_name, observed = sec.get("file"), _date(sec.get("observed_at"))
    if not (isinstance(file_name, str) and _IMAGE_FILE.fullmatch(file_name) and observed
            and sec.get("scene_id") == ndvi["scene_id"] and sec.get("observed_at") == ndvi["observed_at"]
            and sec.get("source") == ndvi["source"] and sec.get("credit") == ndvi["credit"]
            and sec.get("bands") == ["B4", "B3", "B2"] and sec.get("cloud_shadow_masked") is True):
        return None
    return {"file": file_name, "scene_id": ndvi["scene_id"], "observed_at": ndvi["observed_at"],
            "source": ndvi["source"], "credit": ndvi["credit"], "bands": ["B4", "B3", "B2"],
            "cloud_shadow_masked": True}


def _soil(sec) -> dict | None:
    if not isinstance(sec, dict) or not (_text(sec.get("source")) and _text(sec.get("credit"))):
        return None
    props = sec.get("properties")
    if not isinstance(props, dict):
        return None
    clean = {}
    for name, p in props.items():
        if name not in SOILGRIDS_FACTORS or not isinstance(p, dict):
            continue  # unknown properties (including any P or K) are ignored, never shown
        if (p.get("unit") == SOILGRIDS_UNITS[name] and p.get("depth") in SOILGRIDS_DEPTHS
                and p.get("statistic") in SOILGRIDS_STATS and _num(p.get("value"), 0)):
            clean[name] = {k: p[k] for k in ("value", "unit", "depth", "statistic")}
    if not clean:
        return None
    return {"source": sec["source"], "credit": sec["credit"], "resolution_m": 250, "properties": clean}


def _land_cover(sec) -> dict | None:
    # Class names come from the source's own metadata, recorded by the fetch; never assumed here.
    if not isinstance(sec, dict) or sec.get("classes_verified") is not True:
        return None
    if not (_text(sec.get("source")) and _text(sec.get("credit")) and sec.get("map_year") == 2021):
        return None
    shares = sec.get("shares")
    if not isinstance(shares, list) or not shares:
        return None
    clean = []
    for s in shares:
        if not (isinstance(s, dict) and _text(s.get("class_name"), 60) and _num(s.get("fraction"), 0, 1)):
            return None
        clean.append({"class_name": s["class_name"], "fraction": s["fraction"]})
    if not 0.99 <= sum(s["fraction"] for s in clean) <= 1.01:
        return None
    return {"source": sec["source"], "credit": sec["credit"], "map_year": 2021, "shares": clean}


def _weather(sec) -> dict | None:
    # Parameter names and units come from the source's own response, recorded by the fetch.
    if not isinstance(sec, dict) or sec.get("parameters_verified") is not True:
        return None
    start, end = _date(sec.get("period_start")), _date(sec.get("period_end"))
    if not (start and end and start <= end and _text(sec.get("source")) and _text(sec.get("credit"))):
        return None
    values = sec.get("values")
    if not isinstance(values, list) or not values:
        return None
    clean = []
    for v in values:
        if not (isinstance(v, dict) and _text(v.get("parameter"), 40) and _text(v.get("unit"), 20)
                and _text(v.get("statistic"), 40) and _num(v.get("value"))):
            return None
        clean.append({k: v[k] for k in ("parameter", "unit", "statistic", "value")})
    return {"source": sec["source"], "credit": sec["credit"], "period_start": sec["period_start"],
            "period_end": sec["period_end"], "values": clean}


def validate(raw) -> dict:
    """Validate a parsed snapshot. Raises SnapshotError if the snapshot itself is unusable;
    otherwise returns it with only the sections that passed."""
    if not isinstance(raw, dict) or raw.get("schema_version") != SCHEMA_VERSION:
        raise SnapshotError("SNAPSHOT_SCHEMA")
    if raw.get("provenance") != "real":
        raise SnapshotError("SNAPSHOT_PROVENANCE")
    area = raw.get("area")
    if not isinstance(area, dict) or area.get("geonames_id") != APPROVED_GEONAMES_ID:
        raise SnapshotError("SNAPSHOT_AREA")
    if not (_num(area.get("lat"), -90, 90) and _num(area.get("lon"), -180, 180)
            and area.get("square_km") == 1.5 and _text(area.get("name"), 80)):
        raise SnapshotError("SNAPSHOT_AREA")
    if _date(raw.get("fetched_on")) is None:
        raise SnapshotError("SNAPSHOT_SCHEMA")
    sections = raw.get("sections") if isinstance(raw.get("sections"), dict) else {}
    ndvi = _ndvi(sections.get("ndvi"))
    checked = {
        "ndvi": ndvi,
        "ndvi_previous": _ndvi(sections.get("ndvi_previous")),
        "satellite_image": _satellite_image(sections.get("satellite_image"), ndvi),
        "soil": _soil(sections.get("soil")),
        "land_cover": _land_cover(sections.get("land_cover")),
        "weather": _weather(sections.get("weather")),
    }
    if checked["ndvi"] and checked["ndvi_previous"] and \
            checked["ndvi_previous"]["observed_at"] >= checked["ndvi"]["observed_at"]:
        checked["ndvi_previous"] = None  # the earlier image must actually be earlier
    return {
        "provenance": "real",
        "fetched_on": raw["fetched_on"],
        "area": {"geonames_id": APPROVED_GEONAMES_ID, "name": area["name"], "square_km": 1.5,
                 "lat": area["lat"], "lon": area["lon"]},
        "sections": {k: v for k, v in checked.items() if v is not None},
    }


def load(path: str | Path) -> dict:
    """Read and validate the snapshot file. Raises SnapshotError (no values in the message)."""
    p = Path(path)
    try:
        if p.stat().st_size > MAX_SNAPSHOT_BYTES:
            raise SnapshotError("SNAPSHOT_TOO_LARGE")
        raw = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise SnapshotError("SNAPSHOT_UNREADABLE") from None
    return validate(raw)
