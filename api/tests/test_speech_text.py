"""Spoken-form normalisation for Piper (same language as the displayed answer)."""

import pytest

from app.providers.tts.speech_text import hi_int, to_spoken


@pytest.mark.parametrize("n,words", [(0, "शून्य"), (7, "सात"), (17, "सत्रह"), (96, "छियानवे"), (100, "एक सौ"),
                                     (2025, "दो हज़ार पच्चीस"), (2320, "दो हज़ार तीन सौ बीस")])
def test_hindi_numbers(n, words):
    assert hi_int(n) == words


def test_hindi_spoken_form():
    s = to_spoken("धान लगभग 2320 ₹ प्रति क्विंटल — 2025-08-12; pH 7.6; 78%; 34.5 °C; 17 सेमी; 4 मिमी; NDVI 0.55", "hi")
    for part in ("दो हज़ार तीन सौ बीस रुपये", "बारह अगस्त दो हज़ार पच्चीस", "पीएच सात दशमलव छह", "अठहत्तर प्रतिशत",
                 "चौंतीस दशमलव पाँच डिग्री सेल्सियस", "सत्रह सेंटीमीटर", "चार मिलीमीटर", "एन डी वी आई शून्य दशमलव पाँच पाँच"):
        assert part in s, part
    assert not any(ch.isdigit() for ch in s)  # every number spoken as Hindi words


def test_english_spoken_form_stays_english():
    s = to_spoken("Paddy 2320 ₹ per quintal — 2025-08-12; 34.5 °C; 78%; 18.5 m deep; NDVI; 210 kg/ha", "en")
    for part in ("2320 rupees per quintal", "12 August 2025", "34.5 degrees Celsius", "78 percent", "18.5 metres deep",
                 "N D V I", "210 kilograms per hectare"):
        assert part in s, part
    assert not any("ऀ" <= ch <= "ॿ" for ch in s)


# --- Spoken reply path (2026-11-29): complete text reaches Piper; playback has safe edges ---------

import io
import json
import re
import wave

from app.explain import demo_answers as da
from app.providers.tts import local as tts_local


@pytest.mark.parametrize("word", ["has", "harvested", "harder", "hand", "maize", "mm", "made", "cms"])
def test_english_units_do_not_mangle_words(word):
    s = to_spoken(f"The field {word} water. 5 ha, 4 mm, 17 cm, 18.5 m deep.", "en")
    assert f" {word} " in f" {s} ", s
    for part in ("5 hectares", "4 millimetres", "17 centimetres", "18.5 metres"):
        assert part in s
    assert "hectaress" not in s


