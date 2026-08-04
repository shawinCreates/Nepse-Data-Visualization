from datetime import date

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..crud import (
    clamp_window,
    get_breadth_local,
    get_broker_history_local,
    get_brokers_local,
    get_index_candles_local,
    get_index_candles_range,
    get_index_summary_local,
    get_indices_local,
    get_latest_trade_date_local,
    get_market_summary_local,
    get_recent_candles,
    get_top_local,
)
from ..database import get_db
from ..neon import (
    NeonUnavailable,
    get_breadth,
    get_broker_history,
    get_brokers,
    get_indices,
    get_latest_trade_date,
    get_market_indices_timeseries,
    get_market_summary,
    get_top,
)

router = APIRouter(
    prefix="/api/market",
    tags=["Market"],
)


def _value_to_number(value):
    try:
        text = str(value).replace(",", "").strip()
        if "Millions" in text:
            return float(text.replace("Millions", "")) * 1e6
        if "Billions" in text:
            return float(text.replace("Billions", "")) * 1e9
        return float(text)
    except (ValueError, AttributeError):
        return None


def _overview_from_local(db, date):
    summary = get_market_summary_local(db, date)
    if not summary:
        return None
    breadth = get_breadth_local(db, date)
    if breadth is None:
        return None
    parsed = {}
    for row in summary:
        parsed[row.label] = _value_to_number(row.value)
    return {
        "date": str(date),
        "breadth": breadth,
        "market_cap": parsed.get("Total Market Cap (Rs.)"),
        "floated_market_cap": parsed.get("Floated Market Cap (Rs.)"),
        "traded_shares": parsed.get("Total Traded Shares"),
        "transactions": parsed.get("Total Transaction"),
        "turnover": parsed.get("Total Turnovers (Rs.)"),
        "scrips_traded": parsed.get("Total Scrips Traded"),
    }


@router.get("/overview")
def overview(
    db: Session = Depends(get_db),
):
    date = get_latest_trade_date_local(db)
    if date is None:
        raise HTTPException(status_code=503, detail="No local data")
    result = _overview_from_local(db, date)
    if result is not None:
        return result

    try:
        date = get_latest_trade_date()
        if date is None:
            raise HTTPException(status_code=503, detail="Neon unavailable")
        summary = get_market_summary(date)
        breadth = get_breadth(date)
    except NeonUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"Neon unavailable: {exc}") from exc

    parsed = {}
    for row in summary:
        trade_date, label, value = row
        parsed[label] = _value_to_number(value)

    return {
        "date": str(date),
        "breadth": breadth,
        "market_cap": parsed.get("Total Market Cap (Rs.)"),
        "floated_market_cap": parsed.get("Floated Market Cap (Rs.)"),
        "traded_shares": parsed.get("Total Traded Shares"),
        "transactions": parsed.get("Total Transaction"),
        "turnover": parsed.get("Total Turnovers (Rs.)"),
        "scrips_traded": parsed.get("Total Scrips Traded"),
    }


def _indices_response(rows, filter_name=None):
    series = {}
    for row in rows:
        trade_date, index_name, open_, high, low, close, point_change, percent_change, turnover = row
        if filter_name and index_name != filter_name:
            continue
        series.setdefault(index_name, []).append(
            {
                "time": str(trade_date),
                "open": float(open_) if open_ is not None else None,
                "high": float(high) if high is not None else None,
                "low": float(low) if low is not None else None,
                "close": float(close) if close is not None else None,
                "point_change": float(point_change) if point_change is not None else None,
                "percent_change": float(percent_change) if percent_change is not None else None,
                "turnover": float(turnover) if turnover is not None else None,
            }
        )
    return series


@router.get("/indices")
def indices(
    index: str | None = Query(None, description="Filter by index name"),
    db: Session = Depends(get_db),
):
    rows = get_indices_local(db)
    if rows:
        date = get_latest_trade_date_local(db)
        return {"date": str(date) if date else None, "indices": _indices_response(rows, index)}

    try:
        rows = get_indices()
    except NeonUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"Neon unavailable: {exc}") from exc
    date = get_latest_trade_date()
    return {"date": str(date) if date else None, "indices": _indices_response(rows, index)}


