"""
load_to_database.py
--------------------
Reads every cleaned CSV file from CLEANED_DIR and loads the core OHLCV +
turnover data into a single SQLite database (DB_PATH), one row per
(symbol, date). Safe to re-run: existing (symbol, date) rows are replaced,
so re-loading a corrected file will not create duplicates.
"""

import logging
import sqlite3
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CLEANED_DIR = PROJECT_ROOT / "Data" / "cleaned_csv"
DB_PATH = PROJECT_ROOT / "Data" / "database" / "nepse.db"
TABLE_NAME = "ohlcv"

REQUIRED_COLUMNS = ["date", "symbol", "open", "high", "low", "close",
                    "volume", "turnover"]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler("load_to_database.log"), logging.StreamHandler()],
)
logger = logging.getLogger(__name__)


def create_table(conn: sqlite3.Connection):
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
            symbol   TEXT NOT NULL,
            date     TEXT NOT NULL,
            open     REAL,
            high     REAL,
            low      REAL,
            close    REAL,
            volume   REAL,
            turnover REAL,
            PRIMARY KEY (symbol, date)
        )
    """)
    conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_symbol ON {TABLE_NAME}(symbol)")
    conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_date ON {TABLE_NAME}(date)")
    conn.commit()


def load_single_file(conn: sqlite3.Connection, path: Path) -> int:
    df = pd.read_csv(path)

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{path.name} is missing required column(s): {missing}")

    subset = df[REQUIRED_COLUMNS].copy()

    # Skip rows with missing or invalid symbols
    before = len(subset)
    subset = subset.dropna(subset=["symbol", "date"])
    subset = subset[subset["symbol"].astype("string").str.contains(r"[A-Z0-9]", na=False)]
    if len(subset) != before:
        logger.warning("%s: skipped %d row(s) with missing or invalid symbol/date",
                        path.name, before - len(subset))

    rows = list(subset.itertuples(index=False, name=None))

    conn.executemany(
        f"""
        INSERT INTO {TABLE_NAME} (date, symbol, open, high, low, close, volume, turnover)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(symbol, date) DO UPDATE SET
            open=excluded.open,
            high=excluded.high,
            low=excluded.low,
            close=excluded.close,
            volume=excluded.volume,
            turnover=excluded.turnover
        """,
        rows,
    )
    return len(rows)


def main():
    cleaned_files = sorted(CLEANED_DIR.glob("*.csv"))
    if not cleaned_files:
        logger.error("No cleaned CSV files found in %s", CLEANED_DIR.resolve())
        return

    conn = sqlite3.connect(DB_PATH)
    create_table(conn)

    total_rows, failed = 0, 0
    for path in cleaned_files:
        try:
            n = load_single_file(conn, path)
            conn.commit()
            total_rows += n
            logger.info("Loaded %d row(s) from %s", n, path.name)
        except Exception as exc:
            conn.rollback()
            logger.error("FAILED to load %s: %s", path.name, exc)
            failed += 1

    cur = conn.execute(f"SELECT COUNT(*), COUNT(DISTINCT symbol), MIN(date), MAX(date) FROM {TABLE_NAME}")
    total_in_db, distinct_symbols, min_date, max_date = cur.fetchone()
    conn.close()

    logger.info("Done. Files processed: %d, failed: %d", len(cleaned_files), failed)
    logger.info("Database now has %d row(s) across %d symbol(s), date range %s to %s",
                total_in_db, distinct_symbols, min_date, max_date)
    logger.info("Database file: %s", DB_PATH.resolve())


if __name__ == "__main__":
    main()
