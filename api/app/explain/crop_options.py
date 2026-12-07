"""Three ranked crop options from the farmer's own criteria. Transparent and reproducible; no promises.

A. Familiar / easiest fit   - a commonly grown seasonal field crop (the farmer's own previous crop first)
B. Higher-value trial       - a horticultural option, with its extra labour, investment, water and market needs
C. Market opportunity       - only a crop with a current Agmarknet price record nearby, shown as a dated
                              snapshot (never a trend). No subsidy is named: the Haryana horticulture portal
                              returned no usable scheme content on 2026-11-30, so no scheme could be verified.

Score = criteria met / criteria the farmer gave x 100. It is a match to the stated criteria only - not a
chance of success, not suitability, profit or yield. Candidate attributes are AgriWise's relative estimates
from general agronomic knowledge (labelled as such); they are not an official recommendation.
"""

from __future__ import annotations

from datetime import date

LEVEL = {"low": 1, "medium": 2, "high": 3}
CRITERIA = ("water", "labour", "budget", "risk", "market_access")   # what the farmer has / accepts
REQUIRED = ("water", "labour", "budget", "risk")                    # decision-critical
CATALOGUE_NOTE = ("Relative needs are AgriWise's general estimates (low / medium / high), not an official recommendation; "
                  "check local suitability and practices with your Krishi Vigyan Kendra.")
NO_SCHEME = ("No subsidy scheme is named: the Haryana horticulture portal (hortnet.hortharyana.gov.in) gave no usable scheme "
             "information on 2026-11-30, so no current scheme, eligibility or application condition could be verified.")

# season -> crop -> needs (water, labour, investment, risk, market_access needed), group, agmarknet name
CANDIDATES = {
    "rabi": {
        "wheat":       {"needs": {"water": "medium", "labour": "low", "budget": "low", "risk": "low", "market_access": "low"}, "group": "field", "market": "Wheat"},
        "mustard":     {"needs": {"water": "low", "labour": "low", "budget": "low", "risk": "medium", "market_access": "low"}, "group": "field", "market": "Mustard"},
        "chickpea":    {"needs": {"water": "low", "labour": "low", "budget": "low", "risk": "medium", "market_access": "low"}, "group": "field", "market": "Bengal Gram"},
        "potato":      {"needs": {"water": "medium", "labour": "high", "budget": "high", "risk": "high", "market_access": "high"}, "group": "horticulture", "market": "Potato"},
        "cauliflower": {"needs": {"water": "medium", "labour": "high", "budget": "medium", "risk": "high", "market_access": "high"}, "group": "horticulture", "market": "Cauliflower"},
        "onion":       {"needs": {"water": "medium", "labour": "high", "budget": "medium", "risk": "high", "market_access": "high"}, "group": "horticulture", "market": "Onion"},
    },
    "kharif": {
        "paddy":       {"needs": {"water": "high", "labour": "medium", "budget": "medium", "risk": "low", "market_access": "low"}, "group": "field", "market": "Paddy"},
        "maize":       {"needs": {"water": "medium", "labour": "low", "budget": "low", "risk": "medium", "market_access": "low"}, "group": "field", "market": "Maize"},
        "tomato":      {"needs": {"water": "medium", "labour": "high", "budget": "high", "risk": "high", "market_access": "high"}, "group": "horticulture", "market": "Tomato"},
        "brinjal":     {"needs": {"water": "medium", "labour": "high", "budget": "medium", "risk": "high", "market_access": "high"}, "group": "horticulture", "market": "Brinjal"},
    },
}
HI = {"wheat": "गेहूँ", "mustard": "सरसों", "chickpea": "चना", "potato": "आलू", "cauliflower": "फूलगोभी", "onion": "प्याज",
      "paddy": "धान", "maize": "मक्का", "tomato": "टमाटर", "brinjal": "बैंगन"}
NEED_HI = {"water": "पानी", "labour": "मज़दूरी", "budget": "लागत", "risk": "जोखिम", "market_access": "बाज़ार पहुँच"}
ROLE = {"en": {"A": "Familiar / easiest fit", "B": "Higher-value trial", "C": "Market opportunity"},
        "hi": {"A": "परिचित / सबसे आसान", "B": "ज़्यादा मूल्य वाला प्रयोग", "C": "बाज़ार अवसर"}}


# Verified local evidence (retrieved 2026-11-30 from the official dataset below). Ranking is by AREA within
# one district, season and year, so it does not depend on the dataset's unstated units. 2012 is the latest
# year the dataset holds for Karnal; it shows what was common then, not what suits a field today.
LOCAL_SOURCE = {
    "name": "District-wise, season-wise crop production statistics (Ministry of Agriculture and Farmers Welfare), data.gov.in",
    "url": "https://www.data.gov.in/resource/district-wise-season-wise-crop-production-statistics-1997",
    "resource_id": "35be999b-0208-4354-b557-f6ca9a5355de", "year": 2012, "retrieved": "2026-11-30",
    "caveat": "Latest year available is 2012; area units are not stated, so only the ranking within the district is used.",
}
LOCAL_AREA = {  # (state, district) -> season -> [(candidate crop, area in the dataset's units), ...] largest first
    ("Haryana", "Karnal"): {
        "rabi": [("wheat", 172790), ("mustard", 1085), ("chickpea", 97)],      # "Rapeseed &Mustard", "Gram"
        "kharif": [("paddy", 170172), ("maize", 215)],                         # "Rice"
    },
}
DISTRICT_BY_VILLAGE = {"padhana-9978709": ("Haryana", "Karnal")}   # approved real-data area (GeoNames 9978709)
NOT_RECORDED = (None, "", "not_sure", "other", "vegetables")


