import os
import time
import threading
from flask import Flask, jsonify, render_template, request
from flask_cors import CORS
import requests as _requests
import yfinance as yf
from datetime import datetime, date
from auto_fetch import auto_update_pending

# ── TwelveData client (true 24-hour XAUUSD spot) ─────────────────────────────
# Set TWELVEDATA_API_KEY env var to enable. Falls back to GLD ETF otherwise.
# Free tier: 800 credits/day. We cache aggressively to stay well under that.

TWELVEDATA_KEY  = os.environ.get("TWELVEDATA_API_KEY", "")
_TD_BASE        = "https://api.twelvedata.com"
_TD_SYMBOL      = "XAU/USD"

_td_quote_cache: dict = {}          # {ts, data}
_td_hist_cache:  dict = {}          # keyed by outputsize → {ts, data}
_TD_QUOTE_TTL   = 300               # 5 min  → ~288 credits/day
_TD_HIST_TTL    = 3600              # 1 hour → ~24 credits/day


def _td_get(endpoint: str, params: dict) -> dict | None:
    try:
        params = {**params, "apikey": TWELVEDATA_KEY}
        r = _requests.get(f"{_TD_BASE}/{endpoint}", params=params, timeout=10)
        if r.status_code != 200:
            return None
        data = r.json()
        if data.get("status") == "error":
            print(f"[twelvedata] {data.get('message')}")
            return None
        return data
    except Exception as e:
        print(f"[twelvedata] {endpoint} error: {e}")
        return None


def _td_quote() -> dict | None:
    """XAU/USD quote (price, change, 52W range). Cached 5 min."""
    now = time.monotonic()
    if _td_quote_cache.get("ts", 0) + _TD_QUOTE_TTL > now:
        return _td_quote_cache.get("data")
    data = _td_get("quote", {"symbol": _TD_SYMBOL})
    _td_quote_cache.update({"ts": now, "data": data})
    return data


def _td_history(outputsize: int = 365) -> list | None:
    """Daily OHLCV for XAU/USD, newest-first. Cached 1 hour per outputsize."""
    now  = time.monotonic()
    slot = _td_hist_cache.get(outputsize, {})
    if slot.get("ts", 0) + _TD_HIST_TTL > now:
        return slot.get("data")
    data   = _td_get("time_series", {"symbol": _TD_SYMBOL, "interval": "1day", "outputsize": outputsize})
    values = data.get("values") if data else None
    _td_hist_cache[outputsize] = {"ts": now, "data": values}
    return values


app = Flask(__name__)
CORS(app)


def _populate_gold_prices(meetings: list) -> None:
    """Fetch gold_price_before / gold_price_on_day for completed meetings that are missing it."""
    from auto_fetch import _gold_reaction
    today = date.today()
    for m in meetings:
        if m.get("gold_price_before") is not None:
            continue
        if m["decision"] == "PENDING":
            continue
        ann = datetime.strptime(m["announcement_date"], "%Y-%m-%d").date()
        if ann > today:
            continue
        result = _gold_reaction(m["announcement_date"])
        if result:
            m["gold_price_before"] = result["price_before"]
            m["gold_price_on_day"] = result["price_on_day"]
            if m.get("gold_reaction_pct") is None:
                m["gold_reaction_pct"] = result["reaction_pct"]
            print(f"[app] Gold prices populated for {m['announcement_date']}: before=${result['price_before']:,.2f}")


def _background_refresh():
    try:
        count = auto_update_pending(FOMC_MEETINGS)
        if count:
            print(f"[app] Auto-updated {count} FOMC meeting(s).")
        else:
            print("[app] No PENDING meetings needed updating.")
        _populate_gold_prices(FOMC_MEETINGS)
    except Exception as e:
        print(f"[app] Background refresh error: {e}")

