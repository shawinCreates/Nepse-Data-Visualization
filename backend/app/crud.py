from sqlalchemy import func
from sqlalchemy import text

from .models import DailyPrice


def get_symbols(db):
    rows = db.execute(
        text(
            """
            SELECT DISTINCT symbol FROM ohlcv
            WHERE symbol <> 'N/A'
              AND date = (SELECT MAX(date) FROM ohlcv WHERE symbol <> 'N/A')
            ORDER BY symbol
            """
        )
    ).all()

    return [r[0] for r in rows]


def search_symbols(db, q: str):
    rows = db.execute(
        text(
            """
            SELECT DISTINCT symbol FROM ohlcv
            WHERE symbol <> 'N/A'
              AND symbol LIKE '%' || :q || '%'
              AND date = (SELECT MAX(date) FROM ohlcv WHERE symbol <> 'N/A')
            ORDER BY symbol
            LIMIT 20
            """
        ),
        {"q": q},
    ).all()

    return [r[0] for r in rows]


def get_latest(db, symbol: str):
    return (
        db.query(DailyPrice)
        .filter(
            DailyPrice.symbol == symbol
        )
        .order_by(
            DailyPrice.date.desc()
        )
        .first()
    )


def get_recent(db, symbol: str, limit: int = 2):
    return (
        db.query(DailyPrice)
        .filter(
            DailyPrice.symbol == symbol
        )
        .order_by(
            DailyPrice.date.desc()
        )
        .limit(limit)
        .all()
    )


def get_recent_candles(db, symbol: str, limit: int = 20):
    rows = (
        db.query(DailyPrice)
        .filter(DailyPrice.symbol == symbol)
        .order_by(DailyPrice.date.desc())
        .limit(limit)
        .all()
    )
    return list(reversed(rows))


def get_candles(
    db,
    symbol: str,
    start=None,
    end=None,
):
    query = (
        db.query(DailyPrice)
        .filter(
            DailyPrice.symbol == symbol
        )
    )

    if start:
        query = query.filter(
            DailyPrice.date >= start
        )

    if end:
        query = query.filter(
            DailyPrice.date <= end
        )

    return (
        query.order_by(
            DailyPrice.date
        )
        .all()
    )


def clamp_window(start, end, lo, hi):
    """Narrow a request window to the stored [lo, hi] range.

    `start`/`end` may be date objects (FastAPI params); stored bounds are
    YYYY-MM-DD strings. Returns (clamped_start, clamped_end) or (None, None)
    when the window does not overlap the stored data at all.
    """
    if lo is None or hi is None:
        return None, None
    from_ = start.isoformat() if start is not None else lo
    to_ = end.isoformat() if end is not None else hi
    from_ = max(from_, lo)
    to_ = min(to_, hi)
    if from_ > to_:
        return None, None
    return from_, to_


def get_candles_range(db, symbol: str):
    """Earliest and latest stored trade date for a symbol, or (None, None)."""
    row = db.execute(
        text("SELECT MIN(date), MAX(date) FROM ohlcv WHERE symbol = :symbol"),
        {"symbol": symbol},
    ).first()
    return (row[0], row[1]) if row else (None, None)


def get_index_candles_range(db, index_name: str):
    """Earliest and latest stored trade date for an index, or (None, None)."""
    row = db.execute(
        text(
            "SELECT MIN(trade_date), MAX(trade_date) FROM indices "
            "WHERE index_name = :index_name"
        ),
        {"index_name": index_name},
    ).first()
    return (row[0], row[1]) if row else (None, None)


# ---------------------------------------------------------------------------
# SQLite-first (primary) read layer. All dates are stored as TEXT (YYYY-MM-DD).
# ---------------------------------------------------------------------------

def get_latest_trade_date_local(db):
    row = db.execute(
        text("SELECT MAX(date) FROM ohlcv WHERE symbol <> 'N/A'")
    ).first()
    return row[0] if row else None


