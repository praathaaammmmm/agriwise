"""Grounded answers for real-data mode (PLAN.md 5e; GUARDRAILS §3, §5, §6).

Flow: question (after C1) → data types (local LLM classifier, keyword fallback) → registry
entries → ALL wording from deterministic templates using only verified snapshot values →
"not available" and limitation sentences added by code. The LLM never writes answer text
(decided 2026-11-29: speed and wording accuracy).

No number, date or claim reaches the farmer unless it is in the registry facts. Unavailable
data types are stated plainly; their values are never estimated. No advice, forecasts,
field-level or causal claims. Question text is never stored or logged here.
Hindi text is a draft translation and needs review by a fluent speaker.
"""

from __future__ import annotations

import re

from app.domain import data_registry as reg

# --- interpretation (fallback) ---------------------------------------------------------------

KEYWORDS = {
    "satellite_ndvi": ["हरियाली", "hariyali", "greenery", "greenness", "ndvi", "satellite", "उपग्रह",
                       "सैटेलाइट", "earth engine", "google earth engine", "gee", "उपग्रह डेटा", "सैटेलाइट डेटा", "upgrah"],
    "ndvi_dates_side_by_side": ["पहले", "तुलना", "compare", "comparison", "before", "change", "बदला"],
    "land_cover": ["ज़मीन", "जमीन", "land cover", "cropland", "पेड़", "trees", "buildings"],
    "soil_modelled": ["मिट्टी", "मिटटी", "mitti", "soil", "carbon", "कार्बन", "nitrogen", "नाइट्रोजन", "clay", "sand", "cec"],
    "weather_past": ["मौसम", "बारिश", "वर्षा", "तापमान", "गर्मी", "ठंड", "mausam", "barish", "baarish", "weather",
                     "rain", "rainfall", "temperature", "temp"],
    "weather_forecast": ["कल", "आने वाले", "पूर्वानुमान", "forecast", "tomorrow", "next week", "will it rain", "next few days",
                         "coming days", "agle", "अगले", "rahega", "रहेगा", "होगी", "hogi", "will rain"],
    "market_prices": ["मंडी", "भाव", "दाम", "कीमत", "mandi", "bhav", "price", "prices", "rate"],
    "district_yield": ["पैदावार", "उपज", "उत्पादन", "upaj", "paidawar", "yield", "production"],
    "crop_type": ["कौन सी फसल", "kaun si fasal", "which crop", "crop type"],
    # Only real "when to sow / harvest" questions; "I sowed" or "was sown" are statements, not calendar requests.
    "crop_calendar": ["when to sow", "when should i sow", "when do i sow", "sowing time", "sowing window", "best time to sow",
                      "when to harvest", "harvest time", "crop calendar", "calendar", "बुवाई का समय", "बुवाई कब", "कब बोएँ",
                      "कब बोना", "कब बोते", "कब बो", "kab bo", "kab bote", "kab boye", "buvai kab", "कटाई कब", "कब काट",
                      "kab katai", "katai kab"],
    "irrigation_water": ["पानी", "सिंचाई", "paani", "pani", "sinchai", "water", "irrigation", "irrigate"],
    "soil_tests_npk": ["खाद", "यूरिया", "डीएपी", "फॉस्फोरस", "पोटाश", "पोटैशियम", "khad", "urea", "dap", "npk",
                       "phosphorus", "potassium", "potash", "fertilizer", "fertiliser", "soil test", "soil report",
                       "lab report", "मिट्टी की जाँच", "मिट्टी जाँच", "mitti ki jaanch", "mitti jaanch"],
}
ADVICE_WORDS = ["क्या करूँ", "क्या करें", "चाहिए", "डालूँ", "डालें", "डालना", "should", "what to do", "what should",
                "kya karu", "kya karen", "kya karna", "chahiye", "daalu", "daalna", "recommend", "advice", "advise",
                "how much fertilizer", "how much urea", "how much water should"]


