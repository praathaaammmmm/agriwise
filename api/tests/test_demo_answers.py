"""Demo-mode answers from the simulated dataset (no network; fake LLM where needed)."""

import json
import logging
import os
from pathlib import Path

import pytest

from app.explain import demo_answers as da
from app.providers.llm.local import LLMError

QUESTIONS = Path(os.environ.get("DEMO_QUESTIONS", "/srv/web_questions/demoQuestions.json"))


def load_questions():
    if not QUESTIONS.is_file():
        pytest.skip("demo question list not mounted")
    return json.loads(QUESTIONS.read_text(encoding="utf-8"))["questions"]


def test_fifty_varied_questions_cover_every_group_and_language():
    qs = load_questions()
    assert len(qs) == 50 and len({q["text"] for q in qs}) == 50
    assert {q["group"] for q in qs} == {"farm", "suggest", "soil", "water", "weather", "satellite", "crops", "markets", "explain"}
    assert {q["lang"] for q in qs} == {"en", "hi", "mix"}
    assert any(len(q["expect"]) > 1 for q in qs)                     # combinations
    assert any(t.endswith("_compare") for q in qs for t in q["expect"])  # comparisons
    assert any(t.startswith("explain_") for q in qs for t in q["expect"])  # explanations


def test_keyword_fallback_finds_expected_topics_for_all_50():
    misses = [(q["text"], da.classify_keywords(q["text"]), q["expect"]) for q in load_questions()
              if set(da.classify_keywords(q["text"])) != set(q["expect"])]
    assert misses == []


@pytest.mark.parametrize("lang", ["en", "hi"])
def test_every_topic_has_text_and_stays_under_tts_limit(lang):
    for t in da.TOPICS:
        q = "zzq 7 days kharif" if t in ("irrigation_decision", "crop_suggestion") else "zzq"
        text = da.answer(q, lang, llm=FixedLLM([t]))["answer_text"]
        assert len(text) <= da.MAX_CHARS and len(text) > 20, t


class FixedLLM:
    def __init__(self, topics=None, fail=False):
        self.topics, self.fail, self.seen = topics, fail, []

    def classify(self, question, topics, max_items=3):
        self.seen.append(question)
        if self.fail:
            raise LLMError("LLM_UNAVAILABLE")
        return self.topics


def test_answers_still_marked_as_demo_data_for_the_ui_label():
    # The UI shows "Sample answer — fictional data" from data_used provenance; keep it on every data answer.
    for q in ("What is the soil pH?", "How much rain fell last week?", "What is the mandi price of paddy?"):
        r = da.answer(q, "en")
        assert r["data_used"] and all(d["provenance"] == "demo" for d in r["data_used"])


def test_opening_sentence_removed_from_every_answer():
    for q in ("soil?", "random words", "Should I spray?"):
        for lang in ("en", "hi"):
            t = da.answer(q, lang)["answer_text"]
            assert da.NOTICE[lang].format(village=da.dataset()["village"]["name_" + lang]) not in t


def test_prices_not_current_yield_not_prediction_ndvi_not_health():
    p = da.answer("x", "en", llm=FixedLLM(["mandi_prices"]))["answer_text"]
    y = da.answer("x", "en", llm=FixedLLM(["yield"]))["answer_text"]
    n = da.answer("x", "en", llm=FixedLLM(["ndvi_compare"]))["answer_text"]
    assert "not today's prices" in p and "2025-08-12" in p and "₹ per quintal" in p
    assert "not a prediction" in y and "illustrative" in y.lower()
    assert "not a validated trend or a sign of crop health" in n and "0.38" in n and "0.55" in n


@pytest.mark.parametrize("question,lang", [
    ("Can you give me data from a satellite like Google Earth Engine?", "en"),
    ("उपग्रह से कौन सी जानकारी उपलब्ध है?", "hi"),
    ("Satellite se Google Earth Engine jaisa data kya hai?", "en"),
])
def test_broad_satellite_questions_use_simulated_satellite_example(question, lang):
    result = da.answer(question, lang)
    assert result["topics"] == ["ndvi"]
    text = " ".join([result["answer_text"], *result["details"]])
    assert "0.55" in text and "96%" in text
    assert "Google Earth Engine" in text
    assert "simulated" in text.lower() or "सिम्युलेटेड" in text
    assert "crop health" in text.lower() or "फसल की सेहत" in text


@pytest.mark.parametrize("question", [
    "Tell me about satellite information", "Google Earth Engine data kya hai?", "उपग्रह डेटा बताइए",
])
def test_broad_satellite_questions_use_the_illustrative_demo_data(question):
    result = da.answer(question, "hi" if "उपग्रह" in question else "en")
    assert "ndvi" in result["topics"]
    assert any(item["data_type"] == "demo_satellite" and item["provenance"] == "demo" for item in result["data_used"])
    assert "crop health" in result["answer_text"] or "फसल की सेहत" in result["answer_text"]


def test_values_come_from_dataset():
    d = da.dataset()
    r = da.answer("x", "en", llm=FixedLLM(["soil_npk", "groundwater"]))
    assert f"nitrogen (N) {d['soil']['n_kg_ha']} kg/ha" in " ".join(r["details"])   # raw values in details
    assert f"about {d['water']['groundwater_depth_m']} m deep" in r["answer_text"]


