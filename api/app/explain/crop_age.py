"""Crop age from a sowing date: plain date arithmetic, never a growth-stage claim.

The sowing date comes from the question when the farmer gives one (it takes precedence), otherwise
from the selected field's saved sowing date. A missing year is resolved to the most recent past
occurrence; a future or genuinely ambiguous date gets one short clarifying question. `today` is
injectable so tests do not depend on the clock.
"""

from __future__ import annotations

import re
from datetime import date

MONTHS = {
    1: ["january", "jan", "जनवरी", "janvari"], 2: ["february", "feb", "फ़रवरी", "फरवरी", "farvari"],
    3: ["march", "mar", "मार्च"], 4: ["april", "apr", "अप्रैल", "aprail"], 5: ["may", "मई"],
    6: ["june", "jun", "जून"], 7: ["july", "jul", "जुलाई", "julai"], 8: ["august", "aug", "अगस्त", "agast"],
    9: ["september", "sept", "sep", "सितंबर", "सितम्बर", "sitambar"], 10: ["october", "oct", "अक्टूबर", "aktubar"],
    11: ["november", "nov", "नवंबर", "नवम्बर", "navambar", "navamber"], 12: ["december", "dec", "दिसंबर", "दिसम्बर", "disambar"],
}
_MONTH_WORD = {w: m for m, ws in MONTHS.items() for w in ws}
_MW = "|".join(sorted((re.escape(w) for w in _MONTH_WORD), key=len, reverse=True))
_DEV = str.maketrans("०१२३४५६७८९", "0123456789")

AGE_WORDS = ["how old", "how many days", "days old", "days since sowing", "age of my", "age of the", "how long since",
             "kitne din", "kitne dino", "kitne din ka", "kitne din ki", "umar", "umra",
             "कितने दिन", "कितने दिनों", "उम्र", "दिन की हो", "दिन का हो"]
STAGE_WORDS = ["growth stage", "stage", "अवस्था", "avastha"]

CROPS = {  # canonical: (words, en name, hi name)
    "wheat": (["wheat", "gehun", "gehu", "gehoon", "गेहूँ", "गेहूं"], "wheat", "गेहूँ"),
    "mustard": (["mustard", "sarson", "सरसों"], "mustard", "सरसों"),
    "paddy": (["paddy", "rice", "dhan", "dhaan", "धान"], "paddy", "धान"),
    "maize": (["maize", "makka", "मक्का", "corn"], "maize", "मक्का"),
    "potato": (["potato", "aloo", "alu", "आलू"], "potato", "आलू"),
    "sugarcane": (["sugarcane", "ganna", "गन्ना"], "sugarcane", "गन्ना"),
    "cotton": (["cotton", "kapas", "कपास"], "cotton", "कपास"),
    "chickpea": (["chickpea", "chana", "चना"], "chickpea", "चना"),
}
FIELD_CROP = {"rice": "paddy", "vegetables": None, "other": None, "not_sure": None}


def _has(text: str, words) -> bool:
    low = text.lower()
    return any((re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low) if re.search(r"[a-z]", w) else w in text) for w in words)


def is_age_question(text: str) -> bool:
    return _has(text, AGE_WORDS) or _has(text, STAGE_WORDS)


def asked_crop(text: str) -> str | None:
    return next((k for k, (ws, _, _) in CROPS.items() if _has(text, ws)), None)


def _resolve(day: int, month: int, year: int | None, today: date) -> tuple[date | None, str]:
    try:
        if year is not None:
            d = date(year, month, day)
            return (d, "future") if d > today else (d, "ok")
        d = date(today.year, month, day)
        if d > today:
            d = date(today.year - 1, month, day)
        # A year-less date nearly a year back is more likely a mistake than a sowing: ask.
        return (d, "ambiguous") if (today - d).days > 270 else (d, "ok")
    except ValueError:
        return None, "invalid"


