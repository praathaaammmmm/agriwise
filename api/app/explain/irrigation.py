"""Irrigation decision support: a transparent check of what the evidence supports. Never a guess.

Outcomes: "irrigate_now" | "wait_recheck" | "not_enough_evidence".

Paddy (safe alternate wetting and drying, AWD): the decision is made ONLY from a recent field-water-tube
reading entered by the farmer, at a crop stage where AWD applies. IRRI: "AWD entails periodic draining of the
field to a certain threshold, usually 15 cm below the soil surface, and re-flooding" (verified 2026-11-30).
Flowering: AgriWise does not apply the AWD threshold (conservative safety rule; the duration of the
flowering window could not be verified from an official page on 2026-11-30, so no depth or timing is given).
"Watered N days ago" alone never decides anything; the tube level is asked for instead.

A water-balance ESTIMATE (FAO-56 ET_c = Kc x ET0, rainfall, recorded irrigation) is shown as supporting
context only. It excludes seepage and percolation (large in paddy), counts all rainfall as effective
(an upper bound), and uses model weather for a ~25 km cell. SoilGrids describes only the top 0-5 cm of an
area-level model: it is never used as field water or as root-zone water capacity.
"""

from __future__ import annotations

from datetime import date, timedelta

AWD_THRESHOLD_CM = -15          # water level relative to the soil surface; minus = below
TUBE_MAX_AGE_DAYS = 1           # a decision needs a reading from today or yesterday
AWD_STAGES = ("vegetative", "grain_filling")
KC_RICE = (1.05, 1.20)          # FAO-56 Table 12: Kc ini 1.05, Kc mid 1.20 (band used for the estimate)

SOURCES = [
    {"name": "IRRI — Alternate wetting and drying (safe AWD)", "url": "https://ghgmitigation.irri.org/mitigation-technologies/alternate-wetting-and-drying",
     "used_for": "Re-irrigate when the water in the perforated field tube falls to the threshold, usually 15 cm below the soil surface", "checked": "2026-11-30"},
    {"name": "FAO Irrigation and Drainage Paper 56, Table 12 (rice Kc)", "url": "https://www.fao.org/4/X0490E/x0490e0b.htm",
     "used_for": "Crop coefficient band 1.05–1.20 for the water-use estimate", "checked": "2026-11-30"},
    {"name": "FAO — Soil water and available water capacity", "url": "https://www.fao.org/4/Y4690E/y4690e07.htm",
     "used_for": "Available water varies with texture, organic matter, rooting depth and structure, so it is not estimated from area texture", "checked": "2026-11-30"},
    {"name": "Open-Meteo (ECMWF IFS 0.25°), daily ET₀ and precipitation", "url": "https://open-meteo.com/en/docs",
     "used_for": "Reference evapotranspiration (FAO-56 Penman-Monteith) and rainfall, model values for a ~25 km cell", "checked": "2026-11-30"},
]
FLOWERING_NOTE = {"en": "Source for the flowering window not verified on 2026-11-30; AgriWise simply does not apply AWD then.",
                  "hi": "फूल आने की अवधि का आधिकारिक स्रोत 30-11-2026 को जाँचा नहीं जा सका; AgriWise तब AWD लागू नहीं करता।"}

