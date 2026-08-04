from fastapi import APIRouter
from fastapi import Depends
from sqlalchemy.orm import Session

from ..crud import get_latest
from ..crud import get_latest_all
from ..crud import get_symbols
from ..crud import search_symbols
from ..database import get_db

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
    return get_symbols(db)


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
    return [_quote_from_row(*r) for r in get_latest_all(db)]


@router.get("/{symbol}/latest")
def latest(
    symbol: str,
    db: Session = Depends(get_db),
):
    symbol = symbol.upper()

    rows = get_latest(db, symbol, limit=2)
    if not rows:
        return {}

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
    ) = rows[0]
    previous_close = rows[1][9] if len(rows) > 1 else prev_close
    return {
        "symbol": symbol,
        "date": str(trade_date)[:10],
        "open": float(open_) if open_ is not None else None,
        "high": float(high) if high is not None else None,
        "low": float(low) if low is not None else None,
        "close": float(close) if close is not None else None,
        "volume": int(volume) if volume is not None else None,
        "turnover": float(turnover) if turnover is not None else None,
        "transactions": int(transactions) if transactions is not None else None,
        "vwap": _clean(vwap),
        "previous_close": _clean(previous_close),
        "avg_120_days": _clean(avg_120),
        "avg_180_days": _clean(avg_180),
        "week52_high": _clean(week52_high),
        "week52_low": _clean(week52_low),
    }