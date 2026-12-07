"""Multi-part questions: every requested part is answered or clearly marked unavailable, nothing
unrelated is added, and spoken and written answers match."""

import json
import re

import pytest

from app.explain import demo_answers as da
from app.providers.tts.speech_text import to_spoken

HI = lambda t: any("ऀ" <= ch <= "ॿ" for ch in t)  # noqa: E731
WEATHER = ["monsoon", "humid", "मानसून", "उमस", "°C"]


def ask(q, lang=None, ctx=None, llm=None):
    return da.answer(q, lang or ("hi" if HI(q) else "en"), llm=llm, context=ctx)


def covered(r):
    return [(tuple(p["topics"]), p["covered"]) for p in r["parts"]]


# (question, expected parts in order: (topics, covered))
CASES = [
    # 2 parts
    ("What is my soil pH and how much rain fell last week?", [(("soil_ph",), "answered"), (("rainfall",), "answered")]),
    ("How deep is the groundwater, and what is the wheat price?", [(("groundwater",), "answered"), (("mandi_prices",), "answered")]),
    ("मिट्टी का pH क्या है और भूजल कितना गहरा है?", [(("soil_ph",), "answered"), (("groundwater",), "answered")]),
    ("Rabi mein kya ugau aur mandi mein sarson ka bhav kya hai?", [(("crop_suggestion",), "answered"), (("mandi_prices",), "answered")]),
    ("What is the soil pH and who won the cricket match?", [(("soil_ph",), "answered"), ((), "not_available")]),
    ("What is my soil pH and what is the price of gold?", [(("soil_ph",), "answered"), (("mandi_prices",), "not_available")]),
    ("Should I spray pesticide and what is the paddy price?", [((), "not_available"), (("mandi_prices",), "answered")]),
    # 3 parts
    ("What is my soil pH, how much rain fell last week, and what is the wheat price?",
     [(("soil_ph",), "answered"), (("rainfall",), "answered"), (("mandi_prices",), "answered")]),
    ("मिट्टी का pH क्या है और पिछले हफ्ते कितनी बारिश हुई और गेहूँ का भाव क्या है?",
     [(("soil_ph",), "answered"), (("rainfall",), "answered"), (("mandi_prices",), "answered")]),
    ("Mitti kaisi hai, barish kitni hui, aur NDVI kya hai?",
     [(("soil_summary",), "answered"), (("rainfall",), "answered"), (("ndvi",), "answered")]),
    ("Tell me the groundwater depth, is the satellite image cloudy, and is my rice sick with a disease?",
     [(("groundwater",), "answered"), (("satellite_quality",), "answered"), ((), "not_available")]),
    ("What satellite data is available, and how much rain fell last week?",
     [(("ndvi",), "answered"), (("rainfall",), "answered")]),
    # 4 parts
    ("I watered 6 days ago, should I water today, how is the soil, what is the NDVI and which month had most rain?",
     [(("irrigation_decision",), "answered"), (("soil_summary",), "answered"), (("ndvi",), "answered"), (("rainfall_compare",), "answered")]),
    ("गेहूँ का भाव क्या है, सरसों की पैदावार कितनी है, भूजल कितना है और कौन सा क्रिकेट मैच जीता?",
     [(("mandi_prices",), "answered"), (("yield",), "answered"), (("groundwater",), "answered"), ((), "not_available")]),
    ("Rabi mein kya lagau, wheat kab bote hain, mandi rate kya hai, aur wells kitne chal rahe hain?",
     [(("crop_suggestion",), "answered"), (("crop_calendar",), "answered"), (("mandi_prices",), "answered"), (("water_availability",), "answered")]),
]


@pytest.mark.parametrize("q,expected", CASES)
def test_every_part_is_answered_or_marked_unavailable(q, expected):
    r = ask(q)
    assert r["status"] == "ok"
    assert covered(r) == expected, (q, covered(r))
    lines = r["answer_text"].split("\n")
    assert len(lines) == len(expected) and all(l.startswith(f"{i}) ") for i, l in enumerate(lines, 1)), lines
    for (topics, how), line in zip(expected, lines):
        assert line.strip() != f"{lines.index(line) + 1})"
        if how == "not_available":
            assert any(m in line for m in ("not available", "उपलब्ध नहीं", "does not", "cannot", "has no", "नहीं है", "नहीं देता", "नहीं पहचान")), line


@pytest.mark.parametrize("q,expected", CASES)
def test_no_unrelated_facts_are_added(q, expected):
    r = ask(q)
    asked = {t for topics, _ in expected for t in topics}
    if not asked & {"rainfall", "rainfall_compare", "season_summary", "humidity", "temperature"}:
        assert not any(w in r["answer_text"] for w in WEATHER + ["rain", "बारिश"]), r["answer_text"]
    if not asked & {"soil_ph", "soil_summary", "soil_texture", "crop_suggestion"}:
        assert "pH" not in r["answer_text"] and "clay loam" not in r["answer_text"]
    assert set(r["topics"]) <= asked


def test_answers_name_each_requested_crop():
    r = ask("What is the price of rice and wheat?")
    assert "2320" in r["answer_text"] and "2425" in r["answer_text"] and "6100" not in r["answer_text"]
    y = ask("What is the yield of wheat and mustard?")
    d = da.dataset()["markets"]["yield_q_ha"]
    assert str(d["wheat"]) in y["answer_text"] and str(d["mustard"]) in y["answer_text"] and str(d["rice"]) not in y["answer_text"]


