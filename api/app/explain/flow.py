"""Answer flow for real-data mode: how retrieved parts become a short spoken answer, written details,
provenance labels and follow-up suggestions. It only re-arranges text and values already retrieved and
validated by the source modules; it adds no facts. The same answer_text is spoken and written.

Shape of answer_text (concise enough to hear):
  brief acknowledgement -> one short direct line per part, in the order asked, tagged with its kind
  -> only what is missing -> one practical next step.
Everything else (each figure, date, source, credit, caveat) goes to `details` (expandable on screen).
"""

from __future__ import annotations

import re

KIND = {  # what kind of information each part is
    "market_prices": "live", "weather_forecast": "forecast",
    "irrigation_water": "field", "soil_tests_npk": "field", "growth_stage": "calculated",
    "satellite_ndvi": "snapshot", "ndvi_dates_side_by_side": "snapshot", "land_cover": "snapshot",
    "soil_modelled": "snapshot", "weather_past": "snapshot",
    "crop_choice": "combined", "irrigation_plan": "combined", "crop_health": "general",
    "pest_disease": "general", "nutrient": "general",
}
KIND_LABEL = {
    "en": {"live": "Latest published prices", "forecast": "Forecast", "field": "Your records", "snapshot": "Area snapshot",
           "calculated": "Calculated from your date",
           "combined": "Combined data", "general": "Guidance"},
    "hi": {"live": "ताज़ा प्रकाशित भाव", "forecast": "पूर्वानुमान", "field": "आपके रिकॉर्ड", "snapshot": "इलाके का स्नैपशॉट",
           "calculated": "आपकी तारीख से गिना गया",
           "combined": "मिली-जुली जानकारी", "general": "जानकारी"},
}
NAME = {
    "en": {"market_prices": "mandi prices", "weather_forecast": "the forecast", "irrigation_water": "your irrigation",
           "soil_tests_npk": "your soil test", "growth_stage": "crop age", "satellite_ndvi": "satellite greenness",
           "ndvi_dates_side_by_side": "greenness on two dates", "land_cover": "land cover", "soil_modelled": "soil",
           "weather_past": "past weather", "crop_choice": "crop choice", "irrigation_plan": "watering",
           "crop_health": "crop health", "pest_disease": "pests or disease", "nutrient": "fertilizer", "crop_calendar": "sowing time",
           "district_yield": "district yield", "crop_type": "crop type"},
    "hi": {"market_prices": "मंडी भाव", "weather_forecast": "पूर्वानुमान", "irrigation_water": "आपकी सिंचाई",
           "soil_tests_npk": "आपकी मिट्टी जाँच", "growth_stage": "फसल की उम्र", "satellite_ndvi": "उपग्रह हरियाली",
           "ndvi_dates_side_by_side": "दो तारीखों की हरियाली", "land_cover": "ज़मीन का उपयोग", "soil_modelled": "मिट्टी",
           "weather_past": "पिछला मौसम", "crop_choice": "फसल का चुनाव", "irrigation_plan": "सिंचाई",
           "crop_health": "फसल की सेहत", "pest_disease": "कीट या रोग", "nutrient": "खाद", "crop_calendar": "बुवाई का समय",
           "district_yield": "ज़िले की पैदावार", "crop_type": "फसल का प्रकार"},
}
# Follow-up questions AgriWise can answer, per topic (never offered for a topic just answered).
FOLLOW = {
    "en": {"market_prices": ["Which mandi has the highest paddy price?", "What is the potato price?", "Will it rain this week?"],
           "weather_forecast": ["How much rain fell in the last month?", "Should I water this week?"],
           "weather_past": ["Will it rain this week?"],
           "satellite_ndvi": ["How did greenness compare on two dates?", "What is the land cover here?", "What is the soil like in this area?"],
           "ndvi_dates_side_by_side": ["What is the land cover here?"],
           "land_cover": ["What does the satellite show?", "What is the soil like in this area?"],
           "soil_modelled": ["What does my lab soil test say?", "Which crop is better, wheat or mustard?"],
           "soil_tests_npk": ["What is the soil like in this area?"],
           "irrigation_water": ["Will it rain this week?"], "irrigation_plan": ["When did I last water?", "Will it rain this week?", "How many days old is my crop?", "What does my lab soil test say?"],
           "crop_choice": ["Compare paddy prices across mandis", "What is the soil like in this area?"],
           "crop_health": ["What symptoms should I check for?", "How recent is the satellite observation?"],
           "growth_stage": ["Should I water this week?"], "nutrient": ["What does my lab soil test say?"],
           "pest_disease": ["How many days old is my crop?"]},
    "hi": {"market_prices": ["धान का सबसे ऊँचा भाव किस मंडी में है?", "आलू का भाव क्या है?", "इस हफ्ते बारिश होगी?"],
           "weather_forecast": ["पिछले महीने कितनी बारिश हुई?", "क्या इस हफ्ते पानी दूँ?"],
           "weather_past": ["इस हफ्ते बारिश होगी?"],
           "satellite_ndvi": ["दो तारीखों की हरियाली कैसी थी?", "यहाँ ज़मीन का उपयोग क्या है?", "इस इलाके की मिट्टी कैसी है?"],
           "ndvi_dates_side_by_side": ["यहाँ ज़मीन का उपयोग क्या है?"],
           "land_cover": ["उपग्रह क्या दिखाता है?", "इस इलाके की मिट्टी कैसी है?"],
           "soil_modelled": ["मेरी मिट्टी जाँच क्या कहती है?", "गेहूँ या सरसों, कौन सी फसल बेहतर है?"],
           "soil_tests_npk": ["इस इलाके की मिट्टी कैसी है?"],
           "irrigation_water": ["इस हफ्ते बारिश होगी?"], "irrigation_plan": ["आखिरी सिंचाई कब हुई?", "इस हफ्ते बारिश होगी?", "मेरी फसल कितने दिन की है?", "मेरी मिट्टी जाँच क्या कहती है?"],
           "crop_choice": ["मंडियों में धान के भाव की तुलना करें", "इस इलाके की मिट्टी कैसी है?"],
           "crop_health": ["मुझे कौन से लक्षण देखने चाहिए?", "उपग्रह का अवलोकन कितना नया है?"],
           "growth_stage": ["क्या इस हफ्ते पानी दूँ?"], "nutrient": ["मेरी मिट्टी जाँच क्या कहती है?"],
           "pest_disease": ["मेरी फसल कितने दिन की है?"]},
}
COVERS = {"irrigation_plan": {"irrigation_water", "weather_forecast", "weather_past"},
          "crop_choice": {"soil_modelled", "land_cover", "market_prices", "weather_forecast", "weather_past", "irrigation_water"},
          "nutrient": {"soil_tests_npk"}}
