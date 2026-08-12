"""Intraday OHLCV candles built from stored live-market snapshots.

The unofficial NEPSE API does not expose true minute-level OHLCV. Like
nepse-quant-terminal, we poll the whole live market every ~15-30s, persist each
snapshot (LTP + cumulative trade quantity per symbol) to `market_quotes`, and
then bucket the snapshots into 1m/5m/15m candles on read.

Volume semantics: `total_trade_quantity` is cumulative for the session, so the
volume of a bucket is the positive diff between consecutive snapshots.

Only the current (or most recent) trading session is available — historical
intraday bars do not exist.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

import pandas as pd
from sqlalchemy import text

from ..database import engine

INTRADAY_INTERVALS = {"1m": "1min", "5m": "5min", "15m": "15min"}


def _nst_session_date(now_utc=None) -> str:
    """Today's NPT trading date as YYYY-MM-DD (NPT = UTC+5:45)."""
    now = now_utc or datetime.now(timezone.utc)
    return (now + pd.Timedelta(hours=5, minutes=45)).strftime("%Y-%m-%d")


def load_intraday_bars(
    symbol: str,
    interval: str = "5m",
    session_date: Optional[str] = None,
) -> dict:
    """Return {bars: [...], session_date, snapshots} for one symbol/session.

    Each bar: {time: "YYYY-MM-DD HH:MM", open, high, low, close, volume,
    turnover}. Empty bar list when no snapshots exist for the session.
    """
    bucket = INTRADAY_INTERVALS.get(interval, "5min")
    symbol = str(symbol or "").strip().upper()
    if not symbol:
        return {"bars": [], "session_date": None, "snapshots": 0}

    with engine.connect() as conn:
        target_date = session_date
        if target_date:
            probe = conn.execute(
                text(
                    """
                    SELECT COUNT(*) AS cnt FROM market_quotes
                    WHERE symbol = :symbol
                      AND date(datetime(fetched_at_utc, '+5 hours', '+45 minutes')) = :date
                    """
                ),
                {"symbol": symbol, "date": target_date},
            ).scalar()
            if not probe:
                target_date = None

        if not target_date:
            target_date = conn.execute(
                text(
                    """
                    SELECT MAX(date(datetime(fetched_at_utc, '+5 hours', '+45 minutes')))
                    FROM market_quotes WHERE symbol = :symbol
                    """
                ),
                {"symbol": symbol},
            ).scalar()

        if not target_date:
            return {"bars": [], "session_date": None, "snapshots": 0}

        raw = pd.read_sql_query(
            text(
                """
                SELECT fetched_at_utc, last_traded_price, close_price, total_trade_quantity
                FROM market_quotes
                WHERE symbol = :symbol
                  AND date(datetime(fetched_at_utc, '+5 hours', '+45 minutes')) = :date
                ORDER BY fetched_at_utc ASC
                """
            ),
            conn,
            params={"symbol": symbol, "date": target_date},
        )

    if raw.empty:
        return {"bars": [], "session_date": target_date, "snapshots": 0}

    rows = raw.copy()
    rows["price"] = pd.to_numeric(rows["last_traded_price"], errors="coerce")
    rows["close_price"] = pd.to_numeric(rows["close_price"], errors="coerce")
    rows["price"] = rows["price"].fillna(rows["close_price"])
    rows = rows[rows["price"] > 0]
    if rows.empty:
        return {"bars": [], "session_date": target_date, "snapshots": 0}

    rows["cum_qty"] = pd.to_numeric(rows["total_trade_quantity"], errors="coerce").ffill().fillna(0.0)
    rows["volume"] = rows["cum_qty"].diff().clip(lower=0).fillna(0.0)
    rows["ts_npt"] = pd.to_datetime(rows["fetched_at_utc"], utc=True) + pd.Timedelta(hours=5, minutes=45)
    rows["bucket"] = rows["ts_npt"].dt.floor(bucket).dt.tz_localize(None)

    bars = (
        rows.groupby("bucket", sort=True)
        .agg(
            open=("price", "first"),
            high=("price", "max"),
            low=("price", "min"),
            close=("price", "last"),
            volume=("volume", "sum"),
        )
        .reset_index()
        .rename(columns={"bucket": "time"})
    )

    # A coarse bucket collapsing sparse snapshots into one bar degrades the
    # chart — fall back to raw points so the session is still visible.
    if len(bars) < 2 and len(rows) >= 2:
        bars = pd.DataFrame(
            {
                "time": rows["ts_npt"].dt.tz_localize(None),
                "open": rows["price"],
                "high": rows["price"],
                "low": rows["price"],
                "close": rows["price"],
                "volume": rows["volume"],
            }
        )

    return {
        "bars": [
            {
                "time": row.time.strftime("%Y-%m-%d %H:%M"),
                "open": round(float(row.open), 2),
                "high": round(float(row.high), 2),
                "low": round(float(row.low), 2),
                "close": round(float(row.close), 2),
                "volume": int(row.volume),
            }
            for row in bars.itertuples(index=False)
        ],
        "session_date": target_date,
        "snapshots": int(len(rows)),
    }


def load_latest_snapshot_quotes(
    symbols: Optional[List[str]] = None,
    session_date: Optional[str] = None,
) -> dict:
    """Latest persisted market_quotes per symbol (fallback when the in-memory
    store is empty, e.g. the server restarted after market close)."""
    target = session_date or _nst_session_date()
    with engine.connect() as conn:
        sql = (
            """
            SELECT m.symbol, m.last_traded_price, m.previous_close,
                   m.percentage_change, m.total_trade_quantity, m.fetched_at_utc
            FROM market_quotes m
            JOIN (
                SELECT symbol, MAX(fetched_at_utc) AS max_fetched
                FROM market_quotes
                WHERE date(datetime(fetched_at_utc, '+5 hours', '+45 minutes')) = :date
                GROUP BY symbol
            ) latest ON latest.symbol = m.symbol AND latest.max_fetched = m.fetched_at_utc
            """
        )
        params: dict = {"date": target}
        if symbols:
            wanted = [str(s).strip().upper() for s in symbols if str(s).strip()]
            if wanted:
                sql += " AND m.symbol IN (" + ",".join(":sym_%d" % i for i in range(len(wanted))) + ")"
                params.update({f"sym_{i}": s for i, s in enumerate(wanted)})
        rows = conn.execute(text(sql), params).all()
    return {
        "session_date": target,
        "quotes": {
            r[0]: {
                "last_traded_price": r[1],
                "previous_close": r[2],
                "percentage_change": r[3],
                "total_trade_quantity": r[4],
                "fetched_at_utc": r[5],
            }
            for r in rows
        },
    }