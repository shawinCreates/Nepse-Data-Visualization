from datetime import date

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..crud import (
    get_breadth,
    get_broker_history,
    get_brokers,
    get_index_candles,
    get_index_candles_range,
    get_index_summary,
    get_index_volume,
    get_indices,
    get_latest_trade_date,
    get_market_summary,
    get_recent_candles,
    get_top,
)
from ..database import TOP_KIND_COLUMNS, get_db
from ..neon import NeonUnavailable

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


@router.get("/overview")
def overview(
    db: Session = Depends(get_db),
):
    try:
        trade_date = get_latest_trade_date(db)
        if trade_date is None:
            raise HTTPException(status_code=503, detail="No market data")
        summary = get_market_summary(db, trade_date)
        breadth = get_breadth(db, trade_date)
        if not summary or breadth is None:
            raise HTTPException(status_code=503, detail="Market data unavailable")
    except NeonUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"Neon unavailable: {exc}") from exc

    parsed = {}
    for _, label, value in summary:
        parsed[label] = _value_to_number(value)

    return {
        "date": str(trade_date),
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
    try:
        rows = get_indices(db)
        trade_date = get_latest_trade_date(db)
    except NeonUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"Neon unavailable: {exc}") from exc

    series = _indices_response(rows, index)
    # Attach traded-shares volume (constituent sum for sub-indices, whole
    # market for meta indices) so index candles render the volume pane too.
    for name, candles in series.items():
        dates = [c["time"] for c in candles]
        volume_by_date = get_index_volume(db, name, dates)
        for c in candles:
            c["volume"] = volume_by_date.get(c["time"])
    return {"date": str(trade_date) if trade_date else None, "indices": series}


@router.get("/indices/summary")
def indices_summary(
    db: Session = Depends(get_db),
):
    rows = [
        {
            "name": name,
            "date": str(trade_date),
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "point_change": point_change,
            "percent_change": percent_change,
            "turnover": turnover,
        }
        for name, trade_date, open_, high, low, close, point_change, percent_change, turnover in get_index_summary(db)
    ]
    volume_by_index = {
        name: get_index_volume(db, name, [r["date"] for r in rows if r["name"] == name])
        for name in {r["name"] for r in rows}
    }
    for r in rows:
        r["volume"] = volume_by_index.get(r["name"], {}).get(r["date"])
    return rows


def _index_candle_rows(rows, volume_by_date=None):
    volume_by_date = volume_by_date or {}
    return [
        {
            "time": str(trade_date),
            "open": float(open_) if open_ is not None else None,
            "high": float(high) if high is not None else None,
            "low": float(low) if low is not None else None,
            "close": float(close) if close is not None else None,
            "turnover": float(turnover) if turnover is not None else None,
            "volume": volume_by_date.get(str(trade_date)),
        }
        for trade_date, open_, high, low, close, point_change, percent_change, turnover in rows
    ]


def _resample_index_rows(rows, interval):
    df = pd.DataFrame(rows)
    df.index = pd.to_datetime(df["time"])
    df = df.sort_index()
    rule = {"1W": "W", "1M": "ME"}[interval]
    resampled = df.resample(rule).agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "turnover": "sum", "volume": "sum"}
    ).dropna(subset=["open"])
    return [
        {
            "time": idx.isoformat(),
            "open": row.open,
            "high": row.high,
            "low": row.low,
            "close": row.close,
            "turnover": row.turnover,
            "volume": row.volume,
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
    try:
        rows = get_index_candles(db, index_name, from_date, to_date)
    except NeonUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"Neon unavailable: {exc}") from exc

    if not rows and lo is not None:
        # The requested window misses local data — return an empty response
        # instead of the whole series (which makes the chart duplicate bars).
        return {"symbol": index_name, "bars": []}
    if not rows:
        raise HTTPException(status_code=404, detail=f"unknown index: {index_name}")

    volume_by_date = get_index_volume(db, index_name, [str(r[0]) for r in rows])
    candles = _index_candle_rows(rows, volume_by_date)
    if interval != "1D":
        candles = _resample_index_rows(candles, interval)
    if limit is not None:
        candles = candles[-limit:]
    return {"symbol": index_name, "bars": candles}


def _top_to_entry(row, fields):
    base = {
        "date": str(row[0]),
        "rank": row[1],
        "symbol": row[2],
        "company_name": row[3],
    }
    values = dict(zip(fields, row[4 : 4 + len(fields)]))
    o_open, o_high, o_low, o_close, o_volume, _, o_prev_close = row[4 + len(fields) :]
    for dst, value in {
        "open": o_open,
        "high": o_high,
        "low": o_low,
        "close": o_close,
        "volume": o_volume,
    }.items():
        if value is not None and dst not in values:
            values[dst] = value
    if o_prev_close is not None:
        close = values.get("close") or values.get("ltp")
        if close:
            values["change"] = float(close) - float(o_prev_close)
            values["change_percent"] = (float(close) / float(o_prev_close) - 1) * 100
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
    fields = TOP_KIND_COLUMNS.get(kind)
    if not fields:
        fields = ["volume", "ltp"] if kind == "volume" else None
    if not fields:
        raise HTTPException(status_code=404, detail=f"unknown kind: {kind}")

    try:
        rows = get_top(db, kind, date)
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
        rows = get_brokers(db, date)
        history = None if date else get_broker_history(db)
    except NeonUnavailable as exc:
        raise HTTPException(status_code=503, detail=f"Neon unavailable: {exc}") from exc

    if history:
        cumulative = {}
        for trade_date, code, name, purchase, sales, difference in history:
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
    for trade_date, rank, code, name, purchase, sales, total, difference in rows:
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