"""Mandi prices from the official Open Government Data platform (data.gov.in).

Resource 9ef84268-d588-465a-a308-a864a43d0070, "Current Daily Price of Various Commodities from
Various Markets (Mandi)", published by the Ministry of Agriculture and Farmers Welfare (Agmarknet).
Checked 2026-11-30: fields state, district, market, commodity, variety, grade, arrival_date
(dd/mm/yyyy), min_price, max_price, modal_price.

Privacy: the request is FIXED (Haryana; the operator-chosen districts around the approved Padhāna
area). Nothing a farmer says (crop, mandi, village) is ever sent; matching happens locally.
The API key comes only from the environment (DATAGOV_API_KEY) and is never logged or returned.
Prices are never called current: every row carries its own arrival date, and rows older than
MAX_AGE_DAYS are dropped. The response does not state a unit; Agmarknet publishes mandi prices per
quintal, and the UI says that the unit is Agmarknet's convention, not a field of the response.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

RESOURCE = "9ef84268-d588-465a-a308-a864a43d0070"
URL = f"https://api.data.gov.in/resource/{RESOURCE}"
STATE = "Haryana"
DISTRICTS = ("Karnal", "Kurukshetra", "Panipat", "Kaithal")   # around Padhāna (GeoNames 9978709)
PAGE = 100          # records per request; a key limited to fewer still works (offset advances by rows received)
MAX_PAGES = 12      # per district; bounded request volume
CACHE_SECONDS = 30 * 60
MAX_AGE_DAYS = 7
TIMEOUT = 20
UA = "agriwise-client/1"
IST = timezone(timedelta(hours=5, minutes=30))
SOURCE = ("Agmarknet daily mandi prices via data.gov.in (Ministry of Agriculture and Farmers Welfare), "
          "resource 9ef84268-d588-465a-a308-a864a43d0070")
CREDIT = "Data: Open Government Data (OGD) Platform India, data.gov.in — Government Open Data License – India"
UNIT_NOTE = "₹ per quintal (Agmarknet's published unit; the API response itself does not state the unit)"


class MarketError(Exception):
    """Short code only; never contains the key or a URL."""


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f >= 0 and f == f else None


def clean_record(r: dict, today: date) -> dict | None:
    """Validate one source row. Returns None for anything incomplete, implausible or too old."""
    if not isinstance(r, dict):
        return None
    try:
        arrival = datetime.strptime(str(r.get("arrival_date", "")), "%d/%m/%Y").date()
    except ValueError:
        return None
    lo, hi, modal = _num(r.get("min_price")), _num(r.get("max_price")), _num(r.get("modal_price"))
    names = [str(r.get(k) or "").strip() for k in ("district", "market", "commodity")]
    if None in (lo, hi, modal) or not all(names) or not (lo <= modal <= hi) or modal == 0:
        return None
    age = (today - arrival).days
    if age < 0 or age > MAX_AGE_DAYS:
        return None
    return {"district": names[0], "market": names[1], "commodity": names[2],
            "variety": str(r.get("variety") or "").strip() or None, "grade": str(r.get("grade") or "").strip() or None,
            "arrival_date": arrival.isoformat(), "age_days": age,
            "min_price": lo, "max_price": hi, "modal_price": modal}


class DataGovMarketClient:
    provider_id = "datagov_agmarknet"

    def __init__(self, api_key: str, opener=None, clock=time.time, pause=0.6) -> None:
        if not api_key:
            raise MarketError("MARKET_KEY_MISSING")
        self._key = api_key
        self._open = opener or (lambda req: urllib.request.urlopen(req, timeout=TIMEOUT))
        self._clock = clock
        self._lock = threading.Lock()
        self._cache: tuple[float, dict] | None = None
        self._pause = pause  # spacing between requests (the public sample key is rate-limited)

    def _page(self, district: str, offset: int) -> dict:
        q = urllib.parse.urlencode({"api-key": self._key, "format": "json", "limit": PAGE, "offset": offset,
                                    "filters[state.keyword]": STATE, "filters[district]": district})
        req = urllib.request.Request(f"{URL}?{q}", headers={"User-Agent": UA, "Accept": "application/json"})
        body = None
        for attempt in range(2):
            try:
                with self._open(req) as resp:
                    body = json.loads(resp.read(512 * 1024).decode("utf-8"))
                break
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt == 0:
                    time.sleep(max(2.0, self._pause * 4))   # rate-limited: wait once, then retry
                    continue
                raise MarketError("MARKET_UNAVAILABLE") from None
            except (urllib.error.URLError, TimeoutError, OSError, ValueError):
                raise MarketError("MARKET_UNAVAILABLE") from None
        if not isinstance(body, dict) or body.get("status") != "ok":
            raise MarketError("MARKET_UNAVAILABLE")
        return body

    def _fetch(self) -> dict:
        today = datetime.now(IST).date()
        rows, updated, missing = [], None, []
        for district in DISTRICTS:
            offset = 0
            for _ in range(MAX_PAGES):
                if self._pause:
                    time.sleep(self._pause)
                try:
                    body = self._page(district, offset)
                except MarketError:
                    missing.append(district)   # keep what was received; say coverage is partial
                    break
                updated = updated or body.get("updated_date")
                recs = body.get("records") or []
                rows += [c for c in (clean_record(r, today) for r in recs) if c]
                offset += len(recs)
                total = int(body.get("total") or 0)
                if not recs or offset >= total:
                    break
        if missing and not rows:
            raise MarketError("MARKET_UNAVAILABLE")
        rows.sort(key=lambda r: (r["arrival_date"], r["modal_price"]), reverse=True)
        return {"rows": rows, "partial_districts": sorted(set(missing)), "source_updated": updated, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "today_ist": today.isoformat()}

    def latest(self) -> dict:
        """Cached latest rows for the fixed area query. Raises MarketError on failure (no stale substitute
        beyond the cache window, never sample data)."""
        with self._lock:
            now = self._clock()
            if self._cache and now - self._cache[0] < CACHE_SECONDS:
                return self._cache[1]
            data = self._fetch()
            self._cache = (now, data)
            return data


def from_env(env=os.environ) -> DataGovMarketClient | None:
    key = (env.get("DATAGOV_API_KEY") or "").strip()
    return DataGovMarketClient(key) if key else None


# --- matching what the farmer asked (local only) -----------------------------------------------
COMMODITY_WORDS = {
    "Paddy": ["paddy", "dhan", "dhaan", "धान", "rice", "chawal", "चावल", "basmati", "बासमती"],
    "Wheat": ["wheat", "gehun", "gehu", "गेहूँ", "गेहूं"],
    "Mustard": ["mustard", "sarson", "सरसों"],
    "Potato": ["potato", "aloo", "alu", "आलू"],
    "Onion": ["onion", "pyaz", "pyaj", "प्याज"],
    "Tomato": ["tomato", "tamatar", "टमाटर"],
    "Maize": ["maize", "makka", "मक्का", "corn"],
    "Cauliflower": ["cauliflower", "gobhi", "gobi", "गोभी"],
    "Cabbage": ["cabbage", "patta gobhi", "पत्ता गोभी", "bandh gobhi"],
    "Garlic": ["garlic", "lahsun", "लहसुन"],
    "Banana": ["banana", "kela", "केला"],
    "Apple": ["apple", "seb", "सेब"],
}


def _has(text: str, words) -> bool:
    import re
    low = text.lower()
    return any((re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low) if re.search(r"[a-z]", w) else w in text)
               for w in words)


def asked_commodities(text: str) -> list[str]:
    return [k for k, words in COMMODITY_WORDS.items() if _has(text, words)]


def asked_markets(text: str, rows: list[dict]) -> list[str]:
    low = text.lower()
    names = {r["market"] for r in rows}
    return sorted(m for m in names if m.lower().replace(" apmc", "").strip() and m.lower().replace(" apmc", "").strip() in low)


def select(rows: list[dict], commodities: list[str], markets: list[str], limit: int = 4) -> list[dict]:
    out = [r for r in rows if (not commodities or any(r["commodity"].lower().startswith(c.lower()) for c in commodities))
           and (not markets or r["market"] in markets)]
    # newest first, one row per market+commodity+variety
    seen, uniq = set(), []
    for r in out:
        k = (r["market"], r["commodity"], r["variety"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    return uniq[:limit]
