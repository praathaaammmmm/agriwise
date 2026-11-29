"""Output checks. If any check fails, no answer text is shown (Approved)."""

from __future__ import annotations

import re

from app.explain import template

# Words that would imply a category, a comparison, crop health, or live data.
BANNED = {
    "en": [r"\blive\b", r"\breal[- ]?time\b", r"\bmoderate\b", r"\bhealthy\b", r"\bdiseased\b",
           r"\bgreener\b", r"\bless green\b", r"\bgrowing well\b", r"\bapply\b", r"\bspray\b"],
    "hi": [r"लाइव", r"मध्यम", r"स्वस्थ", r"ज़्यादा हरा", r"कम हरा", r"अच्छी बढ़"],
}


def passes(text: str, observation: dict, limitations: list[str], language: str,
           insufficient: list[str]) -> bool:
    if not text or language not in template.FICTIONAL_PREFIX:
        return False
    demo = observation["provenance"] == "demo"
    required = [observation["observed_at"], template.NEXT_STEP[language]]
    if demo:
        required.append(template.FICTIONAL_PREFIX[language])
        if "FICTIONAL_SAMPLE" not in limitations:
            return False
    else:
        if template.FICTIONAL_PREFIX[language] in text:
            return False
    if not insufficient:
        required += [template.NOT_FIELD[language], template.NOT_GROWTH[language]]
    if any(item not in text for item in required):
        return False
    # Raw values stay under source details, never in the main answer.
    for key in ("ndvi_mean", "cloud_fraction", "valid_pixel_fraction"):
        value = observation[key]
        if f"{value}" in text or f"{value:.2f}" in text:
            return False
    lowered = text.lower()
    return not any(re.search(p, lowered) for p in BANNED[language])
