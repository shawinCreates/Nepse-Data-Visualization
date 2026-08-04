from datetime import date

import pandas as pd
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..crud import clamp_window
from ..crud import get_candles
from ..crud import get_candles_range
from ..crud import get_latest
from ..database import get_db
from ..neon import get_candles as neon_get_candles
from ..neon import NeonUnavailable

router = APIRouter(
    prefix="/api/stocks",
    tags=["Candles"],
)


def _clean(value):
    return value if value else None


def _sqlite_row_to_dict(r):
    return {
        "time": r.date.isoformat(),
        "open": r.open,
        "high": r.high,
        "low": r.low,
        "close": r.close,
        "volume": int(r.volume or 0) if r.volume is not None else 0,
        "turnover": r.turnover or 0,
        "vwap": _clean(r.vwap),
        "transactions": int(r.transactions) if r.transactions is not None else None,
        "previous_close": _clean(r.prev_close),
        "avg_120_days": _clean(r.avg_120_days),
        "avg_180_days": _clean(r.avg_180_days),
        "week52_high": _clean(r.week52_high),
        "week52_low": _clean(r.week52_low),
    }


def _neon_row_to_dict(r):
    (
        trade_date,
        open_,
        high,
        low,
        close,
        vwap,
        volume,
        turnover,
        transactions,
        prev_close,
        avg_120,
        avg_180,
        week52_high,
        week52_low,
    ) = r
    return {
        "time": trade_date.isoformat(),
        "open": float(open_) if open_ is not None else None,
        "high": float(high) if high is not None else None,
        "low": float(low) if low is not None else None,
        "close": float(close) if close is not None else None,
        "volume": int(volume) if volume is not None else 0,
        "turnover": float(turnover) if turnover is not None else 0,
        "vwap": float(vwap) if vwap is not None else None,
        "transactions": int(transactions) if transactions is not None else None,
        "previous_close": float(prev_close) if prev_close is not None else None,
        "avg_120_days": float(avg_120) if avg_120 is not None else None,
        "avg_180_days": float(avg_180) if avg_180 is not None else None,
        "week52_high": float(week52_high) if week52_high is not None else None,
        "week52_low": float(week52_low) if week52_low is not None else None,
    }


def _resample(rows, interval):
    rule = {"1W": "W", "1M": "ME"}[interval]
    df = pd.DataFrame(
        [
            {
                "time": pd.Timestamp(row["time"]),
                "open": row["open"],
                "high": row["high"],
                "low": row["low"],
                "close": row["close"],
                "volume": row["volume"] or 0,
                "turnover": row["turnover"] or 0,
                "transactions": row.get("transactions"),
                "vwap": row.get("vwap"),
                "avg_120_days": row.get("avg_120_days"),
                "avg_180_days": row.get("avg_180_days"),
                "week52_high": row.get("week52_high"),
                "week52_low": row.get("week52_low"),
            }
            for row in rows
        ]
    ).set_index("time").sort_index()

    agg = {
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "volume": "sum",
        "turnover": "sum",
        "transactions": "sum",
        "vwap": "last",
        "avg_120_days": "last",
        "avg_180_days": "last",
        "week52_high": "max",
        "week52_low": "min",
    }
    resampled = df.resample(rule).agg(agg).dropna(subset=["open"])
    return resampled


def _rows_to_response(rows, interval):
    if interval == "1D":
        return rows

    df = _resample(rows, interval)
    return [
        {
            "time": idx.isoformat(),
            "open": row.open,
            "high": row.high,
            "low": row.low,
            "close": row.close,
            "volume": int(row.volume),
            "turnover": row.turnover,
            "transactions": int(row.transactions) if pd.notna(row.transactions) else None,
            "vwap": float(row.vwap) if pd.notna(row.vwap) else None,
            "avg_120_days": float(row.avg_120_days) if pd.notna(row.avg_120_days) else None,
            "avg_180_days": float(row.avg_180_days) if pd.notna(row.avg_180_days) else None,
            "week52_high": float(row.week52_high) if pd.notna(row.week52_high) else None,
            "week52_low": float(row.week52_low) if pd.notna(row.week52_low) else None,
        }
        for idx, row in df.iterrows()
    ]


@router.get("/{symbol}/candles")
def candles(
    symbol: str,
    from_date: date | None = None,
    to_date: date | None = None,
    interval: str = Query("1D", pattern="^(1D|1W|1M)$"),
    db: Session = Depends(get_db),
):
    symbol = symbol.upper()

    rows = get_candles(
        db,
        symbol,
        from_date,
        to_date,
    )

    if rows:
        return _rows_to_response([_sqlite_row_to_dict(r) for r in rows], interval)

    known_local = get_latest(db, symbol) is not None
    if known_local:
        # The requested window misses local data (e.g. the widget's loadMore
        # scrolls past the earliest stored bar). Clamp the window to the
        # stored range instead of dumping the whole history — an out-of-range
        # request must yield an empty response or the widget keeps duplicating
        # bars with every further scroll.
        lo, hi = get_candles_range(db, symbol)
        clamped_from, clamped_to = clamp_window(from_date, to_date, lo, hi)
        if clamped_from is not None:
            rows = get_candles(db, symbol, clamped_from, clamped_to)
            if rows:
                return _rows_to_response([_sqlite_row_to_dict(r) for r in rows], interval)
    else:
        try:
            neon_rows = neon_get_candles(symbol, from_date, to_date)
        except NeonUnavailable:
            neon_rows = None
        if neon_rows is not None:
            return _rows_to_response([_neon_row_to_dict(r) for r in neon_rows], interval)

    return []