def parse_sowing_date(text: str, today: date) -> tuple[date | None, str]:
    """(date, status) with status ok | none | future | ambiguous | invalid."""
    t = text.translate(_DEV)
    low = t.lower()
    m = re.search(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)", low)
    if m:
        return _resolve(int(m.group(3)), int(m.group(2)), int(m.group(1)), today)
    m = re.search(r"(?<!\d)(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?(?!\d)", low)
    if m and not re.search(r"\d+\.\d+\s*(mm|cm|%)", low):   # dd/mm[/yyyy], Indian order
        y = m.group(3)
        year = (2000 + int(y) if len(y) == 2 else int(y)) if y else None
        return _resolve(int(m.group(1)), int(m.group(2)), year, today)
    year_pat = r"(?:,?\s*(\d{4}))?"
    m = re.search(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:of\s+)?({_MW})(?![a-z]){year_pat}", low)
    if m:
        return _resolve(int(m.group(1)), _MONTH_WORD[m.group(2)], int(m.group(3)) if m.group(3) else None, today)
    m = re.search(rf"(?<![a-z])({_MW})\s+(\d{{1,2}})(?:st|nd|rd|th)?(?!\d){year_pat}", low)
    if m:
        return _resolve(int(m.group(2)), _MONTH_WORD[m.group(1)], int(m.group(3)) if m.group(3) else None, today)
    m = re.search(r"(\d{1,3})\s*(?:days?\s+ago|din\s+pehle|din\s+pahle|दिन\s+पहले)", low)
    if m:
        from datetime import timedelta
        return today - timedelta(days=int(m.group(1))), "ok"
    return None, "none"


HI_MONTHS = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]
EN_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def _fmt(d: date, lang: str) -> str:
    return f"{d.day} {(HI_MONTHS if lang == 'hi' else EN_MONTHS)[d.month - 1]} {d.year}"


def answer(question: str, lang: str, field: dict | None, today: date | None = None) -> dict:
    """Crop age in elapsed days (and the inclusive day number). Asks only what is missing."""
    today = today or date.today()
    hi = lang == "hi"
    crop_key = asked_crop(question)
    if crop_key is None and field and field.get("crop"):
        crop_key = FIELD_CROP.get(field["crop"], field["crop"]) if field["crop"] in FIELD_CROP else field["crop"]
        crop_key = crop_key if crop_key in CROPS else None
    crop = (CROPS[crop_key][2] if hi else CROPS[crop_key][1]) if crop_key else ("फसल" if hi else "crop")
    asked, status = parse_sowing_date(question, today)
    source = "question"
    if status in ("future", "ambiguous", "invalid"):
        if status == "future":
            text = (f"{_fmt(asked, lang)} अभी आया नहीं है। आपने {crop} किस तारीख को बोया?" if hi else
                    f"{_fmt(asked, lang)} is in the future. On what date did you sow the {crop}?")
        elif status == "ambiguous":
            text = (f"क्या आपका मतलब {_fmt(asked, lang)} है? कृपया साल के साथ तारीख बताइए।" if hi else
                    f"Do you mean {_fmt(asked, lang)}? Please tell me the date with the year.")
        else:
            text = ("यह तारीख सही नहीं लगती। आपने किस तारीख को बोया?" if hi else "That date doesn't look valid. On what date did you sow it?")
        return {"text": text, "follow_up": "sowing_date", "reason": "DATE_UNCLEAR"}
    sown = asked
    if sown is None and field and field.get("sowing_date"):
        sown, source = date.fromisoformat(field["sowing_date"]), "field"
    if sown is None:
        return {"text": (f"आपने {crop} कब बोया? तारीख बताइए, जैसे 1 नवंबर।" if hi else
                         f"When did you sow the {crop}? Tell me the date, for example 1 November."),
                "follow_up": "sowing_date", "reason": "NEED_SOWING_DATE"}
    n = (today - sown).days
    poss = "आपका" if hi else "Your"
    if n == 0:
        lead = (f"{poss} {crop} आज बोया गया है (पहला दिन)।" if hi else f"{poss} {crop} was sown today (day 1).")
    else:
        lead = (f"{poss} {crop} {n} दिन पहले बोया गया था (बुवाई के दिन को पहला दिन मानें तो आज {n + 1}वाँ दिन है)।" if hi else
                f"{poss} {crop} was sown {n} day{'s' if n != 1 else ''} ago (it is on day {n + 1} if the sowing day counts as day 1).")
    how = (("यह आपकी बताई तारीख से गिना गया है" if source == "question" else f"यह '{field['name']}' की सहेजी बुवाई तारीख से गिना गया है") +
           ", यह फसल की जाँची हुई अवस्था नहीं है।" if hi else
           ("This is counted from the date you gave" if source == "question" else f"This is counted from the sowing date saved for '{field['name']}'") +
           "; it is not a verified growth stage.")
    detail = (f"बुवाई: {_fmt(sown, lang)}; आज: {_fmt(today, lang)}; बीते दिन: {n}।" if hi else
              f"Sowing date: {_fmt(sown, lang)}; today: {_fmt(today, lang)}; elapsed days: {n} (day {n + 1} counting the sowing day as day 1).")
    return {"text": f"{lead} {how}", "detail": detail, "elapsed_days": n, "sown": sown.isoformat(), "source": source}
