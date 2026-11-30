# /new-asset

Add a new tracked asset (e.g. Silver, Oil, BTC) alongside gold on the dashboard.

## Usage
```
/new-asset <asset-name> <ticker-or-symbol>
```
Examples: `/new-asset Silver XAG/USD`, `/new-asset Bitcoin BTC/USD`, `/new-asset Oil USOIL`

## Instructions

The user wants to track `$ARGUMENTS` in addition to gold.

### Decision: separate page or same page?
Ask the user before coding:
- **Same page** (side-by-side with gold) — good if closely correlated to FOMC decisions
- **Separate tab/route** — better for assets with different drivers

### Backend (app.py)

Add a new price endpoint following the gold pattern:
```python
@app.route("/api/<asset>-price")
def asset_price():
    # Try TwelveData first with the new symbol
    if TWELVEDATA_KEY:
        try:
            data = _td_get("quote", {"symbol": "XAG/USD"})  # adjust symbol
            if data and "close" in data:
                return jsonify({
                    "price": float(data["close"]),
                    "change": ...,
                    "change_pct": ...,
                    "source": "Asset Name (XAG/USD) — TwelveData",
                    ...
                })
        except Exception as e:
            print(f"[app] Asset price error: {e}")
    # fallback if applicable (yfinance SLV ETF for silver, etc.)
```

Check TwelveData symbol support: common forex pairs (`XAG/USD`, `XPT/USD`),
crypto (`BTC/USD`), commodities (`USOIL`, `BRENTOIL`) all work on free tier.

### FOMC correlation note
If the asset correlates with FOMC decisions (silver, oil, crypto all do to varying degrees),
consider:
- Adding an `asset_gold_impact` classification to FOMC meeting dicts
- Reusing the existing stance → impact logic from `_compute_sentiment`

### Frontend (templates/index.html)

**Minimal addition** — add a new price card in the hero grid:
```html
<article class="card price-card" aria-labelledby="asset-price-heading">
  <p class="price-label" id="asset-price-heading">Silver Spot (XAG/USD)</p>
  <p class="price-value" id="asset-price-val">—</p>
  <p class="price-change" id="asset-price-change">—</p>
</article>
```

Adjust `hero-grid` column count accordingly — add a column to the grid template.

**Chart** — add a second dataset to the existing Chart.js instance:
```js
datasets: [
  { label: "Gold Spot", data: goldValues, borderColor: "oklch(84% .19 88)", ... },
  { label: "Silver Spot", data: silverValues, borderColor: "oklch(72% .10 220)", ... },
]
```

### Rules
- Keep the asset's color distinct from gold's `oklch(84% .19 88)`
- Use semantic tokens where possible — silver could use `var(--neutral-c)`
- Do not break the existing gold FOMC meeting timeline; add asset data as supplementary
