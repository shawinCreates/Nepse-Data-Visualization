import os
from pathlib import Path

from dotenv import load_dotenv
import psycopg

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


def is_available():
    try:
        with _connect() as conn:
            conn.execute("SELECT 1")
        return True
    except Exception:
        return False


def get_symbols():
    rows = _fetch_all(
        "SELECT DISTINCT symbol FROM daily_price WHERE symbol IS NOT NULL AND symbol <> '' AND symbol <> 'N/A' ORDER BY symbol"
    )
    return [r[0] for r in rows]


def get_candles(symbol, start=None, end=None):
    sql = (
        "SELECT trade_date, open, high, low, close, NULLIF(vwap, 0), volume, turnover, "
        "transactions, NULLIF(prev_close, 0), NULLIF(avg_120_days, 0), "
        "NULLIF(avg_180_days, 0), NULLIF(week52_high, 0), NULLIF(week52_low, 0) "
        "FROM daily_price WHERE symbol = %s"
    )
    params = [symbol]
    if start:
        params.append(start)
        sql += " AND trade_date >= %s"
    if end:
        params.append(end)
        sql += " AND trade_date <= %s"
    sql += " ORDER BY trade_date"
    return _fetch_all(sql, params)


def get_recent(symbol, limit=2):
    rows = _fetch_all(
        "SELECT trade_date, open, high, low, close, NULLIF(vwap, 0), volume, turnover, "
        "transactions, NULLIF(prev_close, 0), NULLIF(avg_120_days, 0), "
        "NULLIF(avg_180_days, 0), NULLIF(week52_high, 0), NULLIF(week52_low, 0) "
        "FROM daily_price WHERE symbol = %s ORDER BY trade_date DESC LIMIT %s",
        [symbol, limit],
    )
    return rows


def get_latest_all():
    return _fetch_all(
        """
        SELECT symbol, trade_date, close, prev_close, volume, turnover,
               transactions, avg_120_days, NULLIF(week52_high, 0), NULLIF(week52_low, 0)
        FROM daily_price
        WHERE trade_date = (SELECT MAX(trade_date) FROM daily_price)
        ORDER BY symbol
        """
    )


def get_latest_trade_date():
    rows = _fetch_all("SELECT MAX(trade_date) FROM daily_price")
    return rows[0][0] if rows else None


def get_indices():
    return _fetch_all(
        """
        SELECT trade_date, index_name, open, high, low, close,
               point_change, percent_change, turnover
        FROM indices
        ORDER BY trade_date, index_name
        """
    )


def get_market_summary(date=None):
    if date:
        return _fetch_all(
            "SELECT trade_date, label, value FROM market_summary WHERE trade_date = %s ORDER BY label",
            [date],
        )
    return _fetch_all(
        """
        SELECT trade_date, label, value FROM market_summary
        WHERE trade_date = (SELECT MAX(trade_date) FROM market_summary)
        ORDER BY label
        """
    )


TOP_COLUMNS = {
    "gainers": "trade_date, rank, symbol, company_name, close, change, change_percent",
    "losers": "trade_date, rank, symbol, company_name, close, change, change_percent",
    "turnovers": "trade_date, rank, symbol, company_name, turnover, ltp",
    "tradedshares": "trade_date, rank, symbol, company_name, volume, ltp",
    "transactions": "trade_date, rank, symbol, company_name, transactions, ltp",
}


def get_top(kind, date=None):
    cols = TOP_COLUMNS.get(kind)
    if not cols:
        raise NeonUnavailable(f"unknown top table: {kind}")
    if date:
        sql = f"SELECT {cols} FROM top_{kind} WHERE trade_date = %s ORDER BY rank"
        params = [date]
    else:
        sql = f"""
        SELECT {cols} FROM top_{kind}
        WHERE trade_date = (SELECT MAX(trade_date) FROM top_{kind})
        ORDER BY rank
        """
        params = []
    rows = _fetch_all(sql, params)
    return [_row_to_dict(cols.split(", "), r) for r in rows]


def get_brokers(date=None):
    if date:
        return _fetch_all(
            "SELECT trade_date, rank, broker_code, broker_name, purchase_amount, sales_amount, total_amount, difference FROM top_brokers WHERE trade_date = %s ORDER BY rank",
            [date],
        )
    return _fetch_all(
        """
        SELECT trade_date, rank, broker_code, broker_name, purchase_amount, sales_amount, total_amount, difference
        FROM top_brokers WHERE trade_date = (SELECT MAX(trade_date) FROM top_brokers) ORDER BY rank
        """
    )