def _has(text: str, words: list[str]) -> bool:
    low = text.lower()
    for w in words:
        if re.search(r"[a-z]", w):
            if re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low):
                return True
        elif w in text:
            return True
    return False


# Generic crop words and green leaves are not satellite questions. Require a clear satellite,
# imagery or greenness reference before attaching an NDVI answer or card.
CROP_DOING = ["how is my crop", "how is the crop", "crop growing", "crops growing", "how are my crops", "how does my crop",
              "crop doing", "crop looking", "fasal kaisi", "फसल कैसी", "फ़सल कैसी", "फसल कैसे", "फसल की हालत", "hariyali"]
SAT_EXPLICIT = ["satellite", "उपग्रह", "सैटेलाइट", "upgrah", "ndvi", "greenery", "greenness", "हरियाली", "hariyali",
                "sentinel", "earth engine", "google earth engine", "gee", "satellite image", "उपग्रह तस्वीर"]
PAST_WORDS = ["last", "past", "previous", "so far", "history", "fell", "pichhle", "pichhli", "पिछले", "पिछली",
              "बीते", "हुई", "hui", "gayi"]


def interpret_keywords(question: str) -> list[str]:
    out = [t for t in reg.DATA_TYPES if _has(question, KEYWORDS.get(t, []))]
    # "soil test" asks for the farmer's own lab result, not the modelled area estimate, unless the
    # farmer also asks about the soil generally (checked with the test phrases removed).
    if "soil_tests_npk" in out and "soil_modelled" in out:
        rest = question
        for w in ("soil test", "soil-test", "मिट्टी की जाँच", "मिट्टी जाँच", "mitti ki jaanch", "mitti jaanch"):
            rest = rest.replace(w, " ").replace(w.title(), " ")
        if not _has(rest, KEYWORDS["soil_modelled"]):
            out.remove("soil_modelled")
    # "weather forecast" is about coming days; past weather only when the farmer asks about the past.
    if "weather_forecast" in out and "weather_past" in out and not _has(question, PAST_WORDS):
        out.remove("weather_past")
    if _has(question, ADVICE_WORDS):
        out.append("_advice")
    return out


# --- wording ---------------------------------------------------------------------------------

