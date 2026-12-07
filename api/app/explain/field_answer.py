"""Answers from the farmer's OWN field measurements (entered in My farm). Always labelled as
farmer-entered; never mixed with SoilGrids or satellite area estimates. No advice is given."""

from __future__ import annotations

from datetime import date

from app.domain.farm import SOIL_TEST_FIELDS

ASK_FIELD = {"en": "Which field do you mean? Open My farm, choose the field, then ask again.",
             "hi": "आप किस खेत की बात कर रहे हैं? मेरा खेत खोलकर खेत चुनें, फिर पूछें।"}


def soil(field: dict | None, lang: str) -> dict:
    hi = lang == "hi"
    if field is None:
        return {"text": ASK_FIELD[lang], "reason": "NEEDS_FIELD_DATA"}
    tests = sorted(field.get("soil_tests", []), key=lambda t: t["sample_date"])
    if not tests:
        return {"text": (f"'{field['name']}' के लिए आपने अभी कोई लैब मिट्टी जाँच नहीं जोड़ी। मेरा खेत में अपनी मिट्टी जाँच रिपोर्ट के मान डालें।" if hi else
                         f"You have not added a lab soil test for '{field['name']}' yet. Enter your soil test report values under My farm."),
                "reason": "NEEDS_FIELD_DATA"}
    t = tests[-1]
    vals = ", ".join(f"{SOIL_TEST_FIELDS[k][0]} {v} {SOIL_TEST_FIELDS[k][1]}" for k, v in t["values"].items())
    lead = (f"'{field['name']}' की आपकी मिट्टी जाँच (आपके द्वारा दर्ज, नमूना {t['sample_date']}, {t['depth_cm']:g} सेमी): " if hi else
            f"Your soil test for '{field['name']}' (entered by you; sample {t['sample_date']}, {t['depth_cm']:g} cm): ")
    return {"text": lead + vals + ".", "entry": {"data_type": "soil_tests_npk", "status": "available", "provenance": "farmer",
                                                 "label": "Entered by the farmer from a lab report", "source": t.get("lab") or "Farmer-entered lab result",
                                                 "credit": None, "values": {"tests": tests}}}


def irrigation(field: dict | None, lang: str) -> dict:
    hi = lang == "hi"
    if field is None:
        return {"text": ASK_FIELD[lang], "reason": "NEEDS_FIELD_DATA"}
    # Only entries with an amount or pump hours are waterings; a tube-level check is not.
    rows = sorted((r for r in field.get("irrigation", []) if r.get("amount_mm") is not None or r.get("duration_hours") is not None),
                  key=lambda r: r["date"])
    if not rows:
        return {"text": (f"'{field['name']}' के लिए कोई सिंचाई रिकॉर्ड नहीं है। मेरा खेत में तारीख और पानी की मात्रा या घंटे डालें।" if hi else
                         f"There are no irrigation records for '{field['name']}'. Add the date and the amount or hours under My farm."),
                "reason": "NEEDS_FIELD_DATA"}
    last = rows[-1]
    ago = (date.today() - date.fromisoformat(last["date"])).days
    recent = [r for r in rows if (date.today() - date.fromisoformat(r["date"])).days <= 30]
    total = sum(r["amount_mm"] or 0 for r in recent)
    amt = f"{last['amount_mm']:g} mm" if last.get("amount_mm") is not None else (f"{last['duration_hours']:g} h" if last.get("duration_hours") is not None else "")
    if hi:
        text = (f"'{field['name']}' का आपका सिंचाई रिकॉर्ड: आखिरी सिंचाई {last['date']} ({ago} दिन पहले){', ' + amt if amt else ''}। "
                f"पिछले 30 दिनों में {len(recent)} बार" + (f", कुल {total:g} मिमी दर्ज" if total else "") + "। ये आपके दर्ज किए मान हैं।")
    else:
        text = (f"Your irrigation log for '{field['name']}': last watered {last['date']} ({ago} days ago){', ' + amt if amt else ''}. "
                f"{len(recent)} waterings in the last 30 days" + (f", {total:g} mm recorded in total" if total else "") + ". These are values you entered.")
    return {"text": text, "entry": {"data_type": "irrigation_water", "status": "available", "provenance": "farmer",
                                    "label": "Entered by the farmer", "source": "Farmer-entered irrigation log", "credit": None,
                                    "values": {"readings": rows}}}