def get_latest_all_local(db):
    """One row per symbol for the latest recorded session, using the stored prev_close."""
    return db.execute(
        text(
            """
            SELECT symbol, date, close, prev_close AS previous_close, volume, turnover,
                   transactions, avg_120_days, week52_high, week52_low
            FROM ohlcv
            WHERE date = (SELECT MAX(date) FROM ohlcv WHERE symbol <> 'N/A')
              AND symbol <> 'N/A'
            ORDER BY symbol
            """
        )
    ).all()


def get_latest_local(db, symbol, limit=2):
    return db.execute(
        text(
            """
            SELECT date, open, high, low, close, vwap, volume, turnover,
                   transactions, prev_close, avg_120_days, avg_180_days,
                   week52_high, week52_low
            FROM ohlcv
            WHERE symbol = :symbol
            ORDER BY date DESC
            LIMIT :limit
            """
        ),
        {"symbol": symbol, "limit": limit},
    ).all()


def get_breadth_local(db, date=None):
    if date is None:
        date = get_latest_trade_date_local(db)
    if date is None:
        return None
    row = db.execute(
        text(
            """
            SELECT
                SUM(CASE WHEN close > prev_close THEN 1 ELSE 0 END) AS advancers,
                SUM(CASE WHEN close < prev_close THEN 1 ELSE 0 END) AS decliners,
                SUM(CASE WHEN close = prev_close THEN 1 ELSE 0 END) AS unchanged,
                SUM(CASE WHEN close >= NULLIF(week52_high, 0) THEN 1 ELSE 0 END) AS at_52w_high,
                SUM(CASE WHEN close <= NULLIF(week52_low, 0) THEN 1 ELSE 0 END) AS at_52w_low,
                SUM(CASE WHEN close > avg_120_days THEN 1 ELSE 0 END) AS above_avg120,
                SUM(CASE WHEN close > avg_180_days THEN 1 ELSE 0 END) AS above_avg180,
                COUNT(*) AS total
            FROM ohlcv
            WHERE date = :date AND close IS NOT NULL AND prev_close IS NOT NULL
            """
        ),
        {"date": date},
    ).first()
    return {
        "date": str(date),
        "advancers": row.advancers or 0,
        "decliners": row.decliners or 0,
        "unchanged": row.unchanged or 0,
        "at_52w_high": row.at_52w_high or 0,
        "at_52w_low": row.at_52w_low or 0,
        "above_avg120": row.above_avg120 or 0,
        "above_avg180": row.above_avg180 or 0,
        "total": row.total or 0,
    }


def get_market_summary_local(db, date=None):
    if date:
        return db.execute(
            text("SELECT trade_date, label, value FROM market_summary WHERE trade_date = :date ORDER BY label"),
            {"date": date},
        ).all()
    return db.execute(
        text(
            """
            SELECT trade_date, label, value FROM market_summary
            WHERE trade_date = (SELECT MAX(trade_date) FROM market_summary)
            ORDER BY label
            """
        )
    ).all()


def get_indices_local(db):
    return db.execute(
        text(
            """
            SELECT trade_date, index_name, open, high, low, close,
                   point_change, percent_change, turnover
            FROM indices
            ORDER BY trade_date, index_name
            """
        )
    ).all()


def get_index_candles_local(db, index_name, start=None, end=None):
    sql = (
        "SELECT trade_date, open, high, low, close, point_change, percent_change, turnover "
        "FROM indices WHERE index_name = :index_name"
    )
    params = {"index_name": index_name}
    if start:
        sql += " AND trade_date >= :start"
        params["start"] = start
    if end:
        sql += " AND trade_date <= :end"
        params["end"] = end
    sql += " ORDER BY trade_date"
    return db.execute(text(sql), params).all()


