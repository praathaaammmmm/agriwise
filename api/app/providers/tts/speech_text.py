"""Turn displayed answer text into text a TTS voice pronounces correctly, in the SAME language.

Only the text sent to Piper changes: numbers, decimals, dates, symbols, units and abbreviations
are spelled out (Hindi words for Hindi, English words for English). The meaning, the language
and the order of the sentences stay the same as the displayed answer. Found necessary by a
Piper → Qwen round-trip check (2026-11-29): e.g. "96 मिमी" was heard as "छह अन्य मेमी".
"""

from __future__ import annotations

import re

HI_0_99 = ("शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस "
           "बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस "
           "पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस "
           "सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ "
           "इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर "
           "पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी "
           "सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे "
           "निन्यानवे").split()
HI_MONTHS = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]
EN_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December"]
assert len(HI_0_99) == 100


def hi_int(n: int) -> str:
    if n < 0:
        return "माइनस " + hi_int(-n)
    if n < 100:
        return HI_0_99[n]
    parts = []
    for size, word in ((10_000_000, "करोड़"), (100_000, "लाख"), (1000, "हज़ार"), (100, "सौ")):
        if n >= size:
            parts.append(f"{hi_int(n // size)} {word}")
            n %= size
    if n:
        parts.append(HI_0_99[n])
    return " ".join(parts)


def _hi_number(m: re.Match) -> str:
    whole, frac = m.group(1), m.group(2)
    out = hi_int(int(whole))
    if frac:
        out += " दशमलव " + " ".join(HI_0_99[int(d)] for d in frac)
    return f" {out} "


def to_spoken(text: str, lang: str) -> str:
    if lang == "hi":
        return _hindi(text)
    return _english(text)


def _hindi(t: str) -> str:
    t = re.sub(r"(\d{4})-(\d{2})-(\d{2})", lambda m: f"{int(m.group(3))} {HI_MONTHS[int(m.group(2)) - 1]} {m.group(1)}", t)
    t = re.sub(r"(\d[\d.]*)\s*₹", r"\1 रुपये", t).replace("₹", "रुपये")
    t = t.replace("°C", " डिग्री सेल्सियस").replace("%", " प्रतिशत")
    for a, b in (("किग्रा/हेक्टेयर", "किलो प्रति हेक्टेयर"), ("क्विंटल/हेक्टेयर", "क्विंटल प्रति हेक्टेयर"),
                 ("किमी/घंटा", "किलोमीटर प्रति घंटा"), ("cmol(c)/kg", "सेंटीमोल प्रति किलो"), ("g/kg", "ग्राम प्रति किलो"),
                 ("सेमी", "सेंटीमीटर"), ("मिमी", "मिलीमीटर"), ("किग्रा", "किलो"), ("किमी", "किलोमीटर"),
                 ("NDVI", "एन डी वी आई"), ("pH", "पीएच"), ("औसतन", "औसत"), ("CEC", "सी ई सी"), ("NPK", "एन पी के"),
                 ("(N)", ""), ("(P)", ""), ("(K)", ""), ("सिम्युलेटेड", "सिमुलेटेड"), ("/", " प्रति ")):
        t = t.replace(a, b)
    t = re.sub(r"(?<![\d.])(\d+)(?:\.(\d+))?(?![\d])", _hi_number, t)
    t = t.replace("—", ", ").replace("–", " से ").replace(";", ",").replace("(", ", ").replace(")", ", ")
    return _tidy_end_marks(re.sub(r"\s+([,।])", r"\1", re.sub(r"\s{2,}", " ", t)).strip())


_EN_ORDINAL_POINT = ["One", "Two", "Three", "Four", "Five", "Six"]


def _english(t: str) -> str:
    # Numbered parts of a multi-part answer ("1) …" at a line start) are read "One, …".
    t = re.sub(r"(?m)^([1-6])\) ", lambda m: f"{_EN_ORDINAL_POINT[int(m.group(1)) - 1]}, ", t)
    t = re.sub(r"(\d{4})-(\d{2})-(\d{2})", lambda m: f"{int(m.group(3))} {EN_MONTHS[int(m.group(2)) - 1]} {m.group(1)}", t)
    t = re.sub(r"(\d[\d.]*)\s*₹", r"\1 rupees", t).replace("₹", "rupees")
    t = t.replace("°C", " degrees Celsius").replace("%", " percent")
    for a, b in (("kg/ha", "kilograms per hectare"), ("q/ha", "quintals per hectare"), ("km/h", "kilometres per hour"),
                 ("cmol(c)/kg", "centimoles per kilogram"), ("g/kg", "grams per kilogram"), ("NDVI", "N D V I"),
                 ("CEC", "C E C"), ("NPK", "N P K"), ("pH", "P H"), ("(N)", ""), ("(P)", ""), ("(K)", ""),
                 ("/", " per ")):
        t = t.replace(a, b)
    # Units only right after a number (fix 2026-11-29: " ha" -> " hectares" anywhere turned "has" into
    # "hectaress" and "harvested" into "hectaresrvested", so Piper spoke garbled words).
    for unit, word in (("cm", "centimetres"), ("mm", "millimetres"), ("ha", "hectares"), ("m", "metres")):
        t = re.sub(r"(\d)\s*" + unit + r"\b", r"\1 " + word, t)
    t = t.replace("—", ", ").replace("–", " to ").replace(";", ",")
    return _tidy_end_marks(re.sub(r"\s+([,.])", r"\1", re.sub(r"\s{2,}", " ", t)).strip())


def _tidy_end_marks(t: str) -> str:
    """Drop commas left right before a sentence end (e.g. "(2025-08-14)।" -> "…पच्चीस,।").
    A trailing comma made Piper end the sentence with a 'still continuing' intonation, so the
    reply sounded cut off at the date (fix 2026-11-29). Leading/trailing commas are removed too."""
    t = re.sub(r"[,\s]+([।.?!])", r"\1", t)
    return t.strip(" ,")