T = {
    "en": {
        "irrigate_now": "Irrigate now: the field-water tube shows {lvl} cm, at or below the AWD threshold of 15 cm below the soil.",
        "wait_recheck": "Wait and recheck: the field-water tube shows {lvl} cm, {gap} cm above the AWD threshold of 15 cm below the soil.",
        "need_tube": "Not enough field evidence to decide. Watering {days} days ago does not tell how much water is left. Please check the field-water tube and enter today's level (cm below the soil surface).",
        "need_tube_nodays": "Not enough field evidence to decide. Please check the field-water tube and enter today's level (cm below the soil surface).",
        "stale_tube": "Not enough field evidence to decide: the last tube reading is from {date}. Please check the tube again today and enter the level.",
        "need_stage": "Not enough field evidence to decide: AWD depends on the crop stage. Which stage is the paddy in — vegetative, flowering, grain filling or maturity?",
        "flowering": "Not enough field evidence to apply AWD: the paddy is flowering, a water-sensitive period, so AgriWise does not use the AWD threshold now. Ask your Krishi Vigyan Kendra how much standing water to keep.",
        "maturity": "Not enough field evidence to decide: AgriWise has no verified rule for paddy at maturity. Ask your Krishi Vigyan Kendra.",
        "not_paddy": "Not enough field evidence to decide for {crop}: AgriWise's tube (AWD) check is only for paddy, and there is no measured soil moisture for this field. Please check the soil moisture in the root zone yourself.",
        "need_field": "Which field is this? Choose it in My farm so its records can be used, then add today's field-water-tube level.",
        "next_irrigate": "Next step: irrigate, then check the tube again over the next days and enter the level each time.",
        "next_wait": "Next step: check the tube again tomorrow and enter the level.",
        "next_need": "Next step: enter today's tube level in My Fields → this field → irrigation log.",
        "forecast": "Forecast (not certain): {rain} mm rain over the next {n} days, highest chance {p}%. If heavy rain falls before you irrigate, check the tube again first.",
        "balance": "Estimated crop water use since the last watering ({start} to {end}): {lo}–{hi} mm (ET₀ {et0} mm × Kc 1.05–1.20). Rainfall in that time: {rain} mm. {applied}",
        "applied": "Recorded irrigation then: {mm} mm, so on this estimate {left_lo} to {left_hi} mm could remain before seepage and percolation, which are not included.",
        "no_applied": "No applied amount was recorded, so the remaining water cannot be estimated.",
        "soil": "Soil: SoilGrids model estimate for the area, top 0–5 cm only ({tex}); it is not a field test and does not give the root-zone water capacity.",
    },
    "hi": {
        "irrigate_now": "अभी सिंचाई करें: खेत की पानी नली {lvl} सेमी दिखा रही है, जो AWD सीमा (मिट्टी से 15 सेमी नीचे) पर या उससे नीचे है।",
        "wait_recheck": "रुकें और फिर देखें: खेत की पानी नली {lvl} सेमी दिखा रही है, AWD सीमा (मिट्टी से 15 सेमी नीचे) से {gap} सेमी ऊपर।",
        "need_tube": "फैसले के लिए खेत की पर्याप्त जानकारी नहीं है। {days} दिन पहले पानी देने से यह पता नहीं चलता कि कितना पानी बचा है। खेत की पानी नली देखकर आज का स्तर (मिट्टी से कितने सेमी नीचे) दर्ज करें।",
        "need_tube_nodays": "फैसले के लिए खेत की पर्याप्त जानकारी नहीं है। खेत की पानी नली देखकर आज का स्तर (मिट्टी से कितने सेमी नीचे) दर्ज करें।",
        "stale_tube": "फैसले के लिए पर्याप्त जानकारी नहीं: नली की आखिरी रीडिंग {date} की है। आज फिर देखकर स्तर दर्ज करें।",
        "need_stage": "फैसले के लिए पर्याप्त जानकारी नहीं: AWD फसल की अवस्था पर निर्भर है। धान किस अवस्था में है — बढ़वार, फूल, दाना भरना या पकना?",
        "flowering": "AWD लागू करने के लिए पर्याप्त जानकारी नहीं: धान में फूल आ रहे हैं, जो पानी के लिए संवेदनशील समय है, इसलिए AgriWise अभी AWD सीमा का उपयोग नहीं करता। कितना पानी खड़ा रखें, यह कृषि विज्ञान केंद्र से पूछें।",
        "maturity": "फैसले के लिए पर्याप्त जानकारी नहीं: पकने के समय धान के लिए AgriWise के पास जाँचा हुआ नियम नहीं है। कृषि विज्ञान केंद्र से पूछें।",
        "not_paddy": "{crop} के लिए फैसले की पर्याप्त जानकारी नहीं: नली (AWD) जाँच सिर्फ़ धान के लिए है, और इस खेत की मिट्टी की नमी मापी नहीं गई। जड़ों के पास मिट्टी की नमी खुद देखें।",
        "need_field": "यह कौन सा खेत है? मेरा खेत में खेत चुनें ताकि उसके रिकॉर्ड काम आएँ, फिर आज का पानी नली स्तर जोड़ें।",
        "next_irrigate": "अगला कदम: सिंचाई करें, फिर अगले दिनों में नली देखते रहें और हर बार स्तर दर्ज करें।",
        "next_wait": "अगला कदम: कल फिर नली देखकर स्तर दर्ज करें।",
        "next_need": "अगला कदम: मेरे खेत → यह खेत → सिंचाई रिकॉर्ड में आज का नली स्तर दर्ज करें।",
        "forecast": "पूर्वानुमान (पक्का नहीं): अगले {n} दिनों में {rain} मिमी बारिश, सबसे ज़्यादा संभावना {p}%। सिंचाई से पहले तेज़ बारिश हो जाए तो पहले नली फिर देखें।",
        "balance": "आखिरी सिंचाई के बाद ({start} से {end}) फसल के पानी उपयोग का अनुमान: {lo}–{hi} मिमी (ET₀ {et0} मिमी × Kc 1.05–1.20)। इस बीच बारिश: {rain} मिमी। {applied}",
        "applied": "तब दर्ज सिंचाई: {mm} मिमी, इसलिए इस अनुमान से रिसाव और नीचे जाने वाले पानी (जो शामिल नहीं) से पहले {left_lo} से {left_hi} मिमी बच सकता है।",
        "no_applied": "दी गई पानी की मात्रा दर्ज नहीं है, इसलिए बचा पानी अनुमानित नहीं किया जा सकता।",
        "soil": "मिट्टी: इलाके के लिए SoilGrids मॉडल अनुमान, सिर्फ़ ऊपर के 0–5 सेमी ({tex}); यह खेत की जाँच नहीं है और जड़ क्षेत्र की पानी क्षमता नहीं बताता।",
    },
}
CROP_HI = {"paddy": "धान", "wheat": "गेहूँ", "mustard": "सरसों", "maize": "मक्का", "sugarcane": "गन्ना", "cotton": "कपास", "crop": "फसल"}


