"""Supported question types, re-checked on the server.

The phone detects the question type first; the server re-checks it against the
confirmed question text with the same fixed keyword lists. There is no LLM.
Detection is deliberately narrow: anything else is "unsupported".
"""

from __future__ import annotations

import re

VILLAGE_GREENERY = "village_greenery"
SUPPORTED = {VILLAGE_GREENERY}

# Hindi (Devanagari), romanized Hindi and English keywords for the one supported question.
GREENERY_KEYWORDS = [
    "फसल", "फ़सल", "खेती", "हरियाली", "बढ़", "बढ",
    "fasal", "fasl", "kheti", "hariyali", "badh",
    "crop", "crops", "green", "greenery", "growing",
]

# Topics the MVP must not answer, even if a greenery keyword also appears.
OUT_OF_SCOPE_KEYWORDS = [
    "बीमारी", "रोग", "कीड़", "पानी", "सिंचाई", "बारिश", "मौसम", "मंडी", "भाव", "खाद", "उपज",
    "bimari", "rog", "keeda", "paani", "pani", "sinchai", "barish", "mausam", "mandi", "bhav",
    "khad", "upaj",
    "disease", "pest", "water", "irrigat", "rain", "weather", "mandi", "price", "fertili",
    "yield", "health", "healthy",
]


def _contains(text: str, words: list[str]) -> bool:
    lowered = text.lower()
    for word in words:
        if re.search(r"[a-z]", word):
            if re.search(r"\b" + re.escape(word), lowered):
                return True
        elif word in text:
            return True
    return False


def classify(question_text: str) -> str:
    if _contains(question_text, OUT_OF_SCOPE_KEYWORDS):
        return "unsupported"
    if _contains(question_text, GREENERY_KEYWORDS):
        return VILLAGE_GREENERY
    return "unsupported"
