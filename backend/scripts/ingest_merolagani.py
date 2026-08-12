#!/usr/bin/env python3
"""Merolagani daily OHLCV ingestion for the SmartChart database.

Fetches adjusted daily OHLCV from Merolagani's chart handler
(TechnicalChartHandler.ashx) — the same source nepse-quant-terminal uses —
and upserts it into `ohlcv` (Data/database/nepse.db). ShareSansar remains the
provider for turnover/vwap/transactions; Merolagani rows leave those NULL and
recompute the derived columns (prev_close, avg_120_days, avg_180_days,
week52_high, week52_low) from the merged series.

Usage:
    python -m backend.scripts.ingest_merolagani --all                 # full universe, incremental
    python -m backend.scripts.ingest_merolagani --symbols NABIL SCB   # specific symbols
    python -m backend.scripts.ingest_merolagani --history-days 365    # backfill window
    python -m backend.scripts.ingest_merolagani --days 3              # force recent window
"""

from __future__ import annotations

import argparse
import logging
import sqlite3
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Iterable, List, Optional

import pandas as pd
import requests
from requests.exceptions import HTTPError, RequestException, Timeout
from tenacity import before_sleep_log, retry, retry_if_exception_type, stop_after_attempt, wait_exponential

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_FILE = PROJECT_ROOT / "Data" / "database" / "nepse.db"

logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

DERIVED_WINDOW_DAYS = 400  # enough history to warm avg_180 + week52


class _RateLimiter:
    """Token-bucket rate limiter (0.5 req/sec — respect Merolagani)."""

    def __init__(self, rate: float = 0.5):
        self._min_interval = 1.0 / rate
        self._last_call = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_call
            if elapsed < self._min_interval:
                time.sleep(self._min_interval - elapsed)
            self._last_call = time.monotonic()


_rate_limiter = _RateLimiter(rate=0.5)


def _normalize_epoch_seconds(value: int) -> int:
    ts = int(value)
    return ts // 1000 if ts > 10_000_000_000 else ts


@retry(
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=1, min=2, max=60),
    retry=retry_if_exception_type((RequestException, Timeout, HTTPError, ValueError)),
    before_sleep=before_sleep_log(logger, logging.WARNING),
    reraise=True,
)
def fetch_ohlcv_chunk(symbol: str, start_ts: int, end_ts: int) -> pd.DataFrame:
    """Fetch adjusted daily OHLCV candles from Merolagani."""
    _rate_limiter.wait()
    url = "https://merolagani.com/handlers/TechnicalChartHandler.ashx"
    params = {
        "type": "get_advanced_chart",
        "symbol": symbol,
        "resolution": "1D",
        "rangeStartDate": _normalize_epoch_seconds(start_ts),
        "rangeEndDate": _normalize_epoch_seconds(end_ts),
        "isAdjust": "1",
        "currencyCode": "NPR",
    }
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": f"https://merolagani.com/CompanyDetail.aspx?symbol={symbol}",
        "X-Requested-With": "XMLHttpRequest",
    }
    response = requests.get(url, params=params, headers=headers, timeout=15)
    response.raise_for_status()
    content_type = str(response.headers.get("content-type") or "").lower()
    if "html" in content_type:
        logger.warning("Merolagani returned HTML instead of JSON for %s", symbol)
        return pd.DataFrame()
    try:
        data = response.json()
    except ValueError:
        logger.warning("Merolagani returned non-JSON for %s", symbol)
        return pd.DataFrame()

    if isinstance(data, dict) and str(data.get("s") or "").lower() == "no_data":
        return pd.DataFrame()
    required_keys = {"t", "o", "h", "l", "c", "v"}
    if not required_keys.issubset(data.keys()):
        raise ValueError(f"Invalid schema for symbol={symbol}")
    if len(data["t"]) == 0:
        return pd.DataFrame()

    return pd.DataFrame(
        {
            "date": pd.to_datetime(data["t"], unit="s").strftime("%Y-%m-%d"),
            "open": data["o"],
            "high": data["h"],
            "low": data["l"],
            "close": data["c"],
            "volume": data["v"],
        }
    )


def _window_for_symbol(conn: sqlite3.Connection, symbol: str, history_days: int, force_days: int):
    """Return (start_ts, end_ts) for a fetch window per symbol."""
    end_ts = int(time.time())
    if force_days:
        start = datetime.now() - timedelta(days=force_days)
        return int(start.timestamp()), end_ts
    row = conn.execute(
        "SELECT MAX(date) FROM ohlcv WHERE symbol = ?", (symbol,)
    ).fetchone()
    if not row or row[0] is None:
        start = datetime.now() - timedelta(days=history_days)
        return int(start.timestamp()), end_ts
    # Overlap 5 trading days so a vendor re-base is absorbed.
    start = datetime.fromisoformat(row[0]) - timedelta(days=5)
    return int(start.timestamp()), end_ts


