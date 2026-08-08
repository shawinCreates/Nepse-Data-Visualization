"""Screener router.

- GET /api/screener?preset=strong_trend&limit=250&fmt=json|csv
    Runs the analysis engine over every traded symbol (cached ~15 min in
    the `screener_cache` table so funnel adjustments are instant) and
    applies the preset's filters.

Presets live in PLAN.md Module 3 (`services.screener.PRESETS`):
oversold_bounce, strong_trend, high_volume, near_52w_high, bearish,
at_resistance, plus an unfiltered "all" view.
"""

from __future__ import annotations

import time
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text

from ..database import get_db, SessionLocal
from ..services.screener import PRESETS, apply_filters, build_rows, to_csv
from .analysis import analyze_symbol

router = APIRouter(
    prefix="/api/screener",
    tags=["Market"],
)

CACHE_TTL_S = 15 * 60


def _all_rows(db):
    """Full market analysis pass with SQLite caching."""
    row = db.execute(
        text("SELECT payload, created_at FROM screener_cache WHERE cache_key = 'all'")
    ).fetchone()
    if row:
        try:
            created = datetime.fromisoformat(row[1])
            if time.time() - created.timestamp() < CACHE_TTL_S:
                import json

                return json.loads(row[0])
        except (ValueError, TypeError):
            pass
    from ..crud import get_symbols

    symbols = get_symbols(db)
    results = []
    for i, sym in enumerate(symbols):
        try:
            res = analyze_symbol(db, sym)
        except Exception:
            res = None
        if res and "error" not in res:
            results.append(res)
    rows = build_rows(results)
    import json

    db.execute(
        text(
            "INSERT OR REPLACE INTO screener_cache (cache_key, payload, created_at) "
            "VALUES ('all', :p, :t)"
        ),
        {"p": json.dumps(rows), "t": datetime.now().isoformat()},
    )
    db.commit()
    return rows


@router.get("")
def screener(
    preset: str = Query("all", pattern="^(all|oversold_bounce|strong_trend|high_volume|near_52w_high|bearish|at_resistance)$"),
    limit: int = Query(250, ge=1, le=1000),
    fmt: str = Query("json", pattern="^(json|csv)$"),
    db=Depends(get_db),
):
    from ..services.screener import PRESETS, apply_filters

    rows = _all_rows(db)
    filters = PRESETS.get(preset, {}).get("filters", {})
    filtered = [r for r in rows if apply_filters(r, filters)]
    sort_key = PRESETS.get(preset, {}).get("sort", "score")
    filtered.sort(key=lambda r: (r.get(sort_key) or -1), reverse=True)
    filtered = filtered[:limit]
    if fmt == "csv":
        from fastapi.responses import PlainTextResponse

        return PlainTextResponse(
            to_csv(filtered),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="screener.csv"'},
        )
    from ..services.screener import ROW_KEYS

    return {"count": len(filtered), "preset": preset, "rows": filtered, "keys": ROW_KEYS}