SOIL_NAMES = {
    "en": {"soc": "organic carbon", "nitrogen": "total nitrogen", "clay": "clay", "sand": "sand", "silt": "silt",
           "cec": "cation exchange capacity (CEC)", "phh2o": "pH"},
    "hi": {"soc": "जैविक कार्बन", "nitrogen": "कुल नाइट्रोजन", "clay": "चिकनी मिट्टी (clay)", "sand": "रेत (sand)",
           "silt": "गाद (silt)", "cec": "धनायन विनिमय क्षमता (CEC)", "phh2o": "pH"},
}
TYPE_NAMES = {
    "en": {"satellite_ndvi": "satellite greenery (NDVI)", "ndvi_dates_side_by_side": "greenery on two dates",
           "land_cover": "land-cover share", "soil_modelled": "modelled soil estimates",
           "weather_past": "past weather", "weather_forecast": "weather forecasts", "market_prices": "mandi prices",
           "district_yield": "district yield", "crop_type": "crop type", "irrigation_water": "irrigation or water data",
           "soil_tests_npk": "measured soil tests, phosphorus or potassium (NPK)",
           "crop_calendar": "an official crop calendar"},
    "hi": {"satellite_ndvi": "उपग्रह से हरियाली (NDVI)", "ndvi_dates_side_by_side": "दो तारीखों की हरियाली",
           "land_cover": "ज़मीन के उपयोग का हिस्सा", "soil_modelled": "मिट्टी के मॉडल अनुमान",
           "weather_past": "पिछला मौसम", "weather_forecast": "मौसम का पूर्वानुमान", "market_prices": "मंडी भाव",
           "district_yield": "ज़िले की पैदावार", "crop_type": "फसल का प्रकार", "irrigation_water": "सिंचाई या पानी की जानकारी",
           "soil_tests_npk": "मिट्टी की जाँच, फॉस्फोरस या पोटाश (NPK)",
           "crop_calendar": "आधिकारिक फसल कैलेंडर"},
}
REASON_TEXT = {
    "en": {"UNDER_REVIEW": "its processing is still being checked", "NO_VERIFIED_SOURCE": "no verified source is connected yet",
           "NO_OPEN_SOURCE": "no open source exists for this area", "NO_INTEGRATED_SOURCE": "no source is connected yet",
           "OUT_OF_SCOPE": "AgriWise only reports past data", "NOT_IN_SNAPSHOT": "it could not be verified for this area",
           "NOT_IN_DEMO": "it is not part of this demo",
           "SOURCE_OUTDATED": "the official district dataset found ends in 2012 and does not state its units",
           "NEEDS_FIELD_DATA": "it must come from your own field: add it under My farm"},
    "hi": {"UNDER_REVIEW": "इसकी जाँच अभी चल रही है", "NO_VERIFIED_SOURCE": "अभी कोई जाँचा हुआ स्रोत नहीं जुड़ा है",
           "NO_OPEN_SOURCE": "इस इलाके के लिए कोई खुला स्रोत नहीं है", "NO_INTEGRATED_SOURCE": "अभी कोई स्रोत नहीं जुड़ा है",
           "OUT_OF_SCOPE": "AgriWise सिर्फ़ पिछला डेटा बताता है", "NOT_IN_SNAPSHOT": "इस इलाके के लिए इसकी पुष्टि नहीं हो सकी",
           "NOT_IN_DEMO": "यह इस डेमो का हिस्सा नहीं है",
           "SOURCE_OUTDATED": "मिला हुआ आधिकारिक ज़िला डेटा 2012 पर खत्म होता है और उसमें इकाई नहीं दी गई",
           "NEEDS_FIELD_DATA": "यह आपके अपने खेत से आता है: इसे मेरा खेत में जोड़ें"},
}
TEXT = {
    "en": {
        "area": "This is about an approximate area around {village}, not your field.",
        "soil": "Modelled soil estimates for the top 0–5 cm ({source_short}, 250 m grid, median): {items}.",
        "soil_note": "These are model estimates, not a soil test of your field.",
        "weather": "Past weather from {start} to {end} ({source_short}): {items}.",
        "weather_note": "This is a coarse regional estimate of past days (about a 50 km grid), not a forecast.",
        "satellite": "Sentinel-2 information for the approximate {village} area: image date {date}; NDVI {ndvi}; {valid}% valid pixels and {cloud}% cloud cover. Source: {source}. {credit}",
        "satellite_note": "NDVI is a vegetation indicator for this approximate area. It does not prove crop health or describe an individual field.",
        "land_cover": "Land cover of the approximate {village} area from ESA WorldCover {year} (10 m map, via Google Earth Engine): {items}. The map is from {year}, not current.",
        "ndvi_pair": "Sentinel-2 NDVI for the approximate {village} area on two dates, side by side: {a_date}: {a}; {b_date}: {b}. This is not a validated trend and not a sign of crop health.",
        "satellite_none": "No real Sentinel-2 observation is available yet for the approximate {village} area.",
        "na": "Not available: {name}, because {reason}.",
        "advice": "AgriWise does not give advice. For decisions about your field, check it in person or ask your Krishi Vigyan Kendra.",
        "nothing": "I can tell you about modelled soil estimates and recent past weather for the {village} area. Please ask about one of these.",
        "rain": "rain {v} mm in total", "tmax": "average daily maximum {v} °C", "tmin": "average daily minimum {v} °C",
    },
    "hi": {
        "area": "यह {village} के आसपास के अनुमानित इलाके की जानकारी है, आपके खेत की नहीं।",
        "soil": "ऊपर की 0–5 सेमी मिट्टी के मॉडल अनुमान ({source_short}, 250 मीटर ग्रिड, माध्यिका): {items}।",
        "soil_note": "ये मॉडल के अनुमान हैं, आपके खेत की मिट्टी की जाँच नहीं।",
        "weather": "{start} से {end} तक का पिछला मौसम ({source_short}): {items}।",
        "weather_note": "यह पिछले दिनों का मोटा क्षेत्रीय अनुमान है (लगभग 50 किमी ग्रिड), पूर्वानुमान नहीं।",
        "satellite": "{village} के आसपास के अनुमानित इलाके के लिए Sentinel-2 जानकारी: चित्र की तारीख {date}; NDVI {ndvi}; {valid}% मान्य पिक्सेल और {cloud}% बादल आवरण। स्रोत: {source}। {credit}",
        "satellite_note": "NDVI इस अनुमानित इलाके का वनस्पति संकेतक है। इससे फसल की सेहत साबित नहीं होती और न ही किसी एक खेत का वर्णन होता है।",
        "land_cover": "{village} के अनुमानित इलाके में ज़मीन का उपयोग, ESA WorldCover {year} (10 मीटर नक्शा, Google Earth Engine से): {items}। यह नक्शा {year} का है, आज का नहीं।",
        "ndvi_pair": "{village} के अनुमानित इलाके का Sentinel-2 NDVI, दो तारीखें साथ-साथ: {a_date}: {a}; {b_date}: {b}। यह जाँचा हुआ रुझान या फसल की सेहत का संकेत नहीं है।",
        "satellite_none": "{village} के आसपास के अनुमानित इलाके के लिए अभी कोई वास्तविक Sentinel-2 अवलोकन उपलब्ध नहीं है।",
        "na": "उपलब्ध नहीं: {name}, क्योंकि {reason}।",
        "advice": "AgriWise सलाह नहीं देता। अपने खेत के फैसलों के लिए खेत खुद देखें या अपने कृषि विज्ञान केंद्र से पूछें।",
        "nothing": "मैं {village} इलाके की मिट्टी के मॉडल अनुमान और हाल का पिछला मौसम बता सकता हूँ। कृपया इनमें से किसी के बारे में पूछें।",
        "rain": "कुल बारिश {v} मिमी", "tmax": "औसत दैनिक अधिकतम तापमान {v} °C", "tmin": "औसत दैनिक न्यूनतम तापमान {v} °C",
    },
}
SOURCE_SHORT = {"soil_modelled": "ISRIC SoilGrids", "weather_past": "NASA POWER"}
ANSWERABLE = ("soil_modelled", "weather_past", "satellite_ndvi", "land_cover", "ndvi_dates_side_by_side")