def get_broker_history():
    return _fetch_all(
        """
        SELECT trade_date, broker_code, broker_name, purchase_amount, sales_amount, difference
        FROM top_brokers ORDER BY trade_date, broker_code
        """
    )


def _row_to_dict(cols, row):
    return {col: value for col, value in zip(cols, row)}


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


TOP_BULK_COLUMNS = {
    "top_gainers": "trade_date, rank, symbol, company_name, close, change, change_percent",
    "top_losers": "trade_date, rank, symbol, company_name, close, change, change_percent",
    "top_turnovers": "trade_date, rank, symbol, company_name, turnover, ltp",
    "top_tradedshares": "trade_date, rank, symbol, company_name, volume, ltp",
    "top_transactions": "trade_date, rank, symbol, company_name, transactions, ltp",
}


def get_all_top(table):
    cols = TOP_BULK_COLUMNS.get(table)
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


def get_breadth(date=None):
    if date is None:
        date = get_latest_trade_date()
    if date is None:
        raise NeonUnavailable("no data")
    rows = _fetch_all(
        """
        SELECT
            COUNT(*) FILTER (WHERE close > prev_close)  AS advancers,
            COUNT(*) FILTER (WHERE close < prev_close)  AS decliners,
            COUNT(*) FILTER (WHERE close = prev_close)  AS unchanged,
            COUNT(*) FILTER (WHERE close >= NULLIF(week52_high, 0)) AS at_52w_high,
            COUNT(*) FILTER (WHERE close <= NULLIF(week52_low, 0))  AS at_52w_low,
            COUNT(*) FILTER (WHERE close > avg_120_days) AS above_avg120,
            COUNT(*) FILTER (WHERE close > avg_180_days) AS above_avg180,
            COUNT(*)                                    AS total
        FROM daily_price WHERE trade_date = %s AND close IS NOT NULL AND prev_close IS NOT NULL
        """,
        [date],
    )
    r = rows[0]
    return {
        "date": str(date),
        "advancers": r[0],
        "decliners": r[1],
        "unchanged": r[2],
        "at_52w_high": r[3],
        "at_52w_low": r[4],
        "above_avg120": r[5],
        "above_avg180": r[6],
        "total": r[7],
    }


def get_market_indices_timeseries(index_name=None):
    if index_name:
        rows = _fetch_all(
            "SELECT trade_date, index_name, open, high, low, close, point_change, percent_change, turnover FROM indices WHERE index_name = %s ORDER BY trade_date",
            [index_name],
        )
    else:
        rows = _fetch_all(
            "SELECT trade_date, index_name, open, high, low, close, point_change, percent_change, turnover FROM indices ORDER BY trade_date, index_name"
        )
    return rows


def get_scanner(type_, limit=100, min_turnover=None):
    date = get_latest_trade_date()
    if date is None:
        raise NeonUnavailable("no data")
    clauses = {
        "breakout52": "close >= NULLIF(week52_high, 0)",
        "near_high52": "NULLIF(week52_high, 0) IS NOT NULL AND close >= NULLIF(week52_high, 0) * 0.98",
        "above_avg120": "NULLIF(avg_120_days, 0) IS NOT NULL AND close > NULLIF(avg_120_days, 0)",
        "below_avg180": "NULLIF(avg_180_days, 0) IS NOT NULL AND close < NULLIF(avg_180_days, 0)",
        "liquidity": "turnover IS NOT NULL",
    }
    cond = clauses.get(type_)
    if not cond:
        raise NeonUnavailable(f"unknown scan type: {type_}")
    sql = (
        "SELECT symbol, close, prev_close, volume, turnover, transactions, "
        "NULLIF(avg_120_days, 0), NULLIF(avg_180_days, 0), NULLIF(week52_high, 0), NULLIF(week52_low, 0) "
        "FROM daily_price WHERE trade_date = %s AND close IS NOT NULL AND " + cond
    )
    params = [date]
    if min_turnover:
        params.append(min_turnover)
        sql += " AND turnover >= %s"
    sql += " ORDER BY turnover DESC NULLS LAST LIMIT %s"
    params.append(limit)
    return _fetch_all(sql, params)
