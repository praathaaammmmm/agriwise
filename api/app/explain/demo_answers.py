"""Demo-mode conversation answers from the simulated scenario (fixtures/demo/mock_dataset.json).

Flow: confirmed question (after C1) → topics (local LLM classifier from a fixed list, keyword
fallback) → deterministic templates and demo rules using ONLY the mock scenario → a short
spoken summary (shown and spoken, identical) + optional supporting details. If key context is
missing (days since watering, season), a short follow-up question is returned instead.

Everything is labelled a simulated example: the farm, readings, prices, satellite values and
recommendations are not real or current. The LLM never writes answer text and never decides a
recommendation; the demo rules do. Hindi text is a draft translation.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

DATASET_PATH = Path(__file__).resolve().parents[2] / "fixtures" / "demo" / "mock_dataset.json"
MAX_TOPICS = 3
MAX_CHARS = 1450  # spoken text stays under the TTS limit; extra topics are dropped with a note

# topic -> (group, short description for the classifier)
TOPICS: dict[str, tuple[str, str]] = {
    "irrigation_decision": ("farm", "whether to water/irrigate the rice field now, when to irrigate"),
    "field_water": ("farm", "water level in the rice field / field water tube reading"),
    "crop_stage": ("farm", "the farmer's own crop and its growth stage"),
    "crop_suggestion": ("crops", "which crop to grow / crop suggestions for a season"),
    "soil_texture": ("soil", "soil type/texture, sand silt clay, water-holding"),
    "soil_ph": ("soil", "soil pH, acidic or alkaline"),
    "soil_organic_carbon": ("soil", "soil organic carbon"),
    "soil_npk": ("soil", "soil nitrogen phosphorus potassium (NPK), nutrients"),
    "soil_cec": ("soil", "soil CEC (cation exchange capacity)"),
    "soil_moisture": ("soil", "soil moisture / wetness"),
    "soil_summary": ("soil", "general: how is the soil, overall soil summary"),
    "groundwater": ("water", "groundwater depth or level, water table, compared with last year"),
    "water_availability": ("water", "water availability: wells, tube wells, canal supply"),
    "rainfall": ("weather", "recent rainfall amount"),
    "rainfall_compare": ("weather", "rain by month, which month had most/least rain"),
    "temperature": ("weather", "temperature, heat or cold"),
    "humidity": ("weather", "humidity"),
    "wind": ("weather", "wind speed or direction"),
    "season_summary": ("weather", "season or monsoon summary, weather overall"),
    "ndvi": ("satellite", "satellite greenery / NDVI on the latest image"),
    "ndvi_compare": ("satellite", "greenery on two image dates side by side"),
    "satellite_quality": ("satellite", "satellite image date, cloud cover, visible area"),
    "land_cover": ("satellite", "land cover: share of cropland, trees, buildings, water"),
    "crops_present": ("crops", "which crops are grown in the village"),
    "crop_area": ("crops", "crop area in hectares in the village"),
    "crop_calendar": ("crops", "sowing and harvest time / crop calendar"),
    "mandi_prices": ("markets", "mandi prices of crops"),
    "mandi_compare": ("markets", "compare prices between mandis or crops, which is highest"),
    "yield": ("markets", "crop yield per hectare"),
    "yield_compare": ("markets", "compare yields between crops"),
    "explain_ndvi": ("explain", "what NDVI means"),
    "explain_soil_texture": ("explain", "what soil texture means"),
    "explain_npk": ("explain", "what N, P, K mean"),
    "explain_ph": ("explain", "what pH means"),
    "explain_organic_carbon": ("explain", "what organic carbon means"),
    "explain_cec": ("explain", "what CEC means"),
    "explain_soil_moisture": ("explain", "what soil moisture means"),
    "explain_groundwater": ("explain", "what groundwater depth means"),
    "explain_rainfall": ("explain", "what rainfall in mm means"),
    "explain_humidity": ("explain", "what humidity means"),
    "explain_land_cover": ("explain", "what land cover means"),
    "explain_mandi_price": ("explain", "what modal mandi price means"),
    "explain_yield": ("explain", "what yield per hectare means"),
    "explain_awd": ("explain", "what the field water tube / alternate wetting and drying means"),
}

# --- keyword fallback ------------------------------------------------------------------------

KW: dict[str, list[str]] = {
    "irrigation_decision": ["water today", "water my rice", "should i water", "should i irrigate", "irrigate", "irrigation",
                            "पानी दूँ", "पानी दे", "पानी देना", "पानी लगाऊँ", "पानी लगाना", "सिंचाई", "sinchai",
                            "paani du", "pani du", "paani de", "pani de", "paani dena", "pani dena", "paani lagau", "watered"],
    "field_water": ["field water", "water tube", "pipe", "खेत में पानी", "पाइप", "khet mein paani", "khet me pani", "standing water"],
    "crop_stage": ["growth stage", "stage", "अवस्था", "avastha", "my rice", "मेरा धान", "मेरे धान", "mera dhan", "kitne din ka", "how old"],
    "crop_suggestion": ["which crop should", "what should i grow", "what to grow", "crop suggestion", "suggest", "कौन सी फसल लगाऊँ",
                        "कौन सी फसल लगानी", "कौनसी फसल लगानी", "फसल लगानी चाहिए", "kaun si fasal lagani", "fasal lagani",
                        "कौन सी फसल बोऊँ", "क्या उगाऊँ", "क्या बोऊँ", "कौनसी फसल लगाएं", "fasal sujhav", "sujhav", "सुझाव",
                        "kaun si fasal lagau", "kya ugau", "kya bou", "kaunsi fasal lagaye"],
    "soil_texture": ["texture", "बनावट", "sand", "silt", "clay", "रेत", "बालू", "गाद", "चिकनी", "दोमट", "loam", "mitti ka prakar",
                     "मिट्टी का प्रकार", "type of soil", "soil type", "hold water", "पानी रोक"],
    "soil_ph": ["ph", "पीएच", "क्षारीय", "अम्लीय", "acidic", "alkaline", "khaari"],
    "soil_organic_carbon": ["organic carbon", "जैविक कार्बन", "कार्बन", "carbon", "jaivik"],
    "soil_npk": ["npk", "nitrogen", "phosphorus", "potassium", "potash", "नाइट्रोजन", "फॉस्फोरस", "पोटाश", "पोटैशियम",
                 "nutrient", "nutrients", "पोषक"],
    "soil_cec": ["cec", "cation"],
    "soil_moisture": ["moisture", "नमी", "nami", "गीली", "सूखी", "wet", "dry soil"],
    "soil_summary": ["soil", "मिट्टी", "मिटटी", "mitti"],
    "groundwater": ["groundwater", "ground water", "water table", "भूजल", "जलस्तर", "जल स्तर", "bhujal", "पानी का स्तर",
                    "paani ka star", "pani ka level", "water level"],
    "water_availability": ["well", "wells", "tube well", "tube wells", "tubewell", "tubewells", "ट्यूबवेल", "कुआँ", "कुएँ",
                           "canal", "नहर", "nahar", "water availability", "पानी मिलता", "पानी की उपलब्धता", "paani milta"],
    "rainfall": ["rain", "rainfall", "बारिश", "वर्षा", "barish", "baarish", "mm"],
    "rainfall_compare": ["which month", "किस महीने", "kis mahine", "most rain", "सबसे ज़्यादा बारिश", "sabse zyada barish",
                         "month by month", "महीनेवार"],
    "temperature": ["temperature", "तापमान", "गर्मी", "ठंड", "taapmaan", "tapman", "garmi", "thand", "hot", "cold"],
    "humidity": ["humidity", "आर्द्रता", "aardrata", "humid", "उमस", "umas"],
    "wind": ["wind", "हवा", "hawa"],
    "season_summary": ["monsoon", "मानसून", "मौसम", "mausam", "weather", "season so far", "this season's weather"],
    "ndvi": ["ndvi", "हरियाली", "hariyali", "greenery", "green", "उपग्रह", "सैटेलाइट", "satellite", "satellite data",
             "satellite information", "satellite greenness", "earth engine", "google earth engine", "gee",
             "उपग्रह की जानकारी", "सैटेलाइट की जानकारी", "उपग्रह डेटा", "सैटेलाइट डेटा", "upgrah", "upgrah data"],
    "ndvi_compare": ["pichhle image", "two dates", "दो तारीख", "पहले से", "compared to last image", "change in greenery",
                     "हरियाली बदली", "hariyali badli"],
    "satellite_quality": ["cloud", "cloudy", "clouds", "बादल", "badal", "image date", "तस्वीर की तारीख", "visible", "coverage"],
    "land_cover": ["land cover", "land use", "ज़मीन का उपयोग", "जमीन का उपयोग", "trees", "पेड़", "built", "buildings", "मकान",
                   "cropland", "कितनी ज़मीन पर खेती"],
    "crops_present": ["which crops", "कौन सी फसलें", "kaun si faslein", "crops grown", "फसलें", "fasalein", "kya ugaya", "गाँव में कौन"],
    "crop_area": ["hectare", "hectares", "हेक्टेयर", "crop area", "रकबा", "rakba", "how much land", "acre"],
    "crop_calendar": ["sow", "sown", "sowing", "बुवाई", "बोआई", "buvai", "harvest", "harvested", "कटाई", "katai", "calendar",
                      "कब बोते", "kab bote", "kab katai", "कब काटें", "कब बो", "कब लगा", "kab bo", "kab laga", "when to plant", "when should i plant"],
    "mandi_prices": ["mandi", "मंडी", "price", "prices", "भाव", "दाम", "कीमत", "bhav", "daam", "rate", "keemat"],
    "mandi_compare": ["highest price", "सबसे ज़्यादा भाव", "sabse zyada bhav", "which mandi", "किस मंडी", "kis mandi",
                      "compare price", "भाव की तुलना"],
    "yield": ["yield", "पैदावार", "उपज", "upaj", "paidawar", "production", "उत्पादन"],
    "yield_compare": ["which crop gives more", "सबसे ज़्यादा पैदावार", "sabse zyada upaj", "compare yield", "पैदावार की तुलना"],
}
EXPLAIN_WORDS = ["what does", "meaning", "mean", "means", "explain", "matlab", "मतलब", "क्या होता", "क्या होती",
                 "समझाइए", "समझाओ", "samjhao", "kya hota", "kya hoti"]
EXPLAINABLE = {"ndvi": "explain_ndvi", "soil_texture": "explain_soil_texture", "soil_npk": "explain_npk",
               "soil_ph": "explain_ph", "soil_organic_carbon": "explain_organic_carbon", "soil_cec": "explain_cec",
               "soil_moisture": "explain_soil_moisture", "groundwater": "explain_groundwater",
               "rainfall": "explain_rainfall", "humidity": "explain_humidity", "land_cover": "explain_land_cover",
               "mandi_prices": "explain_mandi_price", "yield": "explain_yield", "field_water": "explain_awd"}
# Fertilizer/pesticide advice stays out of the demo. (Watering is answered by the demo rules.)
ADVICE_WORDS = ["fertilizer", "fertiliser", "urea", "dap", "pesticide", "spray", "खाद", "यूरिया", "डीएपी", "कीटनाशक",
                "छिड़काव", "khad", "yuria", "keetnashak"]
DISEASE_WORDS = ["disease", "pest", "insect", "yellow leaves", "fungus", "बीमारी", "रोग", "कीड़", "कीट", "पत्ते पीले",
                 "bimari", "rog", "keeda", "keede", "patte peele"]
_ORDER = ["irrigation_decision", "crop_suggestion", "field_water", "crop_stage", *[k for k in KW if k not in
          ("irrigation_decision", "crop_suggestion", "field_water", "crop_stage")]]


def _has(text: str, words: list[str]) -> bool:
    low = text.lower()
    for w in words:
        if re.search(r"[a-z]", w):
            if re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low):
                return True
        elif w in text:
            return True
    return False


# --- crop choice and crop mentions -----------------------------------------------------------
# Crop choice is recognised by its structure (a growing verb + a question word, a season or the word
# "crop"), not by one fixed phrase, so paraphrases like "What can I plant in Rabi season?" work.
_STRONG_VERBS = ["grow", "plant", "sow", "cultivate", "उगा", "उगाऊँ", "बोऊँ", "बोएँ", "बोयें", "बोना", "बोएं",
                 "ugau", "ugaun", "ugaye", "ugana", "ugaayen", "bou", "boun", "boye", "bona"]
_WEAK_VERBS = ["लगाऊँ", "लगाएँ", "लगाएं", "लगायें", "लगानी", "लगाना", "lagau", "lagaun", "lagaye", "lagayen", "lagani",
               "lagana", "put in", "take"]
_CHOICE_WORDS = ["what", "which", "best", "good", "suitable", "suit", "should", "kya", "kaun", "kaunsi", "konsi",
                 "कौन", "कौनसी", "क्या", "अच्छी", "अच्छा", "सही", "badhiya", "accha", "achha"]
_CROP_NOUNS = ["crop", "crops", "fasal", "fasle", "फसल", "फ़सल", "फसलें"]
_SEASON_NAMES = ["rabi", "रबी", "kharif", "खरीफ", "खरीफ़", "winter crop", "summer crop"]
_WATER_WORDS = ["पानी", "paani", "pani", "water", "सिंचाई", "irrigat"]
_WHEN_WORDS = ["when", "kab", "कब"]
_VILLAGE_WORDS = ["village", "गाँव", "गांव", "gaon", "gaanv", "people", "log"]

# canonical crop -> words that name it (English, Hindi, romanised)
CROP_WORDS = {
    "wheat": ["wheat", "गेहूँ", "गेहूं", "गेंहू", "gehun", "gehu", "gehoon"],
    "mustard": ["mustard", "सरसों", "सरसो", "sarson", "sarso"],
    "rice": ["rice", "paddy", "धान", "चावल", "dhan", "dhaan", "chawal", "basmati", "बासमती"],
    "maize": ["maize", "corn", "मक्का", "makka", "makki"],
    "sugarcane": ["sugarcane", "गन्ना", "ganna"],
    "chickpea (chana)": ["chickpea", "chana", "gram", "चना"],
    "green gram (moong)": ["moong", "mung", "green gram", "मूंग", "मूँग"],
    "potato": ["potato", "आलू", "aloo", "alu"],
    # crops the demo has no data for (answers say so instead of guessing)
    "tomato": ["tomato", "टमाटर", "tamatar"],
    "onion": ["onion", "प्याज", "pyaz", "pyaj"],
    "cotton": ["cotton", "कपास", "kapas"],
    "soybean": ["soybean", "soyabean", "सोयाबीन"],
}
CROP_HI_EXTRA = {"tomato": "टमाटर", "onion": "प्याज", "cotton": "कपास", "soybean": "सोयाबीन"}


def mentioned_crops(text: str) -> list[str]:
    hits = [k for k, words in CROP_WORDS.items() if _has(text, words)]
    if "green gram (moong)" in hits and "chickpea (chana)" in hits and not _has(text, ["chickpea", "chana", "चना"]):
        hits.remove("chickpea (chana)")  # "green gram" contains "gram"
    return hits


def crop_name(crop: str, lang: str) -> str:
    if lang == "hi":
        return CROP["hi"].get(crop) or CROP_SUGG_HI.get(crop) or CROP_HI_EXTRA.get(crop, crop)
    return CROP["en"].get(crop, crop)


_GENERIC_ITEMS = {"crop", "crops", "my", "the", "a", "it", "this", "that", "paddy", "grain", "today", "fasal", "फसल", "फसलों"}


def unknown_item(text: str) -> str | None:
    """The item in "price/yield of X" / "X का भाव" when X is not a crop in the demo (e.g. gold)."""
    low = text.lower()
    m = re.search(r"(?:price|rate|yield|cost)s?\s+(?:of|for)\s+([a-z]+)", low) or \
        re.search(r"(\S+)\s+(?:का|की)\s+(?:भाव|दाम|कीमत|पैदावार|उपज)", text) or \
        re.search(r"([a-z]+)\s+(?:ka|ki)\s+(?:bhav|daam|keemat|paidawar|upaj)", low)
    if not m:
        return None
    word = m.group(1).strip("?.,!।")
    if word in _GENERIC_ITEMS or mentioned_crops(word):
        return None
    return word


def is_crop_choice(text: str) -> bool:
    if _has(text, _WHEN_WORDS) or (_has(text, _VILLAGE_WORDS) and not _has(text, ["should i", "मुझे", "mujhe"])):
        return False  # "when do I sow…" is the calendar; "what does the village grow" is crops present
    strong, weak = _has(text, _STRONG_VERBS), _has(text, _WEAK_VERBS)
    noun, named = _has(text, _CROP_NOUNS), _has(text, _SEASON_NAMES)
    choice = _has(text, _CHOICE_WORDS)
    if strong and (choice or named or noun):
        return True
    if weak and not _has(text, _WATER_WORDS) and (noun or named) and (choice or named):
        return True
    # "Which crops are good for Rabi?", "Is wheat good for Rabi?"
    return bool(named and (noun or mentioned_crops(text)) and choice)


def classify_keywords(question: str) -> list[str]:
    found = [t for t in _ORDER if _has(question, KW[t])]
    # "satellite" is deliberately a broad demo-data trigger. If the caller asks specifically
    # about image quality, do not add an unrelated greenness answer unless NDVI/greenness was
    # actually named as well.
    if "satellite_quality" in found and "ndvi" in found and not _has(question, ["ndvi", "हरियाली", "hariyali", "greenery"]):
        found.remove("ndvi")
    if is_crop_choice(question):
        found = ["crop_suggestion"] + [t for t in found if t not in ("crop_calendar", "crops_present", "season_summary")]
    if season(question) == "rabi" or _has(question, ["kharif", "खरीफ", "खरीफ़"]):
        # The monsoon weather summary is not an answer about a named crop season.
        if not _has(question, ["weather", "rain", "बारिश", "barish", "mausam kaisa", "मौसम कैसा"]):
            found = [t for t in found if t != "season_summary"]
    found = reduce_topics(found)
    if _has(question, EXPLAIN_WORDS):
        found = [EXPLAINABLE.get(t, t) for t in found]
    return list(dict.fromkeys(found))


def reduce_topics(found: list[str]) -> list[str]:
    """Drop topics already covered by a broader answer (applied to keyword and LLM topics alike)."""
    found = list(dict.fromkeys(found))
    soil_specific = {"soil_texture", "soil_ph", "soil_organic_carbon", "soil_npk", "soil_cec", "soil_moisture"}
    if "soil_summary" in found and soil_specific & set(found):
        found.remove("soil_summary")
    if "irrigation_decision" in found:
        # A watering question is answered as one decision that already uses rain, soil and field water.
        found = ["irrigation_decision"] + [t for t in found if t not in (
            "rainfall", "field_water", "crop_stage", "soil_summary", "soil_moisture", "water_availability", "groundwater")]
    if "crop_suggestion" in found:
        found = ["crop_suggestion"] + [t for t in found if t not in ("crops_present", "season_summary", "soil_summary")]
    for pair in (("rainfall_compare", "rainfall"), ("ndvi_compare", "ndvi"), ("mandi_compare", "mandi_prices"),
                 ("yield_compare", "yield")):
        if pair[0] in found and pair[1] in found:
            found.remove(pair[1])
    if "season_summary" in found and {"rainfall", "rainfall_compare", "temperature", "humidity", "wind"} & set(found):
        found.remove("season_summary")
    return list(dict.fromkeys(found))


# --- context slots ---------------------------------------------------------------------------

_DEV = str.maketrans("०१२३४५६७८९", "0123456789")
_NUM_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "a week": 7, "a day": 1,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "chah": 6, "saat": 7,
    "aath": 8, "nau": 9, "das": 10, "gyarah": 11, "barah": 12, "terah": 13, "chaudah": 14, "pandrah": 15, "hafte": 7,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
    "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14, "पंद्रह": 15, "हफ्ते": 7, "हफ़्ते": 7,
}
_DAY = r"(?:days?|din|दिन|हफ्ते|हफ़्ते|hafte|week)"


def days_since_watering(text: str) -> int | None:
    t = text.lower().translate(_DEV)
    if re.search(r"\b(?:yesterday|kal)\b", t) or re.search(r"(?:^|\s)कल(?:\s|$)", t):
        return 1
    if re.search(r"(?:a|one|ek|एक)\s+(?:week|hafte|हफ्ते|हफ़्ते)", t) or "हफ्ते पहले" in t or "hafte pehle" in t:
        return 7
    m = re.search(r"(\d{1,2})\s*" + _DAY, t)
    if m:
        return int(m.group(1))
    for word, n in sorted(_NUM_WORDS.items(), key=lambda kv: -len(kv[0])):
        if word in ("hafte", "हफ्ते", "हफ़्ते", "a week", "a day"):
            continue
        pat = (r"(?<![a-z])" + re.escape(word) + r"\s*" + _DAY) if re.search(r"[a-z]", word) else (re.escape(word) + r"\s*" + _DAY)
        if re.search(pat, t):
            return n
    return None


def season(text: str) -> str | None:
    if _has(text, ["kharif", "खरीफ", "खरीफ़", "monsoon", "मानसून", "barsat", "बरसात", "rainy season", "summer crop"]):
        return "kharif"
    if _has(text, ["rabi", "रबी", "winter", "सर्दी", "sardi", "jaade", "जाड़े"]):
        return "rabi"
    return None


FOLLOW_UP = {
    "days": {"en": "When did you last water your rice? Please say how many days ago.",
             "hi": "आपने धान में आखिरी बार पानी कब दिया था? कृपया बताइए कितने दिन पहले।"},
    "season": {"en": "For which season — Kharif, the monsoon season, or Rabi, the winter season?",
               "hi": "किस मौसम के लिए — खरीफ़ यानी बरसात, या रबी यानी सर्दी?"},
}

# --- dataset and wording ---------------------------------------------------------------------

_DATA: dict | None = None


def dataset() -> dict:
    global _DATA
    if _DATA is None:
        _DATA = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    return _DATA


CROP = {"en": {"wheat": "wheat", "mustard": "mustard", "sugarcane": "sugarcane", "rice": "rice", "paddy": "paddy",
               "potato": "potato", "maize": "maize", "other": "other crops"},
        "hi": {"wheat": "गेहूँ", "mustard": "सरसों", "sugarcane": "गन्ना", "rice": "धान", "paddy": "धान",
               "potato": "आलू", "maize": "मक्का", "other": "अन्य फसलें"}}
CROP_SUGG_HI = {"rice": "धान", "maize": "मक्का", "green gram (moong)": "मूंग", "wheat": "गेहूँ", "mustard": "सरसों",
                "chickpea (chana)": "चना"}
MONTH = {"en": {"06": "June", "07": "July", "08": "August (so far)"},
         "hi": {"06": "जून", "07": "जुलाई", "08": "अगस्त (अब तक)"}}
LC = {"en": {"cropland": "cropland", "trees": "trees", "built_up": "built-up area", "water": "water", "other": "other land"},
      "hi": {"cropland": "खेती की ज़मीन", "trees": "पेड़", "built_up": "बसावट/मकान", "water": "पानी", "other": "अन्य ज़मीन"}}

NOTICE = {
    "en": "Simulated demo data for {village} — example values, not real measurements.",
    "hi": "{village} का सिम्युलेटेड डेमो डेटा — उदाहरण के मान, असली माप नहीं।",
}
ADVICE = {
    "en": "This demo does not give fertilizer or pesticide advice. For that, please ask your Krishi Vigyan Kendra.",
    "hi": "यह डेमो खाद या कीटनाशक की सलाह नहीं देता। इसके लिए अपने कृषि विज्ञान केंद्र से पूछें।",
}
DISEASE = {
    "en": "This demo cannot identify crop diseases or pests. Please show the plants to your Krishi Vigyan Kendra or an agriculture officer.",
    "hi": "यह डेमो फसल की बीमारी या कीट नहीं पहचान सकता। कृपया पौधे अपने कृषि विज्ञान केंद्र या कृषि अधिकारी को दिखाएँ।",
}
FALLBACK = {
    "en": "I don't have that in this demo. You can ask about watering your rice, crop suggestions, soil, water, rain and weather, satellite greenery, crops, sample mandi prices and yields, or what these terms mean.",
    "hi": "यह जानकारी इस डेमो में नहीं है। आप धान में पानी, फसल के सुझाव, मिट्टी, पानी, बारिश और मौसम, उपग्रह से हरियाली, फसलें, नमूना मंडी भाव और पैदावार, या इन शब्दों का मतलब पूछ सकते हैं।",
}
TOO_MANY = {"en": "Ask about one topic at a time for more.", "hi": "और जानकारी के लिए एक-एक करके पूछें।"}


def irrigation(d: dict, lang: str, days: int) -> tuple[str, list[str]]:
    """Demo rule (illustrative, AWD-style): uses stage, recent rain, field-water reading and soil together."""
    f, r, w, s = d["farm"], d["demo_rules"], d["weather"], d["soil"]
    hi = lang == "hi"
    flowering = f["stage"] in r["standing_water_stages"]
    rained = w["last3_rain_mm"] >= r["rain_wait_mm_3days"]
    dry = f["field_water_cm"] <= r["awd_threshold_cm"]
    below = abs(f["field_water_cm"])
    depth = r["irrigation_depth_cm"]
    if rained:
        decision = "wait"
    elif flowering or dry or days >= 8:
        decision = "water"
    else:
        decision = "wait"
    if decision == "water":
        summary = (f"डेमो उदाहरण: हाँ, आज धान में पानी दीजिए, लगभग {depth} सेमी। खेत की नली में पानी मिट्टी से {below} सेमी नीचे चला गया है, "
                   f"पिछले हफ्ते सिर्फ़ {w['last7_rain_mm']} मिमी बारिश हुई, और कल्ले निकलने के समय धान को नम मिट्टी चाहिए।" if hi else
                   f"Demo example: yes — water your rice today, about {depth} cm. The water in your field tube has dropped {below} cm below the soil, "
                   f"only {w['last7_rain_mm']} mm of rain fell this week, and rice needs moist soil while it is forming new shoots.")
    else:
        summary = (f"डेमो उदाहरण: अभी रुकिए। खेत में अभी पर्याप्त नमी है; दो दिन बाद खेत की नली फिर देखें।" if hi else
                   f"Demo example: wait for now. The field still has enough water; check the field tube again in two days.")
    details = ([f"आपने बताया: {days} दिन पहले पानी दिया था। खेत के रिकॉर्ड में भी आखिरी सिंचाई {f['last_irrigation_days']} दिन पहले, {f['last_irrigation_depth_cm']} सेमी।",
                f"फसल: {f['crop_hi']}, {f['stage_hi']}; {f['next_stage_hi']}।",
                f"खेत की पानी की नली: {f['field_water_cm']} सेमी ({f['field_water_date']}) — ऋण चिह्न यानी मिट्टी की सतह से नीचे। डेमो नियम: {abs(r['awd_threshold_cm'])} सेमी से नीचे जाए तो पानी दें।",
                f"बारिश: पिछले 3 दिन {w['last3_rain_mm']} मिमी, पिछले 7 दिन {w['last7_rain_mm']} मिमी (पूर्वानुमान शामिल नहीं)।",
                f"मिट्टी: {s['texture_hi']}, पानी अच्छी तरह रोकती है (लगभग {s['available_water_mm_per_m']} मिमी प्रति मीटर), इसलिए अगली बार पानी से पहले नली देखें।",
                "बाली निकलने और फूल आने के समय खेत में लगभग 5 सेमी पानी खड़ा रखना डेमो नियमों में है।",
                "यह सिम्युलेटेड खेत के लिए डेमो नियमों का उदाहरण है, असली सलाह नहीं।"] if hi else
               [f"You said: last watered {days} days ago. The farm record also shows the last irrigation {f['last_irrigation_days']} days ago, {f['last_irrigation_depth_cm']} cm.",
                f"Crop: {f['crop_en']}, {f['stage_en']}; {f['next_stage_en']}.",
                f"Field water tube: {f['field_water_cm']} cm on {f['field_water_date']} — minus means below the soil surface. Demo rule: water when it drops past {abs(r['awd_threshold_cm'])} cm.",
                f"Rain: {w['last3_rain_mm']} mm in the last 3 days, {w['last7_rain_mm']} mm in the last 7 days (no forecast used).",
                f"Soil: {s['texture_en']}, holds water well (about {s['available_water_mm_per_m']} mm per metre), so check the tube before the next watering.",
                "At panicle and flowering time the demo rules keep about 5 cm of standing water.",
                "This is an illustrative demo-rule result for a simulated farm, not real advice."])
    return summary, details


def _crop_items(d: dict, which: str) -> list[dict]:
    return d["crop_suggestions"][which]


def _season_name(which: str, lang: str) -> str:
    return ("खरीफ़" if which == "kharif" else "रबी") if lang == "hi" else ("Kharif" if which == "kharif" else "Rabi")


def crop_suggestion(d: dict, lang: str, which: str) -> tuple[str, list[str]]:
    """Answer first (the main crop), a short reason from the fixture, then the low-water alternatives.
    Uses the season, the demo soil, water availability and the crop calendar. No weather values."""
    hi = lang == "hi"
    s, w, cal = d["soil"], d["water"], d["crops"]["calendar"]
    items = _crop_items(d, which)
    names = [crop_name(i["crop"], lang) for i in items]
    sname = _season_name(which, lang)
    main = items[0]["crop"]
    sow = cal.get(main)
    if which == "rabi":
        summary = (f"डेमो उदाहरण, {sname} के लिए: {names[0]} लगाइए — यह यहाँ की आम रबी फसल है और आपकी {s['texture_hi']} मिट्टी के लिए ठीक है"
                   + (f"; बुवाई {sow['sow_hi']}" if sow else "") + "। "
                   f"भूजल पिछले साल से गहरा है ({w['groundwater_depth_prev_m']} से {w['groundwater_depth_m']} मीटर), इसलिए पानी कम हो तो "
                   f"{names[1]} या {names[2]} चुनें — इन्हें कम पानी चाहिए।" if hi else
                   f"Demo example for {sname}: grow {names[0]} — it is the usual Rabi crop here and suits your {s['texture_en']} soil"
                   + (f"; sow it {sow['sow_en']}" if sow else "") + ". "
                   f"Groundwater is deeper than last year ({w['groundwater_depth_prev_m']} to {w['groundwater_depth_m']} m), so if water is short, "
                   f"choose {names[1]} or {names[2]} — they need less water.")
    else:
        summary = (f"डेमो उदाहरण, {sname} के लिए: {names[0]} लगाइए — आपकी {s['texture_hi']} मिट्टी पानी रोकती है और नहर का पानी मिलता है"
                   + (f"; रोपाई {sow['sow_hi']}" if sow else "") + "। "
                   f"पानी कम हो तो {names[1]} लें, उसे बहुत कम पानी चाहिए; {names[2]} छोटी अवधि की फसल है।" if hi else
                   f"Demo example for {sname}: grow {names[0]} — your {s['texture_en']} soil holds water and canal water is available"
                   + (f"; plant it {sow['sow_en']}" if sow else "") + ". "
                   f"If water is short, choose {names[1]}, which needs much less water; {names[2]} is a short crop.")
    details = [f"{n}: {i['why_hi' if hi else 'why_en']}" for n, i in zip(names, items)]
    details.append(f"मिट्टी: {s['texture_hi']}, लगभग {s['available_water_mm_per_m']} मिमी पानी प्रति मीटर रोकती है (नमूना {s['sample_date']})।" if hi else
                   f"Soil: {s['texture_en']}, holds about {s['available_water_mm_per_m']} mm of water per metre (sample {s['sample_date']}).")
    details.append(f"पानी: भूजल {w['groundwater_depth_m']} मीटर ({w['groundwater_date']}), पहले {w['groundwater_depth_prev_m']} मीटर ({w['groundwater_prev_date']}); "
                   f"{w['wells_total']} में से {w['wells_working']} कुएँ चालू; नहर {w['canal_rotation_hi']}।" if hi else
                   f"Water: groundwater {w['groundwater_depth_m']} m ({w['groundwater_date']}), was {w['groundwater_depth_prev_m']} m ({w['groundwater_prev_date']}); "
                   f"{w['wells_working']} of {w['wells_total']} wells working; canal {w['canal_rotation_en']}.")
    for i in items:
        c = cal.get(i["crop"])
        if c:
            details.append(f"{crop_name(i['crop'], lang)}: बुवाई {c['sow_hi']}, कटाई {c['harvest_hi']} (उदाहरण कैलेंडर)।" if hi else
                           f"{crop_name(i['crop'], lang)}: sow {c['sow_en']}, harvest {c['harvest_en']} (example calendar).")
    details.append("यह सिम्युलेटेड खेत के लिए उदाहरण सुझाव है; बीज, बाज़ार और अपने कृषि विज्ञान केंद्र से भी बात करें।" if hi else
                   "Illustrative suggestions for a simulated farm; also consider seed, market and your Krishi Vigyan Kendra.")
    return summary, details


_PRICE_KEY = {"rice": "paddy"}
NO_CROP_DATA = {"en": "This demo has no {what} for {crop}.", "hi": "इस डेमो में {crop} का {what} नहीं है।"}
_WHAT = {"price": ("sample price", "नमूना भाव"), "yield": ("illustrative yield", "उदाहरण पैदावार"),
         "calendar": ("sowing calendar", "बुवाई कैलेंडर"), "suggestion": ("crop-choice rule", "फसल सुझाव नियम"),
         "area": ("village crop area", "गाँव का रकबा")}


def _no_data(what: str, crop: str, lang: str) -> str:
    return NO_CROP_DATA[lang].format(what=_WHAT[what][1 if lang == "hi" else 0], crop=crop_name(crop, lang))


def crop_specific(topic: str, crop: str, lang: str, d: dict, which: str | None) -> tuple[str, list[str]] | None:
    """One crop's answer for a crop topic, from the fixture only. None when the topic is not about crops."""
    hi = lang == "hi"
    m, c = d["markets"], d["crops"]
    n = crop_name(crop, lang)
    if topic in ("mandi_prices", "mandi_compare"):
        rows = [r for r in m["prices"] if r["crop"] == _PRICE_KEY.get(crop, crop)]
        if not rows:
            return _no_data("price", crop, lang), []
        unit = m["unit_hi" if hi else "unit_en"]
        each = ", ".join(f"{r['modal']} {unit} ({r['mandi_hi' if hi else 'mandi_en']})" for r in rows)
        n = crop_name(_PRICE_KEY.get(crop, crop), lang)  # mandis quote "paddy"
        return ((f"{n} का नमूना भाव: {each} — {m['price_date']} का उदाहरण, आज का भाव नहीं।" if hi else
                 f"Sample price of {n}: {each} — an example from {m['price_date']}, not today's prices."),
                [EXPLAIN[lang]["explain_mandi_price"]])
    if topic in ("yield", "yield_compare"):
        y = m["yield_q_ha"].get(crop)
        if y is None:
            return _no_data("yield", crop, lang), []
        return ((f"{n} की उदाहरण पैदावार: लगभग {y} क्विंटल/हेक्टेयर ({m['yield_season_hi']}) — पूर्वानुमान नहीं।" if hi else
                 f"Illustrative {n} yield: about {y} q/ha ({m['yield_season_en']}) — not a prediction."), [])
    if topic == "crop_calendar":
        v = c["calendar"].get(crop)
        if not v:
            return _no_data("calendar", crop, lang), []
        return ((f"उदाहरण कैलेंडर: {n} की बुवाई {v['sow_hi']}, कटाई {v['harvest_hi']}।" if hi else
                 f"Example calendar: sow {n} {v['sow_en']}; harvest in {v['harvest_en']}."), [])
    if topic in ("crops_present", "crop_area"):
        a = c["area_ha"].get(crop)
        if a is None:
            return _no_data("area", crop, lang), []
        return ((f"गाँव में लगभग {a} हेक्टेयर पर {n} है ({c['season_hi']})।" if hi else
                 f"About {a} ha of the village is under {n} ({c['season_en']})."), [])
    if topic == "crop_suggestion":
        seasons = [k for k, items in d["crop_suggestions"].items() if any(i["crop"] == crop for i in items)]
        if not seasons:
            return _no_data("suggestion", crop, lang), []
        which = which if which in seasons else seasons[0]
        item = next(i for i in _crop_items(d, which) if i["crop"] == crop)
        sname = _season_name(which, lang)
        v = c["calendar"].get(crop)
        text = (f"डेमो उदाहरण: {n} {sname} के लिए ठीक है — {item['why_hi']}" + (f"; बुवाई {v['sow_hi']}" if v else "") + "।" if hi else
                f"Demo example: {n} fits {sname} — {item['why_en']}" + (f"; sow it {v['sow_en']}" if v else "") + ".")
        return text, []
    return None


