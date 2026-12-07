"""Farmer profile, fields, field dashboard and satellite status.

All farmer data here is session memory only (deleted with the session) and needs current C1.
Nothing here calls an external service: real data comes only from the validated operator
snapshot already loaded at startup; demo data only from the fictional fixture.
"""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse

from app.domain import consent, farm
from app.explain import demo_answers
from app.routes.sessions import error, session_or_error

router = APIRouter()


def _session(request: Request, authorization: str | None, action: bool = True):
    resolved = session_or_error(request, authorization, farmer_action=action)
    if isinstance(resolved, JSONResponse):
        return resolved
    _, session = resolved
    if not consent.has_current(session, consent.C1):
        return error(403, "CONSENT_REQUIRED")
    farm.ensure_farmer(session)
    return session


def _mode(request: Request) -> str:
    return request.app.state.settings.data_mode


def _village(request: Request, village_id: str) -> dict | None:
    adapter = getattr(request.app.state, "village_adapter", None)
    return adapter.village(village_id) if adapter else None


@router.get("/profile")
def get_profile(request: Request, authorization: str | None = Header(default=None)):
    s = _session(request, authorization, action=False)
    if isinstance(s, JSONResponse):
        return s
    return s.profile or {"display_name": None, "language": s.language or "en", "reply_mode": "auto"}


@router.put("/profile")
def put_profile(body: dict, request: Request, authorization: str | None = Header(default=None)):
    s = _session(request, authorization)
    if isinstance(s, JSONResponse):
        return s
    try:
        s.profile = farm.validate_profile(body)
    except farm.FarmError as exc:
        return error(422, str(exc))
    s.language = s.profile["language"]
    return s.profile


@router.get("/fields")
def list_fields(request: Request, authorization: str | None = Header(default=None)):
    s = _session(request, authorization, action=False)
    if isinstance(s, JSONResponse):
        return s
    return {"fields": [farm.public_field(f, _village(request, f["village_id"]), _mode(request)) for f in s.fields.values()],
            "crops": list(farm.CROPS), "max_fields": farm.MAX_FIELDS}


@router.post("/fields", status_code=201)
def create_field(body: dict, request: Request, authorization: str | None = Header(default=None)):
    s = _session(request, authorization)
    if isinstance(s, JSONResponse):
        return s
    if len(s.fields) >= farm.MAX_FIELDS:
        return error(409, "TOO_MANY_FIELDS")
    village = _village(request, body.get("village_id") or "")
    if village is None:
        return error(404, "VILLAGE_NOT_FOUND")
    fid = secrets.token_hex(8)
    try:
        f = farm.new_field(fid, body, village)
    except farm.FarmError as exc:
        return error(422, str(exc))
    s.fields[fid] = f
    farm.log_event(s, "field", f, "Field added", f"{f['crop'].replace('_', ' ')}")
    if f.get("sowing_date"):
        farm.log_event(s, "sowing", f, "Sowing date recorded", f"{f['crop'].replace('_', ' ')} sown on {f['sowing_date']}")
        s.log[-1]["date"] = f["sowing_date"]
    return farm.public_field(f, village, _mode(request))


@router.patch("/fields/{field_id}")
def update_field(field_id: str, body: dict, request: Request, authorization: str | None = Header(default=None)):
    s = _session(request, authorization)
    if isinstance(s, JSONResponse):
        return s
    f = s.fields.get(field_id)
    if f is None:
        return error(404, "FIELD_NOT_FOUND")
    try:
        name = farm.clean_name(body["name"]) if "name" in body else f["name"]
        crop = body.get("crop", f["crop"])
        if crop not in farm.CROPS:
            raise farm.FarmError("CROP_INVALID")
        sown = farm.sowing_date(body["sowing_date"]) if "sowing_date" in body else f.get("sowing_date")
        water = body.get("water_source", f.get("water_source", "not_sure"))
        if water not in farm.FIELD_WATER:
            raise farm.FarmError("SOURCE_INVALID")
        boundary = f["boundary"]
        if "boundary" in body:
            if body["boundary"] is None:
                boundary = None
            elif body.get("boundary_confirmed") is not True:
                raise farm.FarmError("BOUNDARY_NOT_CONFIRMED")
            else:
                boundary = farm.validate_boundary(body["boundary"])
    except farm.FarmError as exc:
        return error(422, str(exc))
    before = dict(f)
    f.update(name=name, crop=crop, boundary=boundary, sowing_date=sown, water_source=water, updated_at=farm._now())
    changes = farm.describe_changes(before, f)
    if changes:
        farm.log_event(s, "field_edit", f, "Field details updated", changes)
    if before.get("sowing_date") != sown:
        title = "Sowing date recorded" if sown else "Sowing date removed"
        text = f"{crop.replace('_', ' ')} sown on {sown}" if sown else f"Previous sowing date: {before.get('sowing_date')}"
        farm.log_event(s, "sowing", f, title, text)
        if sown:
            s.log[-1]["date"] = sown
    if before.get("boundary") != f.get("boundary"):
        farm.log_event(s, "boundary", f, "Boundary saved" if f.get("boundary") else "Boundary removed",
                       f"Outline drawn by you, about {f['boundary']['area_ha']} ha" if f.get("boundary")
                       else "Field placed in the approximate village area again")
    return farm.public_field(f, _village(request, f["village_id"]), _mode(request))


