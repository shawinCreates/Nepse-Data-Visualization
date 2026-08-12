from datetime import date

import pandas as pd
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..crud import get_candles
from ..database import get_db
from ..services.intraday import load_intraday_bars

router = APIRouter(
    prefix="/api/stocks",
    tags=["Candles"],
)

INTRADAY_INTERVALS = {"1m", "5m", "15m"}


def _clean(value):
    return value if value else None


def _row_to_dict(r):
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
        "time": str(trade_date)[:10],
        "open": float(open_) if open_ is not None else None,
        "high": float(high) if high is not None else None,
        "low": float(low) if low is not None else None,
        "close": float(close) if close is not None else None,
        "volume": int(volume) if volume is not None else 0,
        "turnover": float(turnover) if turnover is not None else 0,
        "vwap": _clean(vwap),
        "transactions": int(transactions) if transactions is not None else None,
        "previous_close": _clean(prev_close),
        "avg_120_days": _clean(avg_120),
        "avg_180_days": _clean(avg_180),
        "week52_high": _clean(week52_high),
        "week52_low": _clean(week52_low),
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
    interval: str = Query("1D", pattern="^(1m|5m|15m|1D|1W|1M)$"),
    session_date: str | None = Query(None, description="NPT session date for intraday, YYYY-MM-DD"),
    db: Session = Depends(get_db),
):
    symbol = symbol.upper()

    if interval in INTRADAY_INTERVALS:
        result = load_intraday_bars(symbol, interval=interval, session_date=session_date)
        return {
            "symbol": symbol,
            "interval": interval,
            "session_date": result["session_date"],
            "snapshots": result["snapshots"],
            "bars": result["bars"],
        }

    rows = get_candles(
        db,
        symbol,
        from_date,
        to_date,
    )
    return _rows_to_response([_row_to_dict(r) for r in rows], interval)