def test_combination_and_topic_limit():
    r = da.answer("x", "en", llm=FixedLLM(["rainfall", "soil_summary", "wind", "humidity"]))
    assert r["topics"] == ["rainfall", "soil_summary", "wind"] and da.TOO_MANY["en"] in r["answer_text"]
    assert {d["data_type"] for d in r["data_used"]} == {"demo_weather", "demo_soil"}


def test_keywords_first_llm_only_for_unrecognised():
    llm = FixedLLM(["soil_ph"])
    r = da.answer("How much rain fell last month?", "en", llm=llm)
    assert r["method"] == "keywords" and r["topics"] == ["rainfall"] and llm.seen == []
    r = da.answer("tell me about the acidity of the ground", "en", llm=llm)
    assert r["method"] == "llm_classify" and r["topics"] == ["soil_ph"]
    # LLM explain topics become values unless the farmer asked what something means
    r = da.answer("how sour is the ground", "en", llm=FixedLLM(["explain_ph"]))
    assert r["topics"] == ["soil_ph"]
    r = da.answer("zzq", "en", llm=FixedLLM(fail=True))
    assert r["topics"] == [] and da.CLARIFY["en"] in r["answer_text"]  # too short to tell: ask, don't guess


def test_llm_unknown_topics_dropped():
    r = da.answer("x", "en", llm=FixedLLM(["made_up_topic"]))
    assert r["topics"] == [] and da.CLARIFY["en"] in r["answer_text"]


@pytest.mark.parametrize("q,key", [
    ("Should I add more urea?", "ADVICE"), ("कितना यूरिया डालूँ?", "ADVICE"),
    ("My wheat has yellow leaves, which disease is it?", "DISEASE"), ("फसल में कीड़े लगे हैं", "DISEASE"),
])
def test_advice_and_disease_kept_out(q, key):
    lang = "hi" if any("ऀ" <= ch <= "ॿ" for ch in q) else "en"
    t = da.answer(q, lang)["answer_text"]
    assert getattr(da, key)[lang] in t


def test_hindi_answers_in_hindi():
    r = da.answer("मेरे गाँव की मिट्टी कैसी है?", "hi")
    assert "चिकनी दोमट" in r["answer_text"] and "pH 7.6" in " ".join(r["details"])


def test_nothing_logged(caplog):
    with caplog.at_level(logging.DEBUG):
        da.answer("UNIQUE-DEMO-MARKER soil", "en")
    assert "UNIQUE-DEMO-MARKER" not in caplog.text


# --- conversation: contextual irrigation decision, follow-ups, suggestions --------------------

def test_irrigation_example_uses_scenario_facts_together():
    r = da.answer("I watered my rice seven days ago — should I water today?", "en")
    t, det = r["answer_text"], " ".join(r["details"])
    assert r["status"] == "ok" and r["topics"] == ["irrigation_decision"]
    assert "Demo example: yes — water your rice today, about 5 cm." in t
    assert "17 cm below the soil" in t and "4 mm of rain" in t and "new shoots" in t
    assert "You said: last watered 7 days ago" in det and "clay loam" in det and "not real advice" in det
    assert "should" not in da.ADVICE["en"]  # the watering question is not treated as banned advice


def test_irrigation_rule_waits_after_rain(monkeypatch):
    d = json.loads(json.dumps(da.dataset()))
    d["weather"]["last3_rain_mm"] = 30
    summary, _ = da.irrigation(d, "en", 7)
    assert summary.startswith("Demo example: wait for now.")


@pytest.mark.parametrize("q,days", [("seven days ago", 7), ("सात दिन पहले", 7), ("saat din pehle", 7),
                                    ("5 दिन", 5), ("१० दिन", 10), ("a week ago", 7), ("yesterday", 1), ("no number", None)])
def test_days_parsing(q, days):
    assert da.days_since_watering(q) == days


def test_follow_up_when_days_missing_then_answer_with_reply():
    r = da.answer("Should I irrigate my rice field?", "en")
    assert r["status"] == "follow_up" and r["follow_up"] == "days" and "how many days ago" in r["answer_text"]
    r2 = da.answer("Should I irrigate my rice field? six days", "en")
    assert r2["status"] == "ok" and "You said: last watered 6 days ago" in " ".join(r2["details"])


def test_crop_suggestion_follow_up_and_answer():
    r = da.answer("Which crop should I grow?", "hi")
    assert r["status"] == "follow_up" and r["follow_up"] == "season"
    r2 = da.answer("Which crop should I grow? rabi", "en")
    assert r2["status"] == "ok" and "Demo example for Rabi: grow wheat" in r2["answer_text"]
    assert any("mustard" in x for x in r2["details"])


def test_spoken_summary_avoids_raw_dumps_details_hold_them():
    r = da.answer("x", "en", llm=FixedLLM(["soil_summary"]))
    assert "kg/ha" not in r["answer_text"] and "kg/ha" in " ".join(r["details"])


def test_llm_topics_are_deduplicated_for_watering():
    r = da.answer("I watered seven days ago, should I water today?", "en",
                  llm=FixedLLM(["irrigation_decision", "field_water", "rainfall"]))
    assert r["topics"] == ["irrigation_decision"] and r["answer_text"].count("17 cm below the soil") == 1


def test_specific_qualifiers_kept_after_removing_opening_sentence():
    assert "not today's prices" in da.answer("What is the mandi price of paddy?", "en")["answer_text"]
    assert "not a prediction" in da.answer("What is the rice yield here?", "en")["answer_text"]
    assert "does not show crop health" in da.answer("What is the NDVI on the latest satellite image?", "en")["answer_text"]