@router.delete("/fields/{field_id}", status_code=204)
def delete_field(field_id: str, request: Request, authorization: str | None = Header(default=None)):
    s = _session(request, authorization)
    if isinstance(s, JSONResponse):
        return s
    gone = s.fields.pop(field_id, None)
    if gone is None:
        return error(404, "FIELD_NOT_FOUND")
    farm.log_event(s, "field_removed", None, "Field removed", f"{gone['name']} and its readings were deleted")
    return None


@router.get("/fields/{field_id}/boundary")
def field_boundary(field_id: str, request: Request, authorization: str | None = Header(default=None)):
    """The owner's own outline only (for drawing it on their screen)."""
    s = _session(request, authorization, action=False)
    if isinstance(s, JSONResponse):
        return s
    f = s.fields.get(field_id)
    if f is None:
        return error(404, "FIELD_NOT_FOUND")
    return {"boundary": f["boundary"]}


@router.get("/fields/{field_id}/dashboard")
def field_dashboard(field_id: str, request: Request, authorization: str | None = Header(default=None)):
    s = _session(request, authorization, action=False)
    if isinstance(s, JSONResponse):
        return s
    f = s.fields.get(field_id)
    if f is None:
        return error(404, "FIELD_NOT_FOUND")
    village = _village(request, f["village_id"])
    if village is None:
        return error(404, "VILLAGE_NOT_FOUND")
    if _mode(request) == "demo":
        return farm.demo_dashboard(f, village, demo_answers.dataset())
    adapter = request.app.state.snapshot_adapter
    return farm.real_dashboard(f, village, adapter.snapshot, adapter.satellite_image_path() is not None,
                               market_live=getattr(request.app.state, "market_client", None) is not None,
                               forecast_live=getattr(request.app.state, "forecast_client", None) is not None)


@router.get("/satellite/status")
def satellite_status(request: Request):
    """Readiness only: no session, no credentials (the API never holds Earth Engine credentials)."""
    adapter = getattr(request.app.state, "snapshot_adapter", None)
    return farm.satellite_status(_mode(request), adapter.snapshot if adapter else None,
                                 bool(adapter and adapter.satellite_image_path()))


@router.get("/area/summary")
def area_summary(request: Request):
    """Operator area data for the landing page and charts (no session: contains no farmer data)."""
    adapter = getattr(request.app.state, "snapshot_adapter", None)
    return farm.area_summary(_mode(request), adapter.snapshot if adapter else None,
                             bool(adapter and adapter.satellite_image_path()))


@router.get("/market/prices")
def market_prices(request: Request):
    """Latest published Agmarknet rows for the fixed operator area (real mode only; no farmer data)."""
    from app.providers.market import datagov as mk
    if _mode(request) != "real":
        return {"status": "demo", "text": "Demo mode does not show live mandi prices."}
    client = getattr(request.app.state, "market_client", None)
    if client is None:
        return {"status": "unavailable", "reason": "MARKET_KEY_MISSING",
                "text": "Live mandi prices need a data.gov.in API key on the server."}
    try:
        data = client.latest()
    except mk.MarketError:
        return {"status": "unavailable", "reason": "MARKET_UNAVAILABLE",
                "text": "Mandi prices could not be fetched from Agmarknet (data.gov.in) right now."}
    return {"status": "ok", "rows": data["rows"][:40], "source": mk.SOURCE, "credit": mk.CREDIT, "unit": mk.UNIT_NOTE,
            "source_updated": data.get("source_updated"), "fetched_at": data.get("fetched_at"),
            "today_ist": data.get("today_ist"), "max_age_days": mk.MAX_AGE_DAYS, "districts": list(mk.DISTRICTS)}