def topic_text(topic: str, lang: str, d: dict) -> tuple[str, list[str]]:  # noqa: C901 - flat per-topic branches
    s, w, wt, sat, c, m, f = d["soil"], d["water"], d["weather"], d["satellite"], d["crops"], d["markets"], d["farm"]
    hi = lang == "hi"
    img_new, img_old = sat["images"][-1], sat["images"][0]
    if topic == "field_water":
        return ((f"आपके खेत की पानी की नली में पानी मिट्टी से {abs(f['field_water_cm'])} सेमी नीचे है ({f['field_water_date']})।" if hi else
                 f"In your field water tube, the water is {abs(f['field_water_cm'])} cm below the soil ({f['field_water_date']})."),
                [EXPLAIN[lang]["explain_awd"]])
    if topic == "crop_stage":
        return ((f"आपका {f['crop_hi']} अभी {f['stage_hi']} में है; {f['next_stage_hi']}।" if hi else
                 f"Your {f['crop_en']} is at {f['stage_en']}; {f['next_stage_en']}."),
                [f"रोपाई: {f['transplanted']}; खेत {f['area_acre']} एकड़; पानी: {f['water_source_hi']}।" if hi else
                 f"Transplanted {f['transplanted']}; field {f['area_acre']} acres; water from {f['water_source_en']}."])
    if topic == "soil_texture":
        return ((f"आपकी मिट्टी {s['texture_hi']} है — यह पानी अच्छी तरह रोकती है।" if hi else
                 f"Your soil is {s['texture_en']} — it holds water well."),
                [f"रेत {s['sand_pct']}%, गाद {s['silt_pct']}%, चिकनी मिट्टी {s['clay_pct']}% (नमूना {s['sample_date']}); लगभग {s['available_water_mm_per_m']} मिमी पानी प्रति मीटर।" if hi else
                 f"Sand {s['sand_pct']}%, silt {s['silt_pct']}%, clay {s['clay_pct']}% (sample {s['sample_date']}); about {s['available_water_mm_per_m']} mm of water per metre."])
    if topic == "soil_ph":
        return ((f"मिट्टी हल्की क्षारीय है, pH {s['ph']} — 7 से ऊपर।" if hi else f"Soil pH is {s['ph']}, which is slightly alkaline (above 7)."),
                [EXPLAIN[lang]["explain_ph"]])
    if topic == "soil_organic_carbon":
        return ((f"जैविक कार्बन कम है, {s['organic_carbon_pct']}%।" if hi else f"Organic carbon is low, at {s['organic_carbon_pct']}%."),
                [EXPLAIN[lang]["explain_organic_carbon"]])
    if topic == "soil_npk":
        return ((f"नाइट्रोजन और पोटाश ठीक-ठाक हैं, फॉस्फोरस कम है।" if hi else "Nitrogen and potassium are moderate; phosphorus is low."),
                [f"नाइट्रोजन (N) {s['n_kg_ha']}, फॉस्फोरस (P) {s['p_kg_ha']}, पोटाश (K) {s['k_kg_ha']} किग्रा/हेक्टेयर।" if hi else
                 f"Available nutrients: nitrogen (N) {s['n_kg_ha']} kg/ha, phosphorus (P) {s['p_kg_ha']} kg/ha, potassium (K) {s['k_kg_ha']} kg/ha.",
                 "स्तर (कम/ठीक) सिर्फ़ इस डेमो की श्रेणियाँ हैं।" if hi else "The low/moderate words are demo categories only."])
    if topic == "soil_cec":
        return ((f"CEC {s['cec_cmol_kg']} cmol(c)/kg है — मिट्टी पोषक तत्व ठीक से पकड़ती है।" if hi else
                 f"CEC is {s['cec_cmol_kg']} cmol(c)/kg — the soil holds nutrients fairly well."), [EXPLAIN[lang]["explain_cec"]])
    if topic == "soil_moisture":
        return ((f"ऊपरी मिट्टी में नमी {s['moisture_pct']}% है ({s['moisture_date']})।" if hi else
                 f"Topsoil moisture is {s['moisture_pct']}% by volume ({s['moisture_date']})."), [EXPLAIN[lang]["explain_soil_moisture"]])
    if topic == "soil_summary":
        return ((f"आपकी मिट्टी {s['texture_hi']} है, पानी अच्छी तरह रोकती है, हल्की क्षारीय है, और इसमें जैविक कार्बन और फॉस्फोरस कम हैं।" if hi else
                 f"Your soil is {s['texture_en']}: it holds water well, is slightly alkaline, and is low in organic carbon and phosphorus."),
                [f"pH {s['ph']}; जैविक कार्बन {s['organic_carbon_pct']}%; N {s['n_kg_ha']}, P {s['p_kg_ha']}, K {s['k_kg_ha']} किग्रा/हेक्टेयर; रेत {s['sand_pct']}%, गाद {s['silt_pct']}%, चिकनी {s['clay_pct']}%; नमी {s['moisture_pct']}%।" if hi else
                 f"pH {s['ph']}; organic carbon {s['organic_carbon_pct']}%; N {s['n_kg_ha']}, P {s['p_kg_ha']}, K {s['k_kg_ha']} kg/ha; sand {s['sand_pct']}%, silt {s['silt_pct']}%, clay {s['clay_pct']}%; moisture {s['moisture_pct']}%."])
    if topic == "groundwater":
        diff = round(w["groundwater_depth_m"] - w["groundwater_depth_prev_m"], 1)
        return ((f"भूजल लगभग {w['groundwater_depth_m']} मीटर गहरा है — पिछले साल से {diff} मीटर नीचे।" if hi else
                 f"Groundwater is about {w['groundwater_depth_m']} m deep — {diff} m deeper than last year."),
                [f"{w['groundwater_date']}: {w['groundwater_depth_m']} मी; {w['groundwater_prev_date']}: {w['groundwater_depth_prev_m']} मी।" if hi else
                 f"{w['groundwater_date']}: {w['groundwater_depth_m']} m; {w['groundwater_prev_date']}: {w['groundwater_depth_prev_m']} m.",
                 EXPLAIN[lang]["explain_groundwater"]])
    if topic == "water_availability":
        return ((f"{w['wells_total']} में से {w['wells_working']} ट्यूबवेल चालू हैं; नहर का पानी बारी से आता है ({w['canal_rotation_hi']})।" if hi else
                 f"{w['wells_working']} of {w['wells_total']} tube wells are working; canal water comes by rotation ({w['canal_rotation_en']})."), [])
    if topic == "rainfall":
        return ((f"पिछले हफ्ते सिर्फ़ {wt['last7_rain_mm']} मिमी बारिश हुई; पिछले 30 दिनों में {wt['last30_rain_mm']} मिमी।" if hi else
                 f"Only {wt['last7_rain_mm']} mm of rain fell last week; {wt['last30_rain_mm']} mm in the last 30 days."),
                [f"इस मानसून में अब तक {wt['monsoon_total_mm']} मिमी, {wt['monsoon_rain_days']} दिन बारिश ({wt['last30_start']}–{wt['last30_end']} अवधि सहित)।" if hi else
                 f"So far this monsoon: {wt['monsoon_total_mm']} mm over {wt['monsoon_rain_days']} rainy days.", EXPLAIN[lang]["explain_rainfall"]])
    if topic == "rainfall_compare":
        months = wt["monthly_rain_mm"]
        top = max(months, key=months.get)
        parts = ", ".join(f"{MONTH[lang][k[5:]]} {v} {'मिमी' if hi else 'mm'}" for k, v in months.items())
        return ((f"सबसे ज़्यादा बारिश {MONTH[lang][top[5:]]} में हुई।" if hi else f"The most rain fell in {MONTH[lang][top[5:]]}."),
                [f"महीनेवार: {parts}।" if hi else f"By month: {parts}."])
    if topic == "temperature":
        return ((f"पिछले महीने दिन में औसतन {wt['last30_tmax_c']} °C और रात में {wt['last30_tmin_c']} °C रहा।" if hi else
                 f"Over the last month, days averaged {wt['last30_tmax_c']} °C and nights {wt['last30_tmin_c']} °C."), [])
    if topic == "humidity":
        return ((f"हवा में नमी ज़्यादा है, औसतन {wt['humidity_pct']}%।" if hi else f"The air is humid, averaging {wt['humidity_pct']}%."),
                [EXPLAIN[lang]["explain_humidity"]])
    if topic == "wind":
        return ((f"हवा हल्की है, लगभग {wt['wind_kmh']} किमी/घंटा, {wt['wind_dir_hi']} से।" if hi else
                 f"Wind is light, about {wt['wind_kmh']} km/h from the {wt['wind_dir_en']}."), [])
    if topic == "season_summary":
        return ((f"इस मानसून में अब तक {wt['monsoon_total_mm']} मिमी बारिश हुई, पर पिछला हफ्ता लगभग सूखा रहा; मौसम गर्म और उमस भरा है।" if hi else
                 f"This monsoon has brought {wt['monsoon_total_mm']} mm so far, but last week was almost dry; it is hot and humid."),
                [f"पिछले 30 दिन: {wt['last30_rain_mm']} मिमी, अधिकतम {wt['last30_tmax_c']} °C, न्यूनतम {wt['last30_tmin_c']} °C, आर्द्रता {wt['humidity_pct']}%।" if hi else
                 f"Last 30 days: {wt['last30_rain_mm']} mm, max {wt['last30_tmax_c']} °C, min {wt['last30_tmin_c']} °C, humidity {wt['humidity_pct']}%."])
    if topic == "ndvi":
        return ((f"यह डेमो में सिम्युलेटेड उपग्रह उदाहरण है, Google Earth Engine या लाइव तस्वीर नहीं। गाँव के इलाके का हरियाली अंक (NDVI) {img_new['ndvi']} है। यह फसल की सेहत या किसी खेत की माप नहीं बताता।" if hi else
                 f"This demo has a simulated satellite example, not Google Earth Engine or live imagery. The village area's greenness score (NDVI) is {img_new['ndvi']}. It does not show crop health or measure a field."),
                [f"तस्वीर की तारीख {img_new['date']}; बादल {img_new['cloud_pct']}%; इलाके का {img_new['coverage_pct']}% साफ़ दिखा।" if hi else
                 f"Image date {img_new['date']}; cloud {img_new['cloud_pct']}%; {img_new['coverage_pct']}% of the area clearly visible.",
                 EXPLAIN[lang]["explain_ndvi"]])
    if topic == "ndvi_compare":
        diff = round(img_new["ndvi"] - img_old["ndvi"], 2)
        return ((f"दो सिम्युलेटेड तस्वीरों में हरियाली अंक {img_old['ndvi']} से {img_new['ndvi']} हुआ। यह जाँचा हुआ रुझान या फसल की सेहत नहीं है।" if hi else
                 f"Across two simulated images, the greenness score went from {img_old['ndvi']} to {img_new['ndvi']}. This is not a validated trend or a sign of crop health."),
                [f"{img_old['date']}: {img_old['ndvi']}; {img_new['date']}: {img_new['ndvi']} (अंतर {diff:+})।" if hi else
                 f"{img_old['date']}: {img_old['ndvi']}; {img_new['date']}: {img_new['ndvi']} (difference {diff:+})."])
    if topic == "satellite_quality":
        return ((f"सबसे नई सिम्युलेटेड तस्वीर {img_new['date']} की है: बादल {img_new['cloud_pct']}%, इलाके का {img_new['coverage_pct']}% साफ़ दिखा।" if hi else
                 f"The latest simulated image is from {img_new['date']}: {img_new['cloud_pct']}% cloud, {img_new['coverage_pct']}% of the area clearly visible."), [])
    if topic == "land_cover":
        lc = sat["land_cover_pct"]
        parts = ", ".join(f"{LC[lang][k]} {v}%" for k, v in lc.items())
        return ((f"गाँव की लगभग तीन-चौथाई ज़मीन ({lc['cropland']}%) पर खेती है।" if hi else
                 f"About three-quarters of the village land ({lc['cropland']}%) is cropland."), [f"{parts}।" if hi else f"{parts}."])
    if topic == "crops_present":
        crops = ", ".join(CROP[lang][k] for k in c["area_ha"] if k != "other")
        return ((f"इस {c['season_hi']} में गाँव में मुख्य रूप से {crops} हैं; आगे {c['next_season_hi']}।" if hi else
                 f"This {c['season_en']}, the village mainly grows {crops}; next comes {c['next_season_en']}."), [])
    if topic == "crop_area":
        parts = ", ".join(f"{CROP[lang][k]} {v} {'हेक्टेयर' if hi else 'ha'}" for k, v in c["area_ha"].items())
        return ((f"गाँव में ज़्यादातर ज़मीन पर धान है, लगभग {c['area_ha']['rice']} हेक्टेयर।" if hi else
                 f"Most village land is under rice, about {c['area_ha']['rice']} ha."), [f"{parts}।" if hi else f"{parts}."])
    if topic == "crop_calendar":
        parts = [f"{CROP[lang][k]}: {'बुवाई' if hi else 'sowing'} {v['sow_hi' if hi else 'sow_en']}, {'कटाई' if hi else 'harvest'} {v['harvest_hi' if hi else 'harvest_en']}"
                 for k, v in c["calendar"].items()]
        return (("उदाहरण कैलेंडर: धान की कटाई अक्टूबर में, गेहूँ की बुवाई नवंबर में।" if hi else
                 "Example calendar: rice is harvested in October; wheat is sown in November."), parts)
    if topic in ("mandi_prices", "mandi_compare"):
        rows = sorted(m["prices"], key=lambda r: -r["modal"])
        unit = m["unit_hi" if hi else "unit_en"]
        lines = [f"{CROP[lang][r['crop']]}, {r['mandi_hi' if hi else 'mandi_en']}: {r['modal']} {unit}" for r in m["prices"]]
        paddy = next(r for r in m["prices"] if r["crop"] == "paddy")
        if topic == "mandi_compare":
            top = rows[0]
            summary = (f"नमूना भावों में सबसे ऊँचा {CROP[lang][top['crop']]} का है, {top['modal']} {unit} ({m['price_date']} का उदाहरण, आज का भाव नहीं)।" if hi else
                       f"Among the sample prices, {CROP[lang][top['crop']]} is highest at {top['modal']} {unit} (an example from {m['price_date']}, not today's prices).")
        else:
            summary = (f"नमूना भाव: धान लगभग {paddy['modal']} {unit} — {m['price_date']} का उदाहरण, आज का भाव नहीं।" if hi else
                       f"Sample price: paddy about {paddy['modal']} {unit} — an example from {m['price_date']}, not today's prices.")
        return summary, lines + [EXPLAIN[lang]["explain_mandi_price"]]
    if topic in ("yield", "yield_compare"):
        y = m["yield_q_ha"]
        items = sorted(y.items(), key=lambda kv: -kv[1])
        unit = "क्विंटल/हेक्टेयर" if hi else "q/ha"
        summary = (f"उदाहरण पैदावार: धान लगभग {y['rice']} {unit} — पूर्वानुमान नहीं।" if hi else
                   f"Illustrative yield: rice about {y['rice']} {unit} — not a prediction.")
        if topic == "yield_compare":
            summary = (f"उदाहरण आँकड़ों में सबसे ज़्यादा पैदावार {CROP[lang][items[0][0]]} की है, {items[0][1]} {unit} — पूर्वानुमान नहीं।" if hi else
                       f"In the illustrative figures, {CROP[lang][items[0][0]]} yields most at {items[0][1]} {unit} — not a prediction.")
        return summary, [", ".join(f"{CROP[lang][k]} {v} {unit}" for k, v in items) + f" ({m['yield_season_hi' if hi else 'yield_season_en']})"]
    if topic.startswith("explain_"):
        return EXPLAIN[lang].get(topic, ""), []
    return "", []


