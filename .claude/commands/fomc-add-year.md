# /fomc-add-year

Add FOMC meeting stubs for a new year to `app.py`.

## Usage
```
/fomc-add-year 2028
```

## Instructions

The user wants to add FOMC meeting stubs for the year specified in `$ARGUMENTS`.

1. Read `app.py` to find the `FOMC_MEETINGS` list and the last existing year's stubs to use as a pattern.

2. The Fed typically holds **8 meetings per year** in: late January, mid March, late April/early May, mid June, late July, mid September, late October/early November, mid December. Look up or estimate the actual scheduled dates for `$ARGUMENTS` based on the Fed's typical schedule (always Tuesday–Wednesday, announced ~1 year in advance).

3. Add 8 new meeting dicts immediately after the last existing entry. Each stub must have:
```python
{
    "id": <next sequential id>,
    "year": <year>,
    "meeting_dates": "Month DD–DD",
    "announcement_date": "YYYY-MM-DD",   # always the Wednesday
    "decision": "PENDING",
    "stance": "unknown",
    "rate_before": <copy rate_after from last completed meeting or last stub>,
    "rate_after": None,
    "rate_change": None,
    "summary": "Upcoming FOMC meeting. Update stance, decision and rate after the announcement.",
    "key_quote": "TBD",
    "gold_impact": "pending",
    "gold_reaction_pct": None,
    "gold_price_before": None,
    "gold_price_on_day": None,
    "status": "upcoming",
}
```

4. After adding, confirm the count (should be 8 new entries) and the first/last announcement dates.

5. No frontend changes needed — the year switcher in `index.html` will need a new button added manually if the year is beyond 2027. Remind the user to add it.