def get_index_summary_local(db):
    return db.execute(
        text(
            """
            SELECT index_name, trade_date, close, point_change, percent_change, turnover
            FROM indices
            WHERE (index_name, trade_date) IN (
                SELECT index_name, MAX(trade_date) FROM indices GROUP BY index_name
            )
            ORDER BY index_name
            """
        )
    ).all()


TOP_LOCAL_COLUMNS = {
    "gainers": "t.close, t.change, t.change_percent",
    "losers": "t.close, t.change, t.change_percent",
    "turnovers": "t.turnover, t.ltp",
    "tradedshares": "t.volume, t.ltp",
    "transactions": "t.transactions, t.ltp",
}


def get_top_local(db, kind, date=None):
    cols = TOP_LOCAL_COLUMNS.get(kind)
    if not cols:
        return None
    sql = (
        f"SELECT t.trade_date, t.rank, t.symbol, t.company_name, {cols}, "
        "o.open AS ohlcv_open, o.high AS ohlcv_high, o.low AS ohlcv_low, "
        "o.close AS ohlcv_close, o.volume AS ohlcv_volume, o.turnover AS ohlcv_turnover, "
        "o.prev_close AS ohlcv_prev_close "
        f"FROM top_{kind} t "
        "LEFT JOIN ohlcv o ON o.symbol = t.symbol AND o.date = t.trade_date "
    )
    params = {}
    if date:
        sql += "WHERE t.trade_date = :date "
        params["date"] = date
    else:
        sql += "WHERE t.trade_date = (SELECT MAX(trade_date) FROM top_{}) ".format(kind)
    sql += "ORDER BY t.rank"
    return db.execute(text(sql), params).all()


def get_brokers_local(db, date=None):
    if date:
        return db.execute(
            text(
                """
                SELECT trade_date, rank, broker_code, broker_name,
                       purchase_amount, sales_amount, total_amount, difference
                FROM top_brokers WHERE trade_date = :date ORDER BY rank
                """
            ),
            {"date": date},
        ).all()
    return db.execute(
        text(
            """
            SELECT trade_date, rank, broker_code, broker_name,
                   purchase_amount, sales_amount, total_amount, difference
            FROM top_brokers
            WHERE trade_date = (SELECT MAX(trade_date) FROM top_brokers)
            ORDER BY rank
            """
        )
    ).all()


def get_broker_history_local(db):
    return db.execute(
        text(
            """
            SELECT trade_date, broker_code, broker_name,
                   purchase_amount, sales_amount, difference
            FROM top_brokers ORDER BY trade_date, broker_code
            """
        )
    ).all()


def get_scanner_local(db, type_, limit=100, min_turnover=None):
    date = get_latest_trade_date_local(db)
    if date is None:
        return None
    clauses = {
        "breakout52": "close >= NULLIF(week52_high, 0)",
        "near_high52": "NULLIF(week52_high, 0) IS NOT NULL AND close >= NULLIF(week52_high, 0) * 0.98",
        "above_avg120": "NULLIF(avg_120_days, 0) IS NOT NULL AND close > NULLIF(avg_120_days, 0)",
        "below_avg180": "NULLIF(avg_180_days, 0) IS NOT NULL AND close < NULLIF(avg_180_days, 0)",
        "liquidity": "turnover IS NOT NULL",
    }
    cond = clauses.get(type_)
    if not cond:
        return None
    sql = (
        "SELECT symbol, close, prev_close, volume, turnover, transactions, "
        "NULLIF(avg_120_days, 0), NULLIF(avg_180_days, 0), NULLIF(week52_high, 0), NULLIF(week52_low, 0) "
        "FROM ohlcv WHERE date = :date AND close IS NOT NULL AND " + cond
    )
    params = {"date": date}
    if min_turnover is not None:
        params["min_turnover"] = min_turnover
        sql += " AND turnover >= :min_turnover"
    sql += " ORDER BY turnover DESC LIMIT :limit"
    params["limit"] = limit
    return db.execute(text(sql), params).all()