from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

BASE_DIR = Path(__file__).resolve().parents[2]
DB_PATH = BASE_DIR / "Data" / "database" / "nepse.db"

DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)

Base = declarative_base()

# Columns added to ohlcv after the initial schema (kept in sync with models.py)
OHLCV_EXTRA_COLUMNS = [
    "vwap REAL",
    "prev_close REAL",
    "transactions REAL",
    "avg_120_days REAL",
    "avg_180_days REAL",
    "week52_high REAL",
    "week52_low REAL",
]

MARKET_TABLES = {
    "indices": """
        CREATE TABLE IF NOT EXISTS indices (
            trade_date TEXT NOT NULL,
            index_name TEXT NOT NULL,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            point_change REAL,
            percent_change REAL,
            turnover REAL,
            PRIMARY KEY (trade_date, index_name)
        )
    """,
    "market_summary": """
        CREATE TABLE IF NOT EXISTS market_summary (
            trade_date TEXT NOT NULL,
            label TEXT NOT NULL,
            value TEXT,
            PRIMARY KEY (trade_date, label)
        )
    """,
    "top_gainers": """
        CREATE TABLE IF NOT EXISTS top_gainers (
            trade_date TEXT NOT NULL,
            rank INTEGER NOT NULL,
            symbol TEXT,
            company_name TEXT,
            close REAL,
            change REAL,
            change_percent REAL,
            PRIMARY KEY (trade_date, rank)
        )
    """,
    "top_losers": """
        CREATE TABLE IF NOT EXISTS top_losers (
            trade_date TEXT NOT NULL,
            rank INTEGER NOT NULL,
            symbol TEXT,
            company_name TEXT,
            close REAL,
            change REAL,
            change_percent REAL,
            PRIMARY KEY (trade_date, rank)
        )
    """,
    "top_turnovers": """
        CREATE TABLE IF NOT EXISTS top_turnovers (
            trade_date TEXT NOT NULL,
            rank INTEGER NOT NULL,
            symbol TEXT,
            company_name TEXT,
            turnover REAL,
            ltp REAL,
            PRIMARY KEY (trade_date, rank)
        )
    """,
    "top_tradedshares": """
        CREATE TABLE IF NOT EXISTS top_tradedshares (
            trade_date TEXT NOT NULL,
            rank INTEGER NOT NULL,
            symbol TEXT,
            company_name TEXT,
            volume REAL,
            ltp REAL,
            PRIMARY KEY (trade_date, rank)
        )
    """,
    "top_transactions": """
        CREATE TABLE IF NOT EXISTS top_transactions (
            trade_date TEXT NOT NULL,
            rank INTEGER NOT NULL,
            symbol TEXT,
            company_name TEXT,
            transactions REAL,
            ltp REAL,
            PRIMARY KEY (trade_date, rank)
        )
    """,
    "top_brokers": """
        CREATE TABLE IF NOT EXISTS top_brokers (
            trade_date TEXT NOT NULL,
            rank INTEGER NOT NULL,
            broker_code TEXT,
            broker_name TEXT,
            purchase_amount REAL,
            sales_amount REAL,
            total_amount REAL,
            difference REAL,
            PRIMARY KEY (trade_date, rank)
        )
    """,
    "holdings": """
        CREATE TABLE IF NOT EXISTS holdings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            quantity REAL NOT NULL,
            avg_price REAL NOT NULL,
            buy_date TEXT,
            note TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """,
    "order_alerts": """
        CREATE TABLE IF NOT EXISTS order_alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            side TEXT NOT NULL CHECK (side IN ('buy','sell')),
            target_price REAL NOT NULL,
            quantity REAL,
            near_pct REAL NOT NULL DEFAULT 1.0,
            status TEXT NOT NULL DEFAULT 'active'
                CHECK (status IN ('active','triggered','dismissed')),
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            triggered_at TEXT,
            trigger_price REAL
        )
    """,
    "screener_cache": """
        CREATE TABLE IF NOT EXISTS screener_cache (
            cache_key TEXT PRIMARY KEY,
            payload TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """,
    "market_quotes": """
        CREATE TABLE IF NOT EXISTS market_quotes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            security_id TEXT,
            security_name TEXT,
            last_traded_price REAL,
            close_price REAL,
            previous_close REAL,
            percentage_change REAL,
            total_trade_quantity REAL,
            source TEXT,
            fetched_at_utc TEXT NOT NULL
        )
    """,
    "market_status_snapshots": """
        CREATE TABLE IF NOT EXISTS market_status_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            is_open INTEGER,
            status_text TEXT,
            as_of TEXT,
            fetched_at_utc TEXT NOT NULL
        )
    """,
    "live_indices": """
        CREATE TABLE IF NOT EXISTS live_indices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            index_name TEXT NOT NULL,
            value REAL,
            open REAL,
            high REAL,
            low REAL,
            change REAL,
            change_pct REAL,
            fetched_at_utc TEXT NOT NULL
        )
    """,
    "securities": """
        CREATE TABLE IF NOT EXISTS securities (
            symbol TEXT PRIMARY KEY,
            name TEXT,
            category TEXT NOT NULL
                CHECK (category IN ('stock', 'index', 'subindex')),
            sector TEXT,
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """,
}


# Canonical column orders shared by the SQLite and Neon read layers
# (app.crud, app.neon, backend/scripts/sync_neon_to_sqlite.py).
# Rows returned by crud functions are tuples in these orders regardless
# of which backend served the query.
OHLCV_COLUMNS = [
    "symbol", "date", "open", "high", "low", "close", "volume", "turnover",
    "vwap", "prev_close", "transactions", "avg_120_days", "avg_180_days",
    "week52_high", "week52_low",
]

INDICES_COLUMNS = [
    "trade_date", "index_name", "open", "high", "low", "close",
    "point_change", "percent_change", "turnover",
]

MARKET_SUMMARY_COLUMNS = ["trade_date", "label", "value"]

BROKERS_COLUMNS = [
    "trade_date", "rank", "broker_code", "broker_name",
    "purchase_amount", "sales_amount", "total_amount", "difference",
]

BROKER_HISTORY_COLUMNS = [
    "trade_date", "broker_code", "broker_name",
    "purchase_amount", "sales_amount", "difference",
]

TOP_KIND_COLUMNS = {
    "gainers": ["close", "change", "change_percent"],
    "losers": ["close", "change", "change_percent"],
    "turnovers": ["turnover", "ltp"],
    "tradedshares": ["volume", "ltp"],
    "transactions": ["transactions", "ltp"],
}


def init_sqlite():
    """Create missing market tables and backfill missing ohlcv columns."""
    with engine.begin() as conn:
        existing = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(ohlcv)")).fetchall()
        }
        for definition in OHLCV_EXTRA_COLUMNS:
            name = definition.split()[0]
            if name not in existing:
                conn.execute(text(f"ALTER TABLE ohlcv ADD COLUMN {definition}"))
        for ddl in MARKET_TABLES.values():
            conn.execute(text(ddl))
        table_names = {
            row[0]
            for row in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
        }
        if "market_quotes" in table_names:
            conn.execute(
                text(
                    """
                    CREATE INDEX IF NOT EXISTS idx_market_quotes_symbol_fetched
                    ON market_quotes (symbol, fetched_at_utc)
                    """
                )
            )
        if "securities" in table_names:
            from .services.securities import sync_securities

            sync_securities()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