def _weather_items(entry: reg.Entry, lang: str) -> list[str]:
    items = []
    for v in entry.values["values"]:
        p = v["parameter"].lower()
        key = "rain" if "precipitation" in p else "tmax" if "maximum" in p else "tmin" if "minimum" in p else None
        if key:
            items.append(TEXT[lang][key].format(v=v["value"]))
    return items


def template_text(entries: dict[str, reg.Entry], requested: list[str], lang: str, village: str) -> str:
    parts = []
    for t in requested:
        e = entries.get(t)
        if not e or e.status != "available" or t not in ANSWERABLE:
            continue
        if t == "soil_modelled":
            items = ", ".join(f'{SOIL_NAMES[lang].get(k, k)} {p["value"]} {p["unit"]}'
                              for k, p in e.values["properties"].items())
            parts.append(TEXT[lang]["soil"].format(source_short=SOURCE_SHORT[t], items=items))
        elif t == "weather_past":
            parts.append(TEXT[lang]["weather"].format(start=e.values["period_start"], end=e.values["period_end"],
                                                      source_short=SOURCE_SHORT[t],
                                                      items=", ".join(_weather_items(e, lang))))
        elif t == "land_cover":
            items = ", ".join(f'{x["class_name"]} {round(x["fraction"] * 100)}%' if x["fraction"] >= 0.01
                              else f'{x["class_name"]} <1%' for x in e.values["shares"])
            parts.append(TEXT[lang]["land_cover"].format(village=village, year=e.values["map_year"], items=items))
        elif t == "ndvi_dates_side_by_side":
            a, b = e.values["earlier"], e.values["later"]
            parts.append(TEXT[lang]["ndvi_pair"].format(village=village, a_date=a["observed_at"], a=a["ndvi_mean"],
                                                        b_date=b["observed_at"], b=b["ndvi_mean"]))
        elif t == "satellite_ndvi":
            parts.append(TEXT[lang]["satellite"].format(
                village=village, date=e.values["observed_at"], ndvi=e.values["ndvi_mean"],
                valid=round(e.values["valid_pixel_fraction"] * 100), cloud=round(e.values["cloud_fraction"] * 100),
                source=e.source, credit=e.credit,
            ))
    return " ".join(parts)