EXPLAIN = {
    "en": {
        "explain_ndvi": "NDVI is a greenness score from −1 to 1 that a satellite calculates from red and near-infrared light. Green plants give higher values. It covers an area including trees, so it cannot show crop health, disease or yield.",
        "explain_soil_texture": "Soil texture is the mix of sand, silt and clay. More clay holds more water; more sand drains faster. Clay loam holds water well.",
        "explain_npk": "N, P and K are nitrogen, phosphorus and potassium — the main plant foods. Soil tests report them in kilograms per hectare, and they vary across a field.",
        "explain_ph": "pH tells if soil is acidic (below 7), neutral (7) or alkaline (above 7). It affects how easily plants take up food.",
        "explain_organic_carbon": "Organic carbon comes from rotted plant and animal matter. More of it usually means better soil structure and fertility.",
        "explain_cec": "CEC shows how much plant food the soil can hold on to. Clay and organic matter raise it.",
        "explain_soil_moisture": "Soil moisture is how much water is in the soil right now. It changes every day with rain, watering and heat.",
        "explain_groundwater": "Groundwater depth is how far down the water is in wells. A bigger number means the water is deeper and pumping is harder.",
        "explain_rainfall": "Rain in millimetres is how deep the water would stand on flat ground. 10 mm is a 1 cm layer.",
        "explain_humidity": "Humidity is how much moisture is in the air, in percent. High humidity feels sticky.",
        "explain_land_cover": "Land cover shows what covers the ground — fields, trees, houses, water — mapped from satellite images, with some errors.",
        "explain_mandi_price": "The modal price is the price at which most produce sold in a mandi that day, in rupees per quintal (100 kg).",
        "explain_yield": "Yield is the harvest from an area, like quintals per hectare. It changes with weather, seed and care.",
        "explain_awd": "A field water tube is a pipe with holes set in the rice field. Looking inside shows how far the water is below the soil. Letting it drop a little before watering again saves water — this is called alternate wetting and drying.",
    },
    "hi": {
        "explain_ndvi": "NDVI −1 से 1 तक का हरियाली अंक है, जो उपग्रह लाल और निकट-अवरक्त रोशनी से निकालता है। हरे पौधों पर यह ज़्यादा होता है। इसमें पेड़ भी शामिल हैं, इसलिए यह फसल की सेहत, बीमारी या पैदावार नहीं बताता।",
        "explain_soil_texture": "मिट्टी की बनावट रेत, गाद और चिकनी मिट्टी का मेल है। ज़्यादा चिकनी मिट्टी ज़्यादा पानी रोकती है; ज़्यादा रेत पानी जल्दी निकाल देती है। चिकनी दोमट पानी अच्छा रोकती है।",
        "explain_npk": "N, P और K यानी नाइट्रोजन, फॉस्फोरस और पोटाश — पौधों का मुख्य भोजन। मिट्टी की जाँच इन्हें किलो प्रति हेक्टेयर में बताती है, और ये खेत में जगह-जगह बदलते हैं।",
        "explain_ph": "pH बताता है कि मिट्टी अम्लीय (7 से कम), उदासीन (7) या क्षारीय (7 से ज़्यादा) है। इससे पौधों के भोजन लेने पर असर पड़ता है।",
        "explain_organic_carbon": "जैविक कार्बन सड़े पौधों और जीवों से आता है। ज़्यादा हो तो आम तौर पर मिट्टी की बनावट और उपजाऊपन बेहतर होता है।",
        "explain_cec": "CEC बताता है कि मिट्टी कितना पौधों का भोजन पकड़ कर रख सकती है। चिकनी मिट्टी और जैविक पदार्थ इसे बढ़ाते हैं।",
        "explain_soil_moisture": "मिट्टी की नमी बताती है कि अभी मिट्टी में कितना पानी है। यह बारिश, सिंचाई और गर्मी से रोज़ बदलती है।",
        "explain_groundwater": "भूजल की गहराई बताती है कि कुएँ में पानी कितना नीचे है। बड़ा अंक यानी पानी ज़्यादा गहरा और खींचना मुश्किल।",
        "explain_rainfall": "मिलीमीटर में बारिश बताती है कि समतल ज़मीन पर पानी कितना गहरा खड़ा होता। 10 मिमी यानी 1 सेमी पानी।",
        "explain_humidity": "आर्द्रता हवा में नमी है, प्रतिशत में। ज़्यादा हो तो उमस लगती है।",
        "explain_land_cover": "ज़मीन का उपयोग बताता है कि ज़मीन पर क्या है — खेत, पेड़, मकान, पानी — उपग्रह तस्वीरों से बना, कुछ गलतियों के साथ।",
        "explain_mandi_price": "मोडल भाव वह भाव है जिस पर उस दिन मंडी में ज़्यादातर माल बिका, रुपये प्रति क्विंटल (100 किलो) में।",
        "explain_yield": "पैदावार यानी किसी ज़मीन से कितनी फसल निकली, जैसे क्विंटल प्रति हेक्टेयर। यह मौसम, बीज और देखभाल से बदलती है।",
        "explain_awd": "खेत की पानी की नली एक छेद वाला पाइप है जो धान के खेत में गाड़ा जाता है। इसमें देखकर पता चलता है कि पानी मिट्टी से कितना नीचे है। दोबारा पानी देने से पहले इसे थोड़ा नीचे जाने देने से पानी बचता है — इसे बारी-बारी से गीला-सूखा करना कहते हैं।",
    },
}


