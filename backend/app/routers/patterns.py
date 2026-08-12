"""Pattern endpoints — Auto Chart Patterns detection over NEPSE candles.

- GET /api/patterns/{symbol}?interval=1D|1W|1M&limit=40
    Runs the guide's Stage 1–5 pipeline over the symbol's history
    (resampled server-side for 1W/1M so overlays match the displayed
    candles) and returns the most recent accepted patterns with full
    overlay geometry (pivots + upper/lower trend-line endpoints).
"""

from __future__ import annotations

import json
from datetime import datetime

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..crud import load_analysis_rows
from ..database import get_db
from ..services.patterns import (
    PATTERN_DEFAULTS,
    detect_patterns,
)

router = APIRouter(
    prefix="/api/patterns",
    tags=["Patterns"],
)

INTERVAL_RULES = {"1D": "D", "1W": "W", "1M": "ME"}


def _rows_to_arrays(rows):
    """Convert 14-tuple candle rows (crud order) to numpy arrays + dates."""
    dates = [str(r[0])[:10] for r in rows]
    arr = {
        "open": np.array([r[1] if r[1] is not None else np.nan for r in rows], dtype=float),
        "high": np.array([r[2] if r[2] is not None else np.nan for r in rows], dtype=float),
        "low": np.array([r[3] if r[3] is not None else np.nan for r in rows], dtype=float),
        "close": np.array([r[4] if r[4] is not None else np.nan for r in rows], dtype=float),
        "volume": np.array([r[6] if r[6] is not None else 0.0 for r in rows], dtype=float),
    }
    return dates, arr


def _resample_arrays(dates, arr, interval):
    if interval == "1D":
        return dates, arr
    rule = INTERVAL_RULES[interval]
    df = pd.DataFrame(
        {
            "time": pd.to_datetime(dates),
            "open": arr["open"],
            "high": arr["high"],
            "low": arr["low"],
            "close": arr["close"],
            "volume": arr["volume"],
        }
    ).set_index("time").sort_index()
    agg = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    rs = df.resample(rule).agg(agg).dropna(subset=["open"])
    return [idx.isoformat()[:10] for idx in rs.index], {
        "open": rs["open"].to_numpy(dtype=float),
        "high": rs["high"].to_numpy(dtype=float),
        "low": rs["low"].to_numpy(dtype=float),
        "close": rs["close"].to_numpy(dtype=float),
        "volume": rs["volume"].to_numpy(dtype=float),
    }


def _parse_zigzag_rows(raw: str | None) -> list[dict]:
    """URL-encoded JSON array of {enabled, length, depth} rows, or the
    guide's defaults when absent/invalid."""
    defaults = PATTERN_DEFAULTS["zigzag_rows"]
    if not raw:
        return [dict(r) for r in defaults]
    try:
        rows = json.loads(raw)
        if not isinstance(rows, list):
            return [dict(r) for r in defaults]
        parsed = []
        for r in rows:
            if not isinstance(r, dict):
                continue
            parsed.append({
                "enabled": bool(r.get("enabled", True)),
                "length": max(1, int(r.get("length", 8))),
                "depth": max(5, int(r.get("depth", 55))),
            })
        return parsed or [dict(r) for r in defaults]
    except (ValueError, TypeError):
        return [dict(r) for r in defaults]


def _parse_types(raw: str | None):
    """Comma-separated allowed types (None/empty = all 13)."""
    if not raw:
        return None
    return [t.strip() for t in raw.split(",") if t.strip()]