def _upsert(conn: sqlite3.Connection, symbol: str, df: pd.DataFrame) -> int:
    rows = [
        (
            symbol,
            row.date,
            row.open,
            row.high,
            row.low,
            row.close,
            row.volume,
        )
        for row in df.itertuples(index=False)
    ]
    if not rows:
        return 0
    conn.executemany(
        """
        INSERT OR REPLACE INTO ohlcv (symbol, date, open, high, low, close, volume)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    return len(rows)


def _recompute_derived(conn: sqlite3.Connection, symbol: str) -> None:
    """Recompute prev_close / avg_120 / avg_180 / week52 from the series.

    Uses only rows whose close we own (share-sourced rows may carry their own
    values; we overwrite the derived ones since they should be consistent).
    """
    df = pd.read_sql_query(
        "SELECT date, close FROM ohlcv WHERE symbol = ? ORDER BY date",
        conn,
        params=(symbol,),
    )
    if df.empty:
        return
    df["prev_close"] = df["close"].shift(1)
    df["avg_120_days"] = df["close"].rolling(120, min_periods=1).mean()
    df["avg_180_days"] = df["close"].rolling(180, min_periods=1).mean()
    df["week52_high"] = df["close"].rolling(252, min_periods=1).max()
    df["week52_low"] = df["close"].rolling(252, min_periods=1).min()
    updates = [
        (
            row.prev_close,
            row.avg_120_days,
            row.avg_180_days,
            row.week52_high,
            row.week52_low,
            symbol,
            row.date,
        )
        for row in df.itertuples(index=False)
    ]
    conn.executemany(
        """
        UPDATE ohlcv
        SET prev_close = ?, avg_120_days = ?, avg_180_days = ?,
            week52_high = ?, week52_low = ?
        WHERE symbol = ? AND date = ?
        """,
        updates,
    )


def get_universe(conn: sqlite3.Connection, symbols: Optional[List[str]]) -> List[str]:
    if symbols:
        return [s.strip().upper() for s in symbols if s.strip()]
    rows = conn.execute(
        "SELECT DISTINCT symbol FROM ohlcv WHERE symbol <> 'N/A' ORDER BY symbol"
    ).fetchall()
    return [r[0] for r in rows]


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Merolagani daily OHLCV ingestion")
    parser.add_argument("--db-file", default=str(DB_FILE))
    parser.add_argument("--symbols", nargs="*", default=None, help="Specific symbols (default: all in DB)")
    parser.add_argument("--history-days", type=int, default=3650, help="Backfill horizon for new symbols")
    parser.add_argument("--days", type=int, default=0, help="Force a recent window of N calendar days")
    parser.add_argument("--sleep-ms", type=int, default=0)
    args = parser.parse_args(argv)

    db_path = Path(args.db_file)
    if not db_path.exists():
        logger.error("database not found: %s", db_path)
        return 1

    conn = sqlite3.connect(str(db_path), timeout=60.0)
    symbols = get_universe(conn, args.symbols)
    if not symbols:
        logger.error("no symbols resolved")
        conn.close()
        return 1

    added_total = 0
    updated = 0
    failed = 0
    for idx, symbol in enumerate(symbols, start=1):
        start_ts, end_ts = _window_for_symbol(conn, symbol, args.history_days, args.days)
        try:
            df = fetch_ohlcv_chunk(symbol, start_ts, end_ts)
        except Exception as exc:
            failed += 1
            logger.warning("[%04d/%04d] %-12s FAILED %s", idx, len(symbols), symbol, exc)
            continue
        if df.empty:
            logger.info("[%04d/%04d] %-12s no data", idx, len(symbols), symbol)
            continue
        n = _upsert(conn, symbol, df)
        _recompute_derived(conn, symbol)
        conn.commit()
        added_total += n
        updated += 1
        logger.info("[%04d/%04d] %-12s upserted %d bars", idx, len(symbols), symbol, n)
        if args.sleep_ms > 0:
            time.sleep(args.sleep_ms / 1000.0)

    conn.close()
    logger.info(
        "done: symbols_updated=%d bars_upserted=%d failed=%d",
        updated,
        added_total,
        failed,
    )
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