# --- conversation context (browser memory only; validated here) -------------------------------
# Allowed: validated topic IDs, structured details (days since watering, season), reply language,
# the slot a follow-up question asked for, how often it was re-asked, and a turn counter.
# Never question text or other free text. Unknown fields are ignored.

CONTEXT_KEYS = ("topics", "days", "season", "reply_language", "asked", "reasks", "turn")


def parse_context(raw) -> dict:
    ctx = {"topics": [], "days": None, "season": None, "reply_language": None, "asked": None, "reasks": 0, "turn": 0}
    if not isinstance(raw, dict):
        return ctx
    topics = raw.get("topics")
    if isinstance(topics, list):
        ctx["topics"] = [t for t in topics if isinstance(t, str) and t in TOPICS][:MAX_TOPICS]
    days = raw.get("days")
    if isinstance(days, int) and not isinstance(days, bool) and 0 <= days <= 60:
        ctx["days"] = days
    if raw.get("season") in ("kharif", "rabi"):
        ctx["season"] = raw["season"]
    if raw.get("reply_language") in ("en", "hi"):
        ctx["reply_language"] = raw["reply_language"]
    if raw.get("asked") in FOLLOW_UP:
        ctx["asked"] = raw["asked"]
    for key, hi in (("reasks", 1), ("turn", 1000)):
        v = raw.get(key)
        if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= hi:
            ctx[key] = v
    return ctx


