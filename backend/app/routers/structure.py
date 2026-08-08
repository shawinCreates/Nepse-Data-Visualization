"""Market-structure intelligence (PLAN.md Module 4 surface, data-permitting).

- GET /api/structure/circuit   stocks locked at upper/lower circuit today
- GET /api/structure/breadth   advance/decline + new-highs/new-lows
- GET /api/structure/top       predefined scans: top score, overbought,
                               oversold, near-52w-high

All built on the same cached full-market analysis pass as the screener,
so numbers agree with the charts.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from ..database import get_db
from .screener import _all_rows

router = APIRouter(
    prefix="/api/structure",
    tags=["Market"],
)


@router.get("/circuit")
def circuit_board(db=Depends(get_db)):
    rows = _all_rows(db)
    locked = [r for r in rows if r.get("circuit_locked")]
    return {
        "count": len(locked),
        "symbols": [
            {
                "symbol": r["symbol"],
                "close": r["close"],
                "change_pct": r["change_pct"],
                "score": r["score"],
            }
            for r in locked
        ],
    }


@router.get("/breadth")
def breadth(db=Depends(get_db)):
    rows = _all_rows(db)
    adv = [r for r in rows if (r.get("change_pct") or 0) > 0]
    dec = [r for r in rows if (r.get("change_pct") or 0) < 0]
    flat = len(rows) - len(adv) - len(dec)
    near_high = [r for r in rows if (r.get("dist_52w_pct") or 0) >= 95]
    return {
        "date": None,
        "advancers": len(adv),
        "decliners": len(dec),
        "unchanged": flat,
        "near_52w_high": len(near_high),
        "net_advance": len(adv) - len(dec),
        "breadth_ratio": round(len(adv) / max(len(dec), 1), 2),
    }


@router.get("/score")
def score_leaders(
    view: str = Query("top", pattern="^(top|overbought|oversold|near_52w_high|volume)$"),
    limit: int = Query(10, ge=1, le=50),
    db=Depends(get_db),
):
    rows = _all_rows(db)

    def pick(v):
        return [r for r in rows if v(r)]

    if view == "overbought":
        filtered = sorted(pick(lambda r: (r.get("rsi") or 0) >= 70),
                          key=lambda r: r.get("rsi") or 0, reverse=True)
    elif view == "oversold":
        filtered = sorted(pick(lambda r: (r.get("rsi") or 100) <= 35),
                          key=lambda r: r.get("rsi") or 100)
    elif view == "near_52w_high":
        filtered = sorted(pick(lambda r: (r.get("dist_52w_pct") or 0) >= 90),
                          key=lambda r: r.get("dist_52w_pct") or 0, reverse=True)
    elif view == "volume":
        filtered = sorted(pick(lambda r: (r.get("rvol20") or 0) >= 1.2),
                          key=lambda r: r.get("rvol20") or 0, reverse=True)
    else:
        filtered = sorted(rows, key=lambda r: r.get("score") or -1, reverse=True)
    shown = filtered[:limit]
    return {
        "view": view,
        "count": len(shown),
        "rows": [
            {
                "symbol": r["symbol"],
                "close": r["close"],
                "change_pct": r["change_pct"],
                "score": r["score"],
                "rsi": r.get("rsi"),
                "rvol20": r.get("rvol20"),
                "dist_52w_pct": r.get("dist_52w_pct"),
                "rating": r.get("rating"),
            }
            for r in shown
        ],
    }