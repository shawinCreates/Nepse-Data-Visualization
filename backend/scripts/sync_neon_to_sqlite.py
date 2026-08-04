"""Incremental sync from the Neon (Postgres) database into the local SQLite
primary database.

Usage:
    python3 scripts/sync_neon_to_sqlite.py [--full]

--full   Re-pull the entire daily_price table (INSERT OR REPLACE).
Default: pull the delta since the local max date, plus full history for any
symbols that don't exist locally yet. Market tables (indices, market_summary,
top_*, top_brokers) are always fully refreshed — they are small.
"""

import argparse
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import (
    BROKERS_COLUMNS,
    INDICES_COLUMNS,
    MARKET_SUMMARY_COLUMNS,
    OHLCV_COLUMNS,
    TOP_KIND_COLUMNS,
    SessionLocal,
    engine,
    DB_PATH,
    init_sqlite,
)  # noqa: E402
from app.models import DailyPrice  # noqa: E402
from app.neon import (  # noqa: E402
    NeonUnavailable,
    get_all_brokers,
    get_all_indices,
    get_all_market_summary,
    get_all_prices,
    get_all_top,
    get_latest_trade_date,
    get_symbols,
)

BATCH_SIZE = 5000
OVERLAP_DAYS = 5

PRICE_UPSERT_SQL = (
    f"INSERT OR REPLACE INTO ohlcv ({', '.join(OHLCV_COLUMNS)}) "
    f"VALUES ({', '.join(['?'] * len(OHLCV_COLUMNS))})"
)


def sync_prices(full: bool):
    db = SessionLocal()
    try:
        local_max = db.query(DailyPrice.date).order_by(DailyPrice.date.desc()).first()
        local_symbols = {
            row[0]
            for row in db.query(DailyPrice.symbol).distinct().all()
        }
        print(f"Local max date: {local_max[0] if local_max else 'none'} ({len(local_symbols)} symbols)")

        neon_symbols = get_symbols()
        neon_max = get_latest_trade_date()
        if neon_max is None:
            print("ERROR: Neon returned no data")
            sys.exit(1)

        if full or local_max is None:
            print("Sync mode: FULL")
            rows = get_all_prices()
        else:
            print("Sync mode: incremental")
            overlap_cutoff = local_max[0] - timedelta(days=OVERLAP_DAYS)
            new_symbols = sorted(set(neon_symbols) - local_symbols)
            print(f"  overlap window from {overlap_cutoff} (heals partial runs)")
            if new_symbols:
                print(f"  backfilling full history for new symbols: {new_symbols}")
            rows = get_all_prices(cutoff=overlap_cutoff)
            if new_symbols:
                rows += get_all_prices(symbols=new_symbols)

        print(f"Neon returned {len(rows)} price rows")

        records = []
        new_local = set()
        for r in rows:
            symbol = r[0]
            if not symbol or symbol in ("", "N/A"):
                continue
            if symbol not in local_symbols:
                new_local.add(symbol)
            records.append(
                (
                    symbol,
                    r[1].isoformat(),
                    float(r[2]) if r[2] is not None else None,
                    float(r[3]) if r[3] is not None else None,
                    float(r[4]) if r[4] is not None else None,
                    float(r[5]) if r[5] is not None else None,
                    int(r[6]) if r[6] is not None else None,
                    float(r[7]) if r[7] is not None else None,
                    float(r[8]) if r[8] is not None else None,
                    float(r[9]) if r[9] is not None else None,
                    int(r[10]) if r[10] is not None else None,
                    float(r[11]) if r[11] is not None else None,
                    float(r[12]) if r[12] is not None else None,
                    float(r[13]) if r[13] is not None else None,
                    float(r[14]) if r[14] is not None else None,
                )
            )

        conn = engine.raw_connection()
        cur = conn.cursor()
        try:
            cur.execute("DELETE FROM ohlcv WHERE symbol = 'N/A'")
            for i in range(0, len(records), BATCH_SIZE):
                cur.executemany(PRICE_UPSERT_SQL, records[i : i + BATCH_SIZE])
                conn.commit()
        finally:
            cur.close()
            conn.close()

        print(f"Done prices. {len(records)} rows written, {len(new_local)} new symbols: {sorted(new_local)}")
    finally:
        db.close()


def sync_market_tables():
    """Full refresh of the small market tables."""
    tables = {
        "indices": (
            get_all_indices(),
            f"INSERT OR REPLACE INTO indices ({', '.join(INDICES_COLUMNS)}) VALUES ({', '.join(['?'] * len(INDICES_COLUMNS))})",
        ),
        "market_summary": (
            get_all_market_summary(),
            f"INSERT OR REPLACE INTO market_summary ({', '.join(MARKET_SUMMARY_COLUMNS)}) VALUES ({', '.join(['?'] * len(MARKET_SUMMARY_COLUMNS))})",
        ),
    }
    for kind, cols in TOP_KIND_COLUMNS.items():
        table = f"top_{kind}"
        full_cols = f"trade_date, rank, symbol, company_name, {', '.join(cols)}"
        placeholders = ", ".join(["?"] * (4 + len(cols)))
        tables[table] = (
            get_all_top(table),
            f"INSERT OR REPLACE INTO {table} ({full_cols}) VALUES ({placeholders})",
        )
    tables["top_brokers"] = (
        get_all_brokers(),
        f"INSERT OR REPLACE INTO top_brokers ({', '.join(BROKERS_COLUMNS)}) VALUES ({', '.join(['?'] * len(BROKERS_COLUMNS))})",
    )

    conn = engine.raw_connection()
    cur = conn.cursor()
    try:
        for name, (rows, upsert_sql) in tables.items():
            if rows is None:
                print(f"SKIP {name}: no data from Neon")
                continue
            records = []
            for r in rows:
                records.append(tuple(
                    r[i].isoformat()
                    if isinstance(r[i], date)
                    else (float(r[i]) if isinstance(r[i], (int, float, Decimal)) else r[i])
                    for i in range(len(r))
                ))
            cur.executemany(upsert_sql, records)
            conn.commit()
            print(f"Done {name}: {len(records)} rows")
    finally:
        cur.close()
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="Sync Neon -> SQLite")
    parser.add_argument("--full", action="store_true", help="Full re-pull")
    args = parser.parse_args()

    init_sqlite()
    try:
        sync_prices(full=args.full)
        sync_market_tables()
    except NeonUnavailable as exc:
        print(f"ERROR: Neon unavailable: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
