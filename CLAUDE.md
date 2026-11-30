# Gold Sentiment — FOMC Tracker

## Purpose
Real-time gold (XAU/USD) market sentiment dashboard driven by FOMC meeting decisions.
Each Fed decision (CUT / HOLD / HIKE) and its hawkish/dovish stance is mapped to a gold
market outlook (bullish / neutral / bearish) and displayed with live price data.

---

## Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11 · Flask 3 · flask-cors |
| Primary data | TwelveData REST API (XAU/USD spot, 24-hour OHLCV) |
| Rate fallback | FRED DFEDTARU.txt (fed funds rate, no API key) |
| Statement scraper | federalreserve.gov press releases (BeautifulSoup / lxml) |
| Gold history fallback | yfinance GLD ETF → converted to spot via oz-ratio formula |
| Frontend | Vanilla HTML/CSS/JS · Chart.js 4 · Google Fonts (Inter + JetBrains Mono) |

---

## File Map

```
app.py              Flask app — all routes, TwelveData client, GLD fallback, FOMC_MEETINGS list
auto_fetch.py       Auto-fetch engine — FRED rates, Fed press release scraper, gold reaction calculator
templates/
  index.html        Single-page frontend — all CSS (@layer) + JS + Chart.js
.env                TWELVEDATA_API_KEY=... (never commit — in .gitignore)
.env.example        Template for the above
.gitignore          Excludes .env, __pycache__, .venv
requirements.txt    flask, yfinance, requests, flask-cors, beautifulsoup4, lxml
.claude/
  commands/         Custom slash commands (skills)
memory/             Auto-memory files for Claude
```

---

## API Endpoints

| Route | Description |
|---|---|
| `GET /` | Renders `templates/index.html` |
| `GET /api/gold-price` | Current spot price, change, PDH/PDL, 52W range |
| `GET /api/gold-history` | 365-day daily OHLCV for chart |
| `GET /api/fomc?year=` | All FOMC meetings for a year with computed status |
| `GET /api/sentiment?year=` | Weighted sentiment score, cuts/hikes/holds YTD |
| `GET /api/refresh` | Trigger auto-fetch for any PENDING past meetings |

### Adding a new endpoint
1. Add the route function in `app.py` after the existing routes
2. Try TwelveData first if relevant, fall back to yfinance/FRED
3. Return `jsonify({...})` — always include an `"error"` key on failure
4. Call it from the frontend JS with `fetch("/api/your-endpoint")`

---

## TwelveData Client (app.py)

```python
TWELVEDATA_KEY = os.environ.get("TWELVEDATA_API_KEY", "")
# Free tier: 800 credits/day
# _td_quote()        → cached 5 min  (~288 calls/day max)
# _td_history(n)     → cached 1 hour per outputsize (~24 calls/day)
```

- If `TWELVEDATA_KEY` is empty, all endpoints silently fall back to GLD ETF
- Cache is per `outputsize` — do NOT share the outputsize=2 and outputsize=365 caches
- TwelveData returns data **newest-first**; reverse for charts

---

## FOMC Meeting Data (app.py)

Each meeting dict has these exact keys:
```python
{
    "id": int,
    "year": int,
    "meeting_dates": "January 27–28",          # display string
    "announcement_date": "2026-01-28",          # YYYY-MM-DD
    "decision": "HOLD" | "CUT" | "HIKE" | "PENDING",
    "stance": "hawkish" | "neutral" | "dovish" | "unknown",
    "rate_before": float,
    "rate_after": float | None,
    "rate_change": float | None,                # negative = cut
    "summary": str,
    "key_quote": str,
    "gold_impact": "bullish" | "neutral" | "bearish" | "pending",
    "gold_reaction_pct": float | None,          # % gold moved on the day
    "gold_price_before": float | None,          # spot price day before
    "gold_price_on_day": float | None,          # spot price on announcement day
    "status": "completed" | "upcoming" | "today",
}
```

Auto-fetch (`auto_fetch.py`) populates all `None` fields for PENDING meetings
whose `announcement_date` has passed. It runs in a background thread on startup
and can be triggered manually via `GET /api/refresh`.

---

## Frontend CSS Architecture

```css
@layer reset, tokens, layout, components, utilities;
```

### Color tokens (oklch — wide gamut)
```css
--gold:      oklch(84% .19 88)      /* brand gold */
--bull:      oklch(72% .19 150)     /* bullish green */
--bear:      oklch(60% .24 25)      /* bearish red */
--neutral-c: oklch(72% .10 220)     /* neutral blue-grey */
--bg:        oklch(10% .015 265)    /* page background */
--surface-1: oklch(14% .018 265)    /* card background */
--text-1:    oklch(96% .005 265)    /* primary text */
--text-3:    oklch(52% .012 265)    /* muted text */
```

### Key CSS patterns used throughout
- `@starting-style` for card/dialog entry animations
- `container-type: inline-size` on stat items and timeline items
- `content-visibility: auto` on below-fold sections
- `clamp()` for all font sizes and spacing
- `@property --gauge-angle` typed custom property for animated gauge needle
- `<dialog>` with `showModal()` and `allow-discrete` transitions
- Logical properties everywhere (`inline-size`, `block-size`, `inset-block-start`, etc.)

### Adding a new card
1. Add a semantic `<article class="card your-card">` in the HTML
2. Style it inside `@layer components { .your-card { ... } }` using CSS nesting
3. Use existing color tokens — never hardcode hex or rgb values
4. Add `@starting-style { opacity: 0; transform: translateY(12px); }` for entry animation
5. Fetch data in a new `async function loadYourCard()` and call it from `loadAll()`

---

## Auto-fetch Flow (auto_fetch.py)

```
startup → _load_fred_rates() → builds _rate_cache dict from FRED txt file
        → for each PENDING meeting past its date:
            1. _fetch_press_release()  → scrapes federalreserve.gov
            2. _parse_statement()      → extracts decision/stance/quote/summary
            3. FRED rate overrides text-parsed rate (more reliable)
            4. _gold_reaction()        → returns {reaction_pct, price_before, price_on_day}
            5. m.update({...})         → updates meeting dict in-place
            6. cascades rate_after → next meeting's rate_before
```

---

## Running Locally

```bash
# Install dependencies
pip install -r requirements.txt

# Set API key (required for true 24h spot data)
export TWELVEDATA_API_KEY=your_key_here
# or: export $(cat .env)

# Start server (auto-reloads on file save)
python app.py

# Open browser
open http://localhost:5000
```

Free TwelveData key: https://twelvedata.com/register (800 credits/day)