NEXT = re.compile(r"^(Next step:|अगला कदम:)")
_SENT = re.compile(r"(?<=[.।?])\s+(?=[^\d])")


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT.split(text or "") if s.strip()]


def _short_date(iso: str, lang: str) -> str:
    from app.explain.market_answer import _day
    try:
        return _day(iso, lang)
    except (ValueError, TypeError):
        return iso


def summary_for(t: str, text: str, lang: str, entries: dict, used: dict) -> str | None:
    """One short spoken line from values already retrieved for this part (None = use the first sentence)."""
    hi = lang == "hi"
    e = entries.get(t)
    v = e.values if e is not None and getattr(e, "status", "") == "available" else None
    if t == "market_prices" and used.get(t):
        rows = used[t]["values"]["rows"]
        if not rows:
            return None
        top, low = rows[0], min(rows, key=lambda r: r["modal_price"])
        day = _short_date(top["arrival_date"], lang)
        m = lambda x: int(x) if float(x).is_integer() else x  # noqa: E731
        if len(rows) >= 2 and top is not low:
            return (f"{top['commodity']}: सबसे ऊँचा सामान्य भाव {top['market']} में ₹{m(top['modal_price'])}, सबसे कम {low['market']} में "
                    f"₹{m(low['modal_price'])} प्रति क्विंटल ({day})।" if hi else
                    f"{top['commodity']}: highest modal price ₹{m(top['modal_price'])} per quintal at {top['market']}, lowest "
                    f"₹{m(low['modal_price'])} at {low['market']} ({day}).")
        return (f"{top['commodity']}: {top['market']} में सामान्य भाव ₹{m(top['modal_price'])} प्रति क्विंटल ({day})।" if hi else
                f"{top['commodity']}: modal price ₹{m(top['modal_price'])} per quintal at {top['market']} ({day}).")
    if t == "weather_forecast" and used.get(t):
        days = used[t]["values"]["days"]
        rain = round(sum(d["precipitation_sum"] for d in days), 1)
        chance = max(d["precipitation_probability_max"] for d in days)
        lo = min(d["temperature_2m_min"] for d in days)
        hi_t = max(d["temperature_2m_max"] for d in days)
        return (f"अगले {len(days)} दिन: कुल {rain} मिमी बारिश, सबसे ज़्यादा संभावना {chance}%, तापमान {lo} से {hi_t} °C।" if hi else
                f"Next {len(days)} days: {rain} mm of rain in total, highest chance {chance}%, temperatures {lo} to {hi_t} °C.")
    if v is None:
        return None
    if t == "satellite_ndvi":
        return (f"{_short_date(v['observed_at'], lang)} की उपग्रह तस्वीर: पूरे इलाके का NDVI {round(v['ndvi_mean'], 2)} (आपका खेत नहीं)।" if hi else
                f"Satellite image of {_short_date(v['observed_at'], lang)}: NDVI {round(v['ndvi_mean'], 2)} for the whole area, not your field.")
    if t == "ndvi_dates_side_by_side":
        a, b = v["earlier"], v["later"]
        return (f"NDVI {_short_date(a['observed_at'], lang)} को {round(a['ndvi_mean'], 2)} और {_short_date(b['observed_at'], lang)} को "
                f"{round(b['ndvi_mean'], 2)} (साथ-साथ, रुझान नहीं)।" if hi else
                f"NDVI {round(a['ndvi_mean'], 2)} on {_short_date(a['observed_at'], lang)} and {round(b['ndvi_mean'], 2)} on "
                f"{_short_date(b['observed_at'], lang)}, side by side (not a trend).")
    if t == "land_cover":
        top = v["shares"][:3]
        items = ", ".join(f"{x['class_name']} {round(x['fraction'] * 100)}%" for x in top)
        return (f"ज़मीन ({v['map_year']} का नक्शा): {items}।" if hi else f"Land cover ({v['map_year']} map): {items}.")
    if t == "soil_modelled":
        p = v["properties"]
        bits = []
        if all(k in p for k in ("sand", "silt", "clay")):
            from app.explain.guidance import usda_texture
            bits.append(usda_texture(p["sand"]["value"], p["silt"]["value"], p["clay"]["value"]))
        if "phh2o" in p:
            bits.append(f"pH {p['phh2o']['value']}")
        if "soc" in p:
            bits.append((f"जैविक कार्बन {p['soc']['value']} g/kg" if hi else f"organic carbon {p['soc']['value']} g/kg"))
        return (f"मॉडल अनुमान (खेत की जाँच नहीं): {', '.join(bits)}।" if hi else
                f"Model estimate (not a field test): {', '.join(bits)}.")
    if t == "weather_past":
        vals = {x["parameter"].lower(): x for x in v["values"]}
        rain = next((x for k, x in vals.items() if "precipitation" in k), None)
        tmax = next((x for k, x in vals.items() if "maximum" in k), None)
        tmin = next((x for k, x in vals.items() if "minimum" in k), None)
        bits = [f"{rain['value']} {rain['unit']}" + (" बारिश" if hi else " rain") if rain else None,
                (f"दिन लगभग {tmax['value']} °C" if hi else f"days about {tmax['value']} °C") if tmax else None,
                (f"रातें लगभग {tmin['value']} °C" if hi else f"nights about {tmin['value']} °C") if tmin else None]
        return ((f"{v['period_start']} से {v['period_end']} (क्षेत्रीय): " if hi else f"{v['period_start']} to {v['period_end']} (regional): ")
                + ", ".join(b for b in bits if b) + ("।" if hi else "."))
    return None


