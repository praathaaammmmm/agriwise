"""Weather FORECAST for the approved Padhāna point from Open-Meteo (free, no key, no billing).

Model: ECMWF IFS 0.25° (models=ecmwf_ifs025), so the resolution is known: one grid cell of about
25 km (the response's own grid point is reported). Checked live 2026-11-30: the response states
units for every variable (°C, mm, %). Kept strictly separate from NASA POWER past weather.
Attribution: "Weather data by Open-Meteo.com" (CC BY 4.0); ECMWF IFS open data. Open-Meteo's free
API is for non-commercial use. The request is a FIXED operator point; nothing farmer-derived is sent.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

LAT, LON = 29.81634, 76.95709          # GeoNames 9978709 (operator-chosen demo area)
URL = "https://api.open-meteo.com/v1/forecast"
MODEL = "ecmwf_ifs025"
DAYS = 7
CACHE_SECONDS = 60 * 60
EXPECTED_UNITS = {"temperature_2m_max": "°C", "temperature_2m_min": "°C", "precipitation_sum": "mm",
                  "precipitation_probability_max": "%"}
SOURCE = "Open-Meteo forecast API, ECMWF IFS 0.25° model (about 25 km grid)"
CREDIT = "Weather data by Open-Meteo.com (CC BY 4.0); ECMWF IFS open data"
UA = "agriwise-client/1"


class ForecastError(Exception):
    pass


class OpenMeteoForecast:
    provider_id = "open_meteo_ecmwf"

    def __init__(self, opener=None, clock=time.time) -> None:
        self._open = opener or (lambda req: urllib.request.urlopen(req, timeout=20))
        self._clock = clock
        self._lock = threading.Lock()
        self._cache: tuple[float, dict] | None = None

    def _fetch(self) -> dict:
        q = urllib.parse.urlencode({"latitude": LAT, "longitude": LON, "daily": ",".join(EXPECTED_UNITS),
                                    "timezone": "Asia/Kolkata", "forecast_days": DAYS, "models": MODEL})
        try:
            with self._open(urllib.request.Request(f"{URL}?{q}", headers={"User-Agent": UA})) as r:
                b = json.loads(r.read(256 * 1024).decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            raise ForecastError("FORECAST_UNAVAILABLE") from None
        units, daily = b.get("daily_units") or {}, b.get("daily") or {}
        if any(units.get(k) != u for k, u in EXPECTED_UNITS.items()):
            raise ForecastError("FORECAST_UNITS_UNVERIFIED")
        times = daily.get("time") or []
        days = []
        for i, t in enumerate(times):
            vals = {k: (daily.get(k) or [None] * len(times))[i] for k in EXPECTED_UNITS}
            if any(not isinstance(v, (int, float)) or isinstance(v, bool) for v in vals.values()):
                continue  # a missing value is left out, never filled
            days.append({"date": t, **vals})
        if not days:
            raise ForecastError("FORECAST_EMPTY")
        return {"days": days, "units": dict(EXPECTED_UNITS), "grid_point": {"lat": b.get("latitude"), "lon": b.get("longitude")},
                "issued_fetch_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "source": SOURCE, "credit": CREDIT,
                "model": MODEL}

    def latest(self) -> dict:
        with self._lock:
            now = self._clock()
            if self._cache and now - self._cache[0] < CACHE_SECONDS:
                return self._cache[1]
            data = self._fetch()
            self._cache = (now, data)
            return data


# --- recent daily water inputs for a water-balance estimate (verified live 2026-11-30) -------------------
# daily et0_fao_evapotranspiration (mm, FAO-56 Penman-Monteith, "well watered grass") and precipitation_sum (mm),
# past_days up to 14 plus the forecast days. Past days are MODEL ANALYSIS for a ~25 km cell, not measurements.
WATER_UNITS = {"et0_fao_evapotranspiration": "mm", "precipitation_sum": "mm"}


def _water_fetch(opener, past_days: int, forecast_days: int) -> dict:
    q = urllib.parse.urlencode({"latitude": LAT, "longitude": LON, "daily": ",".join(WATER_UNITS), "timezone": "Asia/Kolkata",
                                "past_days": past_days, "forecast_days": forecast_days, "models": MODEL})
    try:
        with opener(urllib.request.Request(f"{URL}?{q}", headers={"User-Agent": UA})) as r:
            b = json.loads(r.read(256 * 1024).decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        raise ForecastError("FORECAST_UNAVAILABLE") from None
    units, daily = b.get("daily_units") or {}, b.get("daily") or {}
    if any(units.get(k) != u for k, u in WATER_UNITS.items()):
        raise ForecastError("FORECAST_UNITS_UNVERIFIED")
    days = []
    for i, t in enumerate(daily.get("time") or []):
        et0, rain = (daily.get("et0_fao_evapotranspiration") or [])[i:i + 1], (daily.get("precipitation_sum") or [])[i:i + 1]
        if et0 and rain and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (et0[0], rain[0])):
            days.append({"date": t, "et0_mm": et0[0], "rain_mm": rain[0]})
    return {"days": days, "source": "Open-Meteo, ECMWF IFS 0.25° (about 25 km); daily ET₀ (FAO-56 Penman-Monteith) and precipitation",
            "credit": CREDIT, "note": "Past days are model estimates for a ~25 km grid cell, not measurements at your field."}


def water_inputs(self, past_days: int = 14, forecast_days: int = 7) -> dict:
    key = ("water", past_days, forecast_days)
    with self._lock:
        cache = getattr(self, "_wcache", {})
        hit = cache.get(key)
        if hit and self._clock() - hit[0] < CACHE_SECONDS:
            return hit[1]
        data = _water_fetch(self._open, past_days, forecast_days)
        cache[key] = (self._clock(), data)
        self._wcache = cache
        return data


OpenMeteoForecast.water_inputs = water_inputs