def _field(request, authorization, field_id, action=True):
    s = _session(request, authorization, action=action)
    if isinstance(s, JSONResponse):
        return s, None
    f = s.fields.get(field_id)
    return s, f


def _add_rows(request, authorization, field_id, body, key, maker, limit):
    s, f = _field(request, authorization, field_id)
    if isinstance(s, JSONResponse):
        return s
    if f is None:
        return error(404, "FIELD_NOT_FOUND")
    rows = body.get("rows") if isinstance(body.get("rows"), list) else [body]
    store = f.setdefault(key, [])
    if len(store) + len(rows) > limit or not rows:
        return error(409, "TOO_MANY_ROWS")
    try:
        new = [maker(r if isinstance(r, dict) else {}, secrets.token_hex(6)) for r in rows]
    except farm.FarmError as exc:
        return error(422, str(exc))
    store.extend(new)  # all-or-nothing: nothing is stored if any row fails validation
    return JSONResponse(status_code=201, content={"added": len(new), **farm.field_measurements(f)})


def _delete_row(request, authorization, field_id, key, rid):
    s, f = _field(request, authorization, field_id)
    if isinstance(s, JSONResponse):
        return s
    if f is None:
        return error(404, "FIELD_NOT_FOUND")
    before = len(f.get(key, []))
    gone = next((r for r in f.get(key, []) if r["id"] == rid), None)
    f[key] = [r for r in f.get(key, []) if r["id"] != rid]
    if gone is None:
        return error(404, "ROW_NOT_FOUND")
    farm.log_event(s, f"{key}_removed", f, "Irrigation entry removed" if key == "irrigation" else "Soil test removed",
                   gone.get("date") or gone.get("sample_date") or "")
    return None


@router.get("/fields/{field_id}/measurements")
def get_measurements(field_id: str, request: Request, authorization: str | None = Header(default=None)):
    s, f = _field(request, authorization, field_id, action=False)
    if isinstance(s, JSONResponse):
        return s
    return farm.field_measurements(f) if f else error(404, "FIELD_NOT_FOUND")


@router.post("/fields/{field_id}/irrigation", status_code=201)
def add_irrigation(field_id: str, body: dict, request: Request, authorization: str | None = Header(default=None)):
    return _add_rows(request, authorization, field_id, body, "irrigation", farm.irrigation_reading, farm.MAX_IRRIGATION)


@router.post("/fields/{field_id}/soil-tests", status_code=201)
def add_soil_tests(field_id: str, body: dict, request: Request, authorization: str | None = Header(default=None)):
    return _add_rows(request, authorization, field_id, body, "soil_tests", farm.soil_test, farm.MAX_SOIL_TESTS)


@router.delete("/fields/{field_id}/irrigation/{rid}", status_code=204)
def del_irrigation(field_id: str, rid: str, request: Request, authorization: str | None = Header(default=None)):
    return _delete_row(request, authorization, field_id, "irrigation", rid)


@router.delete("/fields/{field_id}/soil-tests/{rid}", status_code=204)
def del_soil_test(field_id: str, rid: str, request: Request, authorization: str | None = Header(default=None)):
    return _delete_row(request, authorization, field_id, "soil_tests", rid)


@router.get("/weather/forecast")
def weather_forecast(request: Request):
    """Area forecast (fixed operator point; no farmer data). Real mode only."""
    from app.providers.forecast import openmeteo as om
    if _mode(request) != "real":
        return {"status": "demo", "text": "Demo mode does not show a live forecast."}
    client = getattr(request.app.state, "forecast_client", None)
    if client is None:
        return {"status": "unavailable", "text": "No forecast provider is configured."}
    try:
        d = client.latest()
    except om.ForecastError as exc:
        return {"status": "unavailable", "reason": str(exc), "text": "The forecast could not be fetched right now."}
    return {"status": "ok", **d}


@router.get("/activity")
def recent_activity(request: Request, authorization: str | None = Header(default=None)):
    """The farmer's own recent records plus dated area observations (session memory; needs C1)."""
    s = _session(request, authorization, action=False)
    if isinstance(s, JSONResponse):
        return s
    adapter = getattr(request.app.state, "snapshot_adapter", None)
    return {"events": farm.activity(s.fields, _mode(request), adapter.snapshot if adapter else None, log=s.log)}