def build(question: str, lang: str, segments: list[tuple[str, str]], missing: list[str], limits: list[str],
          entries: dict, used: dict, follow_up: str | None = None, classify=None) -> dict:
    hi = lang == "hi"
    lines, details, parts, nexts = [], [], [], []
    for t, text in segments:
        if not text:
            continue
        sents = sentences(text)
        step = [s for s in sents if NEXT.match(s)]
        body = [s for s in sents if not NEXT.match(s)]
        nexts += step
        short = summary_for(t, text, lang, entries, used)
        kind = KIND.get(t, "snapshot")
        if kind == "calculated" and any(x.endswith("?") for x in body):
            kind = "general"   # a clarifying question, not a calculated value: no data label
        failed = kind in ("live", "forecast") and not used.get(t)
        if failed:
            # The source did not return data: say so plainly, without a data label, all of it spoken.
            short, kind = " ".join(body), "general"
        elif short is None:
            # Guidance and field parts are already short; keep their first two sentences.
            n = 3 if KIND.get(t) == "combined" else 2 if KIND.get(t) in ("general", "field", "calculated") else 1
            short = " ".join(body[:n])
        # A clarifying question is never moved to the details: the farmer must hear it.
        for q in [x for x in body if x.endswith("?") and x not in short]:
            short = f"{short} {q}".strip()
        rest = [s for s in body if s not in short]
        label = KIND_LABEL[lang][kind]
        lines.append(f"{label}: {short}" if kind not in ("general", "combined") else short)
        if rest:
            details.append(f"{NAME[lang].get(t, t).capitalize() if not hi else NAME[lang].get(t, t)} — " + " ".join(rest))
        parts.append({"type": t, "kind": kind, "label": label, "status": "answered"})
    details += limits
    # Only what is missing, briefly; the full reason goes to details.
    miss_short = []
    for m in missing:
        mm = re.match(r"^(Not available|उपलब्ध नहीं): ([^,]+), (because|क्योंकि) (.*)$", m)
        if mm:
            miss_short.append(mm.group(2))
            details.append(m)
        else:
            lines.append(m)
    if miss_short:
        lines.append((f"अभी उपलब्ध नहीं: {', '.join(miss_short)} (कारण नीचे विवरण में)।" if hi else
                      f"Not available yet: {', '.join(miss_short)} (reasons in the details)."))
    answered = [NAME[lang].get(p["type"], p["type"]) for p in parts] + miss_short
    ack = None
    if len(answered) >= 2:
        ack = (f"आपने {len(answered)} बातें पूछीं: {', '.join(answered)}।" if hi else
               f"You asked about {len(answered)} things: {', '.join(answered)}.")
    numbered = [f"{i}) {x}" for i, x in enumerate(lines, 1)] if len(lines) >= 2 else lines
    step = list(dict.fromkeys(nexts))[:1]
    text = "\n".join(x for x in [ack, *numbered, *step] if x)
    asked = {p["type"] for p in parts}
    for p in list(asked):  # combined parts already include these topics
        asked |= COVERS.get(p, set())
    sugg = []
    for p in parts:
        for q in FOLLOW[lang].get(p["type"], []):
            if q not in sugg:
                sugg.append(q)
    if classify is not None:  # never suggest what this answer already covered
        sugg = [q for q in sugg if not (set(classify(q)) and set(classify(q)) <= asked)]
    sugg = sugg[:3]
    if follow_up == "commodity":
        sugg = (["धान", "आलू", "प्याज"] if hi else ["Paddy", "Potato", "Onion"])
    return {"answer_text": text, "details": details, "parts": parts,
            "suggestions": [{"id": f"s{i}", "text": q} for i, q in enumerate(sugg)], "asked": sorted(asked)}