@router.get("/indices/summary")
def indices_summary(
    db: Session = Depends(get_db),
):
    rows = get_index_summary_local(db)
    if rows:
        return [
            {
                "name": r.index_name,
                "date": str(r.trade_date),
                "close": r.close,
                "point_change": r.point_change,
                "percent_change": r.percent_change,
                "turnover": r.turnover,
            }
            for r in rows
        ]
    return []


def _index_candle_rows(rows):
    return [
        {
            "time": str(trade_date),
            "open": float(open_) if open_ is not None else None,
            "high": float(high) if high is not None else None,
            "low": float(low) if low is not None else None,
            "close": float(close) if close is not None else None,
            "turnover": float(turnover) if turnover is not None else None,
        }
        for trade_date, open_, high, low, close, point_change, percent_change, turnover in rows
    ]


def _resample_index_rows(rows, interval):
    df = pd.DataFrame(rows)
    df.index = pd.to_datetime(df["time"])
    df = df.sort_index()
    rule = {"1W": "W", "1M": "ME"}[interval]
    resampled = df.resample(rule).agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "turnover": "sum"}
    ).dropna(subset=["open"])
    return [
        {
            "time": idx.isoformat(),
            "open": row.open,
            "high": row.high,
            "low": row.low,
            "close": row.close,
            "turnover": row.turnover,
        }
        for idx, row in resampled.iterrows()
    ]


@router.get("/indices/{index_name}/candles")
def index_candles(
    index_name: str,
    from_date: date | None = None,
    to_date: date | None = None,
    interval: str = Query("1D", pattern="^(1D|1W|1M)$"),
    limit: int | None = Query(None, ge=1, le=10000),
    db: Session = Depends(get_db),
):
    lo, hi = get_index_candles_range(db, index_name)
    rows = get_index_candles_local(db, index_name, from_date, to_date)
    if not rows and (from_date is not None or to_date is not None) and lo is not None:
        # The requested window misses local data — clamp it to the stored
        # range so an out-of-range loadMore returns an empty response instead
        # of the whole series (which makes the chart duplicate every bar).
        clamped_from, clamped_to = clamp_window(from_date, to_date, lo, hi)
        if clamped_from is not None:
            rows = get_index_candles_local(db, index_name, clamped_from, clamped_to)
        if not rows:
            return {"symbol": index_name, "bars": []}
    if not rows and lo is None:
        try:
            neon_rows = get_market_indices_timeseries(index_name)
        except NeonUnavailable as exc:
            raise HTTPException(status_code=503, detail=f"Neon unavailable: {exc}") from exc
        if not neon_rows:
            raise HTTPException(status_code=404, detail=f"unknown index: {index_name}")
        rows = [
            (r[0], r[2], r[3], r[4], r[5], r[6], r[7], r[8])
            for r in neon_rows
            if (from_date is None or r[0] >= from_date) and (to_date is None or r[0] <= to_date)
        ]

    if not rows:
        raise HTTPException(status_code=404, detail=f"unknown index: {index_name}")

    candles = _index_candle_rows(rows)
    if interval != "1D":
        candles = _resample_index_rows(candles, interval)
    if limit is not None:
        candles = candles[-limit:]
    return {"symbol": index_name, "bars": candles}


TOP_FIELDS = {
    "gainers": ["close", "change", "change_percent"],
    "losers": ["close", "change", "change_percent"],
    "turnovers": ["turnover", "ltp"],
    "tradedshares": ["volume", "ltp"],
    "transactions": ["transactions", "ltp"],
}

OHLCV_ALIASES = {
    "ohlcv_open": "open",
    "ohlcv_high": "high",
    "ohlcv_low": "low",
    "ohlcv_close": "close",
    "ohlcv_volume": "volume",
}