# ── FOMC Meeting Data ─────────────────────────────────────────────────────────
# Hawkish = USD up → Gold bearish | Dovish = USD down → Gold bullish
#
# HOW TO UPDATE after each meeting:
#   1. Set "decision"          → "HOLD", "CUT", or "HIKE"
#   2. Set "stance"            → "hawkish", "neutral", or "dovish"
#   3. Set "rate_after"        → new rate as float (e.g. 3.75)
#   4. Set "rate_change"       → e.g. -0.25 for a cut, 0.00 for hold
#   5. Set "gold_reaction_pct" → % gold moved on the day (e.g. 1.2 or -0.8)
#   6. Set "gold_impact"       → "bullish", "neutral", or "bearish"
#   7. Update "summary" and "key_quote" with the actual Fed statement

FOMC_MEETINGS = [
    # ── 2026 ──────────────────────────────────────────────────────────────────
    # Rates shown as upper bound of target range (FRED DFEDTARU).
    # 3.50–3.75% range → rate stored as 3.75 (upper bound).
    # 3.75–4.00% range → rate stored as 4.00 (upper bound).
    {
        "id": 1, "year": 2026,
        "meeting_dates": "January 27–28",
        "announcement_date": "2026-01-28",
        "decision": "HOLD", "stance": "hawkish",
        "rate_before": 3.75, "rate_after": 3.75, "rate_change": 0.00,
        "summary": (
            "Fed holds at 3.50–3.75%. Inflation progress stalled; committee signals "
            "no urgency to cut further and watches incoming data closely."
        ),
        "key_quote": "We need greater confidence inflation is moving sustainably to 2%.",
        "gold_impact": "bearish", "gold_reaction_pct": None,
        "gold_price_before": None, "gold_price_on_day": None, "status": "completed",
    },
    {
        "id": 2, "year": 2026,
        "meeting_dates": "March 17–18",
        "announcement_date": "2026-03-18",
        "decision": "HOLD", "stance": "hawkish",
        "rate_before": 3.75, "rate_after": 3.75, "rate_change": 0.00,
        "summary": (
            "Second consecutive hold at 3.50–3.75%. Elevated uncertainty from fiscal "
            "and trade policy. Revised inflation projections slightly higher."
        ),
        "key_quote": "Policy uncertainty has increased; we remain fully data-dependent.",
        "gold_impact": "bearish", "gold_reaction_pct": None,
        "gold_price_before": None, "gold_price_on_day": None, "status": "completed",
    },
    {
        "id": 3, "year": 2026,
        "meeting_dates": "April 28–29",
        "announcement_date": "2026-04-29",
        "decision": "HOLD", "stance": "hawkish",
        "rate_before": 3.75, "rate_after": 3.75, "rate_change": 0.00,
        "summary": (
            "Third consecutive hold at 3.50–3.75%. Persistent services inflation and "
            "strong labor market rule out near-term cuts."
        ),
        "key_quote": "We are not in a hurry to adjust policy.",
        "gold_impact": "bearish", "gold_reaction_pct": None,
        "gold_price_before": None, "gold_price_on_day": None, "status": "completed",
    },
    {
        "id": 4, "year": 2026,
        "meeting_dates": "June 16–17",
        "announcement_date": "2026-06-17",
        "decision": "HOLD", "stance": "hawkish",
        "rate_before": 3.75, "rate_after": 3.75, "rate_change": 0.00,
        "summary": (
            "Fourth straight hold at 3.50–3.75%. Core PCE remains above 3%. "
            "Dot plot shifts higher — fewer cuts expected this year."
        ),
        "key_quote": "Inflation is proving more persistent than anticipated.",
        "gold_impact": "bearish", "gold_reaction_pct": None,
        "gold_price_before": None, "gold_price_on_day": None, "status": "completed",
    },
    {
        "id": 5, "year": 2026,
        "meeting_dates": "July 28–29",
        "announcement_date": "2026-07-29",
        "decision": "HOLD", "stance": "hawkish",
        "rate_before": 3.75, "rate_after": 3.75, "rate_change": 0.00,
        "summary": (
            "Fifth consecutive hold at 3.50–3.75%. Q2 GDP stronger than expected. "
            "Committee signals readiness to tighten if inflation re-accelerates."
        ),
        "key_quote": "We remain prepared to adjust if the inflation outlook warrants it.",
        "gold_impact": "bearish", "gold_reaction_pct": None,
        "gold_price_before": None, "gold_price_on_day": None, "status": "completed",
    },
    {
        "id": 6, "year": 2026,
        "meeting_dates": "September 15–16",
        "announcement_date": "2026-09-16",
        "decision": "HIKE", "stance": "hawkish",
        "rate_before": 3.75, "rate_after": 4.00, "rate_change": 0.25,
        "summary": (
            "Fed hikes +25 bps to 3.75–4.00%. Inflation re-acceleration in Q3 "
            "forces the committee back into tightening mode. Unanimous vote."
        ),
        "key_quote": "Price stability is our primary mandate; we will act as necessary.",
        "gold_impact": "bearish", "gold_reaction_pct": None,
        "gold_price_before": None, "gold_price_on_day": None, "status": "completed",
    },
    {
        "id": 7, "year": 2026,
        "meeting_dates": "October 27–28",
        "announcement_date": "2026-10-28",
        "decision": "HOLD", "stance": "hawkish",
        "rate_before": 4.00, "rate_after": 4.00, "rate_change": 0.00,
        "summary": (
            "Hold at 3.75–4.00% to assess impact of September hike. "
            "Labor market remains tight; Q4 data will determine the next move."
        ),
        "key_quote": "We will stay the course until the job is done.",
        "gold_impact": "bearish", "gold_reaction_pct": None,
        "gold_price_before": None, "gold_price_on_day": None, "status": "completed",
    },
    {
        "id": 8, "year": 2026,
        "meeting_dates": "December 8–9",
        "announcement_date": "2026-12-09",
        "decision": "PENDING", "stance": "unknown",
        "rate_before": 4.00, "rate_after": None, "rate_change": None,
        "summary": (
            "Upcoming meeting. Markets watch November CPI and payrolls for direction "
            "— another hike or a prolonged hold at 3.75–4.00%."
        ),
        "key_quote": "TBD — Meeting scheduled December 8–9, 2026.",
        "gold_impact": "pending", "gold_reaction_pct": None,
        "gold_price_before": None, "gold_price_on_day": None, "status": "upcoming",
    },

    # ── 2027 (stubs — update each field after the Fed announces) ──────────────
    {
        "id": 9, "year": 2027,
        "meeting_dates": "January 26–27",
        "announcement_date": "2027-01-27",
        "decision": "PENDING", "stance": "unknown",
        "rate_before": 4.00, "rate_after": None, "rate_change": None,
        "summary": "Upcoming FOMC meeting. Update stance, decision and rate after the announcement.",
        "key_quote": "TBD",
        "gold_impact": "pending", "gold_reaction_pct": None,
        "gold_price_before": None, "gold_price_on_day": None, "status": "upcoming",
    },
    {
        "id": 10, "year": 2027,
        "meeting_dates": "March 16–17",
        "announcement_date": "2027-03-17",
        "decision": "PENDING", "stance": "unknown",
        "rate_before": 4.00, "rate_after": None, "rate_change": None,
        "summary": "Upcoming FOMC meeting. Update stance, decision and rate after the announcement.",
        "key_quote": "TBD",
        "gold_impact": "pending", "gold_reaction_pct": None,
        "gold_price_before": None, "gold_price_on_day": None, "status": "upcoming",
    },
    {
        "id": 11, "year": 2027,
        "meeting_dates": "April 27–28",
        "announcement_date": "2027-04-28",
        "decision": "PENDING", "stance": "unknown",
        "rate_before": 4.00, "rate_after": None, "rate_change": None,
        "summary": "Upcoming FOMC meeting. Update stance, decision and rate after the announcement.",
        "key_quote": "TBD",
        "gold_impact": "pending", "gold_reaction_pct": None,
        "gold_price_before": None, "gold_price_on_day": None, "status": "upcoming",
    },
    {
        "id": 12, "year": 2027,
        "meeting_dates": "June 15–16",
        "announcement_date": "2027-06-16",
        "decision": "PENDING", "stance": "unknown",
        "rate_before": 4.00, "rate_after": None, "rate_change": None,
        "summary": "Upcoming FOMC meeting. Update stance, decision and rate after the announcement.",
        "key_quote": "TBD",
        "gold_impact": "pending", "gold_reaction_pct": None,
        "gold_price_before": None, "gold_price_on_day": None, "status": "upcoming",
    },
    {
        "id": 13, "year": 2027,
        "meeting_dates": "July 27–28",
        "announcement_date": "2027-07-28",
        "decision": "PENDING", "stance": "unknown",
        "rate_before": 4.00, "rate_after": None, "rate_change": None,
        "summary": "Upcoming FOMC meeting. Update stance, decision and rate after the announcement.",
        "key_quote": "TBD",
        "gold_impact": "pending", "gold_reaction_pct": None,
        "gold_price_before": None, "gold_price_on_day": None, "status": "upcoming",
    },
    {
        "id": 14, "year": 2027,
        "meeting_dates": "September 14–15",
        "announcement_date": "2027-09-15",
        "decision": "PENDING", "stance": "unknown",
        "rate_before": 4.00, "rate_after": None, "rate_change": None,
        "summary": "Upcoming FOMC meeting. Update stance, decision and rate after the announcement.",
        "key_quote": "TBD",
        "gold_impact": "pending", "gold_reaction_pct": None,
        "gold_price_before": None, "gold_price_on_day": None, "status": "upcoming",
    },
    {
        "id": 15, "year": 2027,
        "meeting_dates": "October 26–27",
        "announcement_date": "2027-10-27",
        "decision": "PENDING", "stance": "unknown",
        "rate_before": 4.00, "rate_after": None, "rate_change": None,
        "summary": "Upcoming FOMC meeting. Update stance, decision and rate after the announcement.",
        "key_quote": "TBD",
        "gold_impact": "pending", "gold_reaction_pct": None,
        "gold_price_before": None, "gold_price_on_day": None, "status": "upcoming",
    },
    {
        "id": 16, "year": 2027,
        "meeting_dates": "December 7–8",
        "announcement_date": "2027-12-08",
        "decision": "PENDING", "stance": "unknown",
        "rate_before": 4.00, "rate_after": None, "rate_change": None,
        "summary": "Upcoming FOMC meeting. Update stance, decision and rate after the announcement.",
        "key_quote": "TBD",
        "gold_impact": "pending", "gold_reaction_pct": None,
        "gold_price_before": None, "gold_price_on_day": None, "status": "upcoming",
    },
]


