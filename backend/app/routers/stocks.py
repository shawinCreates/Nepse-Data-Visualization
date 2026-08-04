from fastapi import APIRouter
from fastapi import Depends
from sqlalchemy.orm import Session

from ..crud import get_latest_all_local
from ..crud import get_latest_local
from ..crud import get_symbols
from ..crud import search_symbols
from ..database import get_db
from ..neon import get_symbols as neon_get_symbols
from ..neon import get_latest_all as neon_get_latest_all
from ..neon import get_recent as neon_get_recent
from ..neon import NeonUnavailable

router = APIRouter(
    prefix="/api/stocks",
    tags=["Stocks"],
)


def _clean(value):
    return value if value else None


@router.get("")
def stocks(
    db: Session = Depends(get_db),
):
    symbols = get_symbols(db)
    if symbols:
        return symbols
    try:
        return neon_get_symbols()
    except NeonUnavailable:
        return []


@router.get("/search")
def search(
    q: str,
    db: Session = Depends(get_db),
):
    return search_symbols(db, q)


def _quote_from_row(symbol, trade_date, close, prev_close, volume, turnover, transactions, avg_120, week52_high, week52_low):
    change_pct = (
        round((float(close) - float(prev_close)) / float(prev_close) * 100, 2)
        if prev_close
        else None
    )
    return {
        "symbol": symbol,
        "date": str(trade_date)[:10],
        "close": float(close) if close is not None else None,
        "previous_close": float(prev_close) if prev_close is not None else None,
        "change_pct": change_pct,
        "volume": int(volume) if volume is not None else None,
        "turnover": float(turnover) if turnover is not None else None,
        "transactions": int(transactions) if transactions is not None else None,
        "avg_120_days": float(avg_120) if avg_120 is not None else None,
        "week52_high": float(week52_high) if week52_high is not None else None,
        "week52_low": float(week52_low) if week52_low is not None else None,
    }


@router.get("/latest")
def latest_all(
    db: Session = Depends(get_db),
):
    rows = get_latest_all_local(db)
    if rows:
        return [
            _quote_from_row(r.symbol, r.date, r.close, r.previous_close, r.volume, r.turnover, r.transactions, r.avg_120_days, r.week52_high, r.week52_low)
            for r in rows
        ]

    try:
        rows = neon_get_latest_all()
    except NeonUnavailable:
        return []

    return [
        _quote_from_row(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9])
        for r in rows
    ]


@router.get("/{symbol}/latest")
def latest(
    symbol: str,
    db: Session = Depends(get_db),
):
    symbol = symbol.upper()

    rows = get_latest_local(db, symbol, limit=2)

    if rows:
        r = rows[0]
        return {
            "symbol": symbol,
            "date": str(r.date)[:10],
            "open": r.open,
            "high": r.high,
            "low": r.low,
            "close": r.close,
            "volume": int(r.volume) if r.volume is not None else None,
            "turnover": r.turnover,
            "transactions": int(r.transactions) if r.transactions is not None else None,
            "vwap": _clean(r.vwap),
            "previous_close": _clean(rows[1].prev_close if len(rows) > 1 else r.prev_close),
            "avg_120_days": _clean(r.avg_120_days),
            "avg_180_days": _clean(r.avg_180_days),
            "week52_high": _clean(r.week52_high),
            "week52_low": _clean(r.week52_low),
        }

    try:
        neon_rows = neon_get_recent(symbol, limit=2)
    except NeonUnavailable:
        return {}

    if not neon_rows:
        return {}

    r = neon_rows[0]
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
        "symbol": symbol,
        "date": str(trade_date),
        "open": float(open_) if open_ is not None else None,
        "high": float(high) if high is not None else None,
        "low": float(low) if low is not None else None,
        "close": float(close) if close is not None else None,
        "volume": int(volume) if volume is not None else None,
        "turnover": float(turnover) if turnover is not None else None,
        "transactions": int(transactions) if transactions is not None else None,
        "vwap": float(vwap) if vwap is not None else None,
        "previous_close": float(prev_close) if prev_close is not None else None,
        "avg_120_days": float(avg_120) if avg_120 is not None else None,
        "avg_180_days": float(avg_180) if avg_180 is not None else None,
        "week52_high": float(week52_high) if week52_high is not None else None,
        "week52_low": float(week52_low) if week52_low is not None else None,
    }
