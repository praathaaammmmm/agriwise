"""Broader farmer questions in real-data mode, answered by COMBINING retrieved facts.

Each handler gathers facts from the validated snapshot (SoilGrids, NASA POWER, Sentinel-2, WorldCover),
live sources (Agmarknet prices, Open-Meteo forecast) and the farmer's own field entries, and says which is
which. Where AgriWise has no authoritative, locally applicable source (crop-choice recommendations,
growth-stage calendars, fertilizer doses, pest/disease control) it says so and gives a next step.
It never names a pesticide, product or dose and never invents a value.
"""

from __future__ import annotations

import re
from datetime import date

KINDS = {
    # A crop-health question is not a request for every agricultural dataset. Answer from the
    # available area observation, while being explicit that it cannot diagnose an individual field.
    "crop_health": ["crop health", "health of my crop", "health of the crop", "is my crop healthy",
                    "how healthy is my crop", "field health", "health of my field", "crop ki sehat",
                    "fasal ki sehat", "फसल की सेहत", "फसल स्वस्थ", "खेत की सेहत", "मेरी फसल कैसी है"],
    "crop_choice": ["which crop", "what crop", "what should i grow", "what to grow", "what to sow", "kaun si fasal",
                    "kaunsi fasal", "kya ugau", "kya bou", "kya lagau", "कौन सी फसल", "कौनसी फसल", "क्या बोऊँ", "क्या लगाऊँ",
                    "better crop", "compare crops", "wheat or mustard", "gehun ya sarson", "गेहूँ या सरसों", "best crop"],
    # Crop age ("how old is my wheat?"); the list lives in crop_age so detection and answers agree.
    "growth_stage": [],
    "irrigation_plan": ["should i water", "should i irrigate", "when to water", "when to irrigate", "need water",
                        "paani du", "pani du", "paani kab", "pani kab", "पानी दूँ", "पानी कब", "सिंचाई करूँ", "sinchai karu",
                        "irrigate today", "water today", "फिर से दूँ", "फिर से पानी", "फिर पानी", "दोबारा पानी", "पानी दे दूँ", "phir se paani", "phir se pani",
                        "dobara paani", "dobara pani", "water it again", "water again", "irrigate again", "need water"],
    "pest_disease": ["pest", "disease", "insect", "fungus", "blight", "rust", "weed", "yellow leaves", "spots", "keeda",
                     "keede", "rog", "bimari", "कीट", "कीड़", "रोग", "बीमारी", "खरपतवार", "पत्ते पीले", "patte peele",
                     "peele patte", "पीले पत्ते", "dawai", "dawa", "दवाई", "दवा", "pesticide", "spray", "छिड़काव", "chhidkav"],
    "nutrient": ["fertilizer", "fertiliser", "urea", "yuria", "dap", "how much khad", "khad", "खाद", "यूरिया", "डीएपी",
                 "nutrient", "पोषक"],
}
CROP_HI = {"rice": "धान", "wheat": "गेहूँ", "maize": "मक्का", "mustard": "सरसों", "sugarcane": "गन्ना", "cotton": "कपास",
           "vegetables": "सब्ज़ियाँ"}
KCC = {"en": "the Kisan Call Centre", "hi": "किसान कॉल सेंटर"}  # number not shown: not verified from an official source


def _has(text: str, words) -> bool:
    low = text.lower()
    return any((re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low) if re.search(r"[a-z]", w) else w in text)
               for w in words)


def detect(question: str) -> list[str]:
    from app.explain import crop_age
    out = [k for k, words in KINDS.items() if words and _has(question, words)]
    if crop_age.is_age_question(question):
        out.insert(0, "growth_stage")
    return out


