"""Optional LLM composition of a real-mode answer from retrieved facts, behind a strict verifier.

The deterministic answer (built from the same facts) is always produced first. The LLM version is used
only if it passes every check; otherwise the deterministic text is used. Spoken and written answers both
use whichever text is returned, so they always match. Question text and outputs are never logged.
"""

from __future__ import annotations

import os
import re

_NUM = re.compile(r"\d+(?:[.,]\d+)?")
BANNED = [r"\blive\b", r"real[- ]?time", r"guarantee", r"officially recommend",
          r"\b\d+(?:[.,]\d+)?\s*(?:ml|millilit(?:er|re)s?|g|kg|l|lit(?:er|re)s?)\s*(?:per|/)\s*(?:acre|hectare|ha)\b",
          r"लाइव", r"गारंटी", r"छिड़काव"]


def _numbers(text: str) -> set[str]:
    out = set()
    for n in _NUM.findall(text):
        n = n.replace(",", "")
        out.add(n)
        if "." in n:
            out.add(n.rstrip("0").rstrip("."))
    return out


def verify(text: str, facts: list[str], lang: str) -> bool:
    if not text or len(text) > 1500:
        return False
    allowed = set().union(*(_numbers(f) for f in facts)) if facts else set()
    if not _numbers(text) <= allowed:
        return False                       # an invented or altered number
    low = text.lower()
    if any(re.search(p, low) for p in BANNED):
        return False
    devanagari = any("ऀ" <= ch <= "ॿ" for ch in text)
    if (lang == "hi") != devanagari:
        return False                       # wrong reply language
    for f in facts:                        # every part keeps at least its first figure
        nums = _NUM.findall(f)
        if nums and nums[0].replace(",", "") not in _numbers(text):
            return False
    return True


def maybe_compose(llm, question: str, lang: str, facts: list[str], deterministic: str) -> tuple[str, str]:
    """(text, method). Uses the LLM only when enabled, available and verified."""
    if llm is None or not facts or os.environ.get("LLM_COMPOSE", "1") != "1":
        return deterministic, "template"
    try:
        from app.providers.llm.local import compose
        text = compose(llm, question, lang, facts).strip()
    except Exception:  # noqa: BLE001 - any LLM failure: deterministic text
        return deterministic, "template"
    return (text, "llm_composed") if verify(text, facts, lang) else (deterministic, "template")


def answer_general(llm, question: str, lang: str, fallback: str) -> tuple[str, str]:
    """Use the local model for a useful open-ended reply when no data intent matched."""
    if llm is None or not hasattr(llm, "_chat"):
        return fallback, "template"
    try:
        from app.providers.llm.local import answer_general
        text = answer_general(llm, question, lang).strip()
    except Exception:  # noqa: BLE001 - preserve a useful fallback when local inference fails
        return fallback, "template"
    return (text, "llm_general") if verify_general(text, lang) else (fallback, "template")


def verify_general(text: str, lang: str) -> bool:
    if not isinstance(text, str) or not text.strip() or len(text) > 1200:
        return False
    if any(re.search(pattern, text.lower()) for pattern in BANNED):
        return False
    devanagari = any("ऀ" <= ch <= "ॿ" for ch in text)
    return (lang == "hi") == devanagari