FU_WORDS = {
    "why": ["why", "reason", "क्यों", "क्यूँ", "कारण", "kyon", "kyun", "kyu", "karan"],
    "simpler": ["simply", "simple", "simpler", "plain words", "आसान", "सरल", "aasan", "asan", "saral"],
    "tomorrow": ["tomorrow", "next day", "कल", "kal"],
    "meaning": ["what does that mean", "what does it mean", "what is that", "meaning of that", "इसका मतलब", "iska matlab",
                "uska matlab", "इसका क्या मतलब"],
    "check_next": ["check next", "what should i check", "next step", "what next", "आगे क्या", "क्या देखूँ",
                   "क्या देखें", "aage kya", "kya dekhu", "kya dekhen"],
}
FU_TEXT = {  # suggestion labels; each contains its own trigger words
    "why": {"en": "Why?", "hi": "क्यों?"},
    "simpler": {"en": "Explain that simply", "hi": "आसान भाषा में बताइए"},
    "check_next": {"en": "What should I check next?", "hi": "आगे क्या देखूँ?"},
    "tomorrow": {"en": "What about tomorrow?", "hi": "कल क्या?"},
    "meaning": {"en": "What does that mean?", "hi": "इसका मतलब क्या है?"},
}
CLARIFY = {"en": "What would you like to know — watering your rice, which crop to grow, your soil, recent rain, or sample prices?",
           "hi": "आप क्या जानना चाहते हैं — धान में पानी, कौन सी फसल लगाएँ, मिट्टी, हाल की बारिश, या नमूना भाव?"}