def _top_to_entry(row, fields):
    if hasattr(row, "rank"):
        base = {
            "date": str(row.trade_date),
            "rank": row.rank,
            "symbol": row.symbol,
            "company_name": row.company_name,
        }
        values = {f: getattr(row, f) for f in fields}
        for src, dst in OHLCV_ALIASES.items():
            value = getattr(row, src, None)
            if value is not None and dst not in values:
                values[dst] = value
        prev_close = getattr(row, "ohlcv_prev_close", None)
        if prev_close is not None:
            close = values.get("close") or values.get("ltp")
            if close:
                values["change"] = float(close) - float(prev_close)
                values["change_percent"] = (float(close) / float(prev_close) - 1) * 100
    else:
        base = {
            "date": str(row[0]),
            "rank": row[1],
            "symbol": row[2],
            "company_name": row[3],
        }
        values = {f: row[4 + i] for i, f in enumerate(fields)}
    entry = {**base, **values}
    for key in ("volume", "transactions", "rank"):
        if key in entry and entry[key] is not None:
            entry[key] = int(entry[key])
    for key in ("close", "change", "change_percent", "turnover", "ltp", "open", "high", "low"):
        if key in entry and entry[key] is not None:
            entry[key] = float(entry[key])
    return entry


@router.get("/top/{kind}")
def top(
    kind: str,
    date: str | None = Query(None, description="YYYY-MM-DD, default latest"),
    db: Session = Depends(get_db),
):
    fields = TOP_FIELDS.get(kind)
    if not fields:
        raise HTTPException(status_code=404, detail=f"unknown kind: {kind}")

    rows = get_top_local(db, kind, date)
    if not rows:
        try:
            rows = get_top(kind, date)
        except NeonUnavailable as exc:
            raise HTTPException(status_code=503, detail=f"Neon unavailable: {exc}") from exc

    return {"rows": [_top_to_entry(r, fields) for r in rows]}


@router.get("/sparklines")
def sparklines(
    symbols: str = Query(..., description="Comma-separated symbols, max 60"),
    limit: int = Query(20, ge=5, le=60),
    db: Session = Depends(get_db),
):
    names = [s.strip() for s in symbols.split(",") if s.strip()][:60]
    out = {}
    for symbol in names:
        rows = get_recent_candles(db, symbol, limit)
        closes = [float(r.close) for r in rows if r.close is not None]
        if closes:
            out[symbol] = closes
    return {"sparklines": out}


@router.get("/brokers")
def brokers(
    date: str | None = Query(None, description="YYYY-MM-DD, default latest"),
    db: Session = Depends(get_db),
):
    try:
        rows = get_brokers_local(db, date)
        history = None if date else get_broker_history_local(db)
    except Exception:
        rows = None
        history = None

    if not rows:
        try:
            rows = get_brokers(date)
            history = None if date else get_broker_history()
        except NeonUnavailable as exc:
            raise HTTPException(status_code=503, detail=f"Neon unavailable: {exc}") from exc

    if history:
        cumulative = {}
        for row in history:
            if hasattr(row, "broker_code"):
                trade_date, code, name, purchase, sales, difference = (
                    row.trade_date, row.broker_code, row.broker_name, row.purchase_amount, row.sales_amount, row.difference
                )
            else:
                trade_date, code, name, purchase, sales, difference = row
            entry = cumulative.setdefault(
                code,
                {
                    "broker_code": code,
                    "broker_name": name,
                    "purchase_amount": 0.0,
                    "sales_amount": 0.0,
                    "difference": 0.0,
                },
            )
            entry["purchase_amount"] += float(purchase or 0)
            entry["sales_amount"] += float(sales or 0)
            entry["difference"] += float(difference or 0)
        cumulative = sorted(
            cumulative.values(),
            key=lambda e: e["difference"],
            reverse=True,
        )
    else:
        cumulative = []

    result = []
    for row in rows:
        if hasattr(row, "broker_code"):
            entry = {
                "date": str(row.trade_date),
                "rank": row.rank,
                "broker_code": row.broker_code,
                "broker_name": row.broker_name,
                "purchase_amount": row.purchase_amount,
                "sales_amount": row.sales_amount,
                "total_amount": row.total_amount,
                "difference": row.difference,
            }
        else:
            trade_date, rank, code, name, purchase, sales, total, difference = row
            entry = {
                "date": str(trade_date),
                "rank": rank,
                "broker_code": code,
                "broker_name": name,
                "purchase_amount": purchase,
                "sales_amount": sales,
                "total_amount": total,
                "difference": difference,
            }
        entry = {k: (float(v) if isinstance(v, (int, float)) and k not in ("rank",) else v) for k, v in entry.items()}
        result.append(entry)
    return {"rows": result, "cumulative": cumulative}
