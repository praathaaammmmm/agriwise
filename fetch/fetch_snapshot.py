"""Operator-only area snapshot fetch for Padhāna (GeoNames 9978709). PLAN.md sections 5d/5e.

Run once by the operator, with network on, before the demo. It reads only small windows of
the approved sources over the 1.5 km demo square, keeps everything in memory, and writes one
validated JSON snapshot. No imagery is saved. No farmer data is involved. Coordinates are
never printed; only counts, dates and byte totals are reported.

Approved sources (operator-only): Google Earth Engine `COPERNICUS/S2_SR_HARMONIZED`, AWS
`esa-worldcover` (WorldCover 2021 v200), ISRIC SoilGrids WCS, NASA POWER daily API.

Unverified details are verified from the source responses at run time; if a check fails, that
section is written as unverified (and the AgriWise loader then treats it as unavailable):
- WorldCover: the tile key is confirmed by an S3 listing; class names must come from the
  raster's own metadata. No class codes are assumed.
- NASA POWER: parameter names and units must be stated in the API response's metadata.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone

GEONAMES_ID = 9978709
NAME = "Padhāna"
LAT, LON = 29.81634, 76.95709          # GeoNames 9978709, verified 2026-11-29
SQUARE_KM = 1.5
WINDOW_DAYS = 60                         # approved image-selection rules
MAX_SCENE_CLOUD = 30
MIN_VALID = 0.80
MIN_GAP_DAYS = 20                        # the earlier side-by-side image must be clearly earlier
WEATHER_DAYS = 30
TIMEOUT = 60
UA = "agriwise-operator-fetch/1"         # generic client name; no personal details

EE_COLLECTION = "COPERNICUS/S2_SR_HARMONIZED"
WORLDCOVER_BUCKET = "https://esa-worldcover.s3.eu-central-1.amazonaws.com"
SOILGRIDS_WCS = "https://maps.isric.org/mapserv?map=/map/{prop}.map"
POWER = "https://power.larc.nasa.gov/api/temporal/daily/point"

# Sentinel-2 L2A scene classification values treated as not clear (no data, saturated/defective,
# cloud shadow, cloud medium/high probability, thin cirrus). Per the ESA L2A SCL definition.
SCL_NOT_CLEAR = (0, 1, 3, 8, 9, 10)
SCL_CLOUD = (3, 8, 9, 10)

SOIL_PROPS = ("phh2o", "soc", "nitrogen", "clay", "sand", "silt", "cec")
SOIL_DEPTH, SOIL_STAT = "0-5cm", "Q0.5"  # the coverage-ID form shown in the ISRIC WCS docs
SOIL_FACTORS = {"phh2o": 10, "soc": 10, "nitrogen": 100, "clay": 10, "sand": 10, "silt": 10, "cec": 10}
SOIL_UNITS = {"phh2o": "pH", "soc": "g/kg", "nitrogen": "g/kg", "clay": "%", "sand": "%", "silt": "%",
              "cec": "cmol(c)/kg"}
IGH = "+proj=igh +lat_0=0 +lon_0=0 +datum=WGS84 +units=m +no_defs"  # SoilGrids native Homolosine

POWER_PARAMS = ("PRECTOTCORR", "T2M_MAX", "T2M_MIN")
POWER_EXPECTED_UNITS = {"PRECTOTCORR": ("mm/day",), "T2M_MAX": ("C", "°C"), "T2M_MIN": ("C", "°C")}

CREDITS = {
    "soil": "ISRIC SoilGrids 2.0, CC BY 4.0; Poggio et al. 2021, SOIL 7, 217-240, doi:10.5194/soil-7-217-2021",
    "land_cover": ("© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) "
                   "processed by ESA WorldCover consortium; CC BY 4.0"),
    "weather": ("The data was obtained from the National Aeronautics and Space Administration (NASA) Langley "
                "Research Center's Prediction Of Worldwide Energy Resources (POWER) project funded through "
                "the NASA Earth Science Division."),
}


# ---------------------------------------------------------------- pure helpers (tested offline)

def square_bounds(lat: float = LAT, lon: float = LON, km: float = SQUARE_KM) -> tuple[float, float, float, float]:
    """(west, south, east, north) of an approximate km x km square centred on the point."""
    half = km / 2
    dlat = half / 111.32
    dlon = half / (111.32 * math.cos(math.radians(lat)))
    return (lon - dlon, lat - dlat, lon + dlon, lat + dlat)


def ndvi_stats(red, nir, scl, red_scale=0.0001, red_offset=0, nir_scale=0.0001, nir_offset=0) -> dict:
    """NDVI mean over clear pixels, plus cloud and valid fractions, from same-shape arrays."""
    import numpy as np

    red_r = red.astype("float64") * red_scale + red_offset
    nir_r = nir.astype("float64") * nir_scale + nir_offset
    total = scl.size
    clear = ~np.isin(scl, SCL_NOT_CLEAR)
    denom = nir_r + red_r
    usable = clear & np.isfinite(denom) & (denom > 0)
    cloud = np.isin(scl, SCL_CLOUD)
    stats = {"pixel_count": int(total), "valid_pixel_fraction": round(float(usable.sum()) / total, 4),
             "cloud_fraction": round(float(cloud.sum()) / total, 4), "ndvi_mean": None}
    if usable.any():
        ndvi = (nir_r[usable] - red_r[usable]) / denom[usable]
        stats["ndvi_mean"] = round(float(np.clip(ndvi, -1, 1).mean()), 4)
    return stats


def pick_images(candidates: list[dict]) -> tuple[dict | None, dict | None]:
    """candidates: dicts with observed_at (ISO date) and valid_pixel_fraction, any order.
    Returns (newest with >= MIN_VALID valid, an earlier qualifying one >= MIN_GAP_DAYS before it)."""
    ok = sorted((c for c in candidates if c.get("ndvi_mean") is not None and c["valid_pixel_fraction"] >= MIN_VALID),
                key=lambda c: c["observed_at"], reverse=True)
    if not ok:
        return None, None
    newest = ok[0]
    cutoff = date.fromisoformat(newest["observed_at"]) - timedelta(days=MIN_GAP_DAYS)
    earlier = next((c for c in ok[1:] if date.fromisoformat(c["observed_at"]) <= cutoff), None)
    return newest, earlier


def worldcover_tile_key(lat: float = LAT, lon: float = LON) -> str:
    """Candidate key for the 3x3-degree 2021 v200 map tile. Only a guess until confirmed by S3 listing."""
    la = math.floor(lat / 3) * 3
    lo = math.floor(lon / 3) * 3
    ns = f"N{la:02d}" if la >= 0 else f"S{-la:02d}"
    ew = f"E{lo:03d}" if lo >= 0 else f"W{-lo:03d}"
    return f"v200/2021/map/ESA_WorldCover_10m_2021_v200_{ns}{ew}_Map.tif"


def s3_list_has_key(xml_text: str, key: str) -> bool:
    root = ET.fromstring(xml_text)
    return any(el.text == key for el in root.iter() if el.tag.endswith("Key"))


def class_names_from_metadata(tags: dict) -> dict[int, str] | None:
    """Class names only if the raster's own metadata states them. Recognised forms: a tag whose
    value is JSON {code: name}, or tags like CLASS_<code>=<name>. Otherwise None (unverified)."""
    found: dict[int, str] = {}
    for k, v in tags.items():
        if not isinstance(v, str):
            continue
        ku = k.upper()
        if ku.startswith("CLASS_") and ku[6:].isdigit() and v.strip():
            found[int(ku[6:])] = v.strip()
        elif "CLASS" in ku or "LEGEND" in ku:
            try:
                obj = json.loads(v)
            except ValueError:
                continue
            if isinstance(obj, dict):
                for code, name in obj.items():
                    if str(code).isdigit() and isinstance(name, str) and name.strip():
                        found[int(code)] = name.strip()
    return found or None


def land_cover_shares(values, names: dict[int, str]) -> list[dict] | None:
    import numpy as np

    vals = values[values != 0] if values.size else values
    if vals.size == 0:
        return None
    codes, counts = np.unique(vals, return_counts=True)
    if any(int(c) not in names for c in codes):
        return None  # a code without a source-stated name: don't guess
    total = counts.sum()
    return [{"class_name": names[int(c)], "fraction": round(float(n) / total, 4)} for c, n in zip(codes, counts)]


def power_summary(body: dict) -> dict:
    """Summarise a NASA POWER daily point JSON response. parameters_verified is True only if the
    response itself states each parameter with the expected unit."""
    meta = (body.get("parameters") or {}) if isinstance(body, dict) else {}
    series = ((body.get("properties") or {}).get("parameter") or {}) if isinstance(body, dict) else {}
    fill = (body.get("header") or {}).get("fill_value", -999) if isinstance(body, dict) else -999
    verified = all(p in meta and str(meta[p].get("units", "")).strip() in POWER_EXPECTED_UNITS[p] and p in series
                   for p in POWER_PARAMS)
    out = {"parameters_verified": False}
    if not verified:
        return out
    days = sorted(set.intersection(*(set(series[p]) for p in POWER_PARAMS)))
    good = [d for d in days if all(isinstance(series[p][d], (int, float)) and series[p][d] != fill
                                   and math.isfinite(series[p][d]) for p in POWER_PARAMS)]
    good = good[-WEATHER_DAYS:]
    if len(good) < 7:
        return out
    to_iso = lambda d: f"{d[:4]}-{d[4:6]}-{d[6:]}"
    n = len(good)
    rain = sum(series["PRECTOTCORR"][d] for d in good)
    tmax = sum(series["T2M_MAX"][d] for d in good) / n
    tmin = sum(series["T2M_MIN"][d] for d in good) / n
    name = lambda p: str(meta[p].get("longname") or p)
    return {
        "parameters_verified": True,
        "period_start": to_iso(good[0]), "period_end": to_iso(good[-1]),
        "values": [
            {"parameter": name("PRECTOTCORR"), "unit": "mm", "statistic": f"total over {n} days", "value": round(rain, 1)},
            {"parameter": name("T2M_MAX"), "unit": "°C", "statistic": f"mean of {n} daily values", "value": round(tmax, 1)},
            {"parameter": name("T2M_MIN"), "unit": "°C", "statistic": f"mean of {n} daily values", "value": round(tmin, 1)},
        ],
    }


# ---------------------------------------------------------------- network (operator run only)

def _http(url: str, data: bytes | None = None, headers: dict | None = None) -> bytes:
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read()


def _read_window(href: str, bounds, out_shape=None):
    import rasterio
    from rasterio.warp import transform_bounds
    from rasterio.windows import from_bounds

    with rasterio.open(href) as ds:
        b = transform_bounds("EPSG:4326", ds.crs, *bounds, densify_pts=21)
        win = from_bounds(*b, transform=ds.transform).round_offsets().round_lengths()
        kw = {"window": win, "boundless": True, "fill_value": 0}
        if out_shape is not None:
            from rasterio.enums import Resampling
            kw.update(out_shape=out_shape, resampling=Resampling.nearest)
        return ds.read(1, **kw), ds.tags(), (ds.tags(1) if ds.count else {})


def _ee_candidate(properties: dict) -> dict | None:
    """Validate the small server-side Earth Engine result before it reaches a snapshot."""
    if not isinstance(properties, dict):
        return None
    try:
        scene_id, observed = properties["scene_id"], properties["observed_at"]
        if not isinstance(scene_id, str) or not scene_id or not isinstance(observed, str):
            return None
        date.fromisoformat(observed)
        st = {k: properties[k] for k in ("ndvi_mean", "cloud_fraction", "valid_pixel_fraction", "pixel_count")}
        if (not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in st.values())
                or not -1 <= st["ndvi_mean"] <= 1 or not 0 <= st["cloud_fraction"] <= 1
                or not 0 <= st["valid_pixel_fraction"] <= 1 or st["pixel_count"] < 1):
            return None
    except (KeyError, TypeError, ValueError):
        return None
    return {"scene_id": scene_id, "observed_at": observed, **{k: round(float(v), 4) if k != "pixel_count" else int(v)
            for k, v in st.items()}, "source": "Google Earth Engine: Sentinel-2 MSI Level-2A Harmonized surface reflectance (COPERNICUS/S2_SR_HARMONIZED)",
            "credit": f"Contains modified Copernicus Sentinel data {observed[:4]}"}


# --- Earth Engine project and readiness (no credentials in code, Git, logs or output) ---------------
# The authorised Cloud project ID comes only from the operator's environment. Credentials come from the
# operator's own Earth Engine sign-in or a service-account key file outside the repository
# (GOOGLE_APPLICATION_CREDENTIALS). Neither value is ever printed; only yes/no facts are reported.
EE_PROJECT_ENV = "AGRIWISE_EE_PROJECT"


class EEConfigError(RuntimeError):
    """Earth Engine is not configured. The message names the missing setting, never a value."""


def ee_project() -> str:
    import os
    project = (os.environ.get(EE_PROJECT_ENV) or "").strip()
    if not project:
        raise EEConfigError(f"{EE_PROJECT_ENV} is not set: an authorised, Earth Engine-registered Cloud project is required")
    return project


def init_ee(ee_module) -> None:
    """Initialise Earth Engine against the operator's registered project only. A service-account
    key named by GOOGLE_APPLICATION_CREDENTIALS (mounted read-only; never printed) is used when
    set, because the Earth Engine client does not pick it up on its own."""
    import os
    key = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if key and Path(key).is_file():
        creds = ee_module.ServiceAccountCredentials(None, key_file=key)
        ee_module.Initialize(credentials=creds, project=ee_project())
    else:
        ee_module.Initialize(project=ee_project())


def preflight() -> dict:
    """Offline readiness check. Never contacts Google and never prints a project ID, key or path."""
    import importlib.util
    import os
    creds = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS") or ""
    user_creds = Path(os.path.expanduser("~/.config/earthengine/credentials"))
    return {
        "earthengine_api_installed": importlib.util.find_spec("ee") is not None,
        "project_configured": bool((os.environ.get(EE_PROJECT_ENV) or "").strip()),
        "service_account_key_file_present": bool(creds) and Path(creds).is_file(),
        "user_credentials_present": user_creds.is_file(),
        "contacted_google": False,
        "still_to_confirm_by_operator": [
            "Cloud project registered for Earth Engine (noncommercial eligibility or a commercial plan)",
            "Earth Engine API enabled on that project and the operator account authorised on it",
            "applicable quota tier and any Cloud billing/cost",
            "Copernicus Sentinel data terms for COPERNICUS/S2_SR_HARMONIZED",
        ],
    }


def fetch_ndvi(bounds, today: date, ee_module=None) -> tuple[dict | None, dict | None, dict]:
    """One operator-run EE request path; this is never imported or called by the API.

    Statistics are calculated in EE over the approved approximate village square. SCL masks
    no-data, defective pixels, cloud shadows, medium/high cloud and cirrus. Fractions are over
    all SCL pixels in the square, and no image pixels or coordinates are persisted in output.
    """
    if ee_module is None:
        try:
            import ee as ee_module
        except ImportError as exc:
            raise RuntimeError("Google Earth Engine client is not installed") from exc
    # Authentication is the operator's own step; the project must be explicitly configured.
    init_ee(ee_module)
    west, south, east, north = bounds
    area = ee_module.Geometry.Rectangle([west, south, east, north], proj="EPSG:4326", geodesic=False)
    start = (today - timedelta(days=WINDOW_DAYS)).isoformat()
    collection = (ee_module.ImageCollection(EE_COLLECTION).filterBounds(area).filterDate(start, today.isoformat())
                  .filter(ee_module.Filter.lte("CLOUDY_PIXEL_PERCENTAGE", MAX_SCENE_CLOUD))
                  .sort("system:time_start", False).limit(50))
    # Sentinel-2 granules are 100 km tiles; the approved square can straddle a tile edge, so one
    # granule may cover only part of it (found 2026-11-30: T43RFN covers 47.6% of the square).
    # All granules from the same UTC date are therefore mosaicked, and every fraction uses the
    # FULL square's expected pixel count (a constant image counted on the same 20 m grid) as its
    # denominator, so missing footprint counts as not valid instead of silently shrinking the area.
    count = int(collection.size().getInfo())
    meta = collection.toList(count).map(
        lambda im: ee_module.Dictionary({"id": ee_module.Image(im).get("system:id"),
                                         "t": ee_module.Image(im).get("system:time_start")})).getInfo() if count else []
    by_date: dict[str, list[str]] = {}
    for m in meta or []:
        if isinstance(m, dict) and m.get("id") and m.get("t") is not None:
            day = datetime.fromtimestamp(m["t"] / 1000, timezone.utc).date().isoformat()
            by_date.setdefault(day, []).append(m["id"])
    candidates = []
    for observed, ids in sorted(by_date.items(), reverse=True):
        first = ee_module.Image(ids[0])
        grid20 = first.select("SCL").projection()           # native UTM 20 m grid of the scene
        grid10 = first.select("B4").projection()            # native UTM 10 m grid
        mosaic = ee_module.ImageCollection([ee_module.Image(i) for i in ids]).mosaic()
        scl = mosaic.select("SCL")
        clear = scl.neq(0).And(scl.neq(1)).And(scl.neq(3)).And(scl.neq(8)).And(scl.neq(9)).And(scl.neq(10))
        cloud = scl.eq(3).Or(scl.eq(8)).Or(scl.eq(9)).Or(scl.eq(10))
        count20 = lambda img, band: img.reduceRegion(ee_module.Reducer.count(), area, crs=grid20, maxPixels=1_000_000).get(band)
        expected = count20(ee_module.Image.constant(1).rename("c"), "c")   # full square, same grid
        covered = count20(scl, "SCL")
        valid = count20(scl.updateMask(clear), "SCL")
        cloudy = count20(scl.updateMask(cloud), "SCL")
        ndvi = mosaic.normalizedDifference(["B8", "B4"]).updateMask(clear).reduceRegion(
            ee_module.Reducer.mean(), area, crs=grid10, maxPixels=1_000_000).get("nd")
        values = ee_module.Dictionary({"expected": expected, "covered": covered, "valid": valid, "cloud": cloudy,
                                       "ndvi": ndvi}).getInfo()
        if not values or not values.get("expected") or values.get("ndvi") is None:
            continue
        candidate = _ee_candidate({"scene_id": "+".join(i.split("/")[-1] for i in ids), "observed_at": observed,
                                   "ndvi_mean": values["ndvi"], "cloud_fraction": values.get("cloud", 0) / values["expected"],
                                   "valid_pixel_fraction": values.get("valid", 0) / values["expected"],
                                   "pixel_count": values["expected"]})
        if candidate:
            # Private operator-only handles and the footprint share; never persisted in the snapshot.
            candidate["_ee_image_ids"] = ids
            candidate["_footprint_fraction"] = round(values.get("covered", 0) / values["expected"], 4)
            candidates.append(candidate)
    newest, earlier = pick_images(candidates)
    return newest, earlier, {"scenes_found": count, "dates_read": len(candidates), "provider": "google_earth_engine",
                             "footprint_fraction": {c["observed_at"]: c["_footprint_fraction"] for c in candidates}}


def export_true_color(image_id, bounds, out_path: str | Path, ee_module=None) -> bool:
    """Export one modest, cloud/shadow-masked B4/B3/B2 PNG for a validated EE image.

    Called only by the one-off operator fetch after that exact image passes NDVI validation.
    The file is static and stored beside the snapshot; neither the API nor browser requests EE.
    """
    if ee_module is None:
        try:
            import ee as ee_module
        except ImportError as exc:
            raise RuntimeError("Google Earth Engine client is not installed") from exc
    init_ee(ee_module)
    west, south, east, north = bounds
    area = ee_module.Geometry.Rectangle([west, south, east, north], proj="EPSG:4326", geodesic=False)
    ids = image_id if isinstance(image_id, (list, tuple)) else [image_id]
    image = ee_module.ImageCollection([ee_module.Image(i) for i in ids]).mosaic() if len(ids) > 1 else ee_module.Image(ids[0])
    scl = image.select("SCL")
    clear = scl.neq(0).And(scl.neq(1)).And(scl.neq(3)).And(scl.neq(8)).And(scl.neq(9)).And(scl.neq(10))
    rgb = image.select(["B4", "B3", "B2"]).updateMask(clear).clip(area).visualize(min=0, max=3000, gamma=1.1)
    url = rgb.getThumbURL({"region": area, "dimensions": 768, "format": "png"})
    raw = _http(url)
    # Reject non-PNG/error bodies and excessive output; no imagery is stored on failure.
    if not raw.startswith(b"\x89PNG\r\n\x1a\n") or len(raw) > 2 * 1024 * 1024:
        return False
    Path(out_path).write_bytes(raw)
    return True


def fetch_land_cover_ee(bounds, ee_module=None) -> tuple[dict | None, dict]:
    """ESA WorldCover v200 (2021) via Earth Engine. Class names and values are read from the image's own
    metadata (Map_class_names / Map_class_values); the map year from its index/time. Nothing is assumed."""
    if ee_module is None:
        import ee as ee_module
    init_ee(ee_module)
    west, south, east, north = bounds
    area = ee_module.Geometry.Rectangle([west, south, east, north], proj="EPSG:4326", geodesic=False)
    img = ee_module.ImageCollection("ESA/WorldCover/v200").first()
    props = img.toDictionary(["Map_class_names", "Map_class_values", "system:index"]).getInfo() or {}
    names, values = props.get("Map_class_names"), props.get("Map_class_values")
    report = {"provider": "google_earth_engine", "dataset": "ESA/WorldCover/v200", "year_in_metadata": props.get("system:index")}
    if not (isinstance(names, list) and isinstance(values, list) and len(names) == len(values) and props.get("system:index") == "2021"):
        report["classes_verified"] = False
        return None, report
    band = img.select("Map")
    hist = band.reduceRegion(ee_module.Reducer.frequencyHistogram(), area, crs=band.projection().atScale(10),
                             maxPixels=10_000_000).get("Map").getInfo() or {}
    lookup = {int(v): str(nm) for v, nm in zip(values, names)}
    total = sum(float(c) for c in hist.values())
    if total <= 0 or any(int(k) not in lookup for k in hist):
        report["classes_verified"] = False
        return None, report
    shares = sorted(({"class_name": lookup[int(k)], "fraction": round(float(c) / total, 4)} for k, c in hist.items()),
                    key=lambda x: -x["fraction"])
    drift = round(1 - sum(x["fraction"] for x in shares), 4)
    shares[0]["fraction"] = round(shares[0]["fraction"] + drift, 4)   # rounding only; sums to 1
    report.update(classes_verified=True, pixels_10m=round(total))
    return {"source": "ESA WorldCover 10 m v200 (2021) via Google Earth Engine (ESA/WorldCover/v200)",
            "credit": CREDITS["land_cover"], "map_year": 2021, "classes_verified": True, "shares": shares}, report


def fetch_land_cover(bounds) -> tuple[dict, dict]:
    key = worldcover_tile_key()
    q = urllib.parse.urlencode({"list-type": "2", "prefix": key})
    listing = _http(f"{WORLDCOVER_BUCKET}/?{q}").decode("utf-8")
    report = {"tile_key_confirmed": s3_list_has_key(listing, key), "class_names_in_metadata": False}
    section = {"classes_verified": False, "source": "ESA WorldCover 2021 v200 (AWS esa-worldcover)",
               "credit": CREDITS["land_cover"], "map_year": 2021, "shares": []}
    if not report["tile_key_confirmed"]:
        return section, report
    values, tags, band_tags = _read_window(f"{WORLDCOVER_BUCKET}/{key}", bounds)
    names = class_names_from_metadata({**tags, **band_tags})
    report["class_names_in_metadata"] = names is not None
    if names:
        shares = land_cover_shares(values, names)
        if shares:
            section.update(classes_verified=True, shares=shares)
    return section, report


def fetch_soil(bounds) -> tuple[dict | None, dict]:
    import numpy as np
    import rasterio
    from rasterio.io import MemoryFile
    from rasterio.warp import transform_bounds

    x0, y0, x1, y1 = transform_bounds("EPSG:4326", rasterio.crs.CRS.from_proj4(IGH), *bounds, densify_pts=21)
    props, report = {}, {"properties_ok": 0, "properties_failed": 0}
    for p in SOIL_PROPS:
        q = [("SERVICE", "WCS"), ("VERSION", "2.0.1"), ("REQUEST", "GetCoverage"),
             ("COVERAGEID", f"{p}_{SOIL_DEPTH}_{SOIL_STAT}"), ("FORMAT", "image/tiff"),
             ("SUBSET", f"X({x0},{x1})"), ("SUBSET", f"Y({y0},{y1})"),
             ("SUBSETTINGCRS", "http://www.opengis.net/def/crs/EPSG/0/152160"),
             ("OUTPUTCRS", "http://www.opengis.net/def/crs/EPSG/0/152160")]
        try:
            raw = _http(SOILGRIDS_WCS.format(prop=p) + "&" + urllib.parse.urlencode(q))
            with MemoryFile(raw) as mf, mf.open() as ds:
                arr = ds.read(1).astype("float64")
                nod = ds.nodata
            vals = arr[(arr != nod) & (arr > 0)] if nod is not None else arr[arr > 0]
            if vals.size == 0:
                raise ValueError("no data")
            props[p] = {"value": round(float(np.mean(vals)) / SOIL_FACTORS[p], 2), "unit": SOIL_UNITS[p],
                        "depth": SOIL_DEPTH, "statistic": SOIL_STAT}
            report["properties_ok"] += 1
        except Exception:  # noqa: BLE001 - that property is simply left out
            report["properties_failed"] += 1
    if not props:
        return None, report
    return {"source": "ISRIC SoilGrids 2.0 (WCS), modelled, 250 m", "credit": CREDITS["soil"], "properties": props}, report


def fetch_weather(today: date) -> tuple[dict, dict]:
    q = urllib.parse.urlencode({"parameters": ",".join(POWER_PARAMS), "community": "AG",
                                "longitude": f"{LON:.4f}", "latitude": f"{LAT:.4f}",
                                "start": (today - timedelta(days=WEATHER_DAYS + 20)).strftime("%Y%m%d"),
                                "end": today.strftime("%Y%m%d"), "format": "JSON", "time-standard": "UTC"})
    s = power_summary(json.loads(_http(f"{POWER}?{q}")))
    section = {"source": "NASA POWER daily (MERRA-2/GEOS), coarse regional grid", "credit": CREDITS["weather"], **s}
    return section, {"parameters_verified": s["parameters_verified"]}


def _rx_tx() -> tuple[int, int]:
    try:
        rx = int(open("/sys/class/net/eth0/statistics/rx_bytes").read())
        tx = int(open("/sys/class/net/eth0/statistics/tx_bytes").read())
        return rx, tx
    except OSError:
        return -1, -1


def main(out_path: str) -> int:
    sys.path.insert(0, "/agriwise-api")
    from app.domain import area_snapshot  # the same validator the API uses

    rx0, tx0 = _rx_tx()
    today = datetime.now(timezone.utc).date()
    bounds = square_bounds()
    report, sections = {}, {}

    for name, fn in (("ndvi", lambda: fetch_ndvi(bounds, today)), ("land_cover", lambda: fetch_land_cover(bounds)),
                     ("soil", lambda: fetch_soil(bounds)), ("weather", lambda: fetch_weather(today))):
        try:
            res = fn()
        except Exception as exc:  # noqa: BLE001 - report the type only, never data
            report[name] = {"error": type(exc).__name__}
            continue
        if name == "ndvi":
            newest, earlier, report[name] = res
            if newest:
                sections["ndvi"] = {k: newest[k] for k in ("scene_id", "source", "observed_at", "ndvi_mean",
                                                            "cloud_fraction", "valid_pixel_fraction", "pixel_count", "credit")}
                # Optional static visual from the same accepted scene. A failed export does not
                # create a substitute graphic or invalidate the already validated metrics.
                try:
                    image_file = "satellite-padhana.png"
                    if export_true_color(newest["_ee_image_ids"], bounds, Path(out_path).with_name(image_file)):
                        sections["satellite_image"] = {"file": image_file, "scene_id": newest["scene_id"],
                                                       "observed_at": newest["observed_at"], "source": newest["source"],
                                                       "credit": newest["credit"], "bands": ["B4", "B3", "B2"],
                                                       "cloud_shadow_masked": True}
                    report[name]["image_exported"] = "satellite_image" in sections
                except Exception:  # noqa: BLE001 - image remains unavailable; no fallback art
                    report[name]["image_exported"] = False
            if earlier:
                sections["ndvi_previous"] = {k: earlier[k] for k in sections["ndvi"]}
            report[name].update(newest=bool(newest), earlier=bool(earlier))
        else:
            sec, report[name] = res
            if sec:
                sections[name] = sec

    raw = {"schema_version": 1, "provenance": "real", "fetched_on": today.isoformat(),
           "area": {"geonames_id": GEONAMES_ID, "name": NAME, "lat": LAT, "lon": LON, "square_km": SQUARE_KM,
                    "label": "Approximate 1.5 km square around the GeoNames point; not an official boundary",
                    "credit": "Village location: GeoNames (https://www.geonames.org/9978709/padhana.html), CC BY 4.0"},
           "sections": sections}
    checked = area_snapshot.validate(raw)
    report["validated_sections"] = sorted(checked["sections"])
    report["dropped_sections"] = sorted(set(sections) - set(checked["sections"]))
    # Save only sections that passed validation; unverified ones stay out (shown as unavailable).
    raw["sections"] = {k: sections[k] for k in checked["sections"]}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(raw, f, ensure_ascii=False, indent=2)
    rx1, tx1 = _rx_tx()
    report["bytes_received"] = rx1 - rx0 if rx0 >= 0 else None
    report["bytes_sent"] = tx1 - tx0 if tx0 >= 0 else None
    print(json.dumps(report, indent=2))  # counts, flags and byte totals only
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--preflight":
        print(json.dumps(preflight(), indent=2))  # yes/no facts only; no network
        raise SystemExit(0)
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "/out/snapshot.json"))