VAGUE_WORDS = ["help", "tell me", "what should i do", "what do i do", "anything", "kya karu", "kya karun", "क्या करूँ",
               "क्या करूं", "बताओ", "बताइए", "batao", "bataiye", "madad", "मदद"]
NO_CROP_FOLLOW = {"en": "This demo has no {crop} information for that. You can ask about {crop} prices, yield, sowing time or crop choice.",
                  "hi": "इसके लिए इस डेमो में {crop} की जानकारी नहीं है। आप {crop} का भाव, पैदावार, बुवाई का समय या फसल सुझाव पूछ सकते हैं।"}
ASK_AGAIN = {
    "days": {"en": "Sorry, I didn't catch the number of days. How many days ago did you water the rice?",
             "hi": "माफ़ कीजिए, दिन सुनाई नहीं दिए। धान में कितने दिन पहले पानी दिया था?"},
    "season": {"en": "Sorry, I didn't catch the season. Kharif or Rabi?",
               "hi": "माफ़ कीजिए, मौसम सुनाई नहीं दिया। खरीफ़ या रबी?"},
}
ASSUMED = {
    "days": {"en": "Using the sample farm record: last watered {n} days ago.",
             "hi": "नमूना खेत के रिकॉर्ड से: आखिरी पानी {n} दिन पहले।"},
    "season": {"en": "Using Kharif, the current season in the sample data.",
               "hi": "नमूना डेटा का मौजूदा मौसम खरीफ़ मानकर।"},
}
NEED_TOPIC = {"en": "What would you like me to explain? You can ask about watering, soil, rain, prices or crops.",
              "hi": "आप किस बारे में जानना चाहते हैं? पानी, मिट्टी, बारिश, भाव या फसल के बारे में पूछ सकते हैं।"}


def follow_up_intent(question: str) -> str | None:
    for intent in ("check_next", "simpler", "meaning", "why", "tomorrow"):
        if _has(question, FU_WORDS[intent]):
            return intent
    return None


def _explain_key(topic: str) -> str | None:
    if topic.startswith("explain_"):
        return topic
    return EXPLAINABLE.get(topic) or {"soil_summary": "explain_soil_texture", "ndvi_compare": "explain_ndvi",
                                      "rainfall_compare": "explain_rainfall", "mandi_compare": "explain_mandi_price",
                                      "yield_compare": "explain_yield", "irrigation_decision": "explain_awd"}.get(topic)


def follow_up_answer(intent: str, topic: str, lang: str, d: dict, ctx: dict) -> tuple[str, list[str]]:
    """Short follow-up replies from the demo dataset and demo rules only."""
    hi = lang == "hi"
    f, r, w = d["farm"], d["demo_rules"], d["weather"]
    group = TOPICS[topic][0]
    if intent == "why":
        if topic == "irrigation_decision":
            return ((f"क्योंकि नमूना रीडिंग में खेत की नली का पानी {abs(f['field_water_cm'])} सेमी नीचे है — {abs(r['awd_threshold_cm'])} सेमी की सीमा से ज़्यादा — "
                     f"पिछले हफ्ते सिर्फ़ {w['last7_rain_mm']} मिमी बारिश हुई, और कल्ले निकलते समय धान को नम मिट्टी चाहिए।" if hi else
                     f"Because in the sample readings the water in the field tube is {abs(f['field_water_cm'])} cm below the soil — past the {abs(r['awd_threshold_cm'])} cm mark — "
                     f"only {w['last7_rain_mm']} mm of rain fell last week, and rice needs moist soil while it forms new shoots."), [])
        if topic == "crop_suggestion":
            which = ctx.get("season") or "kharif"
            reasons = "; ".join(f"{crop_name(i['crop'], lang)}: {i['why_hi' if hi else 'why_en']}" for i in _crop_items(d, which))
            return ((f"क्योंकि डेमो नियमों में — {reasons}।" if hi else f"Because, in the demo rules — {reasons}."), [])
        key = _explain_key(topic)
        if key:
            return EXPLAIN[lang][key], []
        return ((f"यह सीधे नमूना रीडिंग से है।" if hi else "This comes straight from the sample readings."), topic_text(topic, lang, d)[1])
    if intent == "meaning":
        key = _explain_key(topic)
        if key:
            return EXPLAIN[lang][key], []
        if topic == "crop_suggestion":
            intent = "why"
        else:
            return ((f"यह सीधे नमूना रीडिंग से है।" if hi else "This comes straight from the sample readings."), topic_text(topic, lang, d)[1])
    if intent == "simpler":
        if topic == "irrigation_decision":
            return (("आसान शब्दों में: हाँ, आज धान में पानी दीजिए, क्योंकि खेत सूख रहा है।" if hi else
                     "In simple words: yes, give your rice water today, because the field is drying out."), [])
        simple = {
            "soil": ("आसान शब्दों में: आपकी मिट्टी पानी अच्छी तरह रोकती है, पर उसमें थोड़ी जैविक खाद और फॉस्फोरस कम है।",
                     "In simple words: your soil holds water well, but it is a little low in organic matter and phosphorus."),
            "water": ("आसान शब्दों में: कुओं में पानी पिछले साल से थोड़ा और नीचे है।",
                      "In simple words: the well water is a bit deeper down than last year."),
            "weather": ("आसान शब्दों में: पिछला हफ्ता लगभग सूखा रहा।", "In simple words: last week was almost dry."),
            "satellite": ("आसान शब्दों में: उपग्रह से गाँव का इलाका हरा दिखता है, पर इससे फसल की सेहत पता नहीं चलती।",
                          "In simple words: the village area looks green from the satellite, but that does not show crop health."),
            "markets": ("आसान शब्दों में: ये नमूना आँकड़े हैं; बेचने से पहले आज का भाव मंडी में देखें।",
                        "In simple words: these are sample figures; check today's price at your mandi before selling."),
            "crops": ("आसान शब्दों में: गाँव में अभी ज़्यादातर धान लगा है।", "In simple words: most of the village grows rice right now."),
        "crop_suggestion": None,
            "farm": ("आसान शब्दों में: आपका धान अभी बढ़ रहा है और उसे नम मिट्टी चाहिए।",
                     "In simple words: your rice is growing and needs moist soil."),
        }
        if topic == "crop_suggestion":
            which = ctx.get("season") or "kharif"
            n = [crop_name(i["crop"], lang) for i in _crop_items(d, which)]
            return ((f"आसान शब्दों में: {n[0]} लगाइए; पानी कम हो तो {n[1]}।" if hi else
                     f"In simple words: grow {n[0]}; if water is short, grow {n[1]}."), [])
        if simple.get(group):
            return simple[group][0 if hi else 1], []
        key = _explain_key(topic)
        return (EXPLAIN[lang][key] if key else topic_text(topic, lang, d)[0]), []
    if intent == "tomorrow":
        if topic == "irrigation_decision":
            days = (ctx.get("days") or f["last_irrigation_days"]) + 1
            summary, details = irrigation(d, lang, days)
            lead = (f"कल, यानी पानी देने के {days} दिन बाद, नमूना नियम के हिसाब से: " if hi else
                    f"Tomorrow, {days} days after watering, by the sample rule: ")
            return lead + summary.split(":", 1)[-1].strip(), details
        if group == "weather":
            return (("इस डेमो में मौसम का पूर्वानुमान नहीं है; मैं सिर्फ़ पिछले दिनों का मौसम बता सकता हूँ।" if hi else
                     "There is no weather forecast in this demo; I can only tell you about past days."), [])
        if group == "markets":
            return (("कल का भाव मैं नहीं बता सकता; ये नमूना आँकड़े हैं। कल मंडी में भाव देखें।" if hi else
                     "I can't tell tomorrow's price; these are sample figures. Check the rate at your mandi tomorrow."), [])
        return ((f"नमूना रीडिंग {d['scenario_date']} की हैं; कल की रीडिंग मेरे पास नहीं है।" if hi else
                 f"The sample readings are from {d['scenario_date']}; I don't have tomorrow's readings."), [])
    # check_next
    nxt = {
        "farm": ("दो दिन बाद खेत की नली फिर देखें; पानी 15 सेमी से नीचे जाए तो पानी दें — यह नमूना नियम है।",
                 "Check the field water tube again in two days; water when it drops past 15 cm below the soil — that is the sample rule."),
        "soil": ("अपने खेत की मिट्टी की जाँच करवाइए — उससे असली मान पता चलेंगे।",
                 "Get a soil test of your own field — it shows the real values."),
        "water": ("सीज़न से पहले अपने ट्यूबवेल में पानी का स्तर देखें।",
                  "Check the water level in your tube well before the season."),
        "weather": ("बारिश के बाद खेत की नली देखें कि खेत में कितना पानी बचा है।",
                    "After rain, check the field water tube to see how much water is left."),
        "satellite": ("खेत में घूमकर फसल खुद देखें; हरियाली अंक फसल की सेहत नहीं बताता।",
                      "Walk your field and look at the crop yourself; the greenness score does not show crop health."),
        "markets": ("बेचने से पहले आज का भाव अपनी मंडी में देखें।", "Check today's rate at your mandi before selling."),
        "crops": ("बीज की उपलब्धता देखें और अपने कृषि विज्ञान केंद्र से बात करें।",
                  "Check seed availability and talk to your Krishi Vigyan Kendra."),
        "explain": ("कोई और माप पूछिए, या खेत खुद जाकर देखें।", "Ask me about another reading, or check your field in person."),
    }
    return nxt.get(group, nxt["explain"])[0 if hi else 1], []


