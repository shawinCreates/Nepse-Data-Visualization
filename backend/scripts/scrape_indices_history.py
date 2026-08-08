"""Scrape daily OHLCV for NEPSE indices & sector sub-indices (2010 -> present)
from ShareSansar's index-history-data endpoint into the local SQLite `indices`
table (same schema as the Neon sync: trade_date, index_name, open, high, low,
close, point_change, percent_change, turnover).

Usage:
    python3 scripts/scrape_indices_history.py [--year YYYY] [--index ID]

--year   only scrape one year (e.g. --year 2010)
--index  only scrape one ShareSansar index id (see INDEX_MAP)

Rows are INSERT OR REPLACE'd, so re-runs are idempotent and heal partial data.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ENDPOINT = "https://www.sharesansar.com/index-history-data"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126 Safari/537.36",
    "X-Requested-With": "XMLHttpRequest",
    "Referer": "https://www.sharesansar.com/index-history-data",
    "Accept": "application/json, text/javascript, */*; q=0.01",
}

# ShareSansar index id -> name used in the local `indices` table
INDEX_MAP = {
    1: "Banking SubIndex",
    2: "Development Bank Index",
    3: "Finance Index",
    4: "Float Index",
    5: "Hotels And Tourism",
    6: "HydroPower Index",
    7: "Insurance",
    18: "Investment",
    8: "Life Insurance",
    9: "Manufacturing And Processing",
    10: "Microfinance Index",
    11: "Mutual Fund",
    12: "NEPSE Index",
    13: "Non Life Insurance",
    14: "Others Index",
    15: "Sensitive Float Index",
    16: "Sensitive Index",
    17: "Trading Index",
}

DB_PATH = Path(__file__).resolve().parents[2] / "Data" / "database" / "nepse.db"

PAGE_SIZE = 50  # ShareSansar's server-side DataTable caps pages below 99 rows
SLEEP_S = 0.35


def fetch_page(index_id: int, from_date: str, to_date: str, start: int, length: int) -> dict:
    params = {
        "draw": "1",
        "start": str(start),
        "length": str(length),
        "index_id": str(index_id),
        "from": from_date,
        "to": to_date,
    }
    url = f"{ENDPOINT}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def scrape_index(conn: sqlite3.Connection, index_id: int, name: str, start_year: int, end_year: int) -> int:
    total = 0
    year = start_year
    while year <= end_year:
        from_date = f"{year}-01-01"
        to_date = f"{year}-12-31"
        start = 0
        while True:
            payload = fetch_page(index_id, from_date, to_date, start, PAGE_SIZE)
            rows = payload.get("data") or []
            records = []
            for r in rows:
                try:
                    rec = (
                        r["published_date"],
                        name,
                        float(r["open"] or 0),
                        float(r["high"] or 0),
                        float(r["low"] or 0),
                        float(r["current"] or 0),
                        float(r["change_"] or 0),
                        float(r["per_change"] or 0),
                        float(r["turnover"] or 0),
                    )
                except (TypeError, ValueError, KeyError):
                    continue
                records.append(rec)
            if records:
                conn.executemany(
                    "INSERT OR REPLACE INTO indices "
                    "(trade_date, index_name, open, high, low, close, point_change, percent_change, turnover) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    records,
                )
                conn.commit()
            total += len(records)
            records_total = payload.get("recordsTotal") or 0
            start += len(records)
            if not records or start >= records_total:
                break
            time.sleep(SLEEP_S)
        print(f"  {name} ({index_id}) {year}: {total} rows so far")
        year += 1
    return total


def main():
    parser = argparse.ArgumentParser(description="Scrape NEPSE index history into local SQLite")
    parser.add_argument("--year", type=int, help="scrape a single year only")
    parser.add_argument("--index", type=int, help="scrape a single index id only")
    args = parser.parse_args()

    today = date.today()
    start_year = args.year or 2010
    end_year = args.year or today.year

    conn = sqlite3.connect(DB_PATH)
    ids = [args.index] if args.index else sorted(INDEX_MAP)
    for index_id in ids:
        name = INDEX_MAP.get(index_id)
        if not name:
            print(f"unknown index id {index_id}; skipping")
            continue
        n = scrape_index(conn, index_id, name, start_year, end_year)
        print(f"Done {name}: {n} rows")
        time.sleep(SLEEP_S)
    conn.close()
    print("All done.")


if __name__ == "__main__":
    main()
