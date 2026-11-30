# /add-indicator

Add a new price indicator to the gold price card or stats bar.

## Usage
```
/add-indicator <indicator-name>
```
Examples: `/add-indicator RSI`, `/add-indicator 50-day MA`, `/add-indicator open interest`

## Instructions

The user wants to add `$ARGUMENTS` as a new indicator to the dashboard.

### Step 1 — Determine data source
- Check if TwelveData free tier supports this indicator at `https://api.twelvedata.com`
- Common indicators available free: RSI, EMA, SMA, MACD, Bollinger Bands (`/rsi`, `/ema`, `/sma`, etc.)
- If TwelveData supports it, add a new cached fetch function in `app.py` following the `_td_quote` / `_td_history` pattern
- If not available free, calculate it manually from the existing `_td_history(365)` data

### Step 2 — Backend (app.py)
Add or extend an API endpoint:
- If the indicator naturally belongs with price data, add it to `/api/gold-price`
- Otherwise create `/api/indicator/<name>` returning `{"value": ..., "signal": "bullish|neutral|bearish", "label": "..."}`
- Always cache; use `_TD_QUOTE_TTL = 300` (5 min) for fast-moving indicators, `_TD_HIST_TTL = 3600` (1 hr) for slower ones
- Track credit usage — free tier is 800/day total across all calls

### Step 3 — Frontend (templates/index.html)

**For a stat-bar item** (small number, label, sub-text):
```html
<div class="stat-item">
  <span class="stat-label">INDICATOR NAME</span>
  <span class="stat-value" id="stat-indicator-id">—</span>
  <span class="stat-sub">description</span>
</div>
```

**For a price-card meta pair** (compact, inside the existing price card):
```html
<div class="meta-pair"><dt>Label</dt><dd id="indicator-id">—</dd></div>
```

**For a new card** (larger display):
Follow the `.card` pattern in `@layer components`, use existing oklch color tokens,
add `@starting-style` entry animation, use `container-type: inline-size`.

### Step 4 — JS
Add an `async function loadIndicator()` and add it to `loadAll()`:
```js
async function loadIndicator() {
  const d = await fetch("/api/gold-price").then(r => r.json()); // or new endpoint
  $("indicator-id").textContent = /* format value */;
}
```

### Rules
- Never hardcode hex/rgb colors — use `var(--bull)`, `var(--bear)`, `var(--neutral-c)`, `var(--gold)`
- Signal coloring: bullish → `var(--bull)`, bearish → `var(--bear)`, neutral → `var(--neutral-c)`
- Keep the stat-bar at max 4 items — if adding a 5th, propose promoting an existing one to a card instead
