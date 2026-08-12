"""Unified read layer: SQLite-first with a Neon fallback.

Each public function returns rows in a canonical tuple order (see the
column constants in app.database) regardless of which backend served the
query, so callers never branch on the source. Functions raise
NeonUnavailable only when local data is absent AND the Neon fallback also
fails; connection errors on a populated local DB never surface.
"""

from sqlalchemy import text

from .database import (
    BROKERS_COLUMNS,
    BROKER_HISTORY_COLUMNS,
    TOP_KIND_COLUMNS,
)
from .models import DailyPrice

# kind -> table. "volume" is an alias for the top_tradedshares table so the
# API can serve top 10 volume without the SQLite/Neon pipelines knowing it.
KIND_TO_TABLE = {
    "gainers": "top_gainers",
    "losers": "top_losers",
    "turnovers": "top_turnovers",
    "tradedshares": "top_tradedshares",
    "transactions": "top_transactions",
    "volume": "top_tradedshares",
}
from .neon import (
    NeonUnavailable,
    _fetch_all,
    get_latest_trade_date as _neon_latest_trade_date,
    get_symbols as _neon_symbols,
)

# Ordering of the ohlcv/daily_price 14-value rows shared by candles and quotes.
_OHLCV_ROW_SELECT = (
    "date, open, high, low, close, vwap, volume, turnover, "
    "transactions, prev_close, avg_120_days, avg_180_days, week52_high, week52_low"
)
_OHLCV_NEON_ROW_SELECT = (
    "trade_date, open, high, low, close, NULLIF(vwap, 0), volume, turnover, "
    "transactions, NULLIF(prev_close, 0), NULLIF(avg_120_days, 0), "
    "NULLIF(avg_180_days, 0), NULLIF(week52_high, 0), NULLIF(week52_low, 0)"
)


# ---------------------------------------------------------------------------
# Symbols
# ---------------------------------------------------------------------------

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
    if rows:
        return [r[0] for r in rows]
    try:
        return _neon_symbols()
    except NeonUnavailable:
        return []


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


# ---------------------------------------------------------------------------
# Quotes
# ---------------------------------------------------------------------------