def _pattern_payload(p, dates, symbol, interval):
    """Build the overlay-ready payload (guide §7.3: pivots + line ends)."""
    first, last = p.pivots[0], p.pivots[-1]
    # recover the line intercepts from a fitted point (the endpoint pivot)
    first_high = next((x for x in p.pivots if x.is_high), first)
    first_low = next((x for x in p.pivots if not x.is_high), first)
    upper = (p.upper_slope, first_high.price - p.upper_slope * first_high.index)
    lower = (p.lower_slope, first_low.price - p.lower_slope * first_low.index)

    def pt(line, idx):
        return {
            "date": dates[idx],
            "value": round(line[0] * idx + line[1], 2),
        }

    return {
        "id": f"{symbol}-{interval}-L{p.level}-{first.index}-{last.index}",
        "level": p.level,
        "type": p.pattern_type,
        "group": p.group,
        "start": dates[first.index],
        "end": dates[last.index],
        "start_idx": first.index,
        "end_idx": last.index,
        "width": p.width,
        "upper_slope": round(p.upper_slope, 6),
        "lower_slope": round(p.lower_slope, 6),
        "error_pct": round(p.error_pct, 6),
        "pivots": [
            {
                "date": dates[x.index],
                "value": round(x.price, 2),
                "is_high": bool(x.is_high),
            }
            for x in p.pivots
        ],
        "upper": {"start": pt(upper, first.index), "end": pt(upper, last.index)},
        "lower": {"start": pt(lower, first.index), "end": pt(lower, last.index)},
        "flags": {"circuit_locked": bool(p.circuit_flagged)},
    }


@router.get("/{symbol}")
def symbol_patterns(
    symbol: str,
    interval: str = Query("1D", pattern="^(1D|1W|1M)$"),
    limit: int = Query(40, ge=1, le=200),
    # Stage 1+2: zigzag rows (URL-encoded JSON, defaults = guide §8)
    zigzag_rows: str | None = Query(
        None,
        description='URL-encoded JSON: [{"enabled":true,"length":8,"depth":55}, ...]',
    ),
    # Stage 3+4
    num_pivots: int = Query(5, ge=5, le=6, description="window width in pivots"),
    error_threshold: float = Query(0.003, ge=0.0001, le=0.1,
                                   description="relative trend-line fit tolerance"),
    flat_threshold: float = Query(0.15, ge=0.0, le=5.0,
                                  description="k in flatThreshold = k * ATR / barSpan"),
    # Stage 5 filters
    last_pivot_direction: str = Query("both", pattern="^(up|down|both)$"),
    verify_bar_ratio: bool = Query(True, description="leg bar-length proportion check"),
    max_leg_ratio: float = Query(4.0, ge=1.0, le=20.0),
    avoid_overlap: bool = Query(True, description="skip patterns starting inside accepted ones"),
    max_patterns: int = Query(20, ge=1, le=100),
    enabled_pattern_types: str | None = Query(
        None, description="comma-separated allowed types (None = all 13)"
    ),
    ignore_zero_volume: bool = Query(True, description="zero-volume bars can't break rule 3"),
    db: Session = Depends(get_db),
):
    symbol = symbol.upper()
    rows = load_analysis_rows(db, symbol)
    if not rows or len(rows) < PATTERN_DEFAULTS["min_bars"]:
        rows = load_analysis_rows(db, symbol.lower())
    if not rows or len(rows) < PATTERN_DEFAULTS["min_bars"]:
        return {"symbol": symbol, "interval": interval, "computed_at": None, "patterns": []}
    dates, arr = _resample_arrays(*_rows_to_arrays(rows), interval)
    if len(arr["close"]) < PATTERN_DEFAULTS["min_bars"]:
        return {"symbol": symbol, "interval": interval, "computed_at": None, "patterns": []}

    params = {
        **PATTERN_DEFAULTS,
        "zigzag_rows": _parse_zigzag_rows(zigzag_rows),
        "num_pivots": num_pivots,
        "error_threshold": error_threshold,
        "flat_threshold": flat_threshold,
        "last_pivot_direction": last_pivot_direction,
        "verify_bar_ratio": verify_bar_ratio,
        "max_leg_ratio": max_leg_ratio,
        "avoid_overlap": avoid_overlap,
        "max_patterns": max_patterns,
        "enabled_pattern_types": _parse_types(enabled_pattern_types),
        "ignore_zero_volume": ignore_zero_volume,
    }

    patterns = detect_patterns(
        arr["high"], arr["low"], arr["close"], arr["volume"], params=params
    )
    payloads = [_pattern_payload(p, dates, symbol, interval)
                for p in patterns[-limit:]]
    return {
        "symbol": symbol,
        "interval": interval,
        "computed_at": datetime.now().isoformat(timespec="seconds"),
        "count": len(payloads),
        "patterns": payloads,
    }