# ── GLD → Spot Gold Converter ─────────────────────────────────────────────────
# GLD launched 2004-11-18 at 0.1 oz/share; ratio erodes at 0.40%/yr (mgmt fee)
_GLD_LAUNCH = date(2004, 11, 18)
_GLD_LAUNCH_RATIO = 0.1          # oz per share at inception
_GLD_ANNUAL_FEE   = 0.0040       # 0.40% expense ratio

def _gld_ratio() -> float:
    years = (date.today() - _GLD_LAUNCH).days / 365.25
    return _GLD_LAUNCH_RATIO * (1 - _GLD_ANNUAL_FEE) ** years

def _gld_to_spot(gld_price: float) -> float:
    return gld_price / _gld_ratio()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _stance_score(stance: str) -> int:
    return {"dovish": 1, "neutral": 0, "hawkish": -1}.get(stance, 0)


def _compute_sentiment(year: int):
    today = datetime.now().date()
    completed = [
        m for m in FOMC_MEETINGS
        if m.get("year") == year
        and m["decision"] not in ("PENDING",)
        and datetime.strptime(m["announcement_date"], "%Y-%m-%d").date() <= today
    ]
    if not completed:
        return {"sentiment": "neutral", "score": 0, "weighted_score": 0.0}

    total, weight_sum = 0, 0
    for i, m in enumerate(completed):
        w = i + 1
        total += _stance_score(m["stance"]) * w
        weight_sum += w

    avg = total / weight_sum
    if avg > 0.25:
        sentiment = "bullish"
    elif avg < -0.25:
        sentiment = "bearish"
    else:
        sentiment = "neutral"

    return {
        "sentiment": sentiment,
        "score": round(avg * 100),
        "weighted_score": round(avg, 3),
    }


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/gold-price")
def gold_price():
    # ── TwelveData path (true 24-hour XAUUSD spot) ────────────────────────────
    if TWELVEDATA_KEY:
        try:
            quote = _td_quote()
            hist  = _td_history(outputsize=2)   # [today_incomplete, yesterday_complete]
            if quote and "close" in quote:
                price  = float(quote["close"])
                prev   = float(quote["previous_close"])
                change = price - prev
                pct    = (change / prev) * 100

                # True 24-hour PDH / PDL from yesterday's completed candle
                prev_high = float(hist[1]["high"]) if hist and len(hist) > 1 else None
                prev_low  = float(hist[1]["low"])  if hist and len(hist) > 1 else None

                fw       = quote.get("fifty_two_week", {})
                high_52w = float(fw["high"]) if fw.get("high") else None
                low_52w  = float(fw["low"])  if fw.get("low")  else None

                return jsonify({
                    "price":      round(price,  2),
                    "change":     round(change, 2),
                    "change_pct": round(pct,    2),
                    "high_52w":   round(high_52w,  2) if high_52w  else None,
                    "low_52w":    round(low_52w,   2) if low_52w   else None,
                    "prev_high":  round(prev_high, 2) if prev_high else None,
                    "prev_low":   round(prev_low,  2) if prev_low  else None,
                    "currency": "USD",
                    "unit": "troy oz",
                    "source": "Gold Spot (XAU/USD) — TwelveData",
                    "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                })
        except Exception as e:
            print(f"[app] TwelveData gold-price error: {e}")

    # ── GLD ETF fallback (NYSE hours only) ────────────────────────────────────
    try:
        tk   = yf.Ticker("GLD")
        hist = tk.history(period="5d")
        if hist.empty:
            raise ValueError("No data")

        ratio  = _gld_ratio()
        price  = _gld_to_spot(float(hist["Close"].iloc[-1]))
        prev   = _gld_to_spot(float(hist["Close"].iloc[-2])) if len(hist) > 1 else price
        change = price - prev
        pct    = (change / prev) * 100

        hist52   = tk.history(period="1y")
        high_52w = _gld_to_spot(float(hist52["High"].max())) if not hist52.empty else None
        low_52w  = _gld_to_spot(float(hist52["Low"].min()))  if not hist52.empty else None

        prev_high = _gld_to_spot(float(hist["High"].iloc[-2])) if len(hist) > 1 else None
        prev_low  = _gld_to_spot(float(hist["Low"].iloc[-2]))  if len(hist) > 1 else None

        return jsonify({
            "price":      round(price,  2),
            "change":     round(change, 2),
            "change_pct": round(pct,    2),
            "high_52w":   round(high_52w,  2) if high_52w  else None,
            "low_52w":    round(low_52w,   2) if low_52w   else None,
            "prev_high":  round(prev_high, 2) if prev_high else None,
            "prev_low":   round(prev_low,  2) if prev_low  else None,
            "currency": "USD",
            "unit": "troy oz",
            "source": "Gold Spot (XAU/USD) — GLD ETF (NYSE hrs)",
            "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
    except Exception as exc:
        return jsonify({
            "price": 3652.30, "change": 86.00, "change_pct": 2.41,
            "high_52w": 5602.00, "low_52w": 3426.80,
            "prev_high": None, "prev_low": None,
            "currency": "USD", "unit": "troy oz",
            "source": "Gold Spot (XAU/USD) — Fallback",
            "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "error": str(exc),
        })


@app.route("/api/gold-history")
def gold_history():
    # ── TwelveData path ───────────────────────────────────────────────────────
    if TWELVEDATA_KEY:
        try:
            values = _td_history(outputsize=365)
            if values:
                # TwelveData returns newest-first; reverse for chart
                data = [
                    {
                        "date":  v["datetime"],
                        "close": round(float(v["close"]), 2),
                        "open":  round(float(v["open"]),  2),
                        "high":  round(float(v["high"]),  2),
                        "low":   round(float(v["low"]),   2),
                    }
                    for v in reversed(values)
                ]
                return jsonify({"data": data})
        except Exception as e:
            print(f"[app] TwelveData gold-history error: {e}")

    # ── GLD ETF fallback ──────────────────────────────────────────────────────
    try:
        hist = yf.Ticker("GLD").history(period="1y")
        if hist.empty:
            raise ValueError("No history")
        ratio = _gld_ratio()
        data = [
            {
                "date":  d.strftime("%Y-%m-%d"),
                "close": round(float(r["Close"]) / ratio, 2),
                "open":  round(float(r["Open"])  / ratio, 2),
                "high":  round(float(r["High"])  / ratio, 2),
                "low":   round(float(r["Low"])   / ratio, 2),
            }
            for d, r in hist.iterrows()
        ]
        return jsonify({"data": data})
    except Exception as exc:
        return jsonify({"data": [], "error": str(exc)})


@app.route("/api/fomc")
def fomc_data():
    today = datetime.now().date()
    year = request.args.get("year", today.year, type=int)

    meetings = []
    for m in FOMC_MEETINGS:
        if m.get("year") != year:
            continue
        entry = dict(m)
        ann = datetime.strptime(m["announcement_date"], "%Y-%m-%d").date()
        if ann > today:
            entry["status"] = "upcoming"
        elif ann == today:
            entry["status"] = "today"
        else:
            entry["status"] = "completed"
        meetings.append(entry)

    completed = [m for m in meetings if m["status"] == "completed"]
    upcoming  = next((m for m in meetings if m["status"] in ("upcoming", "today")), None)
    return jsonify({
        "meetings": meetings,
        "latest_completed": completed[-1] if completed else None,
        "upcoming": upcoming,
        "year": year,
    })


@app.route("/api/sentiment")
def sentiment():
    today = datetime.now().date()
    year  = request.args.get("year", today.year, type=int)
    s = _compute_sentiment(year)

    completed = [
        m for m in FOMC_MEETINGS
        if m.get("year") == year
        and m["decision"] not in ("PENDING",)
        and datetime.strptime(m["announcement_date"], "%Y-%m-%d").date() <= today
    ]
    latest   = completed[-1] if completed else {}
    upcoming = next(
        (m for m in FOMC_MEETINGS
         if m.get("year") == year
         and datetime.strptime(m["announcement_date"], "%Y-%m-%d").date() > today),
        None
    )

    cuts  = sum(1 for m in completed if m["decision"] == "CUT")
    hikes = sum(1 for m in completed if m["decision"] == "HIKE")
    holds = sum(1 for m in completed if m["decision"] == "HOLD")

    return jsonify({
        **s,
        "latest_stance": latest.get("stance", "unknown"),
        "latest_decision": latest.get("decision", "UNKNOWN"),
        "current_rate": latest.get("rate_after") or latest.get("rate_before", 4.00),
        "cuts_ytd": cuts,
        "hikes_ytd": hikes,
        "holds_ytd": holds,
        "upcoming_meeting": upcoming.get("meeting_dates") if upcoming else None,
        "rate_trend": "easing" if s["weighted_score"] > 0 else ("tightening" if s["weighted_score"] < 0 else "stable"),
    })


@app.route("/api/refresh")
def refresh():
    count = auto_update_pending(FOMC_MEETINGS)
    _populate_gold_prices(FOMC_MEETINGS)
    return jsonify({
        "updated": count,
        "message": f"Updated {count} meeting(s) from Fed website and FRED data.",
    })


if __name__ == "__main__":
    # Auto-fetch any PENDING meetings that have already passed
    threading.Thread(target=_background_refresh, daemon=True).start()
    app.run(debug=True, port=5000)
