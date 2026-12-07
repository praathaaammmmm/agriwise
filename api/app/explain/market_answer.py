"""Deterministic wording for live mandi prices (real-data mode). Numbers, names and dates come only
from validated data.gov.in / Agmarknet rows; nothing is estimated, averaged into a forecast or called
"today's rate" unless the row's own arrival date is today. Question text is used in memory only."""

from __future__ import annotations

from datetime import date

import re

from app.providers.market import datagov as mk

HI_MONTHS = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]
EN_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December"]
AREA = {"en": "markets in Karnal, Kurukshetra, Panipat and Kaithal districts",
        "hi": "करनाल, कुरुक्षेत्र, पानीपत और कैथल ज़िलों की मंडियों"}


def _day(iso: str, lang: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {(HI_MONTHS if lang == 'hi' else EN_MONTHS)[d.month - 1]} {d.year}"


def _p(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:.2f}"


def _row(r: dict, lang: str) -> str:
    name = r["commodity"] + (f", {r['variety']}" if r.get("variety") and r["variety"].lower() not in r["commodity"].lower() else "")
    when = _day(r["arrival_date"], lang)
    if lang == "hi":
        age = "आज की तारीख़ का" if r["age_days"] == 0 else f"{r['age_days']} दिन पुराना"
        return (f"{name} — {r['market']} ({r['district']}), {when} ({age}): सामान्य भाव {_p(r['modal_price'])}, "
                f"न्यूनतम {_p(r['min_price'])}, अधिकतम {_p(r['max_price'])}")
    age = "dated today" if r["age_days"] == 0 else f"{r['age_days']} day{'s' if r['age_days'] != 1 else ''} old"
    return (f"{name} at {r['market']} ({r['district']}) on {when} ({age}): modal {_p(r['modal_price'])}, "
            f"min {_p(r['min_price'])}, max {_p(r['max_price'])}")


COMPARE = ["compare", "comparison", "highest", "lowest", "best price", "best rate", "which mandi", "where", "kahan", "kahaan",
           "sabse", "tulna", "तुलना", "सबसे", "कहाँ", "किस मंडी", "kis mandi", "vs", "versus", "difference"]
TODAY_WORDS = ["today", "aaj", "आज"]
YESTERDAY_WORDS = ["yesterday", "पिछले दिन", "beeta kal"]


def asked_varieties(question: str, rows: list[dict]) -> list[str]:
    """Varieties present in the data that the farmer named (e.g. "1121", "1509"), matched locally."""
    low = question.lower()
    out = []
    for v in {r["variety"] for r in rows if r.get("variety")}:
        token = v.lower().strip()
        if len(token) >= 3 and token not in ("other", "local", "average", "medium") and re.search(r"(?<![\w])" + re.escape(token) + r"(?![\w])", low):
            out.append(v)
    return sorted(out)


def answer(question: str, lang: str, client) -> dict:
    hi = lang == "hi"
    try:
        data = client.latest()
    except mk.MarketError:
        return {"text": ("Agmarknet (data.gov.in) से अभी मंडी भाव नहीं मिल सके। थोड़ी देर बाद फिर पूछें।" if hi else
                         "Mandi prices could not be fetched from Agmarknet (data.gov.in) right now. Please ask again a little later."),
                "reason": "MARKET_UNAVAILABLE"}
    rows = data["rows"]
    crops = mk.asked_commodities(question)
    markets = mk.asked_markets(question, rows)
    if not rows:
        return {"text": (f"पिछले {mk.MAX_AGE_DAYS} दिनों में {AREA['hi']} का कोई भाव Agmarknet पर नहीं मिला।" if hi else
                         f"Agmarknet has no prices from {AREA['en']} in the last {mk.MAX_AGE_DAYS} days."),
                "reason": "NO_RECENT_RECORDS"}
    if not crops and not markets:
        present = sorted({r["commodity"] for r in rows})
        field_first = [n for k in mk.COMMODITY_WORDS for n in present if n.lower().startswith(k.lower())]
        names = list(dict.fromkeys(field_first + present))[:8]
        return {"text": (f"{AREA['hi']} के हाल के भाव इन फसलों के हैं: {', '.join(names)}। आप किस फसल का भाव जानना चाहते हैं?" if hi else
                         f"Recent Agmarknet prices from {AREA['en']} cover: {', '.join(names)}. Which crop do you want the price for?"),
                "follow_up": "commodity", "reason": "NEED_COMMODITY"}
    compare = mk._has(question, COMPARE)
    varieties = asked_varieties(question, rows)
    pool = [r for r in rows if not varieties or r.get("variety") in varieties]
    if mk._has(question, TODAY_WORDS):
        pool = [r for r in pool if r["age_days"] == 0]
    elif mk._has(question, YESTERDAY_WORDS):
        pool = [r for r in pool if r["age_days"] == 1]
    chosen = mk.select(pool, crops, markets, limit=6 if compare else 4)
    if compare:
        chosen = sorted(chosen, key=lambda r: -r["modal_price"])
    if not chosen:
        asked = ", ".join(crops) or ", ".join(markets)
        return {"text": (f"पिछले {mk.MAX_AGE_DAYS} दिनों में {AREA['hi']} से {asked} का कोई भाव Agmarknet पर नहीं है। "
                         f"किसी और फसल के बारे में पूछें, या अपनी मंडी में भाव देखें।" if hi else
                         f"Agmarknet has no price for {asked} from {AREA['en']} in the last {mk.MAX_AGE_DAYS} days. "
                         f"Ask about another crop, or check the rate at your mandi."),
                "reason": "NO_MATCHING_RECORDS"}
    lead = ("Agmarknet (data.gov.in) के ताज़ा उपलब्ध मंडी भाव, ₹ प्रति क्विंटल: " if hi else
            "Latest available mandi prices from Agmarknet (data.gov.in), in ₹ per quintal: ")
    tail = (" ये प्रकाशित रिकॉर्ड हैं; बेचने से पहले अपनी मंडी में आज का भाव पक्का करें।" if hi else
            " These are published records; confirm today's rate at your mandi before selling.")
    partial = data.get("partial_districts") or []
    gap = ((f" {', '.join(partial)} ज़िले के कुछ रिकॉर्ड अभी लोड नहीं हो सके।" if hi else
            f" Some records for {', '.join(partial)} district could not be loaded right now.") if partial else "")
    summary = ""
    if compare and len(chosen) >= 2:
        top, low_ = chosen[0], chosen[-1]
        summary = (f" इन रिकॉर्ड में सबसे ऊँचा सामान्य भाव {top['market']} ({_p(top['modal_price'])}) और सबसे कम {low_['market']} ({_p(low_['modal_price'])}) में है।" if hi else
                   f" Among these records the highest modal price is at {top['market']} ({_p(top['modal_price'])}) and the lowest at {low_['market']} ({_p(low_['modal_price'])}).")
    text = lead + "; ".join(_row(r, lang) for r in chosen) + "." + summary + gap + tail
    entry = {"data_type": "market_prices", "status": "available", "provenance": "real",
             "label": "Latest published Agmarknet mandi prices; not a forecast",
             "source": mk.SOURCE, "credit": mk.CREDIT,
             "values": {"rows": chosen, "unit": mk.UNIT_NOTE, "source_updated": data.get("source_updated"),
                        "fetched_at": data.get("fetched_at")}}
    return {"text": text, "entry": entry}