def fixed_sentences(entries: dict[str, reg.Entry], requested: list[str], lang: str, village: str,
                    advice: bool) -> tuple[list[str], list[str]]:
    """(limitation sentences, not-available sentences), always added by code."""
    limits, missing = [], []
    answered = [t for t in requested if entries.get(t) and entries[t].status == "available" and t in ANSWERABLE]
    if answered:
        limits.append(TEXT[lang]["area"].format(village=village))
    if "soil_modelled" in answered:
        limits.append(TEXT[lang]["soil_note"])
    if "weather_past" in answered:
        limits.append(TEXT[lang]["weather_note"])
    if "satellite_ndvi" in answered:
        limits.append(TEXT[lang]["satellite_note"])
    for t in requested:
        e = entries.get(t)
        if e and (e.status != "available" or t not in ANSWERABLE):
            if t == "satellite_ndvi" and (e.reason or "NOT_IN_SNAPSHOT") == "NOT_IN_SNAPSHOT":
                missing.append(TEXT[lang]["satellite_none"].format(village=village))
            else:
                reason = e.reason or "NOT_IN_SNAPSHOT"
                missing.append(TEXT[lang]["na"].format(name=TYPE_NAMES[lang][t],
                                                        reason=REASON_TEXT[lang].get(reason, REASON_TEXT[lang]["NOT_IN_SNAPSHOT"])))
    if advice:
        missing.append(TEXT[lang]["advice"])
    return limits, missing


# --- assemble ---------------------------------------------------------------------------------

def _first_pos(question: str, t: str) -> int:
    low = question.lower()
    hits = [low.find(w.lower()) for w in KEYWORDS.get(t, []) if w and low.find(w.lower()) >= 0]
    if t == "market_prices" and not hits:
        # Crop names position the price part only when no price word is present ("paddy?").
        from app.providers.market.datagov import COMMODITY_WORDS
        hits += [low.find(w.lower()) for ws in COMMODITY_WORDS.values() for w in ws if low.find(w.lower()) >= 0]
    return min(hits) if hits else len(low) + 1


def _question_order(question: str, types: list[str]) -> list[str]:
    """Order requested data types by where the farmer first mentioned them (unmentioned ones last)."""
    low = question.lower()

    def pos(t: str) -> int:
        hits = [low.find(w.lower()) for w in KEYWORDS.get(t, []) if w and low.find(w.lower()) >= 0]
        return min(hits) if hits else len(low) + 1
    return sorted(types, key=pos)


