"""
Auto-fetches FOMC decision data from official sources after each meeting.

Sources (in priority order):
  1. federalreserve.gov press release  → decision, rate, statement text, stance
  2. FRED public data (DFEDTARU.txt)   → rate change fallback
  3. GLD via yfinance                  → gold price reaction (always calculated)

Call auto_update_pending(FOMC_MEETINGS) to update any PENDING meetings
whose announcement date has already passed.
"""

import re
import threading
from datetime import datetime, date, timedelta

import requests
from bs4 import BeautifulSoup
import yfinance as yf

# ── Config ────────────────────────────────────────────────────────────────────
HEADERS    = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
FED_URL    = "https://www.federalreserve.gov/newsevents/pressreleases/monetary{date}a.htm"
FRED_URL   = "https://fred.stlouisfed.org/data/DFEDTARU.txt"   # upper bound target rate, no key needed

# Keywords for classifying stance on HOLD meetings
_HAWKISH_KW = [
    "not yet confident", "greater confidence", "remain restrictive",
    "above 2 percent", "labor market remains strong", "not appropriate to reduce",
    "uncertainty has increased", "further progress needed", "higher for longer",
    "elevated", "persistent"
]
_DOVISH_KW = [
    "lower the target", "made substantial progress", "confident that inflation",
    "moving sustainably toward", "labor market has cooled", "below 2 percent",
    "softening", "appropriate to ease", "easing is now appropriate",
    "labor market normalization"
]

# ── FRED rate cache ───────────────────────────────────────────────────────────
_rate_cache: dict[str, float] = {}
_rate_lock  = threading.Lock()


def _load_fred_rates() -> None:
    """Download DFEDTARU from FRED's public text file (no API key needed)."""
    global _rate_cache
    try:
        r = requests.get(FRED_URL, headers=HEADERS, timeout=12)
        if r.status_code != 200:
            print(f"[auto_fetch] FRED returned {r.status_code}")
            return
        cache: dict[str, float] = {}
        for line in r.text.splitlines():
            line = line.strip()
            if not line or line.startswith("DATE") or line.startswith("observation"):
                continue
            parts = line.split()
            if len(parts) >= 2 and parts[1] not in (".", ""):
                try:
                    cache[parts[0]] = float(parts[1])
                except ValueError:
                    pass
        with _rate_lock:
            _rate_cache = cache
        print(f"[auto_fetch] Loaded {len(cache)} FRED rate entries.")
    except Exception as e:
        print(f"[auto_fetch] FRED load failed: {e}")


def _rate_on(target: date) -> float | None:
    """Most recent fed funds upper bound on or before target date."""
    with _rate_lock:
        cache = dict(_rate_cache)
    if not cache:
        return None
    target_str = target.strftime("%Y-%m-%d")
    for d in sorted(cache.keys(), reverse=True):
        if d <= target_str:
            return cache[d]
    return None


# ── Fed press release scraper ─────────────────────────────────────────────────

def _fetch_press_release(announcement_date: str) -> str | None:
    """Return full text of the FOMC press release, or None if unavailable."""
    dt  = datetime.strptime(announcement_date, "%Y-%m-%d")
    url = FED_URL.format(date=dt.strftime("%Y%m%d"))
    try:
        r = requests.get(url, headers=HEADERS, timeout=12)
        if r.status_code != 200:
            print(f"[auto_fetch] Press release not found: {url} ({r.status_code})")
            return None
        soup = BeautifulSoup(r.text, "lxml")
        # Fed uses a few different article containers over the years
        article = (
            soup.find("div", id="article") or
            soup.find("div", class_="col-xs-12 col-sm-8 col-md-8") or
            soup.find("article") or
            soup.find("body")
        )
        return article.get_text(separator=" ", strip=True) if article else None
    except Exception as e:
        print(f"[auto_fetch] Press release fetch error: {e}")
        return None


def _rate_str_to_float(s: str) -> float:
    """
    Convert a Fed rate string to float.
    Handles: "4", "4.75", "4-3/4" (=4.75), "3/4" (=0.75), "4-1/4" (=4.25)
    """
    s = s.strip()
    if "-" in s and "/" in s:
        whole, frac = s.split("-", 1)
        num, den = frac.split("/")
        return int(whole) + int(num) / int(den)
    if "/" in s:
        num, den = s.split("/")
        return int(num) / int(den)
    return float(s)


