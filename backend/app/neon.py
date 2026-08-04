"""Neon (Postgres) read layer.

Holds the connection plumbing, the two scalar queries the sync script and
crud layer both need, and the bulk exports used by the Neon -> SQLite sync
script. Per-entity reads (candles, breadth, top, brokers, ...) live in
app.crud, which falls back to raw Neon queries internally.
"""

import os
from pathlib import Path

from dotenv import load_dotenv
import psycopg

from .database import TOP_KIND_COLUMNS

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")

DATABASE_URL = os.environ.get("DATABASE_URL", "")

CONNECT_TIMEOUT = 5


class NeonUnavailable(Exception):
    pass


def _is_configured():
    return bool(DATABASE_URL)


def _connect():
    if not _is_configured():
        raise NeonUnavailable("DATABASE_URL not configured")
    conn = psycopg.connect(
        DATABASE_URL,
        connect_timeout=CONNECT_TIMEOUT,
    )
    conn.execute("SET statement_timeout = 15000")
    return conn


def _fetch_all(sql, params=None):
    try:
        with _connect() as conn, conn.cursor() as cur:
            cur.execute(sql, params or [])
            return cur.fetchall()
    except (psycopg.OperationalError, psycopg.ProgrammingError) as exc:
        raise NeonUnavailable(str(exc)) from exc


def get_symbols():
    rows = _fetch_all(
        "SELECT DISTINCT symbol FROM daily_price WHERE symbol IS NOT NULL AND symbol <> '' AND symbol <> 'N/A' ORDER BY symbol"
    )
    return [r[0] for r in rows]


def get_latest_trade_date():
    rows = _fetch_all("SELECT MAX(trade_date) FROM daily_price")
    return rows[0][0] if rows else None


def get_all_prices(cutoff=None, symbols=None):
    """Bulk OHLCV pull for the sync script."""
    sql = (
        "SELECT symbol, trade_date, open, high, low, close, volume, turnover, "
        "vwap, prev_close, transactions, avg_120_days, avg_180_days, "
        "week52_high, week52_low "
        "FROM daily_price"
    )
    params = []
    where = []
    if cutoff:
        where.append("trade_date >= %s")
        params.append(cutoff)
    if symbols:
        where.append(f"symbol = ANY(%s)")
        params.append(list(symbols))
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY symbol, trade_date"
    return _fetch_all(sql, params)


def get_all_indices():
    return _fetch_all(
        """
        SELECT trade_date, index_name, open, high, low, close,
               point_change, percent_change, turnover
        FROM indices
        ORDER BY trade_date, index_name
        """
    )


def get_all_market_summary():
    return _fetch_all(
        "SELECT trade_date, label, value FROM market_summary ORDER BY trade_date, label"
    )


_TOP_BULK_COLUMNS = {
    f"top_{kind}": f"trade_date, rank, symbol, company_name, {', '.join(cols)}"
    for kind, cols in TOP_KIND_COLUMNS.items()
}


def get_all_top(table):
    cols = _TOP_BULK_COLUMNS.get(table)
    if not cols:
        raise NeonUnavailable(f"unknown top table: {table}")
    return _fetch_all(f"SELECT {cols} FROM {table} ORDER BY trade_date, rank")


def get_all_brokers():
    return _fetch_all(
        """
        SELECT trade_date, rank, broker_code, broker_name,
               purchase_amount, sales_amount, total_amount, difference
        FROM top_brokers
        ORDER BY trade_date, rank
        """
    )