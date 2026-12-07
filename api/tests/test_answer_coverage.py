"""Question coverage: topic selection stays on what was asked, crop choice by season, crop follow-ups,
answer-specific suggestions, clarification instead of guessing, and grounding of every number."""

import json
import re

import pytest

from app.explain import demo_answers as da

HI = lambda t: any("ऀ" <= ch <= "ॿ" for ch in t)  # noqa: E731
WEATHER_WORDS = ["monsoon", "humid", "hot", "मानसून", "उमस", "गर्म", "rain", "बारिश", "°C"]


def ask(q, lang=None, ctx=None, llm=None):
    return da.answer(q, lang or ("hi" if HI(q) else "en"), llm=llm, context=ctx)


# --- the reported failure: "What should I grow in Rabi season?" -------------------------------------

RABI = ["What should I grow in Rabi season?", "What can I grow in Rabi season?", "What should I plant in the rabi season?",
        "What should I sow in rabi season?", "Which crops are good for rabi season?",
        "रबी सीज़न में क्या उगाऊँ?", "रबी के मौसम में कौन सी फसल लगाएँ?", "रबी में कौन सी फसल लगानी चाहिए?",
        "Rabi season mein kaunsi crop lagau?", "rabi me kaun si fasal lagaye", "Rabi mein kya ugau?"]


@pytest.mark.parametrize("q", RABI)
def test_rabi_crop_question_answers_crops_without_weather(q):
    r = ask(q)
    assert r["status"] == "ok" and r["topics"] == ["crop_suggestion"], (q, r["topics"])
    text = r["answer_text"]
    assert ("wheat" in text and "mustard" in text) or ("गेहूँ" in text and "सरसों" in text)
    assert not any(w in text for w in WEATHER_WORDS), text
    assert not any(w in " ".join(r["details"]) for w in ["monsoon", "humid", "मानसून", "उमस"])
    assert r["context"]["season"] == "rabi"


def test_rabi_answer_gives_reasons_from_soil_water_and_calendar():
    d = da.dataset()
    t = ask("What should I grow in Rabi season?")["answer_text"]
    assert d["soil"]["texture_en"] in t and d["crops"]["calendar"]["wheat"]["sow_en"] in t
    assert str(d["water"]["groundwater_depth_m"]) in t and str(d["water"]["groundwater_depth_prev_m"]) in t
    assert t.startswith("Demo example for Rabi: grow wheat")  # answer first


def test_kharif_and_monsoon_crop_questions():
    for q in ["What should I grow in Kharif?", "What can I plant in the monsoon?", "खरीफ़ में कौन सी फसल लगाएँ?"]:
        r = ask(q)
        assert r["topics"] == ["crop_suggestion"] and r["context"]["season"] == "kharif", q
        assert ("rice" in r["answer_text"]) or ("धान" in r["answer_text"])
        assert "humid" not in r["answer_text"] and "उमस" not in r["answer_text"]


def test_crop_choice_without_season_asks_once():
    r = ask("What can I grow?")
    assert r["status"] == "follow_up" and r["follow_up"] == "season"


# --- one-topic questions stay on that topic ----------------------------------------------------------------

@pytest.mark.parametrize("q,topics", [
    ("What is my soil pH?", ["soil_ph"]),
    ("What type of soil do I have?", ["soil_texture"]),
    ("How much nitrogen is in my soil?", ["soil_npk"]),
    ("मेरी मिट्टी कैसी है?", ["soil_summary"]),
    ("How deep is the groundwater?", ["groundwater"]),
    ("How many wells are working?", ["water_availability"]),
    ("How much rain fell last week?", ["rainfall"]),
    ("पिछले हफ्ते कितनी बारिश हुई?", ["rainfall"]),
    ("Which month had the most rain?", ["rainfall_compare"]),
    ("How was the monsoon?", ["season_summary"]),
    ("What is the mandi price of paddy?", ["mandi_prices"]),
    ("मंडी में धान का भाव क्या है?", ["mandi_prices"]),
    ("Which mandi has the highest price?", ["mandi_compare"]),
    ("What is the yield of wheat?", ["yield"]),
    ("What is the NDVI on the latest satellite image?", ["ndvi"]),
    ("Was the satellite image cloudy?", ["satellite_quality"]),
    ("What stage is my rice at?", ["crop_stage"]),
    ("When is wheat sown?", ["crop_calendar"]),
    ("When should I sow wheat?", ["crop_calendar"]),
    ("Which crops are grown in the village?", ["crops_present"]),
    ("I watered my rice seven days ago, should I water today?", ["irrigation_decision"]),
])
def test_single_topic_questions_do_not_acquire_other_topics(q, topics):
    r = ask(q)
    assert r["topics"] == topics, (q, r["topics"])