def _wav(seconds=1.0, rate=22050, level=8000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes((level).to_bytes(2, "little", signed=True) * int(rate * seconds))
    return buf.getvalue()


def test_padding_keeps_all_speech_and_adds_edges():
    raw = _wav(1.0)
    out = tts_local.pad_wav(raw)
    with wave.open(io.BytesIO(raw)) as a, wave.open(io.BytesIO(out)) as b:
        speech = a.readframes(a.getnframes())
        padded = b.readframes(b.getnframes())
        lead = int(b.getframerate() * tts_local.LEAD_SILENCE_MS / 1000) * 2
        tail = int(b.getframerate() * tts_local.TAIL_SILENCE_MS / 1000) * 2
        assert b.getnframes() / b.getframerate() == pytest.approx(1.0 + (tts_local.LEAD_SILENCE_MS + tts_local.TAIL_SILENCE_MS) / 1000, abs=0.001)
        assert padded[:lead] == b"\x00" * lead and padded[-tail:] == b"\x00" * tail
        assert padded[lead:len(padded) - tail] == speech, "speech samples unchanged and complete"


class _Resp:
    def __init__(self, data):
        self._d = data; self.headers = {"Content-Type": "audio/wav"}
    def read(self): return self._d
    def __enter__(self): return self
    def __exit__(self, *a): return False


@pytest.mark.parametrize("lang,question", [
    ("en", "I watered my rice seven days ago, should I water today?"),
    ("en", "Which crop should I grow? kharif"),
    ("hi", "क्या आज धान में पानी दूँ? सात दिन पहले दिया था"),
    ("hi", "मेरी मिट्टी कैसी है?"),
])
def test_complete_answer_text_reaches_piper(monkeypatch, lang, question):
    sent = {}
    def fake_urlopen(req, timeout):
        sent.update(json.loads(req.data.decode("utf-8")))
        return _Resp(_wav(2.0))
    monkeypatch.setattr(tts_local.urllib.request, "urlopen", fake_urlopen)
    answer = da.answer(question, lang)["answer_text"]
    wav = tts_local.LocalTTSClient("http://tts:9002").synthesize(answer, lang)
    assert sent["language"] == lang and sent["text"] == to_spoken(answer, lang)
    # Every word of the written answer (except numbers/units, which are spelled out) is in the text sent.
    words = [w for w in re.findall(r"[^\W\d_]+", answer) if w.lower() not in {"ndvi", "ph", "cec", "npk", "n", "p", "k", "ha", "mm", "cm", "m", "kg", "q", "km", "h", "g", "cmol", "c"}]
    spoken_words = set(re.findall(r"[^\W\d_]+", sent["text"]))
    assert [w for w in words if w not in spoken_words] == []
    assert sent["text"].split()[0] == to_spoken(answer, lang).split()[0] and wav[:4] == b"RIFF"


def test_hindi_date_at_sentence_end_is_spoken_completely_and_finished():
    # Regression (2026-11-29): this reply sounded cut off at "2025".
    t = "आपके खेत की पानी की नली में पानी मिट्टी से 17 सेमी नीचे है (2025-08-14)।"
    s = to_spoken(t, "hi")
    assert s == "आपके खेत की पानी की नली में पानी मिट्टी से सत्रह सेंटीमीटर नीचे है, चौदह अगस्त दो हज़ार पच्चीस।"
    assert ",।" not in s and not s.endswith(",")


def test_no_comma_before_sentence_end_in_any_demo_answer():
    import json as _json
    qs = _json.load(open("/srv/web_questions/demoQuestions.json", encoding="utf-8"))["questions"] if __import__("os").path.exists("/srv/web_questions/demoQuestions.json") else []
    topics = list(da.TOPICS)
    for lang in ("hi", "en"):
        for t in topics:
            q = "zzq 7 days kharif"
            text = da.answer(q, lang, llm=type("L", (), {"classify": lambda self, q, tp, max_items=3, _t=t: [_t]})())["answer_text"]
            s = to_spoken(text, lang)
            assert not re.search(r",\s*[।.?!]", s), (lang, t)
            assert not s.endswith(","), (lang, t)
    assert qs is not None


# --- regression 2026-11-30: the opening word "Demo" was not heard -------------------------------

def test_opening_word_survives_to_the_spoken_text():
    from app.explain import demo_answers as da
    from app.providers.tts.speech_text import to_spoken
    for q, lang, start in (("What can I grow in Rabi season?", "en", "Demo example for Rabi"),
                           ("रबी में कौन सी फसल लगानी चाहिए?", "hi", "डेमो उदाहरण, रबी के लिए")):
        text = da.answer(q, lang)["answer_text"]
        assert text.startswith(start) and to_spoken(text, lang).startswith(start)


def test_opening_word_survives_half_a_second_of_output_wake_up():
    import io
    import struct
    import wave
    rate = 22050
    speech = struct.pack("<h", 9000) * int(rate * 0.3)          # "Demo": loud from the very first sample
    raw = io.BytesIO()
    with wave.open(raw, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(speech)
    out = tts_local.pad_wav(raw.getvalue())
    with wave.open(io.BytesIO(out)) as b:
        frames = b.readframes(b.getnframes())
    lost = int(rate * 0.6) * 2                                    # device drops up to ~600 ms of playback
    assert tts_local.LEAD_SILENCE_MS >= 700
    assert frames[:lost] == b"\x00" * lost                         # only silence is lost
    lead = int(rate * tts_local.LEAD_SILENCE_MS / 1000) * 2
    assert frames[lead:lead + len(speech)] == speech               # the first word is intact after the lead