def _parse_rate(text: str) -> float | None:
    """
    Extract the upper bound of the new fed funds target from statement text.
    Handles decimal ("4.75 to 5 percent") and fraction ("4-3/4 to 5 percent") formats.
    Anchors the search near "federal funds rate" to avoid false matches.
    """
    # Narrow the search to sentences about the federal funds target range
    lower = text.lower()
    # Find the sentence(s) that set the target range
    contexts = re.findall(
        r'(?:target range|federal funds rate).{0,200}?(\d[\d\-\/\.]*)\s+to\s+(\d[\d\-\/\.]*)\s+percent',
        lower
    )
    for _, upper_raw in contexts:
        try:
            val = _rate_str_to_float(upper_raw)
            if 0 < val < 25:        # sanity-check: realistic fed funds range
                return round(val, 2)
        except (ValueError, ZeroDivisionError):
            continue
    return None


def _parse_statement(text: str, rate_before: float | None) -> dict:
    """
    Parse a Fed press release into structured fields.
    Returns: decision, rate_after, rate_change, stance, gold_impact, summary, key_quote
    """
    lower = text.lower()

    # ── Decision ──────────────────────────────────────────────────────────────
    if any(p in lower for p in ["lower the target range", "reduce the target range", "cut the target"]):
        decision = "CUT"
    elif any(p in lower for p in ["raise the target range", "increase the target range"]):
        decision = "HIKE"
    else:
        decision = "HOLD"

    # ── New rate ──────────────────────────────────────────────────────────────
    rate_after  = _parse_rate(text)
    rate_change = None
    if rate_after is not None and rate_before is not None:
        rate_change = round(rate_after - rate_before, 2)

    # ── Stance ────────────────────────────────────────────────────────────────
    if decision == "CUT":
        stance = "dovish"
    elif decision == "HIKE":
        stance = "hawkish"
    else:
        h = sum(1 for kw in _HAWKISH_KW if kw in lower)
        d = sum(1 for kw in _DOVISH_KW  if kw in lower)
        stance = "hawkish" if h > d else ("neutral" if d >= h else "neutral")

    gold_impact = {"dovish": "bullish", "neutral": "neutral", "hawkish": "bearish"}[stance]

    # ── Key quote (first sentence about the rate decision) ────────────────────
    sentences  = re.split(r"(?<=[.!?])\s+", text)
    key_quote  = ""
    for s in sentences:
        s = s.strip()
        if any(kw in s.lower() for kw in ["target range", "federal funds", "lower", "raise", "maintain"]):
            if 20 < len(s) < 300:
                key_quote = s
                break

    # ── Summary (first two meaningful sentences) ──────────────────────────────
    meaningful = [s.strip() for s in sentences if len(s.strip()) > 50]
    summary    = " ".join(meaningful[:2])
    if len(summary) > 380:
        summary = summary[:377] + "..."

    return {
        "decision":    decision,
        "rate_after":  rate_after,
        "rate_change": rate_change,
        "stance":      stance,
        "gold_impact": gold_impact,
        "summary":     summary or "See Fed press release for full statement.",
        "key_quote":   key_quote or "Statement available at federalreserve.gov.",
    }


# ── Gold reaction ─────────────────────────────────────────────────────────────

def _gld_ratio() -> float:
    launch = date(2004, 11, 18)
    years  = (date.today() - launch).days / 365.25
    return 0.1 * (1 - 0.004) ** years


def _gold_reaction(announcement_date: str) -> dict | None:
    """
    Gold spot price info on announcement day vs prior trading close.
    Returns {"reaction_pct", "price_before", "price_on_day"} or None.
    """
    try:
        ann  = datetime.strptime(announcement_date, "%Y-%m-%d").date()
        hist = yf.Ticker("GLD").history(
            start=(ann - timedelta(days=7)).strftime("%Y-%m-%d"),
            end=(ann + timedelta(days=2)).strftime("%Y-%m-%d"),
        )
        if hist.empty:
            return None
        ratio = _gld_ratio()
        dates = [d.date() for d in hist.index]
        if ann not in dates:
            return None
        idx = dates.index(ann)
        if idx == 0:
            return None
        p0 = float(hist["Close"].iloc[idx - 1]) / ratio
        p1 = float(hist["Close"].iloc[idx])     / ratio
        return {
            "reaction_pct": round(((p1 - p0) / p0) * 100, 1),
            "price_before": round(p0, 2),
            "price_on_day": round(p1, 2),
        }
    except Exception as e:
        print(f"[auto_fetch] Gold reaction failed for {announcement_date}: {e}")
        return None