def crop_health(question, lang, snapshot, field, market, forecast) -> dict:
    """Answer crop-health questions with the actual available evidence, without a diagnosis."""
    hi = lang == "hi"
    sections = (snapshot or {}).get("sections", {})
    ndvi = sections.get("ndvi")
    if not ndvi:
        text = ("मेरे पास अभी इस इलाके का मान्य उपग्रह अवलोकन भी नहीं है, और आपके खेत की सेहत जाँचने वाला कोई माप नहीं है। "
                "इसलिए मैं फसल को स्वस्थ या अस्वस्थ नहीं बता सकता। पत्तों या पौधों में क्या बदलाव दिख रहा है, बताइए।" if hi else
                "I don’t have a validated satellite observation for this area or a measurement of your field’s crop condition. "
                "So I can’t rate the crop as healthy or unhealthy. Tell me what changes or symptoms you can see on the plants.")
        return {"text": text, "reason": "NO_FIELD_HEALTH_MEASUREMENT"}

    from app.explain import crop_age
    crop_key = crop_age.asked_crop(question)
    if crop_key is None and field:
        saved = field.get("crop")
        crop_key = crop_age.FIELD_CROP.get(saved, saved) if saved in crop_age.FIELD_CROP else saved
        crop_key = crop_key if crop_key in crop_age.CROPS else None
    crop_label = (crop_age.CROPS[crop_key][2] if hi else crop_age.CROPS[crop_key][1]) if crop_key else None
    date_text = ndvi["observed_at"]
    value = ndvi["ndvi_mean"]
    if hi:
        who = f"आपकी {crop_label} " if crop_label else "आपकी फसल "
        text = (f"{who}की सेहत इस डेटा से तय नहीं की जा सकती। {date_text} के Sentinel-2 NDVI {value} में आसपास के पूरे इलाके की हरियाली दिखती है, "
                "आपके खेत की नहीं; NDVI से बीमारी, पानी की कमी या पैदावार का पता नहीं चलता। पत्तों में क्या लक्षण दिख रहे हैं और कब से, बताइए—मैं आगे क्या जाँचना है, उसमें मदद करूँगा।")
    else:
        who = f"your {crop_label} " if crop_label else "your crop "
        text = (f"I can’t determine {who}health from the available data. The {date_text} Sentinel-2 NDVI is {value} for the surrounding area, "
                "not your field; NDVI can’t diagnose disease, water stress or yield. Tell me what symptoms you see on the plants and when they began, "
                "and I can help you work out what to check next.")
    detail = (f"Sentinel-2 NDVI {value}, observed {date_text}; valid pixels {round(ndvi['valid_pixel_fraction'] * 100)}%; "
              "approximate area, not the selected field. This is a greenness indicator, not a crop-health diagnosis.")
    return {"text": text, "detail": detail, "uses_satellite": True}


def position(question: str, kind: str) -> int:
    from app.explain import crop_age
    low = question.lower()
    words = KINDS.get(kind, []) or (crop_age.AGE_WORDS + crop_age.STAGE_WORDS if kind == "growth_stage" else [])
    hits = [low.find(w.lower()) for w in words if low.find(w.lower()) >= 0]
    return min(hits) if hits else len(low) + 1


def usda_texture(sand: float, silt: float, clay: float) -> str:
    """USDA soil-texture class (NRCS rules) after normalising the three fractions to 100%."""
    tot = sand + silt + clay
    if tot <= 0:
        return ""
    sand, silt, clay = sand * 100 / tot, silt * 100 / tot, clay * 100 / tot
    if silt + 1.5 * clay < 15:
        return "sand"
    if silt + 2 * clay < 30:
        return "loamy sand"
    if (7 <= clay < 20 and sand > 52) or (clay < 7 and silt < 50):
        return "sandy loam"
    if 7 <= clay < 27 and 28 <= silt < 50 and sand <= 52:
        return "loam"
    if silt >= 80 and clay < 12:
        return "silt"
    if (silt >= 50 and 12 <= clay < 27) or (50 <= silt < 80 and clay < 12):
        return "silt loam"
    if 20 <= clay < 35 and silt < 28 and sand > 45:
        return "sandy clay loam"
    if 27 <= clay < 40 and 20 < sand <= 45:
        return "clay loam"
    if 27 <= clay < 40 and sand <= 20:
        return "silty clay loam"
    if clay >= 35 and sand > 45:
        return "sandy clay"
    if clay >= 40 and silt >= 40:
        return "silty clay"
    return "clay"


