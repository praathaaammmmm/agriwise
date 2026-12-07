"""Interactive conversation: context in browser memory, follow-ups, suggestions, re-ask limits."""

import logging

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.domain.consent import C1, C1_NOTICE_VERSION
from app.explain import demo_answers as da
from app.main import create_app


def first(q, lang="en", ctx=None):
    return da.answer(q, lang, context=ctx)


def turn(prev, q, lang="en"):
    return da.answer(q, lang, context=prev["context"])


# --- context validation ----------------------------------------------------------------------

def test_context_validation_keeps_only_safe_fields():
    raw = {"topics": ["soil_ph", "not_a_topic", 7, "rainfall", "wind", "humidity"], "days": 7, "season": "rabi",
           "reply_language": "hi", "asked": "days", "reasks": 1, "turn": 3,
           "question": "my secret question", "free_text": "x" * 5000, "days_extra": 1}
    ctx = da.parse_context(raw)
    assert set(ctx) == set(da.CONTEXT_KEYS)
    assert ctx["topics"] == ["soil_ph", "rainfall", "wind"]
    assert "my secret question" not in repr(ctx) and "xxxx" not in repr(ctx)


@pytest.mark.parametrize("raw", [None, "text", 5, [], {"topics": "soil_ph"}, {"days": -1}, {"days": 999},
                                 {"days": True}, {"season": "summer"}, {"reply_language": "fr"},
                                 {"asked": "anything"}, {"reasks": 9}, {"turn": -2}])
def test_invalid_context_values_are_dropped(raw):
    ctx = da.parse_context(raw)
    assert ctx["topics"] == [] or isinstance(ctx["topics"], list)
    assert ctx["days"] in (None,) and ctx["season"] is None or raw == {"days": True}
    assert ctx["reasks"] in (0,) and ctx["turn"] in (0,)


def test_returned_context_has_no_question_text():
    q = "UNIQUE-QUESTION-TEXT how much rain fell last week?"
    r = first(q)
    assert "UNIQUE-QUESTION-TEXT" not in repr(r["context"]) and r["context"]["topics"] == ["rainfall"]
    assert set(r["context"]) == set(da.CONTEXT_KEYS)


# --- follow-ups about the current topic ------------------------------------------------------------

@pytest.mark.parametrize("lang,start,why", [
    ("en", "I watered my rice seven days ago, should I water today?", "Why?"),
    ("hi", "धान में 7 दिन पहले पानी दिया था, क्या आज पानी दूँ?", "क्यों?"),
])
def test_why_explains_the_watering_reason_from_sample_readings(lang, start, why):
    a = first(start, lang)
    b = turn(a, why, lang)
    assert b["status"] == "ok" and b["topics"] == ["irrigation_decision"]
    assert ("17" in b["answer_text"]) and ("15" in b["answer_text"])
    assert all(d["provenance"] == "demo" for d in b["data_used"]) and b["data_used"]


@pytest.mark.parametrize("q", ["What about tomorrow?", "कल क्या?"])
def test_tomorrow_for_watering_uses_the_rule_with_one_more_day(q):
    lang = "hi" if "कल" in q else "en"
    a = first("I watered my rice seven days ago, should I water today?", lang)
    b = turn(a, q, lang)
    assert "8" in b["answer_text"] or "आठ" in b["answer_text"]


@pytest.mark.parametrize("lang", ["en", "hi"])
def test_tomorrow_for_weather_says_no_forecast(lang):
    a = first("How much rain fell last week?" if lang == "en" else "पिछले हफ्ते कितनी बारिश हुई?", lang)
    b = turn(a, "What about tomorrow?" if lang == "en" else "कल क्या?", lang)
    assert ("no weather forecast" in b["answer_text"]) if lang == "en" else ("पूर्वानुमान नहीं" in b["answer_text"])


@pytest.mark.parametrize("start,check", [
    ("What is the mandi price of paddy?", "today's rate at your mandi"),
    ("What is my soil like?", "soil test"),
    ("What is the NDVI on the latest satellite image?", "does not show crop health"),
    ("I watered my rice seven days ago, should I water today?", "field water tube again in two days"),
])
def test_what_to_check_next_comes_from_demo_rules(start, check):
    b = turn(first(start), "What should I check next?")
    assert check in b["answer_text"]


def test_explain_simply_is_plainer_and_keeps_qualifiers():
    a = first("What is the NDVI on the latest satellite image?")
    b = turn(a, "Explain that simply")
    assert b["answer_text"].startswith("In simple words:") and "does not show crop health" in b["answer_text"]
    p = turn(first("What is the mandi price of paddy?"), "Explain that simply")
    assert "sample figures" in p["answer_text"] and "today's price" in p["answer_text"]


def test_why_without_context_asks_what_to_explain():
    r = first("Why?")
    assert r["answer_text"] == da.NEED_TOPIC["en"] and r["data_used"] == []


def test_a_new_topic_replaces_the_context():
    a = first("What is the mandi price of paddy?")
    b = turn(a, "How deep is the groundwater?")
    assert b["topics"] == ["groundwater"] and b["context"]["topics"] == ["groundwater"]