# --- farmer profiles on this session -------------------------------------------------------------------
@router.get("/farmers")
def list_farmers(request: Request, authorization: str | None = Header(default=None)):
    s = _session(request, authorization, action=False)
    if isinstance(s, JSONResponse):
        return s
    return {"farmers": farm.farmers_list(s), "max": farm.MAX_FARMERS,
            "storage": "Kept in this session only: deleted 2 hours after the last action, on Delete, or on restart."}


@router.post("/farmers", status_code=201)
def create_farmer(body: dict, request: Request, authorization: str | None = Header(default=None)):
    s = _session(request, authorization)
    if isinstance(s, JSONResponse):
        return s
    try:
        farm.add_farmer(s, farm.validate_profile(body))
    except farm.FarmError as exc:
        return error(409 if str(exc) == "TOO_MANY_FARMERS" else 422, str(exc))
    return {"farmers": farm.farmers_list(s)}


@router.post("/farmers/{farmer_id}/activate")
def activate_farmer(farmer_id: str, request: Request, authorization: str | None = Header(default=None)):
    s = _session(request, authorization)
    if isinstance(s, JSONResponse):
        return s
    try:
        farm.switch_farmer(s, farmer_id)
    except farm.FarmError as exc:
        return error(404, str(exc))
    if s.profile.get("language"):
        s.language = s.profile["language"]
    return {"farmers": farm.farmers_list(s), "profile": s.profile}


@router.delete("/farmers/{farmer_id}")
def delete_farmer(farmer_id: str, request: Request, authorization: str | None = Header(default=None)):
    s = _session(request, authorization)
    if isinstance(s, JSONResponse):
        return s
    try:
        farm.remove_farmer(s, farmer_id)
    except farm.FarmError as exc:
        return error(409 if str(exc) == "LAST_FARMER" else 404, str(exc))
    return {"farmers": farm.farmers_list(s)}


# --- device backup (the farmer keeps the file; the server keeps nothing beyond the session) ---------------
@router.get("/export")
def export_farm(request: Request, authorization: str | None = Header(default=None)):
    s = _session(request, authorization)
    if isinstance(s, JSONResponse):
        return s
    return farm.export_data(s, include_saved=consent.has_current(s, consent.C5))


@router.post("/import")
def import_farm(body: dict, request: Request, authorization: str | None = Header(default=None)):
    s = _session(request, authorization)
    if isinstance(s, JSONResponse):
        return s
    try:
        res = farm.import_data(s, body, lambda vid: _village(request, vid or ""), include_saved=consent.has_current(s, consent.C5))
    except farm.FarmError as exc:
        return error(422, str(exc))
    return {"restored": res, "farmers": farm.farmers_list(s)}


# --- opt-in saved questions (consent C5) -----------------------------------------------------------------
@router.get("/saved-questions")
def saved_questions(request: Request, authorization: str | None = Header(default=None)):
    s = _session(request, authorization, action=False)
    if isinstance(s, JSONResponse):
        return s
    return {"enabled": consent.has_current(s, consent.C5), "items": list(reversed(s.saved))}


@router.delete("/saved-questions/{qid}", status_code=204)
def delete_saved(qid: str, request: Request, authorization: str | None = Header(default=None)):
    s = _session(request, authorization)
    if isinstance(s, JSONResponse):
        return s
    before = len(s.saved)
    s.saved[:] = [q for q in s.saved if q["id"] != qid]
    return None if len(s.saved) < before else error(404, "NOT_FOUND")


# --- irrigation decision and crop options (real field records; demo scenarios are separate) -------------
def _lang(s) -> str:
    return (s.profile or {}).get("language") or s.language or "en"


@router.get("/fields/{field_id}/irrigation-decision")
def irrigation_decision(field_id: str, request: Request, authorization: str | None = Header(default=None)):
    from app.explain import guidance
    s, f = _field(request, authorization, field_id, action=False)
    if isinstance(s, JSONResponse):
        return s
    if f is None:
        return error(404, "FIELD_NOT_FOUND")
    adapter = getattr(request.app.state, "snapshot_adapter", None)
    q = "should I water" + (" paddy" if f.get("crop") == "rice" else "")
    r = guidance.irrigation_plan(q, _lang(s), adapter.snapshot if adapter else None, f, None,
                                 getattr(request.app.state, "forecast_client", None))
    return r["card"]


@router.get("/fields/{field_id}/crop-criteria")
def get_criteria(field_id: str, request: Request, authorization: str | None = Header(default=None)):
    s, f = _field(request, authorization, field_id, action=False)
    if isinstance(s, JSONResponse):
        return s
    return {"criteria": f.get("crop_criteria") or {}} if f else error(404, "FIELD_NOT_FOUND")