def _soil_line(sec: dict, lang: str) -> str | None:
    so = sec.get("soil")
    p = (so or {}).get("properties", {})
    if not all(k in p for k in ("sand", "silt", "clay")):
        return None
    tex = usda_texture(p["sand"]["value"], p["silt"]["value"], p["clay"]["value"])
    ph = p.get("phh2o", {}).get("value")
    if lang == "hi":
        return (f"मिट्टी (SoilGrids मॉडल अनुमान, 250 मीटर, खेत की जाँच नहीं): बनावट {tex} (रेत {p['sand']['value']}%, गाद {p['silt']['value']}%, "
                f"चिकनी {p['clay']['value']}% से निकाली गई)" + (f", pH {ph}" if ph is not None else "") + "।")
    return (f"Soil (SoilGrids model estimate, 250 m, not a field test): texture {tex} (derived from sand {p['sand']['value']}%, "
            f"silt {p['silt']['value']}%, clay {p['clay']['value']}%)" + (f", pH {ph}" if ph is not None else "") + ".")


def _rain_line(sec: dict, lang: str) -> str | None:
    w = sec.get("weather")
    if not w:
        return None
    rain = next((v for v in w["values"] if "precipitation" in v["parameter"].lower()), None)
    if not rain:
        return None
    return (f"पिछली बारिश (NASA POWER, क्षेत्रीय, {w['period_start']} से {w['period_end']}): {rain['value']} {rain['unit']}।" if lang == "hi" else
            f"Past rain (NASA POWER, regional, {w['period_start']} to {w['period_end']}): {rain['value']} {rain['unit']}.")


def _forecast_line(forecast, lang: str) -> str | None:
    if forecast is None:
        return None
    try:
        days = forecast.latest()["days"]
    except Exception:  # noqa: BLE001 - forecast unavailable: simply not used
        return None
    total = round(sum(d["precipitation_sum"] for d in days), 1)
    pmax = max(d["precipitation_probability_max"] for d in days)
    return (f"पूर्वानुमान (Open-Meteo, ~25 किमी, अगले {len(days)} दिन, पक्का नहीं): कुल बारिश {total} मिमी, अधिकतम संभावना {pmax}%।" if lang == "hi" else
            f"Forecast (Open-Meteo, ~25 km, next {len(days)} days, not certain): {total} mm rain in total, highest chance {pmax}%.")


def _field_irrigation_line(field: dict | None, lang: str) -> str | None:
    # Only entries with an amount or pump hours are waterings; a tube-level check is not.
    rows = sorted((r for r in (field or {}).get("irrigation", []) if r.get("amount_mm") is not None or r.get("duration_hours") is not None),
                  key=lambda r: r["date"])
    if not rows:
        return None
    last = rows[-1]
    ago = (date.today() - date.fromisoformat(last["date"])).days
    tube = f"; field-water tube {last['field_water_cm']} cm" if last.get("field_water_cm") is not None else ""
    return (f"आपका रिकॉर्ड ('{field['name']}'): आखिरी सिंचाई {last['date']} ({ago} दिन पहले)।" if lang == "hi" else
            f"Your log for '{field['name']}': last watered {last['date']} ({ago} days ago){tube}.")


def crop_choice(question, lang, snapshot, field, market, forecast, today=None) -> dict:
    """Three ranked options from the farmer's own criteria (see crop_options.py). Asks for missing criteria."""
    from app.explain import crop_options
    today = today or date.today()
    hi = lang == "hi"
    if field is None:
        return {"text": ("तीन फसल विकल्पों के लिए मेरा खेत में खेत चुनें और फसल विकल्प में पानी, मज़दूरी, लागत और जोखिम चुनें।" if hi else
                         "For three crop options, choose a field in My farm and set water, labour, budget and risk under Crop options."),
                "follow_up": "field"}
    rows, meta = [], {}
    if market is not None:
        try:
            m = market.latest(); rows, meta = m["rows"], {"source": "Agmarknet via data.gov.in", "fetched_at": m.get("fetched_at")}
        except Exception:  # noqa: BLE001 - no market option then
            rows = []
    r = crop_options.recommend(lang, field.get("crop_criteria") or {}, today, previous_crop=field.get("crop"),
                               market_rows=rows, market_meta=meta,
                               district=crop_options.DISTRICT_BY_VILLAGE.get(field.get("village_id")))
    if r["status"] == "need_input":
        return {"text": r["headline"] + (" (मेरे खेत → फसल विकल्प)" if hi else " (My Fields → Crop options)"),
                "follow_up": "crop_criteria", "card": {"type": "crop_options", **r}}
    return {"text": f"{r['headline']} {r['caveat']}", "detail": f"{r['catalogue_note']} {r['scheme_note']}",
            "card": {"type": "crop_options", **r}}