# --- missing details: ask once, re-ask once, then continue --------------------------------------

def test_missing_days_asked_then_answered_from_short_reply():
    a = first("Should I irrigate my rice field?")
    assert a["status"] == "follow_up" and a["context"]["asked"] == "days"
    b = turn(a, "six days")
    assert b["status"] == "ok" and "You said: last watered 6 days ago" in " ".join(b["details"])
    assert b["context"]["days"] == 6 and b["context"]["asked"] is None


def test_missing_days_reasked_once_then_farm_record_is_used_and_stated():
    a = first("Should I irrigate my rice field?")
    b = turn(a, "I am not sure")
    assert b["status"] == "follow_up" and b["answer_text"] == da.ASK_AGAIN["days"]["en"] and b["context"]["reasks"] == 1
    c = turn(b, "hmm")
    assert c["status"] == "ok" and "Using the sample farm record: last watered 7 days ago." in c["answer_text"]


def test_missing_season_reasked_once_then_kharif_stated_in_hindi():
    a = first("मुझे कौन सी फसल लगानी चाहिए?", "hi")
    b = turn(a, "पता नहीं", "hi")
    assert b["status"] == "follow_up" and b["context"]["reasks"] == 1
    c = turn(b, "हम्म", "hi")
    assert c["status"] == "ok" and da.ASSUMED["season"]["hi"] in c["answer_text"]


def test_season_known_from_context_is_reused():
    a = turn(first("Which crop should I grow?"), "rabi")
    b = turn(a, "Which crop should I grow?")
    assert b["status"] == "ok" and "Rabi" in b["answer_text"]


# --- suggestions, hint, spoken == written ------------------------------------------------------------

@pytest.mark.parametrize("lang", ["en", "hi"])
def test_suggestions_fit_topic_language_and_trigger_follow_ups(lang):
    a = first("I watered my rice seven days ago, should I water today?" if lang == "en"
              else "धान में 7 दिन पहले पानी दिया था, क्या आज पानी दूँ?", lang)
    ids = [s["id"] for s in a["suggestions"]]
    assert ids == ["why", "tomorrow", "check_next"]
    for s in a["suggestions"]:
        assert da.follow_up_intent(s["text"]) == s["id"], s["text"]
        assert turn(a, s["text"], lang)["status"] == "ok"


def test_no_generic_hint_is_appended_to_answers():
    a = first("How much rain fell last week?")
    assert "You can ask why" not in a["answer_text"]


def test_follow_up_answer_language_follows_the_request():
    a = first("मेरी मिट्टी कैसी है?", "hi")
    b = turn(a, "क्यों?", "hi")
    assert any("ऀ" <= ch <= "ॿ" for ch in b["answer_text"]) and b["context"]["reply_language"] == "hi"


# --- route ------------------------------------------------------------------------------------------

def _client():
    app = create_app(Settings("demo", None), run_purge_loop=False)
    client = TestClient(app)
    token = client.post("/sessions").json()["token"]
    h = {"Authorization": f"Bearer {token}"}
    assert client.post("/sessions/current/consents", headers=h, json={"type": C1, "notice_version": C1_NOTICE_VERSION}).status_code == 201
    area = client.post("/areas", headers=h, json={"village_id": "sample-village", "confirmed_at": "x",
                                                   "c1_notice_version": C1_NOTICE_VERSION}).json()["area_id"]
    return app, client, h, token, area


def test_route_works_with_and_without_context_and_stores_nothing(caplog):
    app, client, h, token, area = _client()
    body = {"area_id": area, "intent": "village_greenery", "language": "en", "question_text": "MARKER-Q How much rain fell last week?"}
    with caplog.at_level(logging.DEBUG):
        r1 = client.post("/answers", headers=h, json=body).json()
        r2 = client.post("/answers", headers=h, json={**body, "question_text": "Why?", "context": {**r1["context"], "junk": "x"}}).json()
    assert r1["status"] == "ok" and r1["context"]["topics"] == ["rainfall"] and r1["suggestions"]
    assert r2["status"] == "ok" and r2["topics"] == ["rainfall"]
    sess = repr(vars(app.state.store.get(token)))
    assert "MARKER-Q" not in sess and "MARKER-Q" not in caplog.text
    assert all(a.get("answer_text") is not None for a in app.state.store.get(token).answers.values())


def test_route_rejects_non_object_context_gracefully():
    app, client, h, token, area = _client()
    r = client.post("/answers", headers=h, json={"area_id": area, "intent": "village_greenery", "language": "en",
                                                  "question_text": "Why?", "context": "not an object"})
    assert r.status_code == 422  # schema: context must be an object (or omitted)


def test_home_crop_suggestions_button_text_is_recognised_without_the_llm():
    # The Hindi "Crop suggestions" button sends exactly this text (strings.ts cropSuggestQuestion).
    assert da.classify_keywords("मुझे कौन सी फसल लगानी चाहिए?") == ["crop_suggestion"]
    assert da.classify_keywords("Which crop should I grow?") == ["crop_suggestion"]