def local_rank(district: tuple | None, season: str) -> dict[str, int]:
    rows = LOCAL_AREA.get(district or (), {}).get(season, [])
    return {crop: i for i, (crop, _) in enumerate(rows)}


def season_for(d: date) -> str:
    return "rabi" if d.month in (9, 10, 11, 12, 1, 2) else "kharif"


def clean_criteria(raw: dict | None) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    out = {k: raw[k] for k in CRITERIA if raw.get(k) in LEVEL}
    if raw.get("farm_size_acre") not in (None, ""):
        try:
            v = float(raw["farm_size_acre"])
            if 0 < v <= 500:
                out["farm_size_acre"] = round(v, 2)
        except (TypeError, ValueError):
            pass
    return out


def score(crop: dict, criteria: dict) -> dict:
    """Each criterion the farmer gave is met when the crop's need is within what the farmer has/accepts."""
    rows, met = [], 0
    for k in CRITERIA:
        if k not in criteria:
            rows.append({"criterion": k, "need": crop["needs"][k], "yours": None, "met": None})
            continue
        ok = LEVEL[crop["needs"][k]] <= LEVEL[criteria[k]]
        met += ok
        rows.append({"criterion": k, "need": crop["needs"][k], "yours": criteria[k], "met": ok})
    given = sum(1 for k in CRITERIA if k in criteria)
    return {"met": met, "given": given, "percent": round(100 * met / given) if given else None, "rows": rows,
            "unknown": [k for k in CRITERIA if k not in criteria]}


def recommend(lang: str, criteria: dict, today: date, previous_crop: str | None = None, market_rows: list | None = None,
              market_meta: dict | None = None, scenario: bool = False, district: tuple | None = None) -> dict:
    hi = lang == "hi"
    crit = clean_criteria(criteria)
    missing = [k for k in REQUIRED if k not in crit]
    season = season_for(today)
    label = (("डेमो परिदृश्य — उदाहरण मानदंड, आपका खेत नहीं" if hi else "Demo scenario — example criteria, not your farm") if scenario else None)
    if missing:
        names = ", ".join(NEED_HI[k] if hi else k.replace("_", " ") for k in missing)
        return {"status": "need_input", "missing": missing, "season": season, "label": label, "provenance": "demo_scenario" if scenario else "real",
                "headline": (f"तीन विकल्पों की तुलना के लिए यह बताइए: {names} (कम / मध्यम / ज़्यादा)।" if hi else
                             f"To compare three options, tell me your {names} (low / medium / high)."),
                "options": []}
    pool = CANDIDATES[season]
    scored = {c: {**v, "crop": c, "score": score(v, crit)} for c, v in pool.items()}
    by = lambda xs: sorted(xs, key=lambda c: (-(c["score"]["percent"] or 0), c["crop"]))  # noqa: E731
    field = by([c for c in scored.values() if c["group"] == "field"])
    prev = None if previous_crop in NOT_RECORDED else ("paddy" if previous_crop == "rice" else previous_crop)
    ranks = local_rank(district, season)
    a_basis = "score"
    if prev in scored and scored[prev]["group"] == "field":
        a, a_basis = scored[prev], "previous_crop"      # only a crop the farmer actually recorded
    else:
        top = max(c["score"]["percent"] or 0 for c in field)
        tied = [c for c in field if (c["score"]["percent"] or 0) == top]
        # Among the crops with the TOP criteria score only: verified local commonness first, then lower total needs.
        tied.sort(key=lambda c: (ranks.get(c["crop"], 99), sum(LEVEL[v] for v in c["needs"].values())))
        a = tied[0]
        if a["crop"] in ranks:
            a_basis = "local_common"
        elif len(tied) > 1:
            a_basis = "tie_lower_needs"
    b = by([c for c in scored.values() if c["group"] == "horticulture"])[0]
    rows = market_rows or []
    priced = [c for c in by(list(scored.values())) if c["crop"] not in (a["crop"], b["crop"])
              and any(r["commodity"].lower().startswith(c["market"].lower()) for r in rows)]
    c = priced[0] if priced else None
    options = []
    for role, item in (("A", a), ("B", b), ("C", c)):
        if item is None:
            options.append({"rank": len(options) + 1, "role": role, "role_label": ROLE[lang][role], "crop": None,
                            "unavailable": ("आस-पास की मंडियों में किसी और विकल्प का हाल का Agmarknet भाव नहीं मिला।" if hi else
                                            "No other option has a recent Agmarknet price in the nearby markets, so no market option is shown.")})
            continue
        sc = item["score"]
        mrows = [r for r in rows if r["commodity"].lower().startswith(item["market"].lower())][:3]
        options.append({
            "rank": len(options) + 1, "role": role, "role_label": ROLE[lang][role], "crop": item["crop"],
            "crop_name": HI.get(item["crop"], item["crop"]) if hi else item["crop"],
            "score_percent": sc["percent"], "score_meaning": (f"{sc['met']} में से {sc['given']} मानदंड मेल खाते हैं — यह सफलता की संभावना नहीं है" if hi else
                                                               f"Meets {sc['met']} of the {sc['given']} criteria you gave — a match to your criteria, not a chance of success"),
            "criteria": sc["rows"], "unknown": sc["unknown"], "needs": item["needs"], "group": item["group"],
            "previous_crop": item["crop"] == prev,
            "why": _why(role, item, prev, lang),
            "basis": a_basis if role == "A" else None,
            "local_evidence": (_local_text(item["crop"], district, season, lang) if role == "A" and a_basis == "local_common" else None),
            "local_source": LOCAL_SOURCE if role == "A" and a_basis == "local_common" else None,
            "market": {"rows": mrows, "note": (f"Agmarknet के {mrows[0]['arrival_date']} के प्रकाशित भाव; यह कई साल का रुझान नहीं है।" if hi else
                                               f"Published Agmarknet records dated {mrows[0]['arrival_date']}; a one-day snapshot, not a multi-year trend.")
                       if mrows else None, "source": (market_meta or {}).get("source")},
            "scheme": NO_SCHEME if role in ("B", "C") else None,
        })
    ranked = [o for o in options if o.get("crop")]
    head = "; ".join(f"{o['rank']}) {o['role_label']}: {o['crop_name']} ({o['score_percent']}% {'मानदंड मेल' if hi else 'criteria match'})" for o in ranked)
    return {"status": "ok", "season": season, "criteria": crit, "options": options, "label": label,
            "provenance": "demo_scenario" if scenario else "real",
            "headline": (f"{'रबी' if season == 'rabi' else 'खरीफ़'} के लिए आपके मानदंडों पर {len(ranked)} विकल्प: {head}।" if hi else
                         f"{len(ranked)} option{'s' if len(ranked) != 1 else ''} for {season.title()} against your criteria: {head}."),
            "caveat": ("स्कोर सिर्फ़ आपके दिए मानदंडों से मेल है; मुनाफ़ा, पैदावार, योजना पात्रता या सफलता का वादा नहीं।" if hi else
                       "Scores only show the match to the criteria you gave; there is no promise of profit, yield, scheme eligibility or success."),
            "catalogue_note": CATALOGUE_NOTE, "scheme_note": NO_SCHEME}