@pytest.mark.parametrize("q", ["What is my soil pH?", "What is the mandi price of paddy?", "How deep is the groundwater?",
                               "What is the NDVI on the latest satellite image?"])
def test_non_weather_answers_have_no_weather_text(q):
    t = ask(q)["answer_text"]
    assert not any(w in t for w in ["monsoon", "humid", "hot and"]), t


def test_crop_specific_price_yield_and_calendar():
    d = da.dataset()
    p = ask("What is the price of wheat?")["answer_text"]
    assert "2425" in p and "not today's prices" in p and "2320" not in p
    y = ask("What is the yield of mustard?")["answer_text"]
    assert str(d["markets"]["yield_q_ha"]["mustard"]) in y and "not a prediction" in y
    c = ask("गेहूँ कब बोएँ?")["answer_text"]
    assert d["crops"]["calendar"]["wheat"]["sow_hi"] in c


# --- multi-part questions answer all and only the requested topics ----------------------------------------

@pytest.mark.parametrize("q,topics", [
    ("What is my soil pH and how much rain fell last week?", ["soil_ph", "rainfall"]),
    ("What is the paddy price and how deep is the groundwater?", ["groundwater", "mandi_prices"]),
    ("What should I grow in Rabi and what is the price of wheat?", ["crop_suggestion", "mandi_prices"]),
    ("मिट्टी का pH और भूजल कितना है?", ["soil_ph", "groundwater"]),
])
def test_multi_topic_questions(q, topics):
    r = ask(q)
    assert sorted(r["topics"]) == sorted(topics), (q, r["topics"])
    assert "humid" not in r["answer_text"] and "monsoon" not in r["answer_text"]


# --- follow-ups keep the topic and language ----------------------------------------------------------------

@pytest.mark.parametrize("lang,start,about,expect", [
    ("en", "What should I grow in Rabi season?", "What about mustard?", "mustard fits Rabi"),
    ("hi", "रबी में कौन सी फसल लगानी चाहिए?", "सरसों के बारे में?", "सरसों रबी के लिए ठीक"),
    ("en", "What is the mandi price of paddy?", "What about wheat?", "Sample price of wheat: 2425"),
    ("en", "What is the yield of rice?", "and maize?", "maize yield: about 35"),
])
def test_what_about_crop_continues_the_topic(lang, start, about, expect):
    a = ask(start, lang)
    b = ask(about, lang, ctx=a["context"])
    assert expect in b["answer_text"] and b["context"]["reply_language"] == lang


def test_what_about_a_crop_without_data_says_so():
    a = ask("What should I grow in Rabi season?")
    assert "no crop-choice rule for sugarcane" in ask("What about sugarcane?", ctx=a["context"])["answer_text"]
    s = ask("What about wheat?", ctx=ask("What is my soil pH?")["context"])
    assert "no wheat information" in s["answer_text"] and s["data_used"] == []


@pytest.mark.parametrize("lang,start,why", [
    ("en", "What should I grow in Rabi season?", "Why?"),
    ("hi", "रबी में कौन सी फसल लगानी चाहिए?", "क्यों?"),
])
def test_why_for_crops_lists_the_fixture_reasons(lang, start, why):
    d = da.dataset()
    b = ask(why, lang, ctx=ask(start, lang)["context"])
    for item in d["crop_suggestions"]["rabi"]:
        assert item["why_hi" if lang == "hi" else "why_en"] in b["answer_text"]