# Canonical order: (symbol, date, close, prev_close, volume, turnover,
# transactions, avg_120_days, week52_high, week52_low)
def get_latest_all(db):
    rows = db.execute(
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
    if rows:
        return rows
    try:
        return _fetch_all(
            """
            SELECT symbol, trade_date, close, prev_close, volume, turnover,
                   transactions, avg_120_days, week52_high, week52_low
            FROM daily_price
            WHERE trade_date = (SELECT MAX(trade_date) FROM daily_price)
            ORDER BY symbol
            """
        )
    except NeonUnavailable:
        return []


# Canonical order: (date, open, high, low, close, vwap, volume, turnover,
# transactions, prev_close, avg_120_days, avg_180_days, week52_high, week52_low)
def get_latest(db, symbol: str, limit: int = 2):
    rows = db.execute(
        text(
            f"""
            SELECT {_OHLCV_ROW_SELECT} FROM ohlcv
            WHERE symbol = :symbol
            ORDER BY date DESC
            LIMIT :limit
            """
        ),
        {"symbol": symbol, "limit": limit},
    ).all()
    if rows:
        return rows
    try:
        return _fetch_all(
            f"""
            SELECT {_OHLCV_NEON_ROW_SELECT} FROM daily_price
            WHERE symbol = %s ORDER BY trade_date DESC LIMIT %s
            """,
            [symbol, limit],
        )
    except NeonUnavailable:
        return []


def get_recent_candles(db, symbol: str, limit: int = 20):
    rows = (
        db.query(DailyPrice)
        .filter(DailyPrice.symbol == symbol)
        .order_by(DailyPrice.date.desc())
        .limit(limit)
        .all()
    )
    return list(reversed(rows))


# ---------------------------------------------------------------------------
# Candles (ohlcv — same 14-value row order as get_latest)
# ---------------------------------------------------------------------------

def _candles_local(db, symbol, start=None, end=None):
    sql = f"SELECT {_OHLCV_ROW_SELECT} FROM ohlcv WHERE symbol = :symbol"
    params = {"symbol": symbol}
    if start:
        sql += " AND date >= :start"
        params["start"] = start
    if end:
        sql += " AND date <= :end"
        params["end"] = end
    sql += " ORDER BY date"
    return db.execute(text(sql), params).all()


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


def get_candles(db, symbol: str, start=None, end=None):
    rows = _candles_local(db, symbol, start, end)
    if rows:
        return rows
    known_local = (
        db.execute(
            text("SELECT 1 FROM ohlcv WHERE symbol = :symbol LIMIT 1"),
            {"symbol": symbol},
        ).first()
        is not None
    )
    if known_local:
        # The requested window misses local data (e.g. the widget's loadMore
        # scrolls past the earliest stored bar). Clamp the window to the
        # stored range instead of dumping the whole history.
        lo, hi = get_candles_range(db, symbol)
        clamped_from, clamped_to = clamp_window(start, end, lo, hi)
        if clamped_from is None:
            return []
        return _candles_local(db, symbol, clamped_from, clamped_to)
    try:
        sql = f"SELECT {_OHLCV_NEON_ROW_SELECT} FROM daily_price WHERE symbol = %s"
        params = [symbol]
        if start:
            params.append(start)
            sql += " AND trade_date >= %s"
        if end:
            params.append(end)
            sql += " AND trade_date <= %s"
        sql += " ORDER BY trade_date"
        return _fetch_all(sql, params)
    except NeonUnavailable:
        return []


# ---------------------------------------------------------------------------
# Market
# ---------------------------------------------------------------------------

def get_latest_trade_date(db):
    row = db.execute(
        text("SELECT MAX(date) FROM ohlcv WHERE symbol <> 'N/A'")
    ).first()
    if row and row[0]:
        return row[0]
    try:
        return _neon_latest_trade_date()
    except NeonUnavailable:
        raise


def get_breadth(db, date=None):
    if date is None:
        date = get_latest_trade_date(db)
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
            """,
        ),
        {"date": date},
    ).first()
    if row is not None:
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
    try:
        date = _neon_latest_trade_date() if date is None else date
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
    except NeonUnavailable:
        raise


def get_market_summary(db, date=None):
    if date:
        rows = db.execute(
            text("SELECT trade_date, label, value FROM market_summary WHERE trade_date = :date ORDER BY label"),
            {"date": date},
        ).all()
    else:
        rows = db.execute(
            text(
                """
                SELECT trade_date, label, value FROM market_summary
                WHERE trade_date = (SELECT MAX(trade_date) FROM market_summary)
                ORDER BY label
                """
            )
        ).all()
    if rows:
        return rows
    try:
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
    except NeonUnavailable:
        raise


# Canonical order: INDICES_COLUMNS (trade_date, index_name, open, high, low,
# close, point_change, percent_change, turnover)
def get_indices(db):
    rows = db.execute(
        text(
            """
            SELECT trade_date, index_name, open, high, low, close,
                   point_change, percent_change, turnover
            FROM indices
            ORDER BY trade_date, index_name
            """
        )
    ).all()
    if rows:
        return rows
    try:
        return _fetch_all(
            """
            SELECT trade_date, index_name, open, high, low, close,
                   point_change, percent_change, turnover
            FROM indices
            ORDER BY trade_date, index_name
            """
        )
    except NeonUnavailable:
        raise


def get_index_candles_range(db, index_name: str):
    """Earliest and latest stored trade date for an index, or (None, None)."""
    row = db.execute(
        text(
            "SELECT MIN(trade_date), MAX(trade_date) FROM indices "
            "WHERE index_name = :index_name COLLATE NOCASE"
        ),
        {"index_name": index_name},
    ).first()
    return (row[0], row[1]) if row else (None, None)


# Canonical order: (trade_date, open, high, low, close, point_change,
# percent_change, turnover)
def get_index_candles(db, index_name: str, start=None, end=None):
    lo, hi = get_index_candles_range(db, index_name)
    rows = _index_candles_local(db, index_name, start, end)
    if not rows and (start is not None or end is not None) and lo is not None:
        clamped_from, clamped_to = clamp_window(start, end, lo, hi)
        if clamped_from is not None:
            rows = _index_candles_local(db, index_name, clamped_from, clamped_to)
    if lo is not None:
        return rows
    try:
        sql = (
            "SELECT trade_date, open, high, low, close, point_change, "
            "percent_change, turnover FROM indices WHERE index_name = %s"
        )
        params = [index_name]
        if start:
            params.append(start)
            sql += " AND trade_date >= %s"
        if end:
            params.append(end)
            sql += " AND trade_date <= %s"
        sql += " ORDER BY trade_date"
        return _fetch_all(sql, params)
    except NeonUnavailable:
        raise


def _index_candles_local(db, index_name, start=None, end=None):
    sql = (
        "SELECT trade_date, open, high, low, close, point_change, percent_change, turnover "
        "FROM indices WHERE index_name = :index_name COLLATE NOCASE"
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


# Canonical order: (index_name, trade_date, open, high, low, close,
# point_change, percent_change, turnover). Local data only.
def get_index_summary(db):
    return db.execute(
        text(
            """
            SELECT index_name, trade_date, open, high, low, close, point_change, percent_change, turnover
            FROM indices
            WHERE (index_name, trade_date) IN (
                SELECT index_name, MAX(trade_date) FROM indices GROUP BY index_name
            )
            ORDER BY index_name
            """
        )
    ).all()


def get_index_volume(db, index_name: str, dates=None):
    """traded-shares volume for an index on the given dates.

    Meta indices (NEPSE, Float, ...) carry the whole market's traded shares
    from the session summary; sector sub-indices sum the volumes of their
    constituent stocks via the securities catalog. Returns {date: volume}.
    """
    from .services.securities import META_INDEX_NAMES, SECTOR_GROUP_BY_INDEX

    if index_name in META_INDEX_NAMES:
        rows = db.execute(
            text(
                """
                SELECT trade_date, value FROM market_summary
                WHERE label = 'Total Traded Shares'
                  AND trade_date = (SELECT MAX(trade_date) FROM market_summary)
                """
            )
        ).all() if not dates else db.execute(
            text(
                f"""
                SELECT trade_date, value FROM market_summary
                WHERE label = 'Total Traded Shares'
                  AND trade_date IN ({",".join(":d%d" % i for i in range(len(dates)))})
                """
            ),
            {f"d{i}": d for i, d in enumerate(dates)},
        ).all()
        out = {}
        for trade_date, value in rows:
            try:
                out[str(trade_date)] = float(str(value).replace(",", ""))
            except (TypeError, ValueError):
                pass
        return out

    group = SECTOR_GROUP_BY_INDEX.get(index_name)
    if not group:
        return {}

    symbols = [
        r[0]
        for r in db.execute(
            text(
                """
                SELECT symbol FROM securities
                WHERE category = 'stock' AND sector = :group
                """
            ),
            {"group": group},
        ).all()
    ]
    if not symbols:
        return {}

    params = {f"s{i}": s for i, s in enumerate(symbols)}
    if dates:
        params.update({f"d{i}": d for i, d in enumerate(dates)})
    rows = db.execute(
        text(
            f"""
            SELECT date, SUM(volume) AS vol FROM ohlcv
            WHERE symbol IN ({",".join(":s%d" % i for i in range(len(symbols)))})
              {f"AND date IN ({','.join(':d%d' % i for i in range(len(dates)))})" if dates else ""}
            GROUP BY date
            """
        ),
        params,
    ).all()
    return {str(d): float(v) if v is not None else 0.0 for d, v in rows}


def load_analysis_rows(db, symbol: str):
    """Candle rows in the unified 14-tuple order for analysis/patterns.

    Stocks read straight from `ohlcv`; index and sub-index names (including
    canonical names of live sectors) are served from the `indices` table with
    a derived volume column and prev_close from the prior bar, so the whole
    indicator/pattern pipeline works on every chartable series.
    """
    from .services.securities import is_index_symbol

    rows = get_candles(db, symbol)
    if rows or not is_index_symbol(symbol):
        return rows

    index_rows = _index_candles_local(db, symbol)
    if not index_rows:
        return []
    dates = [str(r[0]) for r in index_rows]
    volume_by_date = get_index_volume(db, symbol, dates)
    out = []
    prev_close = None
    for trade_date, open_, high, low, close, _pt, _pct, turnover in index_rows:
        out.append(
            (
                trade_date,
                open_ if open_ is not None else close,
                high if high is not None else close,
                low if low is not None else close,
                close,
                None,  # vwap
                volume_by_date.get(str(trade_date), 0),  # volume
                turnover,
                None,  # transactions
                prev_close,
                None,
                None,
                None,
                None,
            )
        )
        prev_close = close
    return out


# Canonical order: (trade_date, rank, symbol, company_name, *kind_fields,
# ohlcv_open, ohlcv_high, ohlcv_low, ohlcv_close, ohlcv_volume,
# ohlcv_turnover, ohlcv_prev_close) — 13 values
def get_top(db, kind, date=None):
    cols = TOP_KIND_COLUMNS.get(kind)
    if not cols:
        cols = ["volume", "ltp"] if kind == "volume" else None
    if not cols:
        raise NeonUnavailable(f"unknown top table: {kind}")
    kind_sql = ", ".join(f"t.{col}" for col in cols)
    table = KIND_TO_TABLE.get(kind, f"top_{kind}")
    if date:
        rows = db.execute(
            text(
                f"""
                SELECT t.trade_date, t.rank, t.symbol, t.company_name, {kind_sql},
                       o.open AS ohlcv_open, o.high AS ohlcv_high, o.low AS ohlcv_low,
                       o.close AS ohlcv_close, o.volume AS ohlcv_volume,
                       o.turnover AS ohlcv_turnover, o.prev_close AS ohlcv_prev_close
                FROM {table} t
                LEFT JOIN ohlcv o ON o.symbol = t.symbol AND o.date = t.trade_date
                WHERE t.trade_date = :date
                ORDER BY t.rank
                """
            ),
            {"date": date},
        ).all()
    else:
        rows = db.execute(
            text(
                f"""
                SELECT t.trade_date, t.rank, t.symbol, t.company_name, {kind_sql},
                       o.open AS ohlcv_open, o.high AS ohlcv_high, o.low AS ohlcv_low,
                       o.close AS ohlcv_close, o.volume AS ohlcv_volume,
                       o.turnover AS ohlcv_turnover, o.prev_close AS ohlcv_prev_close
                FROM {table} t
                LEFT JOIN ohlcv o ON o.symbol = t.symbol AND o.date = t.trade_date
                WHERE t.trade_date = (SELECT MAX(trade_date) FROM {table})
                ORDER BY t.rank
                """
            )
        ).all()
    if rows:
        return rows
    try:
        if date:
            return _fetch_all(
                f"""SELECT t.trade_date, t.rank, t.symbol, t.company_name, {kind_sql},
                       o.open, o.high, o.low, o.close, o.volume, o.turnover, o.prev_close
                    FROM {table} t
                    LEFT JOIN daily_price o ON o.symbol = t.symbol AND o.trade_date = t.trade_date
                    WHERE t.trade_date = %s ORDER BY t.rank""",
                [date],
            )
        return _fetch_all(
            f"""SELECT t.trade_date, t.rank, t.symbol, t.company_name, {kind_sql},
                   o.open, o.high, o.low, o.close, o.volume, o.turnover, o.prev_close
                FROM {table} t
                LEFT JOIN daily_price o ON o.symbol = t.symbol AND o.trade_date = t.trade_date
                WHERE t.trade_date = (SELECT MAX(trade_date) FROM {table})
                ORDER BY t.rank"""
        )
    except NeonUnavailable:
        raise


# Canonical order: BROKERS_COLUMNS
def get_brokers(db, date=None):
    if date:
        rows = db.execute(
            text(
                f"""
                SELECT {", ".join(BROKERS_COLUMNS)} FROM top_brokers
                WHERE trade_date = :date ORDER BY rank
                """
            ),
            {"date": date},
        ).all()
    else:
        rows = db.execute(
            text(
                f"""
                SELECT {", ".join(BROKERS_COLUMNS)} FROM top_brokers
                WHERE trade_date = (SELECT MAX(trade_date) FROM top_brokers)
                ORDER BY rank
                """
            )
        ).all()
    if rows:
        return rows
    try:
        if date:
            return _fetch_all(
                f"""
                SELECT {", ".join(BROKERS_COLUMNS)} FROM top_brokers
                WHERE trade_date = %s ORDER BY rank
                """,
                [date],
            )
        return _fetch_all(
            f"""
            SELECT {", ".join(BROKERS_COLUMNS)} FROM top_brokers
            WHERE trade_date = (SELECT MAX(trade_date) FROM top_brokers)
            ORDER BY rank
            """
        )
    except NeonUnavailable:
        raise


# Canonical order: BROKER_HISTORY_COLUMNS
def get_broker_history(db):
    rows = db.execute(
        text(
            f"""
            SELECT {", ".join(BROKER_HISTORY_COLUMNS)} FROM top_brokers
            ORDER BY trade_date, broker_code
            """
        )
    ).all()
    if rows:
        return rows
    try:
        return _fetch_all(
            f"""
            SELECT {", ".join(BROKER_HISTORY_COLUMNS)} FROM top_brokers
            ORDER BY trade_date, broker_code
            """
        )
    except NeonUnavailable:
        raise