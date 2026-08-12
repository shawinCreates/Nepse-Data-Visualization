"""Analysis router (PLAN.md Module 3 surface).

- GET /api/analysis/{symbol}   one-symbol composite: indicator snapshot,
    SmartChart Score, Entry Risk, S/R zones, deterministic signals.
- GET /api/analysis/scan?limit=N   top-N ranked by score across the
    whole market (feeds the screener page).
"""

from __future__ import annotations

from datetime import datetime

import numpy as np
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..crud import load_analysis_rows
from ..database import get_db
from ..services.indicators import indicators_latest
from ..services.score import entry_risk, rating, smartchart_score
from ..services.signals import signals_for, support_resistance

router = APIRouter(
    prefix="/api/analysis",
    tags=["Analysis"],
)


def _arrays(rows):
    o = [r[1] if r[1] is not None else float("nan") for r in rows]
    h = [r[2] if r[2] is not None else float("nan") for r in rows]
    l = [r[3] if r[3] is not None else float("nan") for r in rows]
    c = [r[4] if r[4] is not None else float("nan") for r in rows]
    v = [r[6] if r[6] is not None else 0.0 for r in rows]
    prev = [r[10] if len(r) > 10 and r[10] is not None else None for r in rows]
    return o, h, l, c, v, prev


def analyze_symbol(db, symbol: str):
    rows = load_analysis_rows(db, symbol)
    if not rows or len(rows) < 60:
        rows = load_analysis_rows(db, symbol.upper())
    if not rows or len(rows) < 60:
        return None
    o, h, l, c, v, prev = _arrays(rows)
    i = indicators_latest(h, l, c, o, v, prev_close=prev)

    prev_closes = np.array([r[10] for r in rows if r[10] is not None], float)
    pc = prev_closes[-1] if prev_closes.size else None
    i["prev_close"] = pc
    last_close = c[-1] if len(c) else float("nan")
    i["change_pct"] = round((last_close / pc - 1) * 100, 2) if pc and np.isfinite(last_close) else None

    sr, pivots = support_resistance(h, l, c)
    score = smartchart_score(i)
    signals = signals_for(i, sr=sr)
    risk = entry_risk(i, sr)
    return {
        "symbol": symbol.upper(),
        "computed_at": datetime.now().isoformat(timespec="seconds"),
        "indicators": i,
        "score": score,
        "rating": rating(score["score"]),
        "entry_risk": risk,
        "sr": {"support": sr.get("support"), "resistance": sr.get("resistance"),
               "levels": sr.get("levels")},
        "signals": signals,
    }


@router.get("/scan")
def scan_scores(
    limit: int = Query(300, ge=1, le=900),
    sort: str = Query("score", pattern="^(score|rvol20|rsi)$"),
    db: Session = Depends(get_db),
):
    """Top symbols by SmartChart Score — light pre-analysis pass."""
    from ..crud import get_symbols

    symbols = get_symbols(db)
    rows_out = []
    for sym in symbols[:limit]:
        try:
            res = analyze_symbol(db, sym)
        except Exception:
            continue
        if res and "error" not in res:
            rows_out.append({
                "symbol": sym,
                "score": res["score"]["score"],
                "rating": res["rating"],
                "close": res["indicators"].get("close"),
                "rsi": res["indicators"].get("rsi"),
                "rvol20": res["indicators"].get("rvol20"),
                "change_pct": res["indicators"].get("change_pct"),
            })
    rows_out.sort(key=lambda r: (r.get(sort)) if r.get(sort) is not None else -1,
                  reverse=True)
    return {"count": len(rows_out), "symbols": rows_out[:limit]}


@router.get("/{symbol}")
def analyze(symbol: str, db: Session = Depends(get_db)):
    result = analyze_symbol(db, symbol)
    if result is None:
        return {"symbol": symbol.upper(), "error": "not enough candle history"}
    return result