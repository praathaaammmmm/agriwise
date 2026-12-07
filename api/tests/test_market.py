"""Live mandi prices (data.gov.in / Agmarknet): fixed area query, local matching, dates always shown,
old rows dropped, failures stated plainly, no sample data in real mode. Synthetic rows; no network."""

import io
import json
from datetime import date, datetime

import pytest

from app.domain import data_registry as reg
from app.explain import grounded, market_answer
from app.providers.market import datagov as mk

TODAY = datetime.now(mk.IST).date()


def row(market="Tarori APMC", district="Karnal", commodity="Paddy(Basmati)", variety="1121", days=0, lo=4000, modal=4200, hi=4400):
    d = date.fromordinal(TODAY.toordinal() - days)
    return {"state": "Haryana", "district": district, "market": market, "commodity": commodity, "variety": variety,
            "grade": "FAQ", "arrival_date": d.strftime("%d/%m/%Y"), "min_price": lo, "max_price": hi, "modal_price": modal}


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def opener_for(records, seen=None):
    def op(req):
        if seen is not None:
            seen.append(req.full_url)
        q = req.full_url
        district = next(d for d in mk.DISTRICTS if f"filters%5Bdistrict%5D={d}" in q)
        recs = [r for r in records if r["district"] == district]
        offset = int(q.split("offset=")[1].split("&")[0])
        return Resp(json.dumps({"status": "ok", "total": len(recs), "updated_date": "2026-11-30T14:00:58Z",
                                "records": recs[offset:offset + mk.PAGE]}).encode())
    return op


def client(records, seen=None):
    return mk.DataGovMarketClient("test-key", opener=opener_for(records, seen), pause=0)


def test_rows_are_validated_and_old_or_bad_rows_dropped():
    assert mk.clean_record(row(), TODAY)["modal_price"] == 4200
    assert mk.clean_record(row(days=mk.MAX_AGE_DAYS + 1), TODAY) is None
    assert mk.clean_record(row(lo=5000), TODAY) is None          # modal below min
    assert mk.clean_record({**row(), "arrival_date": "2026-13-45"}, TODAY) is None


def test_the_request_is_fixed_and_never_contains_what_the_farmer_said():
    seen = []
    c = client([row()], seen)
    c.latest()
    assert seen and all("Haryana" in u and "Tarori" not in u and "paddy" not in u.lower() for u in seen)


def test_answer_names_market_date_and_unit_and_never_says_current_for_old_rows():
    c = client([row(days=0), row(market="Indri APMC", days=3, modal=4100, lo=3900, hi=4300)])
    a = market_answer.answer("paddy ka bhav kya hai?", "en", c)
    assert "Tarori APMC (Karnal)" in a["text"] and "dated today" in a["text"] and "3 days old" in a["text"]
    assert "₹ per quintal" in a["text"] and a["entry"]["provenance"] == "real"
    assert "confirm today's rate at your mandi" in a["text"]


def test_missing_crop_asks_one_question():
    a = market_answer.answer("what are mandi prices?", "en", client([row(), row(commodity="Potato", variety="Other")]))
    assert a["follow_up"] == "commodity" and a["text"].endswith("Which crop do you want the price for?")


def test_crop_without_records_says_so():
    a = market_answer.answer("wheat price?", "hi", client([row()]))
    assert a["reason"] == "NO_MATCHING_RECORDS" and "Wheat" in a["text"]


def test_source_failure_is_stated_plainly():
    def boom(req):
        raise OSError("down")
    a = market_answer.answer("paddy price", "en", mk.DataGovMarketClient("k", opener=boom, pause=0))
    assert a["reason"] == "MARKET_UNAVAILABLE" and "could not be fetched" in a["text"]


def test_grounded_combines_soil_and_market_in_question_order():
    entries = reg.build("real", snapshot={"provenance": "real", "sections": {
        "soil": {"source": "SoilGrids (test)", "credit": "c", "resolution_m": 250,
                 "properties": {"soc": {"value": 8.36, "unit": "g/kg", "depth": "0-5cm", "statistic": "Q0.5"}}}}})
    r = grounded.answer("What is the paddy mandi price and how is my soil?", "en", entries, "Padhāna", market=client([row()]))
    t = r["answer_text"]
    assert "Tarori" in t and "8.36" in t
    assert {d["data_type"] for d in r["data_used"]} >= {"market_prices", "soil_modelled"}


def test_crop_reply_continues_the_price_question():
    entries = reg.build("real", snapshot={"provenance": "real", "sections": {}})
    r = grounded.answer("paddy", "en", entries, "Padhāna", market=client([row()]))
    assert "Tarori" in r["answer_text"]


def test_no_market_client_keeps_prices_unavailable():
    entries = reg.build("real", snapshot={"provenance": "real", "sections": {}})
    r = grounded.answer("paddy mandi price?", "en", entries, "Padhāna")
    assert any(n["data_type"] == "market_prices" for n in r["not_available"]) and "4200" not in r["answer_text"]


def test_key_comes_only_from_the_environment():
    assert mk.from_env({}) is None
    with pytest.raises(mk.MarketError):
        mk.DataGovMarketClient("")


def test_partial_district_failure_keeps_received_rows_and_says_so():
    good = opener_for([row()])
    def op(req):
        if "Kaithal" in req.full_url:
            raise OSError("rate limited")
        return good(req)
    c = mk.DataGovMarketClient("k", opener=op, pause=0)
    a = market_answer.answer("paddy price", "en", c)
    assert "Tarori" in a["text"] and "Kaithal district could not be loaded" in a["text"]