def _r(x: float) -> float:
    return round(x, 1)


def water_balance(days: list[dict], since: date, today: date, applied_mm: float | None, lang: str) -> dict | None:
    """FAO-56 style estimate between the last watering (exclusive) and today (inclusive). Model inputs only."""
    window = [d for d in days if since < date.fromisoformat(d["date"]) <= today]
    if not window:
        return None
    et0 = sum(d["et0_mm"] for d in window)
    rain = sum(d["rain_mm"] for d in window)
    lo, hi = et0 * KC_RICE[0], et0 * KC_RICE[1]
    s = T[lang]
    applied = (s["applied"].format(mm=_r(applied_mm), left_lo=_r(applied_mm + rain - hi), left_hi=_r(applied_mm + rain - lo))
               if applied_mm is not None else s["no_applied"])
    return {"text": s["balance"].format(start=window[0]["date"], end=window[-1]["date"], lo=_r(lo), hi=_r(hi), et0=_r(et0), rain=_r(rain), applied=applied),
            "et0_mm": _r(et0), "rain_mm": _r(rain), "etc_mm": [_r(lo), _r(hi)], "kc": list(KC_RICE), "days": len(window),
            "applied_mm": applied_mm,
            "assumptions": ["Crop water use = ET₀ × Kc (FAO-56), Kc band 1.05–1.20 for rice",
                            "All rainfall counted as effective (an upper bound)",
                            "Seepage and deep percolation are not included (they are large in paddy)",
                            "Weather is a model estimate for a ~25 km cell, not a measurement at the field"]}


