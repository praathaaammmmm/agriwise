"""Client for the local LLM service (llama.cpp server, internal network only; PLAN.md 5e).

The LLM only maps the confirmed question to data types from a fixed list. It never writes answer
text; all wording comes from deterministic templates (decided 2026-11-29). Prompts, question text and outputs are never logged or stored.
Every failure raises LLMError; callers then use the deterministic path.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

INTERPRET_TIMEOUT = 25
_THINK = re.compile(r"<think>.*?</think>", re.S)


class LLMError(Exception):
    pass


class LocalLLMClient:
    provider_id = "local_llm_qwen3_4b"

    def __init__(self, base_url: str) -> None:
        self._base = base_url.rstrip("/")

    def _chat(self, system: str, user: str, timeout: float, schema: dict | None = None,
              max_tokens: int = 300) -> str:
        body = {
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0.1,
            "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if schema is not None:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "out", "schema": schema}}
        req = urllib.request.Request(f"{self._base}/v1/chat/completions", data=json.dumps(body).encode(),
                                     method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                out = json.loads(r.read().decode("utf-8"))
            text = out["choices"][0]["message"]["content"]
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError, IndexError, TypeError):
            raise LLMError("LLM_UNAVAILABLE") from None
        if not isinstance(text, str):
            raise LLMError("LLM_BAD_OUTPUT")
        return _THINK.sub("", text).strip()

    def interpret(self, question: str, allowed: list[str]) -> list[str]:
        schema = {"type": "object", "additionalProperties": False, "required": ["data_types", "asks_advice"],
                  "properties": {"data_types": {"type": "array", "items": {"type": "string", "enum": allowed},
                                                "maxItems": len(allowed)},
                                 "asks_advice": {"type": "boolean"}}}
        system = ("You classify a farmer's question for AgriWise. Choose which data types the question asks "
                  "about, only from this list: " + ", ".join(allowed) + ". "
                  "satellite_ndvi = greenery/crop greenness from satellite; ndvi_dates_side_by_side = greenery "
                  "on two dates; land_cover = how much land is cropland/trees/buildings; soil_modelled = soil "
                  "properties (organic carbon, nitrogen, texture, CEC); weather_past = recent rain or "
                  "temperature; weather_forecast = future weather; market_prices = mandi prices; "
                  "district_yield = yield/production; crop_type = which crop is grown; irrigation_water = "
                  "water/irrigation; soil_tests_npk = ONLY when the question explicitly mentions phosphorus, "
                  "potassium, NPK, fertilizer, urea/DAP or a soil test. Choose the fewest types that answer the "
                  "question; never add related types it did not ask about. Set asks_advice true if the question "
                  "asks what to do. Answer with JSON only.")
        raw = self._chat(system, question, INTERPRET_TIMEOUT, schema=schema, max_tokens=120)
        try:
            obj = json.loads(raw)
        except ValueError:
            raise LLMError("LLM_BAD_OUTPUT") from None
        types = obj.get("data_types") if isinstance(obj, dict) else None
        if not isinstance(types, list) or any(t not in allowed for t in types):
            raise LLMError("LLM_BAD_OUTPUT")
        out = list(dict.fromkeys(types))
        if obj.get("asks_advice") is True:
            out.append("_advice")
        return out

    def classify(self, question: str, topics: dict[str, str], max_items: int = 3) -> list[str]:
        """Demo mode: pick up to `max_items` topics (names only) from a fixed list."""
        names = list(topics)
        schema = {"type": "object", "additionalProperties": False, "required": ["topics"],
                  "properties": {"topics": {"type": "array", "items": {"type": "string", "enum": names},
                                            "maxItems": max_items}}}
        listing = "; ".join(f"{k} = {v}" for k, v in topics.items())
        system = ("You classify a farmer's question (Hindi, English or mixed) for an agricultural demo. Pick the "
                  f"fewest topics (at most {max_items}) that the question asks about, only from this list: {listing}. "
                  "Use an explain_* topic when the farmer asks what a measure means. Use a *_compare topic when "
                  "they ask which is higher/lower or to compare. If nothing fits, return an empty list. "
                  "Answer with JSON only.")
        raw = self._chat(system, question, INTERPRET_TIMEOUT, schema=schema, max_tokens=80)
        try:
            obj = json.loads(raw)
        except ValueError:
            raise LLMError("LLM_BAD_OUTPUT") from None
        found = obj.get("topics") if isinstance(obj, dict) else None
        if not isinstance(found, list) or any(t not in topics for t in found):
            raise LLMError("LLM_BAD_OUTPUT")
        return list(dict.fromkeys(found))[:max_items]


COMPOSE_TIMEOUT = 40


def _compose_system(lang: str) -> str:
    language = "Hindi (Devanagari script)" if lang == "hi" else "simple English"
    return (
        "You are the answer-writing assistant for AgriWise. Write naturally in " + language + ". Answer the farmer's actual "
        "question directly and cover only the topics they asked about; do not narrate a list of detected topics. The numbered "
        "FACTS are retrieved evidence for this area or the farmer's own records. Use them as the sole source for local, current, "
        "measured or field-specific claims, preserving their source and scope. You may add useful general agricultural knowledge, "
        "but clearly mark it as general guidance and never present it as a measurement or observation of this farmer's field. "
        "Satellite NDVI indicates vegetation greenness over the stated area; it cannot diagnose an individual crop, disease, water "
        "stress or yield. Do not invent local numbers, dates, prices, measurements, field observations or data sources. Do not give "
        "pesticide/chemical products or application doses. If the data cannot answer the exact question, say what it can show and "
        "give one useful next step or ask one focused question. Avoid boilerplate disclaimers. At most 120 words. Output only the answer."
    )


def compose(client: "LocalLLMClient", question: str, lang: str, facts: list[str]) -> str:
    user = "QUESTION: " + question + "\nFACTS:\n" + "\n".join(f"{i + 1}. {f}" for i, f in enumerate(facts))
    return client._chat(_compose_system(lang), user, COMPOSE_TIMEOUT, max_tokens=400)


def answer_general(client: "LocalLLMClient", question: str, lang: str) -> str:
    """Answer open-ended questions from the local model when no AgriWise data topic matches."""
    language = "Hindi (Devanagari script)" if lang == "hi" else "simple English"
    system = (
        "You are AgriWise, a helpful assistant for farmers and general questions. Answer directly and conversationally in " + language + ". "
        "Use your general knowledge to answer; do not behave like a fixed FAQ or list available datasets. If a question asks for "
        "current local information or this farmer's field condition, do not pretend to have it: say what evidence is missing and "
        "offer a useful way forward. Clearly distinguish general knowledge from AgriWise measurements. Ask at most one short follow-up "
        "when needed. Do not invent observations, prices, dates or measurements about the user's field. Do not prescribe pesticide or "
        "chemical products or application doses. Keep the answer under 120 words. Output only the answer text."
    )
    return client._chat(system, question, COMPOSE_TIMEOUT, max_tokens=400)