def test_season_follow_up_reply_keeps_language():
    a = ask("मुझे कौन सी फसल लगानी चाहिए?", "hi")
    b = ask("रबी", "hi", ctx=a["context"])
    assert b["topics"] == ["crop_suggestion"] and HI(b["answer_text"]) and b["context"]["season"] == "rabi"


# --- suggestions are specific to the answer and language ---------------------------------------------------

@pytest.mark.parametrize("q,lang", [
    ("What should I grow in Rabi season?", "en"), ("रबी में कौन सी फसल लगानी चाहिए?", "hi"),
    ("What is my soil pH?", "en"), ("मेरी मिट्टी कैसी है?", "hi"), ("How much rain fell last week?", "en"),
    ("What is the mandi price of paddy?", "en"), ("मंडी में धान का भाव क्या है?", "hi"),
    ("What is the NDVI on the latest satellite image?", "en"), ("How deep is the groundwater?", "en"),
    ("Which crops are grown in the village?", "en"), ("What is the yield of rice?", "en"),
])
def test_every_suggestion_is_answerable_and_in_the_reply_language(q, lang):
    a = ask(q, lang)
    assert a["suggestions"]
    for s in a["suggestions"]:
        assert HI(s["text"]) == (lang == "hi"), s
        b = ask(s["text"], lang, ctx=a["context"])
        assert b["status"] in ("ok", "follow_up"), s
        assert b["answer_text"] not in (da.FALLBACK[lang], da.CLARIFY[lang]), s
        assert b["answer_text"] != a["answer_text"], s  # it moves the conversation on


def test_crop_suggestions_name_the_suggested_crops():
    texts = [s["text"] for s in ask("What should I grow in Rabi season?")["suggestions"]]
    assert texts == ["Why?", "When should I sow wheat?", "What about mustard?"]
    k = [s["text"] for s in ask("What should I grow in Kharif?")["suggestions"]]
    assert k == ["Why?", "When should I sow rice?", "What about maize?"]


def test_suggestions_differ_by_topic():
    groups = {tuple(s["id"] for s in ask(q)["suggestions"]) for q in
              ["What should I grow in Rabi season?", "What is my soil pH?", "How much rain fell last week?",
               "What is the mandi price of paddy?", "What is the NDVI on the latest satellite image?"]}
    assert len(groups) == 5


# --- unexpected and ambiguous questions: clarify or say unavailable --------------------------------------

class FakeLLM:
    def __init__(self, topics):
        self.topics, self.calls = topics, 0

    def classify(self, question, topics):
        self.calls += 1
        return self.topics


@pytest.mark.parametrize("q", ["help", "Tell me something", "क्या करूँ?", "Tell me about rabi season"])
def test_vague_questions_get_a_short_clarification(q):
    r = ask(q, llm=FakeLLM([]))
    assert r["answer_text"] in (da.CLARIFY["en"], da.CLARIFY["hi"]) and r["data_used"] == []


@pytest.mark.parametrize("q", ["Who won the cricket match yesterday?", "How do I apply for a bank loan for my tractor?"])
def test_out_of_scope_questions_say_unavailable(q):
    r = ask(q, llm=FakeLLM([]))
    assert r["answer_text"] == da.FALLBACK["en"] and r["data_used"] == []


@pytest.mark.parametrize("q,item", [("What is the price of gold?", "gold"), ("What is the price of tomato?", "tomato"),
                                    ("प्याज का भाव क्या है?", "प्याज")])
def test_prices_of_items_not_in_the_demo_are_not_guessed(q, item):
    r = ask(q)
    assert item in r["answer_text"] and "2320" not in r["answer_text"] and "2425" not in r["answer_text"]


