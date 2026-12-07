"""Data registry: what AgriWise can and cannot report, with provenance and sources (PLAN.md 5e).

Every data type AgriWise is meant to support has exactly one entry per answer:
- status "available": values come only from the demo fixture (demo mode, labelled fictional)
  or from the validated operator snapshot (real mode). Nothing is computed beyond plain
  arithmetic on those values (the NDVI date difference).
- status "unavailable": a plain reason; no value is ever estimated or invented.

Mandi prices, district yield, crop type, irrigation/water, measured soil tests (including
phosphorus and potassium) and forecasts are always unavailable: no source is integrated and
verified, so they are never read even if a snapshot contains them.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

# Order is the order shown to the farmer.
DATA_TYPES = (
    "satellite_ndvi",
    "ndvi_dates_side_by_side",
    "land_cover",
    "soil_modelled",
    "weather_past",
    "market_prices",
    "district_yield",
    "crop_type",
    "irrigation_water",
    "soil_tests_npk",
    "weather_forecast",
    "crop_calendar",
)

ALWAYS_UNAVAILABLE = {
    "market_prices": "NO_VERIFIED_SOURCE",       # data.gov.in / Agmarknet access not verified
    "district_yield": "SOURCE_OUTDATED",         # data.gov.in district dataset ends 2012, states no units (checked 2026-11-30)
    "crop_type": "NO_OPEN_SOURCE",               # no open village-level crop map
    "irrigation_water": "NO_INTEGRATED_SOURCE",
    "soil_tests_npk": "NO_INTEGRATED_SOURCE",    # SoilGrids has no P or K; no measured soil tests
    "weather_forecast": "NO_INTEGRATED_SOURCE",  # answered live by Open-Meteo when configured (see grounded.answer)
    "crop_calendar": "NO_VERIFIED_SOURCE",       # no official HAU/Agri Haryana calendar could be verified (2026-11-30)
}

LABELS = {
    "satellite_ndvi": "One dated Sentinel-2 image over the approximate village area, not a field",
    "ndvi_dates_side_by_side": "Two dated values side by side; not a validated trend",
    "land_cover": "ESA WorldCover 2021 map; not current",
    "soil_modelled": "SoilGrids modelled estimate, 250 m; not a soil test; no phosphorus or potassium",
    "weather_past": "NASA POWER coarse regional past weather; not a forecast",
}


@dataclass(frozen=True)
class Entry:
    data_type: str
    status: str                      # "available" | "unavailable"
    provenance: str | None = None    # "demo" | "real" when available
    reason: str | None = None        # set when unavailable
    label: str | None = None
    source: str | None = None
    credit: str | None = None
    values: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


def _unavailable(data_type: str, reason: str) -> Entry:
    return Entry(data_type=data_type, status="unavailable", reason=reason)


def _demo_entries(observation: dict | None) -> dict[str, Entry]:
    """Demo mode: only the fictional fixture's NDVI-like sample value. Everything else unavailable."""
    out: dict[str, Entry] = {}
    if observation and observation.get("provenance") == "demo":
        out["satellite_ndvi"] = Entry(
            data_type="satellite_ndvi", status="available", provenance="demo",
            label="Fictional sample value, not from a satellite",
            source=observation.get("source"), credit=None,
            values={k: observation.get(k) for k in ("source_id", "observed_at", "ndvi_mean",
                                                     "cloud_fraction", "valid_pixel_fraction")},
        )
    return out


def _real_entries(snapshot: dict | None) -> dict[str, Entry]:
    out: dict[str, Entry] = {}
    if not snapshot or snapshot.get("provenance") != "real":
        return out
    s = snapshot.get("sections", {})
    ndvi, prev = s.get("ndvi"), s.get("ndvi_previous")
    if ndvi:
        out["satellite_ndvi"] = Entry(
            "satellite_ndvi", "available", "real", label=LABELS["satellite_ndvi"],
            source=ndvi["source"], credit=ndvi["credit"],
            values={**{k: ndvi[k] for k in ("scene_id", "observed_at", "ndvi_mean", "cloud_fraction",
                                             "valid_pixel_fraction", "pixel_count")},
                    **({"satellite_image": s["satellite_image"]} if s.get("satellite_image") else {})})
    if ndvi and prev:
        out["ndvi_dates_side_by_side"] = Entry(
            "ndvi_dates_side_by_side", "available", "real", label=LABELS["ndvi_dates_side_by_side"],
            source=ndvi["source"],
            credit=ndvi["credit"] if ndvi["credit"] == prev["credit"] else f'{prev["credit"]}; {ndvi["credit"]}',
            values={
                "earlier": {"observed_at": prev["observed_at"], "ndvi_mean": prev["ndvi_mean"], "scene_id": prev["scene_id"]},
                "later": {"observed_at": ndvi["observed_at"], "ndvi_mean": ndvi["ndvi_mean"], "scene_id": ndvi["scene_id"]},
                # Plain arithmetic only; never described as a trend or a cause.
                "difference": round(ndvi["ndvi_mean"] - prev["ndvi_mean"], 3),
            })
    if s.get("land_cover"):
        lc = s["land_cover"]
        out["land_cover"] = Entry("land_cover", "available", "real", label=LABELS["land_cover"],
                                  source=lc["source"], credit=lc["credit"],
                                  values={"map_year": lc["map_year"], "shares": lc["shares"]})
    if s.get("soil"):
        so = s["soil"]
        out["soil_modelled"] = Entry("soil_modelled", "available", "real", label=LABELS["soil_modelled"],
                                     source=so["source"], credit=so["credit"],
                                     values={"resolution_m": so["resolution_m"], "properties": so["properties"]})
    if s.get("weather"):
        w = s["weather"]
        out["weather_past"] = Entry("weather_past", "available", "real", label=LABELS["weather_past"],
                                    source=w["source"], credit=w["credit"],
                                    values={"period_start": w["period_start"], "period_end": w["period_end"],
                                            "values": w["values"]})
    return out


HELD: dict[str, str] = {}


def build(data_mode: str, *, demo_observation: dict | None = None, snapshot: dict | None = None,
          held: dict[str, str] | None = None) -> list[Entry]:
    """One entry per data type, in DATA_TYPES order. Demo and real sources are never mixed.
    Real mode exposes only validated saved snapshot sections; it never performs provider calls."""
    if data_mode == "demo":
        found = _demo_entries(demo_observation)
        held = held or {}
    elif data_mode == "real":
        found = _real_entries(snapshot)
        held = HELD if held is None else held
    else:
        raise ValueError("data_mode must be 'demo' or 'real'")
    entries = []
    for t in DATA_TYPES:
        if t in held:
            entries.append(_unavailable(t, held[t]))
        elif t in ALWAYS_UNAVAILABLE:
            entries.append(_unavailable(t, ALWAYS_UNAVAILABLE[t]))
        elif t in found:
            entries.append(found[t])
        else:
            entries.append(_unavailable(t, "NOT_IN_SNAPSHOT" if data_mode == "real" else "NOT_IN_DEMO"))
    return entries