def growth_stage(question, lang, snapshot, field, market, forecast, today=None) -> dict:
    """Crop age from the question's sowing date (or the selected field's saved one). No stage claim."""
    from app.explain import crop_age
    return crop_age.answer(question, lang, field, today)


def irrigation_plan(question, lang, snapshot, field, market, forecast, today=None) -> dict:
    """Irrigation decision support (see irrigation.py): result, inputs, calculation, sources and one next step."""
    from app.explain import crop_age, irrigation
    from app.explain.demo_answers import days_since_watering
    today = today or date.today()
    sec = (snapshot or {}).get("sections", {})
    crop = crop_age.asked_crop(question)
    water = fc = None
    if forecast is not None:
        try:
            water = forecast.water_inputs()
        except Exception:  # noqa: BLE001 - weather unavailable: the estimate is simply left out
            water = None
        try:
            fc = forecast.latest()["days"]
        except Exception:  # noqa: BLE001
            fc = None
    tex = None
    p = (sec.get("soil") or {}).get("properties", {})
    if all(k in p for k in ("sand", "silt", "clay")):
        tex = usda_texture(p["sand"]["value"], p["silt"]["value"], p["clay"]["value"])
    d = irrigation.decide(lang, field, crop, days_since_watering(question), today, water=water, forecast_days=fc, soil_texture=tex)
    text = " ".join(x for x in [d["headline"], d["forecast"], d["next_step"]] if x)
    details = d["calculation"] + ([d["soil_note"]] if d["soil_note"] else []) + d["assumptions"] + \
        [f"{x['name']}: {x['url']} (checked {x['checked']})" for x in d["sources"]]
    out = {"text": text, "detail": " ".join(details) if details else None, "card": {"type": "irrigation_decision", **d}}
    if d["follow_up"]:
        out["follow_up"] = d["follow_up"]
    return out


def pest_disease(question, lang, snapshot, field, market, forecast) -> dict:
    hi = lang == "hi"
    return {"text": (f"AgriWise विवरण से कीट या रोग नहीं पहचान सकता और कोई दवा या उसकी मात्रा नहीं बताता। "
                     f"अगला कदम: पौधे या उसकी साफ़ फोटो अपने कृषि विज्ञान केंद्र को दिखाएँ या {KCC['hi']} पर फ़ोन करें, और फसल, "
                     f"पत्तों पर क्या दिखता है और कब से, यह बताएँ।" if hi else
                     f"AgriWise cannot identify a pest or disease from a description and does not name pesticides or doses. "
                     f"Next step: show the plant or a clear photo to your Krishi Vigyan Kendra or call {KCC['en']}, and tell "
                     f"them the crop, what the leaves or plants look like, and since when."),
            "reason": "NO_AUTHORITATIVE_SOURCE"}


def nutrient(question, lang, snapshot, field, market, forecast) -> dict:
    hi = lang == "hi"
    from app.explain import field_answer
    own = field_answer.soil(field, lang) if field else None
    base = ("AgriWise खाद की मात्रा नहीं बताता, क्योंकि इसके लिए आपके खेत की जाँच पर आधारित आधिकारिक सलाह चाहिए।" if hi else
            "AgriWise does not give fertilizer doses, because that needs official advice based on your own field's test.")
    nxt = ("अगला कदम: अपने मृदा स्वास्थ्य कार्ड या लैब रिपोर्ट पर लिखी मात्रा मानें, या कृषि विज्ञान केंद्र से पूछें।" if hi else
           "Next step: follow the dose on your Soil Health Card or lab report, or ask your Krishi Vigyan Kendra.")
    return {"text": " ".join(x for x in [base, own["text"] if own and own.get("entry") else None, nxt] if x),
            "reason": "NO_AUTHORITATIVE_SOURCE"}


HANDLERS = {"crop_choice": crop_choice, "growth_stage": growth_stage, "irrigation_plan": irrigation_plan,
            "pest_disease": pest_disease, "nutrient": nutrient}