def test_llm_interprets_unexpected_wording_but_only_into_known_topics():
    llm = FakeLLM(["groundwater", "made_up_topic"])
    r = ask("Are the wells drying up compared to before?", llm=FakeLLM(["groundwater", "made_up_topic"]))
    assert r["topics"] in (["water_availability"], ["groundwater"])  # keywords may already catch "wells"
    r2 = ask("Is the deep water going down?", llm=llm)
    assert r2["topics"] == ["groundwater"] and r2["method"] == "llm_classify"


def test_llm_monsoon_pick_for_a_rabi_question_is_dropped():
    r = ask("Rabi ke liye sabse accha kya rahega?", llm=FakeLLM(["season_summary", "crop_suggestion"]))
    assert "humid" not in r["answer_text"] and "season_summary" not in r["topics"]


# --- grounding: every number comes from the fixture, the question, or an explicit demo rule ---------------

def _fixture_numbers():
    raw = json.dumps(da.dataset(), ensure_ascii=False)
    nums = set(re.findall(r"\d+(?:\.\d+)?", raw))
    nums |= {str(abs(int(float(n)))) for n in nums if re.fullmatch(r"-?\d+(?:\.\d+)?", n)}
    d = da.dataset()
    # values the answers compute from the fixture (differences stated in the text)
    nums.add(f"{d['water']['groundwater_depth_m'] - d['water']['groundwater_depth_prev_m']:.1f}")
    expl = json.dumps(da.EXPLAIN, ensure_ascii=False)  # fixed definitions (e.g. "pH 7 is neutral")
    return nums | set(re.findall(r"\d+(?:\.\d+)?", expl))


ALL_Q = RABI + ["What should I grow in Kharif?", "What is my soil pH?", "What type of soil do I have?", "How much nitrogen is in my soil?",
                "How deep is the groundwater?", "How much rain fell last week?", "Which month had the most rain?",
                "What is the mandi price of paddy?", "What is the price of wheat?", "Which mandi has the highest price?",
                "What is the yield of wheat?", "What is the NDVI on the latest satellite image?", "When should I sow wheat?",
                "Which crops are grown in the village?", "How much land is under rice?", "What stage is my rice at?",
                "I watered my rice seven days ago, should I water today?", "धान में 7 दिन पहले पानी दिया था, क्या आज पानी दूँ?",
                "मेरी मिट्टी कैसी है?", "पिछले हफ्ते कितनी बारिश हुई?", "मंडी में धान का भाव क्या है?"]


@pytest.mark.parametrize("q", ALL_Q)
def test_every_number_in_answers_and_details_is_grounded(q):
    allowed = _fixture_numbers() | set(re.findall(r"\d+", q.translate(str.maketrans("०१२३४५६७८९", "0123456789"))))
    r = ask(q)
    for fu in ("Why?", "What should I check next?", "What about tomorrow?"):
        r2 = ask(fu, ctx=r["context"]) if r["context"]["topics"] else r
        text = " ".join([r["answer_text"], *r["details"], r2["answer_text"], *r2["details"]])
        for n in re.findall(r"\d+(?:\.\d+)?", text):
            # "8" = days+1 for "tomorrow" (stated rule); "2" = re-check after two days (demo rule)
            assert n in allowed or n in {"8", "2"}, (q, fu, n, text)


def test_crop_recommendations_come_only_from_the_fixture_lists():
    d = da.dataset()
    for which, q in (("rabi", "What should I grow in Rabi season?"), ("kharif", "What should I grow in Kharif?")):
        r = ask(q)
        named = da.mentioned_crops(r["answer_text"])
        assert set(named) <= {i["crop"] for i in d["crop_suggestions"][which]}, named


def test_qualifiers_are_kept():
    assert "not today's" in ask("What is the price of wheat?")["answer_text"]
    assert "not a prediction" in ask("What is the yield of wheat?")["answer_text"]
    assert "does not show crop health" in ask("What is the NDVI on the latest satellite image?")["answer_text"]
    assert all(x["provenance"] == "demo" for x in ask("What should I grow in Rabi season?")["data_used"])