# Suggested next questions, specific to the answer just given. Each text is a question the demo
# itself answers (checked by the tests): either a follow-up intent or a question that classifies.
SUGGEST_Q = {
    "sow_main": {"en": "When should I sow {crop}?", "hi": "{crop} कब बोएँ?"},
    "price_main": {"en": "What is the price of {crop}?", "hi": "{crop} का भाव क्या है?"},
    "about_alt": {"en": "What about {crop}?", "hi": "{crop} के बारे में?"},
    "top_mandi": {"en": "Which mandi has the highest price?", "hi": "किस मंडी में सबसे ज़्यादा भाव है?"},
    "top_yield": {"en": "Which crop gives more yield?", "hi": "सबसे ज़्यादा पैदावार किसकी है?"},
    "rain_month": {"en": "Which month had the most rain?", "hi": "किस महीने सबसे ज़्यादा बारिश हुई?"},
    "cloudy": {"en": "Was the image cloudy?", "hi": "क्या तस्वीर में बादल थे?"},
    "groundwater": {"en": "Is the groundwater deeper than last year?", "hi": "क्या भूजल पिछले साल से गहरा है?"},
    "which_crop": {"en": "Which crop should I grow?", "hi": "मुझे कौन सी फसल लगानी चाहिए?"},
}


def suggestions(topics: list[str], lang: str, ctx: dict | None = None, d: dict | None = None) -> list[dict]:
    if not topics:
        return []
    t = topics[0]
    group = TOPICS[t][0]
    d = d or dataset()
    ctx = ctx or {}

    def fu(i):
        return {"id": i, "text": FU_TEXT[i][lang]}

    def q(key, **kw):
        return {"id": key, "text": SUGGEST_Q[key][lang].format(**kw)}

    if t == "irrigation_decision":
        out = [fu("why"), fu("tomorrow"), fu("check_next")]
    elif t == "crop_suggestion":
        items = _crop_items(d, ctx.get("season") or "kharif")
        main, alt = crop_name(items[0]["crop"], lang), crop_name(items[1]["crop"], lang)
        out = [fu("why"), q("sow_main", crop=main), q("about_alt", crop=alt)]
    elif group == "explain":
        out = [fu("simpler"), fu("check_next")]
    elif group == "weather":
        out = [fu("tomorrow"), *([] if t == "rainfall_compare" else [q("rain_month")]), fu("check_next")]
    elif group == "satellite":
        out = [fu("meaning"), *([] if t == "satellite_quality" else [q("cloudy")]), fu("check_next")]
    elif group == "markets":
        top = q("top_yield") if t.startswith("yield") else q("top_mandi")
        out = [fu("simpler"), *([] if t in ("mandi_compare", "yield_compare") else [top]), fu("check_next")]
    elif group == "water":
        out = [fu("meaning"), *([] if t == "groundwater" else [q("groundwater")]), fu("check_next")]
    elif group == "soil":
        out = [fu("meaning") if _explain_key(t) else fu("simpler"), q("which_crop"), fu("check_next")]
    elif group == "crops":
        out = [q("which_crop"), fu("check_next")]
    else:  # farm
        out = [fu("meaning") if _explain_key(t) else fu("simpler"), fu("check_next")]
    return out[:3]


def _demo_data_used(d: dict, topics: list[str]) -> list[dict]:
    groups = list(dict.fromkeys(TOPICS[t][0] for t in topics))
    return [{"data_type": f"demo_{g}", "status": "available", "provenance": "demo",
             "label": "Simulated example data", "source": f"AgriWise demo scenario ({d['dataset_id']}, fictional)",
             "credit": None} for g in groups]


def _answer_single(question: str, lang: str, llm=None, context=None) -> dict:
    d = dataset()
    ctx = parse_context(context)
    # Keywords first (measured 50/50 on the example set); the local LLM only handles questions the
    # keyword rules do not recognise (measured 24/50 alone on 2026-11-29: it over-picks explain_*).
    topics, method = classify_keywords(question), "keywords"
    intent = follow_up_intent(question) if ctx["topics"] or not topics else None
    crops = mentioned_crops(question)
    # "What about wheat?" — a crop named alone continues the current topic for that crop.
    if not topics and not intent and crops and ctx["topics"] and not ctx["asked"]:
        topic = ctx["topics"][0]
        got = crop_specific(topic, crops[0], lang, d, ctx["season"])
        if got is None:
            return _result(d, NO_CROP_FOLLOW[lang].format(crop=crop_name(crops[0], lang)), [], ctx["topics"], method, ctx, lang,
                           data_topics=[])
        return _result(d, got[0], got[1], [topic], method, ctx, lang)
    if not topics and llm is not None and not ctx["asked"] and not (intent and ctx["topics"]):
        try:
            topics = llm.classify(question, {k: v[1] for k, v in TOPICS.items()})
            method = "llm_classify"
            if not _has(question, EXPLAIN_WORDS):  # values, not definitions, unless asked what it means
                base = {v: k for k, v in EXPLAINABLE.items()}
                topics = [base.get(t, t) for t in topics]
        except Exception:  # noqa: BLE001 - any LLM failure: keep the (empty) keyword result
            topics = []
    topics = [t for t in topics if t in TOPICS]
    if method == "llm_classify" and season(question) == "rabi":
        topics = [t for t in topics if t != "season_summary"]  # the weather summary is the monsoon (Kharif) one
    topics = reduce_topics(topics)
    advice, disease = _has(question, ADVICE_WORDS), _has(question, DISEASE_WORDS)

    days = days_since_watering(question)
    sea = season(question)
    # A reply to our own follow-up question ("how many days?" / "which season?").
    if ctx["asked"] and not topics:
        topics = list(ctx["topics"]) or (["irrigation_decision"] if ctx["asked"] == "days" else ["crop_suggestion"])
    note = None
    if "irrigation_decision" in topics and days is None:
        days = ctx["days"]
        if days is None:
            if ctx["asked"] == "days" and ctx["reasks"] >= 1:
                days = d["farm"]["last_irrigation_days"]
                note = ASSUMED["days"][lang].format(n=days)
            else:
                return _follow_up("days", lang, method, d, ctx, again=ctx["asked"] == "days")
    if "crop_suggestion" in topics and sea is None:
        sea = ctx["season"]
        if sea is None:
            if ctx["asked"] == "season" and ctx["reasks"] >= 1:
                sea = "kharif"
                note = ASSUMED["season"][lang]
            else:
                return _follow_up("season", lang, method, d, ctx, again=ctx["asked"] == "season")

    # Follow-up about the previous topic ("why?", "explain simply", "tomorrow?", "what next?").
    if not topics and intent:
        if not ctx["topics"]:
            return _result(d, NEED_TOPIC[lang], [], [], method, ctx, lang)
        topic = ctx["topics"][0]
        text, details = follow_up_answer(intent, topic, lang, d, ctx)
        return _result(d, text, details, ctx["topics"], method, ctx, lang, data_topics=[topic])

    # The opening "Simulated demo data…" sentence is no longer spoken or written (removed 2026-11-29);
    # the interface labels each answer card as sample data instead. Specific qualifiers (prices not
    # current, yields not predictions, satellite values not crop health) stay in the sentences.
    parts, details, used = [], [], []
    one_crop = crops[0] if len(crops) == 1 else None
    item = unknown_item(question) if not crops else None
    if item and set(topics) & {"mandi_prices", "mandi_compare", "yield", "yield_compare"}:
        text = (f"इस डेमो में {item} का भाव या पैदावार नहीं है; नमूना आँकड़े सिर्फ़ धान, गेहूँ, मक्का और सरसों के हैं।" if lang == "hi" else
                f"This demo has no price or yield for {item}; the sample figures cover only paddy, wheat, maize and mustard.")
        return _result(d, text, [], [], method, ctx, lang)
    for t in topics[:MAX_TOPICS]:
        got = crop_specific(t, one_crop, lang, d, sea) if one_crop else None
        if got is not None:
            summary, extra = got
        elif t == "irrigation_decision":
            summary, extra = irrigation(d, lang, days if days is not None else d["farm"]["last_irrigation_days"])
        elif t == "crop_suggestion":
            summary, extra = crop_suggestion(d, lang, sea or "kharif")
        else:
            summary, extra = topic_text(t, lang, d)
        if not summary:
            continue
        if len(" ".join([*parts, summary])) > MAX_CHARS:
            break
        parts.append(summary)
        details += extra
        used.append(t)
    tail = []
    if note:
        tail.append(note)
    if len(used) < len(topics):
        tail.append(TOO_MANY[lang])
    if disease:
        tail.append(DISEASE[lang])
    if advice:
        tail.append(ADVICE[lang])
    if not parts and not tail:
        # Nothing recognised (keywords, then the local LLM): ask what they mean when the question is
        # vague; otherwise say the demo has no information for it. Never guess.
        vague = _has(question, VAGUE_WORDS) or len(question.split()) <= 2
        tail.append((CLARIFY if vague else FALLBACK)[lang])
    new_ctx = {**ctx, "topics": used or ctx["topics"], "asked": None, "reasks": 0,
               "days": days if "irrigation_decision" in used else ctx["days"],
               "season": sea if "crop_suggestion" in used else ctx["season"]}
    return _result(d, " ".join([*parts, *tail]), details, used, method, new_ctx, lang)


# --- multi-part questions ----------------------------------------------------------------------
# A turn may hold several requests ("What is my soil pH, how much rain fell, and what is the wheat
# price?"). The question is split into clauses; each clause is classified on its own (keywords first,
# the local LLM only for a clause the keywords miss); every distinct request then gets a numbered
# section: an answer from the dataset/demo rules, or a clear "not available in this demo". The
# coverage check guarantees no part is silently dropped.

MAX_PARTS = 4
_SPLIT = re.compile(r"\?|।|;|,|(?<![a-z])(?:and also|also|and|plus|aur|tatha)(?![a-z])|(?<!\S)(?:और|तथा|साथ ही)(?!\S)",
                    re.IGNORECASE)
_STOP = set("""what how is are was were the a an my of in on for to do does did i me much many tell about please
            and also then which there this that it its give know want can could should would will be any some
            kya hai hain ka ki ke ko mein me mera meri mere kitna kitni kitne batao bataiye bhi aur
            क्या है हैं था थी का की के को में मेरा मेरी मेरे कितना कितनी कितने बताओ बताइए भी और मुझे यह वह""".split())
NOT_AVAILABLE = {"en": "This part is not available in this demo.", "hi": "यह हिस्सा इस डेमो में उपलब्ध नहीं है।"}
MORE_PARTS = {"en": "You asked more than {n} things; please ask the rest next.",
              "hi": "आपने {n} से ज़्यादा बातें पूछीं; बाकी अगली बार पूछिए।"}
CLARIFY_SPLIT = {"en": "I could not follow every part. Please ask one question at a time — about watering, crops, soil, rain or prices.",
                 "hi": "मैं हर हिस्सा नहीं समझ पाया। कृपया एक-एक सवाल पूछिए — पानी, फसल, मिट्टी, बारिश या भाव के बारे में।"}
NEED_DETAIL = {"days": {"en": "For watering: ", "hi": "पानी के लिए: "}, "season": {"en": "For crop choice: ", "hi": "फसल के लिए: "}}


def _content_words(text: str) -> list[str]:
    return [w for w in re.findall(r"[\wऀ-ॿ]+", text.lower()) if w not in _STOP and not w.isdigit()]


_QUESTION_WORDS = ["what", "how", "which", "when", "why", "who", "where", "is", "are", "was", "can", "should", "do", "does",
                   "will", "tell", "kya", "kaun", "kaunsi", "kitna", "kitni", "kab", "kyon", "kaise", "kahan", "batao",
                   "क्या", "कौन", "कितन", "कब", "क्यों", "कैसे", "कैसी", "कैसा", "कहाँ", "बताइए", "बताओ"]


