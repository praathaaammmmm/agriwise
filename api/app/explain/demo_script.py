"""Deterministic demo conversation for the recorded walkthrough (real-data mode).

Only the exact prompts below (English or Hindi, case/punctuation-insensitive) are answered here; anything
else goes through the normal answer pipeline. The LLM is never used. Each answer combines:
  - REAL data, labelled as such: the verified Karnal crop-area ranking, live Agmarknet rows, the validated
    area snapshot (Sentinel-2 NDVI, SoilGrids), the live Open-Meteo forecast, and date arithmetic;
  - DEMO SCENARIO values, always labelled: the demo field's stated criteria and the irrigation inputs.
Demo values are never written to any farmer record. No price, subsidy, trend, yield, profit or field
measurement is invented; when a real source is unavailable the answer says so.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from app.explain import crop_age, crop_options, irrigation

DEMO_FIELD_LABEL = {"en": "Demo scenario field — a new Haryana (Karnal district) Rabi field with no crop history",
                    "hi": "डेमो परिदृश्य खेत — हरियाणा (करनाल ज़िला) का नया रबी खेत, कोई पिछली फसल दर्ज नहीं"}
DEMO_CRITERIA = {"water": "medium", "labour": "medium", "budget": "medium", "risk": "medium", "market_access": "medium"}
DEMO_IRRIGATION = {"days_since_watering": 5, "applied_mm": 50.0, "tube_cm": -17.0, "crop_stage": "vegetative", "et0_mm_per_day": 2.5}

# id -> (English prompt, Hindi prompt)
PROMPTS = {
    "recs": ("I’m choosing a crop for this Rabi season. Give me three different options for my farm: the familiar, easiest option; a higher-value option that needs more effort; and one with a current market opportunity or a verified scheme. Explain the trade-offs.",
             "मैं इस रबी मौसम के लिए फसल चुन रहा हूँ। मेरे खेत के लिए तीन अलग विकल्प दीजिए: जानी-पहचानी आसान फसल; ज़्यादा मेहनत वाली ज़्यादा मूल्य की फसल; और एक जिसमें अभी बाज़ार का अवसर या जाँची हुई योजना हो। फायदे-नुकसान समझाइए।"),
    "why_wheat": ("Why wheat for the first option—what local evidence supports it?", "पहले विकल्प में गेहूँ क्यों—कौन सा स्थानीय सबूत इसका समर्थन करता है?"),
    "higher_value": ("I can manage extra work. What would I need to try the higher-value option?", "मैं ज़्यादा मेहनत कर सकता हूँ। ज़्यादा मूल्य वाला विकल्प आज़माने के लिए मुझे क्या चाहिए?"),
    "mandi_plant": ("This crop has a good mandi price today. Does that mean I should plant it?", "इस फसल का आज मंडी भाव अच्छा है। क्या इसका मतलब है कि मुझे इसे लगाना चाहिए?"),
    "water_limited": ("What would change if water were limited?", "अगर पानी कम हो तो क्या बदलेगा?"),
    "irrigate": ("I watered my paddy five days ago. Should I water again?", "मैंने पाँच दिन पहले धान में पानी दिया था। क्या फिर से पानी दूँ?"),
    "tube": ("The tube reads minus 17 centimetres and the crop is vegetative. How did you reach that decision?",
             "नली में माइनस 17 सेंटीमीटर दिख रहा है और फसल बढ़वार की अवस्था में है। आपने यह फैसला कैसे किया?"),
    "satellite": ("Does the satellite image prove my crop is healthy?", "क्या उपग्रह की तस्वीर साबित करती है कि मेरी फसल स्वस्थ है?"),
    "soil": ("What does the soil information tell us about water holding—and what can’t it tell us?",
             "मिट्टी की जानकारी पानी रोकने के बारे में क्या बताती है—और क्या नहीं बता सकती?"),
    "forecast": ("The forecast shows little rain this week. How should I use that information?",
                 "पूर्वानुमान में इस हफ्ते कम बारिश है। मैं इस जानकारी का कैसे उपयोग करूँ?"),
    "wheat_age": ("I sowed wheat on 1 November. How old is it?", "मैंने 1 नवंबर को गेहूँ बोया। यह कितने दिन का है?"),
    # follow-ups
    "fu_budget": ("What if my budget is low?", "अगर मेरा बजट कम हो तो?"),
    "fu_trend": ("Is that a trend or just today’s price?", "क्या यह रुझान है या सिर्फ़ आज का भाव?"),
    "fu_tomorrow": ("What measurement should I check tomorrow?", "कल मुझे कौन सी माप देखनी चाहिए?"),
    "fu_symptoms": ("What symptoms should I look for on the plants?", "पौधों पर मुझे कौन से लक्षण देखने चाहिए?"),
}
MAIN_ORDER = ["recs", "why_wheat", "higher_value", "mandi_plant", "water_limited", "irrigate", "tube", "satellite", "soil", "forecast", "wheat_age"]
FOLLOW = {"recs": ["fu_budget", "why_wheat", "higher_value"], "why_wheat": ["higher_value", "fu_budget"],
          "higher_value": ["mandi_plant", "water_limited"], "mandi_plant": ["fu_trend", "water_limited"], "fu_trend": ["water_limited"],
          "water_limited": ["fu_budget", "irrigate"], "fu_budget": ["water_limited", "why_wheat"], "irrigate": ["tube"],
          "tube": ["fu_tomorrow", "satellite"], "fu_tomorrow": ["satellite"], "satellite": ["fu_symptoms", "soil"],
          "fu_symptoms": ["soil"], "soil": ["forecast"], "forecast": ["wheat_age"], "wheat_age": ["recs"]}


def _norm(t: str) -> str:
    t = t.lower().replace("’", "'").replace("—", " ").replace("–", " ")
    return re.sub(r"\s+", " ", re.sub(r"[^\wऀ-ॿ' ]+", " ", t)).strip()


_INDEX = {_norm(txt): pid for pid, pair in PROMPTS.items() for txt in pair}


def match(question: str) -> str | None:
    return _INDEX.get(_norm(question or ""))


def prompt_list(lang: str) -> dict:
    i = 1 if lang == "hi" else 0
    return {"main": [{"id": p, "text": PROMPTS[p][i]} for p in MAIN_ORDER],
            "follow_ups": [{"id": p, "text": PROMPTS[p][i]} for p in PROMPTS if p.startswith("fu_")]}


def _sugg(pid: str, lang: str) -> list[dict]:
    i = 1 if lang == "hi" else 0
    return [{"id": f, "text": PROMPTS[f][i]} for f in FOLLOW.get(pid, [])]


def _demo_recs(lang: str, today: date, market_rows: list, criteria: dict | None = None) -> dict:
    return crop_options.recommend(lang, criteria or DEMO_CRITERIA, today, previous_crop=None, market_rows=market_rows,
                                  market_meta={"source": "Agmarknet via data.gov.in (real published records)"}, scenario=True,
                                  district=("Haryana", "Karnal"))


def _option(recs: dict, role: str) -> dict | None:
    return next((o for o in recs.get("options", []) if o["role"] == role and o.get("crop")), None)


def answer(pid: str, lang: str, today: date | None = None, snapshot: dict | None = None, market=None, forecast=None) -> dict:
    today = today or date.today()
    hi = lang == "hi"
    rows, mmeta = [], None
    if market is not None:
        try:
            m = market.latest(); rows, mmeta = m["rows"], m
        except Exception:  # noqa: BLE001 - shown as unavailable, never replaced
            rows = []
    sec = (snapshot or {}).get("sections", {})
    out = {"demo_script": True, "prompt_id": pid, "cards": [], "data_used": [], "details": [], "parts": [], "suggestions": _sugg(pid, lang)}

    def part(kind, label):
        out["parts"].append({"type": pid, "kind": kind, "label": label, "status": "answered"})

    if pid in ("recs", "fu_budget", "water_limited"):
        crit = dict(DEMO_CRITERIA)
        if pid == "fu_budget":
            crit["budget"] = "low"
        if pid == "water_limited":
            crit["water"] = "low"
        r = _demo_recs(lang, today, rows, crit)
        out["cards"].append({"type": "crop_options", **r})
        a, b, c = _option(r, "A"), _option(r, "B"), _option(r, "C")
        names = lambda o: o["crop_name"] if o else ("—")  # noqa: E731
        if pid == "recs":
            text = (f"इस डेमो खेत के लिए तीन विकल्प: पहला {names(a)} — यहाँ सबसे आम रबी फसल, सबसे कम मेहनत। दूसरा {names(b)} — ज़्यादा मूल्य की संभावना, पर ज़्यादा मेहनत, लागत और पक्का खरीदार चाहिए। "
                    f"तीसरा {names(c)} — आज की मंडी में दर्ज भाव के आधार पर, यह सिर्फ़ आज की तस्वीर है। कोई योजना जाँची नहीं जा सकी। स्कोर सिर्फ़ डेमो मानदंडों से मेल दिखाते हैं, सफलता की संभावना नहीं।" if hi else
                    f"Three options for this demo field. First, {names(a)}: the most common Rabi crop here and the least effort. Second, {names(b)}: possibly higher value, but more labour, investment and a reliable buyer. "
                    f"Third, {names(c)}: based on today's recorded mandi price, which is only a snapshot. No scheme could be verified. The scores only show the match to the demo criteria, not a chance of success."
                    if c else
                    f"Two options for this demo field: {names(a)}, the most common Rabi crop here and the least effort; and {names(b)}, possibly higher value but with more labour, investment and a buyer needed. "
                    f"No current mandi record was available for a third, market option, and no scheme could be verified. Scores only show the match to the demo criteria.")
        elif pid == "fu_budget":
            text = (f"कम बजट में भी पहला विकल्प {names(a)} रहता है; ज़्यादा लागत वाले विकल्प का स्कोर घटता है ({names(b)}: {b['score_percent'] if b else '—'}%)। " if hi else
                    f"With a low budget the familiar option is still {names(a)}; the higher-investment option scores lower ({names(b)}: {b['score_percent'] if b else '—'}% match). ") + \
                (("स्कोर डेमो मानदंडों से मेल हैं, सफलता की संभावना नहीं।" if hi else "Scores are matches to the demo criteria, not chances of success."))
        else:
            text = (f"पानी कम होने पर कम पानी वाली फसलें ऊपर आती हैं: पहला विकल्प अब {names(a)} है। गेहूँ को मध्यम पानी चाहिए, इसलिए उसका मेल घटता है। "
                    f"यह डेमो मानदंडों पर आधारित है; असली फैसले के लिए अपने पानी के स्रोत और कृषि विज्ञान केंद्र की सलाह देखें।" if hi else
                    f"With limited water, lower-water crops move up: the familiar option becomes {names(a)}. Wheat needs medium water, so its match drops. "
                    f"This uses the demo criteria; for a real decision, check your water source and your Krishi Vigyan Kendra's advice.")
        out["details"] += [DEMO_FIELD_LABEL[lang], f"Demo criteria: " + ", ".join(f"{k} {v}" for k, v in crit.items()),
                           r.get("caveat", ""), r.get("catalogue_note", ""), r.get("scheme_note", "")]
        part("combined", "डेमो मानदंड + असली आँकड़े" if hi else "Demo criteria + real records")
    elif pid == "why_wheat":
        r = _demo_recs(lang, today, rows)
        a = _option(r, "A")
        src = crop_options.LOCAL_SOURCE
        text = (("गेहूँ इसलिए क्योंकि आधिकारिक ज़िला आँकड़ों में करनाल में रबी फसलों में रकबे के हिसाब से यह पहले नंबर पर है (2012, नवीनतम उपलब्ध), और डेमो मानदंडों पर यह 100% मेल खाता है। "
                 "इससे पता चलता है कि यह यहाँ आम है; यह साबित नहीं करता कि यह हर खेत के लिए सही है।") if hi else
                ("Wheat, because official district statistics rank it first by area among Rabi crops in Karnal (2012, the latest available), and it meets all of the demo criteria. "
                 "That shows it is common here; it does not prove it suits every field."))
        out["details"] += [f"{src['name']} — {src['url']} (resource {src['resource_id']}, year {src['year']}, retrieved {src['retrieved']}). {src['caveat']}",
                           "Karnal Rabi 2012 area ranking: wheat 172,790; rapeseed & mustard 1,085; masoor 238; peas & beans 212; gram 97; barley 28 (dataset units not stated).",
                           a["score_meaning"] if a else ""]
        out["cards"].append({"type": "crop_options", **r})
        part("snapshot", "आधिकारिक ज़िला आँकड़े (2012)" if hi else "Official district statistics (2012)")
    elif pid == "higher_value":
        r = _demo_recs(lang, today, rows)
        b = _option(r, "B")
        n = b["crop_name"] if b else "—"
        text = (f"{n} आज़माने के लिए: ज़्यादा मज़दूर (रोपाई, निराई, तुड़ाई), ज़्यादा लागत (बीज/पौध, खाद, सिंचाई), नियमित पानी, और पक्का खरीदार या भंडारण — क्योंकि यह जल्दी खराब हो सकता है और भाव जल्दी बदलते हैं। "
                f"पहले छोटे हिस्से में आज़माएँ और कृषि विज्ञान केंद्र या ज़िला बागवानी कार्यालय से सलाह लें। AgriWise मुनाफ़े का अनुमान नहीं देता।" if hi else
                f"To try {n} you would need: more labour (transplanting, weeding, harvesting), more investment (seed or seedlings, inputs, irrigation), regular water, and a sure buyer or storage — it is perishable and prices move quickly. "
                f"Start on a small part of the field and get advice from your Krishi Vigyan Kendra or the district horticulture office. AgriWise does not estimate profit.")
        out["details"] += [f"Relative needs for {n}: " + ", ".join(f"{k} {v}" for k, v in (b or {}).get("needs", {}).items()), crop_options.CATALOGUE_NOTE]
        part("general", "सामान्य जानकारी" if hi else "General guidance")
    elif pid in ("mandi_plant", "fu_trend"):
        r = _demo_recs(lang, today, rows)
        c = _option(r, "C")
        mrow = (c or {}).get("market", {}).get("rows", [None])[0] if c else None
        if mrow is None:
            text = ("अभी इस फसल का कोई ताज़ा मंडी रिकॉर्ड उपलब्ध नहीं है, इसलिए भाव के आधार पर कुछ नहीं कहा जा सकता।" if hi else
                    "No current mandi record is available for this crop right now, so nothing can be said from price.")
        elif pid == "mandi_plant":
            text = (f"ज़रूरी नहीं। {mrow['market']} में {mrow['arrival_date']} को {mrow['commodity']} का सामान्य भाव ₹{mrow['modal_price']:g} प्रति क्विंटल दर्ज है — यह एक दिन का भाव है। "
                    f"फसल तैयार होने तक भाव बदल सकता है; लागत, पानी, मज़दूर और खरीदार भी देखें। यह मुनाफ़े का सबूत नहीं है।" if hi else
                    f"Not necessarily. {mrow['commodity']} recorded a modal price of ₹{mrow['modal_price']:g} per quintal at {mrow['market']} on {mrow['arrival_date']} — that is one day's price. "
                    f"By harvest the price can change; also weigh costs, water, labour and a buyer. It is not proof the crop will be profitable.")
        else:
            text = ("यह सिर्फ़ आज का भाव है, रुझान नहीं। AgriWise के पास इस फसल के भाव का जाँचा हुआ कई साल का रिकॉर्ड नहीं है, इसलिए कोई रुझान नहीं बताया जाता।" if hi else
                    "It is just today's price, not a trend. AgriWise has no verified multi-year price series for this crop, so no trend is claimed.")
        if mrow:
            out["data_used"].append({"data_type": "market_prices", "status": "available", "provenance": "real",
                                     "label": "Latest published Agmarknet mandi prices; not a forecast", "source": (mmeta or {}).get("source") or "Agmarknet via data.gov.in",
                                     "credit": "Open Government Data Platform India", "values": {"rows": c["market"]["rows"], "unit": "₹ per quintal (Agmarknet's published unit)"}})
            out["details"].append(f"Agmarknet via data.gov.in: {mrow['commodity']}, {mrow['market']} ({mrow['district']}), arrival date {mrow['arrival_date']}, "
                                  f"min ₹{mrow['min_price']:g}, modal ₹{mrow['modal_price']:g}, max ₹{mrow['max_price']:g} per quintal. Fetched {(mmeta or {}).get('fetched_at')}.")
        part("live", "ताज़ा प्रकाशित भाव" if hi else "Latest published prices")
    elif pid in ("irrigate", "tube", "fu_tomorrow"):
        di = DEMO_IRRIGATION
        readings = [{"id": "d1", "date": (today - timedelta(days=di["days_since_watering"])).isoformat(), "amount_mm": di["applied_mm"],
                     "duration_hours": None, "field_water_cm": None, "source": "canal", "crop_stage": di["crop_stage"]}]
        if pid != "irrigate":   # the farmer has now given the tube reading
            readings.append({"id": "d2", "date": today.isoformat(), "amount_mm": None, "duration_hours": None,
                             "field_water_cm": di["tube_cm"], "source": "canal", "crop_stage": di["crop_stage"]})
        field = {"field_id": "demo", "name": "Demo scenario field", "crop": "rice", "irrigation": readings}
        water = {"days": [{"date": (today - timedelta(days=i)).isoformat(), "et0_mm": di["et0_mm_per_day"], "rain_mm": 0.0}
                          for i in range(di["days_since_watering"] - 1, -1, -1)]}
        d = irrigation.decide(lang, field, "paddy", di["days_since_watering"], today, water=water, scenario=True)
        d["inputs"].append({"name": "Weather (example)", "value": f"ET₀ {di['et0_mm_per_day']} mm/day, no rain", "source": "demo scenario input"})
        out["cards"].append({"type": "irrigation_decision", **d})
        if pid == "irrigate":
            text = d["headline"]
        elif pid == "tube":
            text = (f"नली −17 सेमी दिखा रही है, जो AWD सीमा −15 सेमी से नीचे है, और फसल बढ़वार की अवस्था में है जहाँ AWD लागू होता है — इसलिए: अभी सिंचाई करें। "
                    f"पाँच दिन का समय अकेले फैसला नहीं करता; नली की माप करती है। ये डेमो परिदृश्य के मान हैं।" if hi else
                    f"The tube shows −17 cm, below the AWD threshold of −15 cm, and the crop is vegetative, a stage where AWD applies — so: irrigate now. "
                    f"Five days alone did not decide it; the tube reading did. These are demo scenario values.")
        else:
            text = ("कल फिर खेत की पानी नली देखें और स्तर दर्ज करें: मिट्टी से 15 सेमी नीचे या उससे कम हो तो सिंचाई, नहीं तो रुककर फिर देखें। फसल की अवस्था भी दर्ज करें।" if hi else
                    "Tomorrow, check the field-water tube again and enter the level: at or below 15 cm under the soil, irrigate; above it, wait and recheck. Note the crop stage too.")
        out["details"] += d["calculation"] + d["assumptions"] + [f"{s['name']}: {s['url']}" for s in d["sources"]]
        part("combined", "डेमो परिदृश्य के मान" if hi else "Demo scenario values")
    elif pid in ("satellite", "fu_symptoms"):
        nd = sec.get("ndvi")
        if pid == "satellite":
            if nd:
                text = (f"नहीं। {nd['observed_at']} की Sentinel-2 तस्वीर में पूरे अनुमानित इलाके का हरियाली अंक (NDVI) {round(nd['ndvi_mean'], 2)} है। यह इलाके की हरियाली है, आपके खेत की नहीं, "
                        f"और हरियाली फसल की सेहत, रोग या पैदावार साबित नहीं करती। सेहत के लिए खेत में पौधे खुद देखें।" if hi else
                        f"No. The Sentinel-2 image of {nd['observed_at']} gives a greenness score (NDVI) of {round(nd['ndvi_mean'], 2)} for the whole approximate area. That is area greenness, not your field, "
                        f"and greenness does not prove crop health, disease or yield. To judge health, look at the plants in the field.")
                out["data_used"].append({"data_type": "satellite_ndvi", "status": "available", "provenance": "real", "label": "One dated Sentinel-2 image over the approximate village area, not a field",
                                         "source": nd["source"], "credit": nd["credit"], "values": {k: nd[k] for k in ("observed_at", "ndvi_mean", "cloud_fraction", "valid_pixel_fraction", "scene_id", "pixel_count")}})
                out["details"].append(f"{nd['source']}; scene {nd['scene_id']}; {round(nd['valid_pixel_fraction'] * 100)}% clear, {round(nd['cloud_fraction'] * 100)}% cloud; "
                                       f"approximate 1.5 km square around Padhāna (GeoNames 9978709), not an official boundary. {nd['credit']}.")
            else:
                text = ("अभी कोई जाँचा हुआ उपग्रह अवलोकन उपलब्ध नहीं है।" if hi else "No validated satellite observation is available right now.")
            part("snapshot", "इलाके का स्नैपशॉट" if hi else "Area snapshot")
        else:
            text = ("AgriWise रोग की पहचान नहीं करता, पर पौधों को ध्यान से देखें: पत्तों का रंग बदलना या पीलापन, धब्बे, छेद या कुतरे हिस्से, कीड़े या अंडे, मुरझाना, और खेत में ये कहाँ-कहाँ हैं। "
                    "साफ़ फोटो लें और कृषि विज्ञान केंद्र को दिखाएँ।" if hi else
                    "AgriWise does not identify diseases, but look closely at the plants: changes in leaf colour or yellowing, spots, holes or chewed parts, insects or eggs, wilting, and where in the field these appear. "
                    "Take clear photos and show them to your Krishi Vigyan Kendra.")
            part("general", "सामान्य जानकारी" if hi else "General guidance")
    elif pid == "soil":
        so = sec.get("soil")
        if so and all(k in so["properties"] for k in ("sand", "silt", "clay")):
            p = so["properties"]
            from app.explain.guidance import usda_texture
            tex = usda_texture(p["sand"]["value"], p["silt"]["value"], p["clay"]["value"])
            text = (f"SoilGrids मॉडल के अनुसार इलाके की ऊपरी 0–5 सेमी मिट्टी {tex} है (रेत {p['sand']['value']}%, गाद {p['silt']['value']}%, चिकनी {p['clay']['value']}%)। "
                    f"दोमट मिट्टी आमतौर पर अच्छा पानी रोकती है, पर यह मॉडल अनुमान है — खेत की जाँच नहीं, और यह पूरे जड़ क्षेत्र की पानी क्षमता नहीं बताता। उसके लिए खेत की मिट्टी जाँच करवाएँ।" if hi else
                    f"The SoilGrids model gives the top 0–5 cm of the area as {tex} (sand {p['sand']['value']}%, silt {p['silt']['value']}%, clay {p['clay']['value']}%). "
                    f"FAO notes loam textures generally hold the most available water, but this is a model estimate for the area — not a field test, and it cannot tell the water capacity of the whole root zone. For that, test your field's soil.")
            out["data_used"].append({"data_type": "soil_modelled", "status": "available", "provenance": "real", "label": "SoilGrids modelled estimate, 250 m; not a soil test",
                                     "source": so["source"], "credit": so["credit"], "values": {"properties": so["properties"], "resolution_m": so.get("resolution_m", 250)}})
            out["details"] += [f"{so['source']}; {so['credit']}.",
                               "FAO: available water capacity varies with texture, organic matter, rooting depth and structure (https://www.fao.org/4/Y4690E/y4690e07.htm).",
                               "No numeric root-zone water capacity is given: it cannot be derived from a 0–5 cm area texture."]
        else:
            text = ("अभी मिट्टी की जाँची हुई जानकारी उपलब्ध नहीं है।" if hi else "Validated soil information is not available right now.")
        part("snapshot", "इलाके का स्नैपशॉट" if hi else "Area snapshot")
    elif pid == "forecast":
        days = []
        if forecast is not None:
            try:
                f = forecast.latest(); days = f["days"]
            except Exception:  # noqa: BLE001
                days = []
        if days:
            nxt = days[:7]
            rain = round(sum(d["precipitation_sum"] for d in nxt), 1)
            pmax = max(d["precipitation_probability_max"] for d in nxt)
            text = (f"पूर्वानुमान अगले {len(nxt)} दिनों में कुल {rain} मिमी बारिश और अधिकतम {pmax}% संभावना दिखाता है — यह अनुमान है, पक्का नहीं। "
                    f"इसे योजना के लिए इस्तेमाल करें, पर सिंचाई का फैसला खेत की पानी नली से करें; बारिश हो जाए तो पहले नली फिर देखें।" if hi else
                    f"The forecast shows {rain} mm of rain in total over the next {len(nxt)} days, with at most a {pmax}% chance — it is an estimate, not certain. "
                    f"Use it for planning, but decide irrigation from the field-water tube; if rain does fall, check the tube again first.")
            out["data_used"].append({"data_type": "weather_forecast", "status": "available", "provenance": "real", "label": "Model forecast for a ~25 km grid cell; not certain",
                                     "source": f["source"], "credit": f["credit"], "values": {"days": nxt, "units": f["units"], "grid_point": f["grid_point"]}})
            out["details"].append(f"{f['source']}; grid point {f['grid_point']}; fetched {f.get('issued_fetch_utc')}. {f['credit']}. Forecast, not observed weather.")
        else:
            text = ("अभी पूर्वानुमान उपलब्ध नहीं है।" if hi else "The forecast is not available right now.")
        part("forecast", "पूर्वानुमान" if hi else "Forecast")
    elif pid == "wheat_age":
        r = crop_age.answer(PROMPTS["wheat_age"][0], lang, None, today)
        text = r["text"]
        if r.get("detail"):
            out["details"].append(r["detail"])
        part("calculated", "आपकी तारीख से गिना गया" if hi else "Calculated from your date")
    else:
        raise KeyError(pid)
    out["answer_text"] = text
    out["details"] = [d for d in out["details"] if d]
    return out
