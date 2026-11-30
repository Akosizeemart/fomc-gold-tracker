# /add-datasource

Wire a new market data API into the app following the existing TwelveData → GLD fallback pattern.

## Usage
```
/add-datasource <ApiName> <what-it-provides>
```
Example: `/add-datasource Polygon.io silver spot price`

## Instructions

The user wants to integrate `$ARGUMENTS` as a new data source.

### Pattern to follow (from app.py)
```python
# 1. Read key from env
NEW_API_KEY = os.environ.get("NEW_API_KEY", "")

# 2. Cache dict + TTL constants
_new_cache: dict = {}
_NEW_TTL = 300  # adjust to data freshness needs

# 3. Fetcher with cache
def _new_get(endpoint, params):
    # call API, check status/error, return dict or None

def _new_quote():
    now = time.monotonic()
    if _new_cache.get("ts", 0) + _NEW_TTL > now:
        return _new_cache.get("data")
    data = _new_get(...)
    _new_cache.update({"ts": now, "data": data})
    return data

# 4. In the route: try new source first, fall back to existing
@app.route("/api/something")
def something():
    if NEW_API_KEY:
        try:
            d = _new_quote()
            if d:
                return jsonify({...})
        except Exception as e:
            print(f"[app] NewAPI error: {e}")
    # fall back to TwelveData or GLD
```

### Steps

1. **Read `app.py`** to understand the existing TwelveData client block as the reference implementation.

2. **Add env var** — name it `<APINAME>_API_KEY` and document it in `.env.example`.

3. **Implement client** — follow the pattern above exactly: separate cache dict, TTL constant, fetcher, cached wrapper.

4. **Wire into route** — the new source should be the highest priority if it provides better data, otherwise add it as a secondary fallback below TwelveData.

5. **Update footer** in `templates/index.html` to list the new data source.

6. **Update CLAUDE.md** Stack table to include the new API.

7. **Remind user** to add the key to `.env` and restart the server:
```bash
NEW_API_KEY=your_key_here python app.py
# or add to .env then: export $(cat .env) && python app.py
```

### Rate limit checklist
- Document the free tier limit in a comment next to the TTL constant
- Calculate worst-case calls/day: `86400 / TTL = max_calls_per_day`
- Ensure this stays within the free tier limit