def _is_request(clause: str) -> bool:
    low = clause.lower()
    return _has(clause, _QUESTION_WORDS) or any(w in clause for w in ("क्या", "कितन", "कैस")) or low.endswith("?")


def split_parts(question: str) -> list[dict]:
    """Clauses of the question, each with its own topics. Tiny clauses without a topic ("how much?")
    belong to the clause before; a crop named alone ("rice and wheat prices") joins the next clause."""
    raw = [c.strip() for c in _SPLIT.split(question) if c and c.strip()]
    # A clause that only gives a detail ("I watered 7 days ago", "it is Rabi") is not a request of
    # its own: it joins the next clause (or the previous one at the end).
    joined: list[str] = []
    pending = ""
    for c in raw:
        if not classify_keywords(c) and not _is_request(c) and not _has(c, ADVICE_WORDS + DISEASE_WORDS):
            pending = (pending + " " + c).strip()
            continue
        joined.append((pending + " " + c).strip() if pending else c)
        pending = ""
    if pending:
        if joined:
            joined[-1] += " " + pending
        else:
            joined.append(pending)
    raw = joined
    units: list[dict] = []
    for c in raw:
        u = {"text": c, "topics": classify_keywords(c), "crops": mentioned_crops(c),
             "advice": _has(c, ADVICE_WORDS), "disease": _has(c, DISEASE_WORDS)}
        if u["advice"] or u["disease"]:  # "is my rice sick?": the notice answers it, not the crop stage
            u["topics"] = [t for t in u["topics"] if t not in ("crop_stage", "crops_present")]
        if not u["topics"] and not u["advice"] and not u["disease"] and not u["crops"] and not _content_words(c) and units:
            units[-1]["text"] += " " + c
            continue
        units.append(u)
    merged: list[dict] = []
    carry: list[str] = []
    for u in units:
        if not u["topics"] and u["crops"] and not u["advice"] and not u["disease"] and len(_content_words(u["text"])) <= 2:
            carry += u["crops"]  # "rice" in "rice and wheat prices"
            continue
        if carry:
            u["crops"] = list(dict.fromkeys(carry + u["crops"]))
            carry = []
        merged.append(u)
    if carry:  # crops at the end with no topic of their own: they belong to the previous request
        if merged:
            merged[-1]["crops"] = list(dict.fromkeys(merged[-1]["crops"] + carry))
        else:
            merged.append({"text": question, "topics": [], "crops": carry, "advice": False, "disease": False})
    # A clause that repeats an earlier request (same topics, same crops) is the same request.
    out: list[dict] = []
    for u in merged:
        dup = next((o for o in out if u["topics"] and set(u["topics"]) <= set(o["topics"]) and set(u["crops"]) <= set(o["crops"])), None)
        if dup is None:
            out.append(u)
    return out


def _first_sentence(text: str) -> str:
    return re.split(r"(?<=[.।!?])\s", text, maxsplit=1)[0]


def _section(u: dict, lang: str, d: dict, sea: str | None, days: int | None) -> tuple[str, list[str]]:
    texts, details = [], []
    for t in u["topics"]:
        crop_hits = [c for c in u["crops"]] or [None]
        for crop in crop_hits:
            got = crop_specific(t, crop, lang, d, sea) if crop else None
            if got is not None:
                summary, extra = got
            elif t == "irrigation_decision":
                summary, extra = irrigation(d, lang, days if days is not None else d["farm"]["last_irrigation_days"])
            elif t == "crop_suggestion":
                summary, extra = crop_suggestion(d, lang, sea or "kharif")
            else:
                summary, extra = topic_text(t, lang, d)
            if summary and summary not in texts:
                texts.append(summary)
                details += [x for x in extra if x not in details]
            if got is None:
                break  # not a crop-specific topic: one answer covers it
    return " ".join(texts), details


def answer(question: str, lang: str, llm=None, context=None) -> dict:
    ctx = parse_context(context)
    units = split_parts(question)
    several_crops = len(units) == 1 and len(units[0]["crops"]) > 1 and units[0]["topics"] and not is_crop_choice(question)
    if (len(units) <= 1 and not several_crops) or ctx["asked"]:
        return _answer_single(question, lang, llm=llm, context=context)
    return _answer_multi(question, units, lang, llm, ctx)


def _answer_multi(question: str, units: list[dict], lang: str, llm, ctx: dict) -> dict:  # noqa: C901
    d = dataset()
    method = "keywords"
    # The local LLM interprets only the clauses the keyword rules did not recognise (structured: it
    # returns topic ids from the fixed list, which are validated here); it never supplies facts.
    for u in units:
        if not u["topics"] and not u["advice"] and not u["disease"] and llm is not None and _content_words(u["text"]):
            try:
                picked = [t for t in llm.classify(u["text"], {k: v[1] for k, v in TOPICS.items()}) if t in TOPICS]
                if not _has(u["text"], EXPLAIN_WORDS):
                    base = {v: k for k, v in EXPLAINABLE.items()}
                    picked = [base.get(t, t) for t in picked]
                if season(u["text"]) == "rabi":
                    picked = [t for t in picked if t != "season_summary"]
                u["topics"] = reduce_topics(picked)
                if u["topics"]:
                    method = "keywords+llm"
            except Exception:  # noqa: BLE001 - LLM failure: the clause stays unrecognised
                pass
    resolved = [u for u in units if u["topics"] or u["advice"] or u["disease"]]
    unresolved = [u for u in units if u not in resolved]
    if not resolved:
        return _answer_single(question, lang, llm=None, context=ctx)
    if len(unresolved) >= 2 and len(unresolved) > len(resolved):
        return _result(d, CLARIFY_SPLIT[lang], [], [], method, ctx, lang)

    over = len(units) > MAX_PARTS
    units = units[:MAX_PARTS]
    days = days_since_watering(question)
    if days is None:
        days = ctx["days"]
    sea = season(question) or ctx["season"]
    ask: str | None = None
    notes = []
    for u in units:
        need = "days" if "irrigation_decision" in u["topics"] and days is None else \
               "season" if "crop_suggestion" in u["topics"] and sea is None else None
        if need and ask is None:
            ask, u["ask"] = need, need
        elif need == "days":
            days = d["farm"]["last_irrigation_days"]
            notes.append(ASSUMED["days"][lang].format(n=days))
        elif need == "season":
            sea = "kharif"
            notes.append(ASSUMED["season"][lang])

    sections, details, used, parts = [], [], [], []
    for u in units:
        if u.get("ask"):
            parts.append({"topics": list(u["topics"]), "covered": "asked"})
            continue
        item = unknown_item(u["text"]) if not u["crops"] else None
        if item and set(u["topics"]) & {"mandi_prices", "mandi_compare", "yield", "yield_compare"}:
            text, extra = "", []
            u["missing_item"] = item
        elif u["topics"]:
            text, extra = _section(u, lang, d, sea, days)
        else:
            text, extra = "", []
        bits = [text] if text else []
        if u["disease"]:
            bits.append(DISEASE[lang])
        if u["advice"]:
            bits.append(ADVICE[lang])
        if text:
            used += [t for t in u["topics"] if t not in used]
            details += [x for x in extra if x not in details]
            parts.append({"topics": list(u["topics"]), "covered": "answered"})
        else:
            parts.append({"topics": list(u["topics"]), "covered": "not_available"})
        if u.get("missing_item"):
            bits.append(f"इस डेमो में {u['missing_item']} का भाव या पैदावार नहीं है।" if lang == "hi" else
                        f"This demo has no price or yield for {u['missing_item']}.")
        sections.append(" ".join(bits) if bits else NOT_AVAILABLE[lang])
    if ask:
        sections.append(NEED_DETAIL[ask][lang] + FOLLOW_UP[ask][lang])
    if len(" ".join(sections)) > MAX_CHARS:  # keep every part; shorten each to its first sentence
        sections = [_first_sentence(x) for x in sections]
    lines = [f"{i}) {x}" for i, x in enumerate(sections, 1)] if len(sections) > 1 else sections
    tail = notes + ([MORE_PARTS[lang].format(n=MAX_PARTS)] if over else [])
    text = "\n".join(lines + ([" ".join(tail)] if tail else []))

    # Coverage check: every request has exactly one numbered section.
    assert len(parts) == len(units) and len(lines) == len(units) + (1 if ask else 0) - sum(1 for p in parts if p["covered"] == "asked"), \
        "multi-part coverage"
    if ask:
        topic = "irrigation_decision" if ask == "days" else "crop_suggestion"
        out_ctx = {k: ctx.get(k) for k in CONTEXT_KEYS}
        out_ctx.update({"topics": [topic], "asked": ask, "reasks": 0, "reply_language": lang, "turn": ctx.get("turn", 0),
                        "season": sea if sea else ctx["season"]})
        return {"status": "follow_up", "answer_text": text, "details": details, "topics": used,
                "data_used": _demo_data_used(d, used), "not_available": [], "method": method, "follow_up": ask,
                "suggestions": [], "context": out_ctx, "parts": parts}
    new_ctx = {**ctx, "topics": used or ctx["topics"], "asked": None, "reasks": 0,
               "days": days if "irrigation_decision" in used else ctx["days"],
               "season": sea if "crop_suggestion" in used else ctx["season"]}
    r = _result(d, text, details, used, method, new_ctx, lang)
    r["parts"] = parts
    r["suggestions"] = combined_suggestions(used, lang, r["context"], d)
    return r


def combined_suggestions(topics: list[str], lang: str, ctx: dict, d: dict) -> list[dict]:
    """One topic-specific next question per answered part (round robin), then the generic follow-ups."""
    lists = [suggestions([t], lang, ctx, d) for t in topics]
    specific = [[x for x in lst if x["id"] not in FU_TEXT] for lst in lists]
    out: list[dict] = []
    for row in range(3):
        for lst in specific:
            if row < len(lst) and lst[row]["text"] not in [o["text"] for o in out]:
                out.append(lst[row])
    if len(out) < 3:
        out += [x for x in (lists[0] if lists else []) if x["id"] in FU_TEXT and x["id"] != "why"]
    return out[:3]


def _result(d: dict, text: str, details: list[str], topics: list[str], method: str, ctx: dict, lang: str,
            data_topics: list[str] | None = None) -> dict:
    out_ctx = {k: ctx.get(k) for k in CONTEXT_KEYS}
    out_ctx.update({"topics": list(topics), "reply_language": lang, "turn": min(ctx.get("turn", 0) + 1, 1000),
                    "asked": None, "reasks": 0})
    return {"status": "ok", "answer_text": text, "details": details, "topics": list(topics),
            "data_used": _demo_data_used(d, data_topics if data_topics is not None else topics),
            "not_available": [], "method": method, "follow_up": None,
            "suggestions": suggestions(topics, lang, out_ctx, d), "context": out_ctx}


def _follow_up(slot: str, lang: str, method: str, d: dict, ctx: dict | None = None, again: bool = False) -> dict:
    """A short spoken question for a missing detail. Asked once, re-asked at most once (then the sample
    farm record / current season is used and stated)."""
    ctx = ctx or parse_context(None)
    topic = "irrigation_decision" if slot == "days" else "crop_suggestion"
    out_ctx = {k: ctx.get(k) for k in CONTEXT_KEYS}
    out_ctx.update({"topics": [topic], "asked": slot, "reasks": 1 if again else 0, "reply_language": lang,
                    "turn": ctx.get("turn", 0)})
    return {"status": "follow_up", "answer_text": (ASK_AGAIN if again else FOLLOW_UP)[slot][lang], "details": [],
            "topics": [], "data_used": [], "not_available": [], "method": method, "follow_up": slot,
            "suggestions": [], "context": out_ctx}