def answer(question: str, lang: str, entries_list: list[reg.Entry], village: str, llm=None, market=None,
           forecast=None, field=None, snapshot=None, context=None, today=None) -> dict:
    entries = {e.data_type: e for e in entries_list}
    keyword_requested = interpret_keywords(question)
    from app.explain import guidance
    kinds = guidance.detect(question)
    requested, method = keyword_requested, "intent" if kinds else "keywords"
    # Specific answer handlers own interpretation of their topic. Calling a broad classifier as
    # well caused one crop-health question to balloon into weather, soil, irrigation and crop type.
    # For unfamiliar wording, ask the model for at most one topic; explicit multi-part keywords
    # remain anchored to the words the farmer actually used.
    if llm is not None and not kinds and not keyword_requested:
        try:
            llm_requested = llm.interpret(question, list(reg.DATA_TYPES))
            if llm_requested:
                requested, method = list(llm_requested[:1]), "llm_classify"
        except Exception:  # noqa: BLE001 - any LLM failure falls back to keywords
            pass
    # The no-advice notice appears only for explicit advice requests (deterministic phrases).
    advice = _has(question, ADVICE_WORDS)
    requested = _question_order(question, [t for t in dict.fromkeys(requested) if t in reg.DATA_TYPES])

    # Broader questions (crop choice, growth stage, irrigation planning, pests, nutrients) answered by
    # combining facts; they replace the narrower data type that would only repeat part of them.
    covers = {"crop_choice": ("crop_type",), "irrigation_plan": ("irrigation_water",), "nutrient": ("soil_tests_npk",),
              "growth_stage": ("crop_calendar", "crop_type"), "crop_health": ("crop_type",)}
    for k in kinds:
        requested = [t for t in requested if t not in covers.get(k, ())]
    # Satellite types matched only by generic words ("crop", "compare", "before") give way to the
    # other parts of the question unless the farmer explicitly asks about the satellite or greenness.
    others = [t for t in requested if t not in ("satellite_ndvi", "ndvi_dates_side_by_side")]
    if (kinds or others or not _has(question, CROP_DOING)) and not _has(question, SAT_EXPLICIT):
        requested = others
    if kinds:
        advice = False  # each handler states what AgriWise can and cannot advise, with a next step
    # A follow-up with no new topic ("and in Kaithal?", "why?") continues the previous real-data topics.
    raw_topics = (context or {}).get("topics") if isinstance(context, dict) else None
    prev = [t for t in (raw_topics if isinstance(raw_topics, list) else [])[:4]
            if isinstance(t, str) and (t in reg.DATA_TYPES or t in guidance.KINDS)]
    if not requested and not kinds and prev and len(question.split()) <= 6:
        requested = [t for t in prev if t in reg.DATA_TYPES]
        kinds = [t for t in prev if t in guidance.KINDS]
    # A crop named on its own (a reply to "which crop?") continues the mandi-price question.
    if market is not None and not requested:
        from app.providers.market.datagov import asked_commodities
        if asked_commodities(question) and not kinds:
            requested = ["market_prices"]
    # Live sources and the farmer's own field measurements are answered separately, in the farmer's order.
    extra_parts: list[dict] = []
    if "weather_forecast" in requested and forecast is not None:
        from app.explain import forecast_answer
        extra_parts.append(forecast_answer.answer(question, lang, forecast) | {"_type": "weather_forecast"})
        requested = [t for t in requested if t != "weather_forecast"]
    from app.explain import field_answer
    for t, fn in (("soil_tests_npk", field_answer.soil), ("irrigation_water", field_answer.irrigation)):
        if t in requested:
            extra_parts.append(fn(field, lang) | {"_type": t})
            requested = [x for x in requested if x != t]
    market_part = None
    if "market_prices" in requested and market is not None:
        from app.explain import market_answer
        market_part = market_answer.answer(question, lang, market)
        requested = [t for t in requested if t != "market_prices"]

    # Each part in the order the farmer asked: snapshot templates, live sources and own measurements.
    segments = [(t, template_text(entries, [t], lang, village)) for t in requested]
    if market_part:
        segments.append(("market_prices", market_part["text"]))
    segments += [(part["_type"], part["text"]) for part in extra_parts]
    guide_parts = []
    for k in kinds:
        if k == "crop_health":
            g = guidance.crop_health(question, lang, snapshot, field, market, forecast) | {"_type": k}
        elif k in ("growth_stage", "irrigation_plan", "crop_choice"):
            g = guidance.HANDLERS[k](question, lang, snapshot, field, market, forecast, today=today) | {"_type": k}
        else:
            g = guidance.HANDLERS[k](question, lang, snapshot, field, market, forecast) | {"_type": k}
        guide_parts.append(g)
        segments.append((k, g["text"]))
    pos = {t: guidance.position(question, t) for t in kinds}
    base = {t: _first_pos(question, t) for t, _ in segments if t not in pos}
    base.update(pos)
    order = {t: base.get(t, 10_000) for t, _ in segments}
    body = " ".join(text for t, text in sorted(segments, key=lambda x: order.get(x[0], 10_000)) if text)
    limits, missing = fixed_sentences(entries, requested, lang, village, advice)
    if not body and not missing:
        body = TEXT[lang]["nothing"].format(village=village)
    text = " ".join(p for p in [body, *limits, *missing] if p)
    # Conversation flow: short spoken/written answer per part in order, details for the screen.
    from app.explain import flow
    ordered = [(t, x) for t, x in sorted(segments, key=lambda x: order.get(x[0], 10_000)) if x]
    used_by_type = {d["data_type"]: d for d in (market_part or {}).get("entry") and [market_part["entry"]] or []}
    used_by_type.update({p["_type"]: p["entry"] for p in extra_parts if p.get("entry")})
    fu_now = (market_part or {}).get("follow_up") or next((g.get("follow_up") for g in guide_parts if g.get("follow_up")), None)

    def _classify(q: str) -> list[str]:
        return [t for t in interpret_keywords(q) if not t.startswith("_")] + guidance.detect(q)
    shaped = flow.build(question, lang, ordered, missing, limits, entries, used_by_type, fu_now, classify=_classify)
    shaped["details"] = [g["detail"] for g in guide_parts if g.get("detail")] + shaped["details"]
    text = shaped["answer_text"] or text
    # Optional: the local LLM rewrites the same facts more naturally; used only if it passes the verifier.
    facts = [x for _, x in sorted(segments, key=lambda x: order.get(x[0], 10_000)) if x] + limits + missing
    compose_method = "template"
    if llm is not None and hasattr(llm, "_chat") and facts:
        from app.explain import compose
        text, compose_method = compose.maybe_compose(llm, question, lang, facts, text)
    elif llm is not None and hasattr(llm, "_chat") and not ordered and not missing:
        # Open-ended model answers are available when no integrated-data intent matches. The
        # local model may use general knowledge, but must not claim current or field-specific data.
        from app.explain import compose
        text, compose_method = compose.answer_general(llm, question, lang, text)
        shaped["answer_text"] = text

    data_used = [entries[t].as_dict() for t in requested
                 if t in entries and entries[t].status == "available" and t in ANSWERABLE]
    if any(g["_type"] == "crop_health" and g.get("uses_satellite") for g in guide_parts):
        sat = entries.get("satellite_ndvi")
        if sat and sat.status == "available" and not any(d["data_type"] == "satellite_ndvi" for d in data_used):
            data_used.append(sat.as_dict())
    not_available = [{"data_type": t, "reason": entries[t].reason or "NOT_IN_SNAPSHOT"} for t in requested
                     if t in entries and not (entries[t].status == "available" and t in ANSWERABLE)]
    if market_part:
        if market_part.get("entry"):
            data_used.append(market_part["entry"])
        elif market_part.get("reason"):
            not_available.append({"data_type": "market_prices", "reason": market_part["reason"]})
    for part in extra_parts:
        if part.get("entry"):
            data_used.append(part["entry"])
        elif part.get("reason"):
            not_available.append({"data_type": part["_type"], "reason": part["reason"]})
    out = {"answer_text": text, "details": shaped["details"], "parts": shaped["parts"], "suggestions": shaped["suggestions"],
           "cards": [g["card"] for g in guide_parts if g.get("card")],
           "data_used": data_used, "not_available": not_available,
           "method": method if compose_method == "template" else f"{method}+{compose_method}",
           "context": {"topics": (list(dict.fromkeys([t for t, _ in segments])) or prev)[:4], "reply_language": lang}}
    fu = next((g["follow_up"] for g in guide_parts if g.get("follow_up")), None)
    if fu:
        out["follow_up"] = fu
    if market_part and market_part.get("follow_up"):
        out["follow_up"] = market_part["follow_up"]
    return out