def _local_text(crop: str, district: tuple, season: str, lang: str) -> str:
    rows = LOCAL_AREA[district][season]
    pos = [c for c, _ in rows].index(crop) + 1
    sname = ("रबी" if season == "rabi" else "खरीफ़") if lang == "hi" else season.title()
    if lang == "hi":
        return (f"आधिकारिक ज़िला आँकड़ों (2012, नवीनतम उपलब्ध) में {district[1]} ज़िले में {sname} फसलों में रकबे के हिसाब से {pos} नंबर पर। "
                f"यह बताता है कि यहाँ यह फसल आम रही है, न कि आपके खेत के लिए उपयुक्तता।")
    return (f"Ranked #{pos} by area among {sname} crops in {district[1]} district in official statistics (2012, latest available). "
            f"This shows the crop has been common here; it is not proof of suitability for your field.")


def _why(role: str, item: dict, prev: str | None, lang: str) -> str:
    hi = lang == "hi"
    n = item["needs"]
    if role == "A":
        base = ("आपकी दर्ज की हुई पिछली फसल, जिसे आप जानते हैं" if hi else "Your recorded previous crop, which you already know") if item["crop"] == prev \
            else ("आपके मानदंडों पर सबसे ऊँचे स्कोर वाली खेत फसल" if hi else "The field crop with the top score on your criteria")
        return base + (f"; ज़रूरत: पानी {n['water']}, मज़दूरी {n['labour']}, लागत {n['budget']}।" if hi else
                       f"; needs: water {n['water']}, labour {n['labour']}, investment {n['budget']}.")
    if role == "B":
        return ("ज़्यादा मूल्य की संभावना, पर ज़्यादा मेहनत, लागत, नियमित सिंचाई, जल्दी बिक्री या भंडारण और बाज़ार पहुँच चाहिए।" if hi else
                "Possible higher value, but more labour, investment, regular irrigation, quick sale or storage, and good market access are needed.")
    return ("आस-पास की मंडियों में हाल का भाव दर्ज है; यह एक दिन की तस्वीर है, आगे का भाव नहीं।" if hi else
            "Has recent price records in nearby markets; this is a one-day snapshot, not a future price.")


DEMO_CRITERIA = {"water": "medium", "labour": "medium", "budget": "medium", "risk": "medium", "market_access": "medium", "farm_size_acre": 2.5}