@router.put("/fields/{field_id}/crop-criteria")
def put_criteria(field_id: str, body: dict, request: Request, authorization: str | None = Header(default=None)):
    from app.explain import crop_options
    s, f = _field(request, authorization, field_id)
    if isinstance(s, JSONResponse):
        return s
    if f is None:
        return error(404, "FIELD_NOT_FOUND")
    f["crop_criteria"] = crop_options.clean_criteria(body)
    farm.log_event(s, "field_edit", f, "Crop-option criteria updated",
                   ", ".join(f"{k} {v}" for k, v in f["crop_criteria"].items()) or "cleared")
    return {"criteria": f["crop_criteria"]}


@router.get("/fields/{field_id}/crop-options")
def crop_options_for_field(field_id: str, request: Request, authorization: str | None = Header(default=None)):
    from app.explain import guidance
    s, f = _field(request, authorization, field_id, action=False)
    if isinstance(s, JSONResponse):
        return s
    if f is None:
        return error(404, "FIELD_NOT_FOUND")
    adapter = getattr(request.app.state, "snapshot_adapter", None)
    market = getattr(request.app.state, "market_client", None) if _mode(request) == "real" else None
    return guidance.crop_choice("which crop", _lang(s), adapter.snapshot if adapter else None, f, market, None)["card"]


@router.post("/demo/irrigation-scenario")
def demo_irrigation(body: dict, request: Request):
    """Clearly labelled demo scenario with editable example inputs. Never uses or stores real field data."""
    from datetime import date as _d, timedelta
    from app.explain import irrigation
    lang = body.get("language") if body.get("language") in ("en", "hi") else "en"
    try:
        days_ago = int(body.get("days_since_watering", 5)); tube = float(body.get("tube_cm", -17))
        applied = float(body.get("applied_mm", 50)); et0 = float(body.get("et0_mm_per_day", 2.5)); rain = float(body.get("rain_mm_total", 0))
    except (TypeError, ValueError):
        return error(422, "VALUE_INVALID")
    stage = body.get("crop_stage", "vegetative")
    if not (0 <= days_ago <= 30 and -40 <= tube <= 30 and 0 <= applied <= 300 and 0 <= et0 <= 15 and 0 <= rain <= 300) \
            or stage not in ("vegetative", "flowering", "grain_filling", "maturity", "not_sure"):
        return error(422, "VALUE_OUT_OF_RANGE")
    today = _d.today()
    field = {"field_id": "demo", "name": "Demo scenario field", "crop": "rice",
             "irrigation": [{"date": (today - timedelta(days=days_ago)).isoformat(), "amount_mm": applied, "duration_hours": None,
                             "field_water_cm": None, "source": "canal", "crop_stage": stage},
                            {"date": today.isoformat(), "amount_mm": None, "duration_hours": None, "field_water_cm": tube,
                             "source": "canal", "crop_stage": stage}]}
    water = {"days": [{"date": (today - timedelta(days=i)).isoformat(), "et0_mm": et0, "rain_mm": rain / max(days_ago, 1)}
                      for i in range(days_ago - 1, -1, -1)]}
    d = irrigation.decide(lang, field, "paddy", days_ago, today, water=water, scenario=True)
    d["inputs"].append({"name": "Weather (example)", "value": f"ET₀ {et0} mm/day, rain {rain} mm in total", "source": "demo scenario input"})
    return d


@router.post("/demo/crop-options")
def demo_crop_options(body: dict, request: Request):
    """Demo scenario with editable example criteria. Market rows, if any, are real records and labelled as such."""
    from datetime import date as _d
    from app.explain import crop_options
    lang = body.get("language") if body.get("language") in ("en", "hi") else "en"
    crit = {**crop_options.DEMO_CRITERIA, **crop_options.clean_criteria(body.get("criteria"))}
    rows, meta = [], {}
    client = getattr(request.app.state, "market_client", None) if _mode(request) == "real" else None
    if client is not None:
        try:
            m = client.latest(); rows, meta = m["rows"], {"source": "Agmarknet via data.gov.in (real published records)"}
        except Exception:  # noqa: BLE001
            rows = []
    # Demo: no invented crop history; the local ranking uses the real official district statistics (labelled).
    return crop_options.recommend(lang, crit, _d.today(), previous_crop=body.get("previous_crop"),
                                  market_rows=rows, market_meta=meta, scenario=True, district=("Haryana", "Karnal"))
