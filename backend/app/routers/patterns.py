"""Pattern endpoints — ACP detection over NEPSE candles.

- GET /api/patterns/{symbol}?interval=1D|1W|1M&limit=40
    Detects patterns on the fly over the symbol's full history (resampled
    server-side for 1W/1M so overlays match the displayed candles) and
    returns the most recent patterns with full overlay geometry.
- GET /api/patterns/scan
    Scans every currently-traded symbol; results are cached in the
    `patterns` SQLite table for 12h. Returns active (unbroken, recent)
    patterns ranked by confidence — feeds the pattern scanner page.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..crud import get_candles, get_symbols
from ..database import get_db
from ..services.patterns import (
    ACP_DEFAULTS,
    detect_patterns,
    pattern_confidence,
)
from ..services.elliott import count_waves as count_ew_waves

router = APIRouter(
    prefix="/api/patterns",
    tags=["Patterns"],
)

CACHE_TTL_HOURS = 12
MAX_SCAN_SYMBOLS = 600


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
    rule = {"1W": "W", "1M": "ME"}[interval]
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


def _rv_at(volume, idx, window=20):
    lo = max(0, idx - window + 1)
    base = np.nanmean(volume[lo : idx + 1])
    if not base or base <= 0:
        return None
    return float(volume[idx] / base)


def _pattern_payload(p, dates, arr, symbol, interval):
    rv = None
    if p.is_broken and p.breakout_idx is not None:
        rv = _rv_at(arr["volume"], p.breakout_idx)
    elif p.end_idx < len(arr["volume"]):
        rv = _rv_at(arr["volume"], min(p.end_idx, len(arr["volume"]) - 1))
    return {
        "symbol": symbol,
        "interval": interval,
        "type": p.pattern_type,
        "pair": p.pair,
        "start": dates[p.start_idx],
        "end": dates[p.end_idx],
        "start_idx": p.start_idx,
        "end_idx": p.end_idx,
        "width": p.width,
        "size_pct": round(p.size_pct, 2),
        "error_pct": round(p.error_pct, 3),
        "upper_slope": round(p.upper_slope, 4),
        "lower_slope": round(p.lower_slope, 4),
        "pivots": [
            {
                "date": dates[i],
                "value": round(float(v), 2),
                "is_high": bool(h),
            }
            for i, v, h in zip(p.pivot_idxs, p.pivot_vals, p.pivot_is_high)
        ],
        "broken": bool(p.is_broken),
        "breakout_side": p.breakout_side,
        "breakout_date": dates[p.breakout_idx] if p.breakout_idx is not None else None,
        "breakout_price": round(float(arr["close"][p.breakout_idx]), 2) if p.breakout_idx is not None else None,
        "rv": round(rv, 2) if rv is not None else None,
        "flags": {
            "circuit_locked": bool(p.circuit_flagged),
            "gap": bool(p.gap_flagged),
        },
        "confidence": pattern_confidence(p, rv),
    }


@router.get("/scan")
def scan_patterns(
    interval: str = Query("1D", pattern="^(1D|1W|1M)$"),
    refresh: bool = False,
    db: Session = Depends(get_db),
):
    now = datetime.now()
    if not refresh:
        row = db.execute(
            text(
                "SELECT MAX(scan_date) FROM patterns "
                "WHERE interval = :interval AND scan_date >= :cutoff"
            ),
            {"interval": interval, "cutoff": (now - timedelta(hours=CACHE_TTL_HOURS)).isoformat()},
        ).first()
        if row and row[0]:
            cached = db.execute(
                text(
                    "SELECT symbol, start_date, end_date, pattern_type, pair, width, "
                    "size_pct, breakout_side, rv, circuit_flagged, gap_flagged, confidence "
                    "FROM patterns WHERE interval = :interval AND scan_date = :scan "
                    "AND breakout_side IS NULL ORDER BY confidence DESC LIMIT 500"
                ),
                {"interval": interval, "scan": row[0]},
            ).all()
            if cached:
                return {
                    "computed_at": row[0],
                    "interval": interval,
                    "cached": True,
                    "count": len(cached),
                    "patterns": [_scan_row_to_dict(r) for r in cached],
                }

    symbols = [s for s in get_symbols(db) if s not in ("N/A", "")][:MAX_SCAN_SYMBOLS]
    all_inserts = []
    active = []
    scan_ts = now.isoformat(timespec="seconds")

    def scan_one(symbol):
        """Detect active patterns for one symbol; worker uses its own session."""
        from ..database import SessionLocal
        session = SessionLocal()
        try:
            rows = get_candles(session, symbol)
            if len(rows) < 300:
                return []
            dates, arr = _resample_arrays(*_rows_to_arrays(rows), interval)
            if len(arr["close"]) < 300:
                return []
            patterns = detect_patterns(
                arr["high"], arr["low"], arr["close"], arr["volume"],
                open_=arr["open"],
                params={**ACP_DEFAULTS, "zigzag_k": 2.0},
            )
            out = []
            for p in patterns:
                if p.is_broken:
                    continue
                active_window = max(10, int(p.width * 0.2))
                if len(dates) - 1 - p.end_idx > active_window:
                    continue
                payload = _pattern_payload(p, dates, arr, symbol, interval)
                out.append((symbol, p, dates, payload))
            return out
        finally:
            session.close()

    from concurrent.futures import ThreadPoolExecutor, as_completed
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(scan_one, s): s for s in symbols}
        for fut in as_completed(futs):
            try:
                for symbol, p, dates, payload in fut.result():
                    active.append(payload)
                    all_inserts.append(
                        {
                            "symbol": symbol,
                            "interval": interval,
                            "scan_date": scan_ts,
                            "start_bar": p.start_idx,
                            "end_bar": p.end_idx,
                            "start_date": dates[p.start_idx],
                            "end_date": dates[p.end_idx],
                            "pattern_type": p.pattern_type,
                            "pair": p.pair,
                            "width": p.width,
                            "size_pct": p.size_pct,
                            "upper_slope": p.upper_slope,
                            "lower_slope": p.lower_slope,
                            "error_pct": p.error_pct,
                            "breakout_side": p.breakout_side,
                            "breakout_date": dates[p.breakout_idx] if p.breakout_idx is not None else None,
                            "rv": payload["rv"],
                            "circuit_flagged": int(p.circuit_flagged),
                            "gap_flagged": int(p.gap_flagged),
                            "confidence": payload["confidence"],
                            "pivots_json": str(payload["pivots"]),
                        }
                    )
            except Exception:
                continue

    for params in all_inserts:
        db.execute(
            text(
                """
                INSERT OR REPLACE INTO patterns (
                    symbol, interval, scan_date, start_bar, end_bar, start_date,
                    end_date, pattern_type, pair, width, size_pct, upper_slope,
                    lower_slope, error_pct, breakout_side, breakout_date, rv,
                    circuit_flagged, gap_flagged, confidence, pivots_json
                ) VALUES (
                    :symbol, :interval, :scan_date, :start_bar, :end_bar,
                    :start_date, :end_date, :pattern_type, :pair, :width,
                    :size_pct, :upper_slope, :lower_slope, :error_pct,
                    :breakout_side, :breakout_date, :rv, :circuit_flagged,
                    :gap_flagged, :confidence, :pivots_json
                )
                """
            ),
            params,
        )
    db.commit()

    active.sort(key=lambda x: (x["confidence"], x["end"]), reverse=True)
    return {
        "computed_at": scan_ts,
        "interval": interval,
        "cached": False,
        "count": len(active),
        "patterns": active[:500],
    }


def _scan_row_to_dict(r):
    return {
        "symbol": r[0],
        "start": r[1],
        "end": r[2],
        "type": r[3],
        "pair": r[4],
        "width": r[5],
        "size_pct": r[6],
        "breakout_side": r[7],
        "rv": r[8],
        "flags": {"circuit_locked": bool(r[9]), "gap": bool(r[10])},
        "confidence": r[11],
    }



@router.get("/{symbol}")
def symbol_patterns(
    symbol: str,
    interval: str = Query("1D", pattern="^(1D|1W|1M)$"),
    limit: int = Query(40, ge=1, le=200),
    # ACP fine-tuning settings (defaults = ACP_DEFAULTS; the UI sends its own)
    zigzag_k: float = Query(2.0, ge=0.5, le=5.0),
    min_pivot_gap: int = Query(1, ge=1, le=10, description="zigzag depth: min bars between pivots"),
    zigzag_levels: int = Query(2, ge=1, le=3, description="multi-level recursive zigzag depth"),
    pivots: str = Query("both", pattern="^(5|6|both)$"),
    error_atr: float = Query(0.25, ge=0.05, le=1.0),
    flat_deg: float = Query(5.0, ge=0.0, le=15.0),
    min_width: int = Query(6, ge=3, le=60),
    max_width: int = Query(120, ge=10, le=500),
    min_range_atr: float = Query(1.5, ge=0.5, le=5.0),
    max_overlap: float = Query(0.5, ge=0.0, le=1.0),
    overlap_strategy: str = Query("score", pattern="^(score|first|latest|none)$"),
    min_confidence: float = Query(0.0, ge=0.0, le=1.0),
    check_bar_ratio: bool = Query(True, description="leg bar-length proportion check"),
    bar_ratio_limit: float = Query(3.0, ge=1.0, le=10.0),
    last_pivot_direction: str = Query("both", pattern="^(up|down|both)$"),
    include_types: str = Query(None, description="comma-separated allowed pattern types (None = all)"),
    db: Session = Depends(get_db),
):
    symbol = symbol.upper()
    rows = get_candles(db, symbol)
    if not rows or len(rows) < 300:
        return {"symbol": symbol, "interval": interval, "computed_at": None, "patterns": []}
    dates, arr = _resample_arrays(*_rows_to_arrays(rows), interval)
    if len(arr["close"]) < 300:
        return {"symbol": symbol, "interval": interval, "computed_at": None, "patterns": []}
    params = {
        **ACP_DEFAULTS,
        "zigzag_k": zigzag_k,
        "min_pivot_gap": min_pivot_gap,
        "zigzag_levels": zigzag_levels,
        "windows": {"5": (5,), "6": (6,), "both": (5, 6)}[pivots],
        "error_atr": error_atr,
        "flat_deg": flat_deg,
        "min_width": min_width,
        "max_width": max_width,
        "min_range_atr": min_range_atr,
        "max_overlap": max_overlap,
        "overlap_strategy": overlap_strategy,
        "check_bar_ratio": check_bar_ratio,
        "bar_ratio_limit": bar_ratio_limit,
        "last_pivot_direction": last_pivot_direction,
        "include_types": (include_types or "").upper(),
    }
    patterns = detect_patterns(
        arr["high"], arr["low"], arr["close"], arr["volume"],
        open_=arr["open"],
        params=params,
    )
    payloads = []
    for p in patterns:
        pl = _pattern_payload(p, dates, arr, symbol, interval)
        if pl["confidence"] >= min_confidence:
            payloads.append(pl)
    return {
        "symbol": symbol,
        "interval": interval,
        "computed_at": datetime.now().isoformat(timespec="seconds"),
        "patterns": payloads[-limit:],
    }


def _wave_leg_dates(wave, dates):
    """Attach ISO dates to each counted leg; drop raw indices."""
    legs = []
    for leg in wave.get("legs", []):
        legs.append(
            {
                "label": leg["label"],
                "start_date": dates[leg["start_idx"]],
                "end_date": dates[leg["end_idx"]],
                "start_price": leg["start_price"],
                "end_price": leg["end_price"],
                "retr": leg.get("retr"),
                "circuit_locked": leg.get("circuit_locked", False),
                "gap": leg.get("gap", False),
            }
        )
    out = {k: v for k, v in wave.items() if k != "legs"}
    out["legs"] = legs
    return out


@router.get("/{symbol}/wave")
def symbol_wave(
    symbol: str,
    interval: str = Query("1D", pattern="^(1D|1W)$"),
    db: Session = Depends(get_db),
):
    """Automatic Elliott Wave count for a symbol (EW_STUDY §5).

    Computed on the fly over the full (resampled) history. Returns the
    preferred structure with labeled legs — impulse 1..5 or corrective
    A/B/C — plus confidence and honesty flags. 204 (no content) when the
    series is too short or nothing qualifies.
    """
    symbol = symbol.upper()
    rows = get_candles(db, symbol)
    if not rows or len(rows) < 300:
        return Response(status_code=204)
    dates, arr = _resample_arrays(*_rows_to_arrays(rows), interval)
    if len(arr["close"]) < 300:
        return Response(status_code=204)
    wave = count_ew_waves(
        arr["high"], arr["low"], arr["close"],
        open_=arr["open"],
        degree="weekly" if interval == "1W" else "daily",
    )
    if wave is None:
        return Response(status_code=204)
    return {
        "symbol": symbol,
        "interval": interval,
        "computed_at": datetime.now().isoformat(timespec="seconds"),
        "wave": _wave_leg_dates(wave, dates),
    }


