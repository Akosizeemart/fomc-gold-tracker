# FOMC Gold Tracker

Real-time gold (XAU/USD) market sentiment dashboard tracking Federal Reserve FOMC decisions and their hawkish/dovish impact on price. Auto-fetches Fed press releases, FRED rate data, and live spot prices after each meeting.

---

## Features

- **Live Gold Spot Price** — True 24-hour XAU/USD via TwelveData API (not futures, not ETF)
- **Previous Day High / Low** — Accurate 24h PDH/PDL matching TradingView & LuxAlgo
- **FOMC Sentiment Gauge** — Weighted YTD score across all Fed decisions (bullish / neutral / bearish)
- **Auto-fetch on Startup** — Scrapes federalreserve.gov and FRED automatically for any past PENDING meetings
- **Decision Timeline** — Every 2026–2027 FOMC meeting with stance, gold reaction %, and pre-announcement price
- **1-Year Gold Chart** — Daily OHLCV with FOMC vertical lines colored by stance (green = dovish, red = hawkish)
- **Meeting Detail Dialog** — Click any row for the full rate change, gold before/on-day, key Fed quote, and summary
- **Year Switcher** — Toggle between 2026 and 2027 data
- **GLD ETF Fallback** — Automatic fallback to Yahoo Finance GLD if TwelveData is unavailable

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11 · Flask 3 · flask-cors |
| Primary Data | [TwelveData](https://twelvedata.com) REST API (XAU/USD spot, free tier) |
| Rate Data | [FRED](https://fred.stlouisfed.org) DFEDTARU (no API key required) |
| Fed Statements | federalreserve.gov press release scraper |
| Fallback | yfinance GLD ETF → converted to spot via oz-ratio formula |
| Frontend | Vanilla HTML/CSS/JS · Chart.js 4 |
| CSS Architecture | `@layer` · `oklch()` · CSS nesting · container queries · `@starting-style` |

---

## Getting Started

### 1. Clone the repo

```bash
git clone git@github.com:Akosizeemart/fomc-gold-tracker.git
cd fomc-gold-tracker
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Set up your API key

Get a **free** TwelveData key at [twelvedata.com/register](https://twelvedata.com/register) (800 credits/day, no credit card).

```bash
cp .env.example .env
# Edit .env and paste your key:
# TWELVEDATA_API_KEY=your_key_here
```

### 4. Run the server

```bash
export $(cat .env) && python app.py
```

Open [http://localhost:5000](http://localhost:5000)

> **Without a TwelveData key** the app still works — it falls back to Yahoo Finance GLD ETF for price and history (NYSE hours only, so PDH/PDL will differ from TradingView).

---

## Project Structure

```
fomc-gold-tracker/
├── app.py                  # Flask app — routes, TwelveData client, FOMC data
├── auto_fetch.py           # Auto-fetch engine — FRED + Fed press release scraper
├── requirements.txt
├── .env.example            # API key template
├── .gitignore
├── CLAUDE.md               # Project context for Claude Code
├── templates/
│   └── index.html          # Single-page frontend (CSS @layer + Chart.js + JS)
└── .claude/
    └── commands/           # Claude Code slash commands (skills)
        ├── fomc-add-year.md
        ├── add-indicator.md
        ├── add-datasource.md
        └── new-asset.md
```

---

## API Endpoints

| Endpoint | Description |
|---|---|
| `GET /api/gold-price` | Current spot price, change, PDH/PDL, 52W range |
| `GET /api/gold-history` | 365-day daily OHLCV |
| `GET /api/fomc?year=` | All FOMC meetings for a year |
| `GET /api/sentiment?year=` | Weighted sentiment score, cuts/hikes/holds YTD |
| `GET /api/refresh` | Trigger auto-fetch for past PENDING meetings |

---

## How Auto-fetch Works

On startup (and on `/api/refresh`), the app scans for any PENDING meetings whose announcement date has already passed and:

1. Downloads the FRED `DFEDTARU` rate series (official fed funds rate, no key needed)
2. Scrapes the Fed press release from `federalreserve.gov`
3. Parses decision (CUT / HOLD / HIKE), stance (hawkish / neutral / dovish), key quote, and summary
4. Overrides text-parsed rate with FRED data (more reliable)
5. Fetches GLD history to calculate gold price before announcement and % reaction
6. Updates all meeting fields in-place and cascades `rate_after` to the next meeting's `rate_before`

---

## Claude Code Skills

This project includes custom slash commands for Claude Code:

| Command | What it does |
|---|---|
| `/fomc-add-year 2028` | Adds 8 FOMC meeting stubs for a new year |
| `/add-indicator RSI` | Adds a new price indicator to the dashboard |
| `/add-datasource Polygon.io silver` | Wires a new market data API |
| `/new-asset Silver XAG/USD` | Adds a new tracked asset alongside gold |

---

## Data Sources

- **[TwelveData](https://twelvedata.com)** — Live XAU/USD spot price and 24-hour OHLCV history
- **[FRED](https://fred.stlouisfed.org/series/DFEDTARU)** — Federal funds upper target rate (St. Louis Fed)
- **[federalreserve.gov](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm)** — FOMC press releases and statements
- **[Yahoo Finance](https://finance.yahoo.com)** (GLD ETF) — Fallback price source when TwelveData unavailable

---

## License

MIT