# ── Main updater ──────────────────────────────────────────────────────────────

def auto_update_pending(meetings: list) -> int:
    """
    Scans FOMC_MEETINGS for PENDING entries whose date has passed,
    fetches real data, and updates the dict in-place.
    Returns the number of meetings successfully updated.
    """
    today = date.today()
    _load_fred_rates()
    updated = 0

    for i, m in enumerate(meetings):
        if m["decision"] != "PENDING":
            continue
        ann_date = datetime.strptime(m["announcement_date"], "%Y-%m-%d").date()
        if ann_date > today:
            continue

        yr_label = f"{m.get('year', '')} " if m.get("year") else ""
        print(f"[auto_fetch] Fetching {yr_label}{m['meeting_dates']}...")

        # Rate before this meeting — use FRED as ground truth, fall back to stored value
        rate_before = _rate_on(ann_date - timedelta(days=1)) or m.get("rate_before")

        # FRED rate is ground truth for the actual number; press release for tone
        fred_rate_after = _rate_on(ann_date)

        # ── Try Fed press release first ───────────────────────────────────────
        text = _fetch_press_release(m["announcement_date"])
        if text:
            parsed = _parse_statement(text, rate_before)
            # Override text-parsed rate with FRED when available (more reliable)
            if fred_rate_after is not None:
                parsed["rate_after"]  = fred_rate_after
                parsed["rate_change"] = round(fred_rate_after - rate_before, 2) if rate_before else parsed["rate_change"]
        else:
            # ── Fallback: derive from FRED rate change alone ──────────────────
            rate_after = _rate_on(ann_date)
            if rate_after is None:
                print(f"[auto_fetch]   No data yet for {m['announcement_date']}, skipping.")
                continue
            rate_change = round(rate_after - rate_before, 2) if rate_before is not None else None
            if not rate_change:
                decision, stance, gold_impact = "HOLD", "neutral", "neutral"
            elif rate_change < 0:
                decision, stance, gold_impact = "CUT", "dovish", "bullish"
            else:
                decision, stance, gold_impact = "HIKE", "hawkish", "bearish"
            parsed = {
                "decision": decision, "rate_after": rate_after, "rate_change": rate_change,
                "stance": stance, "gold_impact": gold_impact,
                "summary": f"Fed {decision.lower()}s rates to {rate_after}%. (Full statement at federalreserve.gov)",
                "key_quote": "Full statement available at federalreserve.gov.",
            }

        # ── Gold reaction ─────────────────────────────────────────────────────
        rxn_data     = _gold_reaction(m["announcement_date"])
        reaction     = rxn_data["reaction_pct"] if rxn_data else None
        price_before = rxn_data["price_before"]  if rxn_data else None
        price_on_day = rxn_data["price_on_day"]  if rxn_data else None

        # ── Update meeting in-place ───────────────────────────────────────────
        m.update({
            **parsed,
            "gold_reaction_pct": reaction,
            "gold_price_before": price_before,
            "gold_price_on_day": price_on_day,
            "status": "completed",
        })

        # Cascade rate_after → next meeting's rate_before
        if parsed.get("rate_after") is not None and i + 1 < len(meetings):
            nxt = meetings[i + 1]
            if nxt["decision"] == "PENDING":
                nxt["rate_before"] = parsed["rate_after"]

        rate_str = f"{parsed.get('rate_after')}%" if parsed.get("rate_after") else "?"
        rxn_str  = f"{reaction:+.1f}%" if reaction is not None else "?"
        pre_str  = f"${price_before:,.2f}" if price_before is not None else "?"
        print(f"[auto_fetch]   ✓ {m['decision']} | rate→{rate_str} | stance={m['stance']} | gold_before={pre_str} | Δgold={rxn_str}")
        updated += 1

    return updated
