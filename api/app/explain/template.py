"""Deterministic templates (Approved: template-only MVP, no LLM).

The answer describes only that greenery was measured in the village area on one
image date. It never states a category, a comparison, crop growth or crop health,
and never puts raw values in the main text. Hindi text is a draft translation and
needs review by a fluent speaker.
"""

from __future__ import annotations

FICTIONAL_PREFIX = {
    "en": "This is fictional sample information, not from a satellite.",
    "hi": "यह काल्पनिक नमूना जानकारी है, उपग्रह से नहीं।",
}
MEASURED = {
    "en": {
        "demo": "On the sample date {date}, the greenery in the {village} area was measured.",
        "real": "In the satellite image from {date}, the greenery in the {village} area was measured.",
    },
    "hi": {
        "demo": "नमूना तारीख {date} को {village} के इलाके की हरियाली नापी गई।",
        "real": "{date} की उपग्रह तस्वीर में {village} के इलाके की हरियाली नापी गई।",
    },
}
NOT_FIELD = {
    "en": "This is about the whole village area, not your field, and it includes trees and other land, not only crops.",
    "hi": "यह पूरे गाँव के इलाके की जानकारी है, आपके खेत की नहीं, और इसमें पेड़ और दूसरी ज़मीन भी शामिल है, सिर्फ़ फसल नहीं।",
}
NOT_GROWTH = {
    "en": "I can't yet say whether it is low or high, and it does not show crop growth or crop health.",
    "hi": "अभी मैं इसे कम या ज़्यादा नहीं बता सकता, और इससे फसल की बढ़त या सेहत का पता नहीं चलता।",
}
NEXT_STEP = {
    "en": "To know how your crop is doing, check your field or ask your Krishi Vigyan Kendra.",
    "hi": "अपनी फसल का हाल जानने के लिए खेत खुद देखें या अपने कृषि विज्ञान केंद्र से पूछें।",
}
INSUFFICIENT = {
    "en": {
        "demo": "There was no clear reading for the {village} area on the sample date {date}: {reasons}. So I can't tell you about the greenery right now.",
        "real": "There was no clear reading for the {village} area in the satellite image from {date}: {reasons}. So I can't tell you about the greenery right now.",
    },
    "hi": {
        "demo": "नमूना तारीख {date} को {village} के इलाके की साफ़ जानकारी नहीं मिली: {reasons}। इसलिए मैं अभी हरियाली के बारे में नहीं बता सकता।",
        "real": "{date} की उपग्रह तस्वीर में {village} के इलाके की साफ़ जानकारी नहीं मिली: {reasons}। इसलिए मैं अभी हरियाली के बारे में नहीं बता सकता।",
    },
}
REASONS = {
    "en": {"CLOUDY": "it was too cloudy", "LOW_COVERAGE": "too little of the area was visible"},
    "hi": {"CLOUDY": "बादल ज़्यादा थे", "LOW_COVERAGE": "इलाके का बहुत कम हिस्सा दिखा"},
}
UNSUPPORTED = {
    "en": ("Right now I can only tell you about the greenery seen in your village area. "
           "I can't answer questions about crop health, disease, irrigation, standing water, weather or mandi prices."),
    "hi": ("अभी मैं सिर्फ़ आपके गाँव के इलाके में दिखी हरियाली के बारे में बता सकता हूँ। "
           "फसल की सेहत, बीमारी, सिंचाई, खेत में पानी, मौसम या मंडी भाव के सवालों का जवाब मैं नहीं दे सकता।"),
}
READBACK = {
    "en": "You are asking about the greenery seen in the {village} area. I will reply in English. Is that right?",
    "hi": "आप {village} के इलाके में दिखी हरियाली के बारे में पूछ रहे हैं। मैं हिंदी में जवाब दूँगा। क्या यह सही है?",
}
FIXED = {
    "ask_village": {"en": "Which village is your field in?", "hi": "आपका गाँव कौन सा है?"},
    "unsupported": UNSUPPORTED,
    "not_heard": {"en": "I couldn't hear that clearly. Please try again.",
                  "hi": "मैं ठीक से सुन नहीं पाया। कृपया फिर से बोलिए।"},
}


def village_name(village: dict, language: str) -> str:
    return village["name_hi"] if language == "hi" else village["name_en"]


def build_readback(village: dict, language: str) -> str:
    return READBACK[language].format(village=village_name(village, language))


def base_limitations(observation: dict) -> list[str]:
    codes = []
    if observation["provenance"] == "demo":
        codes.append("FICTIONAL_SAMPLE")
    codes += ["VILLAGE_AREA_NOT_FIELD", "INCLUDES_NON_CROP_LAND", "NOT_GROWTH_OR_HEALTH", "SINGLE_IMAGE_ONLY"]
    return codes


def build_answer(observation: dict, village: dict, language: str,
                 insufficient: list[str]) -> tuple[str, list[str]]:
    mode = "demo" if observation["provenance"] == "demo" else "real"
    name = village_name(village, language)
    date = observation["observed_at"]
    limitations = base_limitations(observation) + insufficient
    parts = [FICTIONAL_PREFIX[language]] if mode == "demo" else []
    if insufficient:
        reasons = ", ".join(REASONS[language][r] for r in insufficient)
        parts.append(INSUFFICIENT[language][mode].format(village=name, date=date, reasons=reasons))
    else:
        parts.append(MEASURED[language][mode].format(village=name, date=date))
        parts.append(NOT_FIELD[language])
        parts.append(NOT_GROWTH[language])
    parts.append(NEXT_STEP[language])
    return " ".join(parts), limitations