def test_a_detail_clause_is_not_a_separate_request():
    for q in ["धान में 7 दिन पहले पानी दिया था, क्या आज पानी दूँ?", "I watered my rice 7 days ago, should I water today?"]:
        r = ask(q)
        assert r["topics"] == ["irrigation_decision"] and "\n" not in r["answer_text"], q


def test_tiny_clause_belongs_to_the_previous_request():
    r = ask("Should I water my rice today, I watered seven days ago, and how much?")
    assert r["topics"] == ["irrigation_decision"]


def test_missing_detail_is_asked_last_and_other_parts_are_still_answered():
    r = ask("Should I water today and how deep is the groundwater?")
    assert r["status"] == "follow_up" and r["follow_up"] == "days"
    lines = r["answer_text"].split("\n")
    assert "18.5" in lines[0] and lines[-1].startswith("2) For watering:")
    assert [p["covered"] for p in r["parts"]] == ["asked", "answered"]
    b = ask("seven days", ctx=r["context"])
    assert b["status"] == "ok" and b["topics"] == ["irrigation_decision"]


def test_two_missing_details_ask_one_and_state_the_assumption_for_the_other():
    r = ask("Should I water today and which crop should I grow?")
    assert r["status"] == "follow_up" and r["follow_up"] == "days"
    assert da.ASSUMED["season"]["en"] in r["answer_text"]


def test_more_than_four_parts_says_so_instead_of_dropping_silently():
    q = "What is my soil pH, how deep is the groundwater, how much rain fell last week, what is the NDVI, and what is the paddy price?"
    r = ask(q)
    assert len(r["parts"]) == da.MAX_PARTS
    assert da.MORE_PARTS["en"].format(n=da.MAX_PARTS) in r["answer_text"]


def test_too_ambiguous_to_split_asks_one_clarification():
    r = ask("What is the soil pH, what about the thing, and how is that other stuff?")
    assert r["answer_text"] == da.CLARIFY_SPLIT["en"] and r["data_used"] == []


class FakeLLM:
    def __init__(self, topics):
        self.topics, self.seen = topics, []

    def classify(self, question, topics):
        self.seen.append(question)
        return self.topics


def test_llm_interprets_only_the_unrecognised_clause_and_only_into_known_topics():
    llm = FakeLLM(["groundwater", "invented_topic"])
    r = ask("What is my soil pH and is the deep water going down?", llm=llm)
    assert llm.seen == ["is the deep water going down"]
    assert covered(r) == [(("soil_ph",), "answered"), (("groundwater",), "answered")]
    assert r["method"] == "keywords+llm"


def test_llm_failure_marks_the_part_unavailable():
    class Broken:
        def classify(self, q, t):
            raise RuntimeError("down")
    r = ask("What is my soil pH and is the deep water going down?", llm=Broken())
    assert covered(r) == [(("soil_ph",), "answered"), ((), "not_available")]


@pytest.mark.parametrize("q,_", CASES)
def test_spoken_and_written_match_part_by_part(q, _):
    r = ask(q)
    lang = "hi" if HI(q) else "en"
    written = r["answer_text"].split("\n")
    spoken = to_spoken(r["answer_text"], lang)
    assert spoken.count("\n") == len(written) - 1 or lang == "hi"
    for line in written:
        assert to_spoken(line, lang).split(",", 1)[-1].strip()[:12] in spoken


def test_english_numbered_parts_are_spoken_as_words():
    s = to_spoken("1) Soil pH is 7.6.\n2) Only 4 mm of rain fell.", "en")
    assert s.startswith("One, Soil") and "\nTwo, Only" in s


@pytest.mark.parametrize("q,_", CASES)
def test_combined_suggestions_relate_to_the_parts_and_language(q, _):
    r = ask(q)
    lang = "hi" if HI(q) else "en"
    assert 0 < len(r["suggestions"]) <= 3
    for s in r["suggestions"]:
        assert HI(s["text"]) == (lang == "hi")
        b = ask(s["text"], lang, ctx=r["context"])
        assert b["answer_text"] not in (da.FALLBACK[lang], da.CLARIFY[lang], da.CLARIFY_SPLIT[lang]), s


def _allowed():
    d = da.dataset()
    nums = set(re.findall(r"\d+(?:\.\d+)?", json.dumps(d, ensure_ascii=False)))
    nums |= {n.lstrip("-") for n in nums}
    nums.add(f"{d['water']['groundwater_depth_m'] - d['water']['groundwater_depth_prev_m']:.1f}")
    nums |= set(re.findall(r"\d+(?:\.\d+)?", json.dumps(da.EXPLAIN, ensure_ascii=False)))
    return nums | {str(i) for i in range(1, da.MAX_PARTS + 1)}  # part numbers


@pytest.mark.parametrize("q,_", CASES)
def test_all_numbers_are_grounded(q, _):
    r = ask(q)
    allowed = _allowed() | set(re.findall(r"\d+", q))
    for n in re.findall(r"\d+(?:\.\d+)?", r["answer_text"] + " " + " ".join(r["details"])):
        assert n in allowed, (q, n)


def test_sample_qualifiers_survive_in_multi_part_answers():
    r = ask("What is the wheat price, what is the yield of rice, and what is the NDVI?")
    t = r["answer_text"]
    assert "not today's prices" in t and "not a prediction" in t and "does not show crop health" in t
    assert all(x["provenance"] == "demo" for x in r["data_used"])