def decide(lang: str, field: dict | None, crop: str | None, days_ago: int | None, today: date,
           water: dict | None = None, forecast_days: list[dict] | None = None, soil_texture: str | None = None,
           scenario: bool = False) -> dict:
    """The core check, shared by real answers and the clearly labelled demo scenario (scenario=True)."""
    s = T[lang]
    hi = lang == "hi"
    readings = sorted((field or {}).get("irrigation", []), key=lambda r: r["date"])
    crop = crop or ((field or {}).get("crop") if (field or {}).get("crop") not in (None, "not_sure", "other") else None)
    crop = "paddy" if crop == "rice" else crop
    last_water = next((r for r in reversed(readings) if r.get("amount_mm") is not None or r.get("duration_hours") is not None), None)
    tube = next((r for r in reversed(readings) if r.get("field_water_cm") is not None), None)
    stage = next((r["crop_stage"] for r in reversed(readings) if r.get("crop_stage")), None)
    if days_ago is None and last_water:
        days_ago = (today - date.fromisoformat(last_water["date"])).days
    inputs = [
        {"name": "Crop", "value": crop or "unknown", "source": "your question or field record"},
        {"name": "Days since last watering", "value": days_ago, "source": "your question" if last_water is None else "your irrigation log"},
        {"name": "Applied water at last watering", "value": f"{last_water['amount_mm']} mm" if last_water and last_water.get("amount_mm") is not None else None, "source": "your irrigation log"},
        {"name": "Field-water tube level", "value": f"{tube['field_water_cm']} cm on {tube['date']}" if tube else None, "source": "your irrigation log (measured by you)"},
        {"name": "Crop stage", "value": stage, "source": "your irrigation log"},
        {"name": "AWD threshold", "value": f"{AWD_THRESHOLD_CM} cm (usually 15 cm below the soil surface)", "source": "IRRI"},
    ]
    outcome, reason, follow = "not_enough_evidence", None, None
    if field is None and not scenario:
        headline, reason, follow = s["need_field"], "NEED_FIELD", "field"
    elif crop != "paddy":
        headline, reason = s["not_paddy"].format(crop=(CROP_HI.get(crop or "crop", crop) if hi else (crop or "this crop"))), "NOT_PADDY"
    elif tube is None:
        headline = (s["need_tube"].format(days=days_ago) if days_ago is not None else s["need_tube_nodays"])
        reason, follow = "NEED_TUBE_READING", "tube_reading"
    elif (today - date.fromisoformat(tube["date"])).days > TUBE_MAX_AGE_DAYS:
        headline, reason, follow = s["stale_tube"].format(date=tube["date"]), "STALE_TUBE_READING", "tube_reading"
    elif stage in (None, "not_sure"):
        headline, reason, follow = s["need_stage"], "NEED_STAGE", "crop_stage"
    elif stage == "flowering":
        headline, reason = s["flowering"], "FLOWERING_EXCEPTION"
    elif stage == "maturity":
        headline, reason = s["maturity"], "NO_VERIFIED_RULE"
    else:
        lvl = tube["field_water_cm"]
        if lvl <= AWD_THRESHOLD_CM:
            outcome, headline = "irrigate_now", s["irrigate_now"].format(lvl=_fmt(lvl))
        else:
            outcome, headline = "wait_recheck", s["wait_recheck"].format(lvl=_fmt(lvl), gap=_fmt(lvl - AWD_THRESHOLD_CM))
    next_step = {"irrigate_now": s["next_irrigate"], "wait_recheck": s["next_wait"]}.get(outcome, s["next_need"])
    if reason in ("FLOWERING_EXCEPTION", "NO_VERIFIED_RULE", "NOT_PADDY"):
        next_step = None
    calc, assumptions = [], []
    if outcome != "not_enough_evidence":
        calc.append(f"Tube level {tube['field_water_cm']} cm vs threshold {AWD_THRESHOLD_CM} cm → "
                    f"{'at or below: irrigate' if outcome == 'irrigate_now' else 'above: wait and recheck'}")
    if reason == "FLOWERING_EXCEPTION":
        assumptions.append(FLOWERING_NOTE[lang])
    since = (today - timedelta(days=days_ago)) if days_ago is not None else None
    balance = water_balance(water["days"], since, today, last_water.get("amount_mm") if last_water else None, lang) \
        if (water and since is not None and crop == "paddy") else None
    if balance:
        calc.append(balance["text"]); assumptions += balance["assumptions"]
    fc = None
    if forecast_days:
        nxt = [d for d in forecast_days if date.fromisoformat(d["date"]) > today][:3]
        if nxt:
            fc = s["forecast"].format(rain=_r(sum(d["precipitation_sum"] for d in nxt)), n=len(nxt),
                                      p=max(d["precipitation_probability_max"] for d in nxt))
    soil = s["soil"].format(tex=soil_texture) if soil_texture else None
    sources = [x for x in SOURCES if (x["name"].startswith("IRRI") or balance or soil or fc)]
    return {"outcome": outcome, "reason": reason, "headline": headline, "next_step": next_step, "follow_up": follow,
            "inputs": inputs, "calculation": calc, "assumptions": assumptions, "forecast": fc, "soil_note": soil,
            "water_balance": balance, "sources": sources, "crop": crop, "stage": stage,
            "provenance": "demo_scenario" if scenario else "real",
            "label": ("Demo scenario — example inputs, not your field" if not hi else "डेमो परिदृश्य — उदाहरण मान, आपका खेत नहीं") if scenario else None}


def _fmt(x: float) -> str:
    return f"{x:g}"
