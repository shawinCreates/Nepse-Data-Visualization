"""Securities catalog: canonical symbol, name and category for every
stock, index and sub-index (sector index) the app knows about.

Stocks are seeded from the `ohlcv` table (names backfilled from the latest
live-market snapshots in `market_quotes`). Indices/sub-indices are seeded
from the `indices` table. Sector membership for stocks is enriched from
NEPSE's sector-scrips map when the poller can reach the live API, which
also enables per-sector volume aggregation for sub-index charts.

Categories:
    stock    — NEPSE-listed securities (ticker symbols)
    index    — market meta indices (NEPSE, Float, Sensitive, Sensitive Float)
    subindex — sector sub-indices that double as the sector performance list
"""

from __future__ import annotations

import logging

from sqlalchemy import text

from ..database import engine

logger = logging.getLogger(__name__)

META_INDEX_NAMES = {
    "NEPSE Index",
    "Float Index",
    "Sensitive Index",
    "Sensitive Float Index",
}

# Canonical sub-index name -> sector group used to aggregate constituent
# volumes (group names follow the live NEPSE sector-scrips map).
SECTOR_GROUP_BY_INDEX = {
    "Banking SubIndex": "Commercial Banks",
    "Development Bank Index": "Development Banks",
    "Finance Index": "Finance",
    "Hotels And Tourism": "Hotels And Tourism",
    "HydroPower Index": "Hydro Power",
    "Investment": "Investment",
    "Life Insurance": "Life Insurance",
    "Manufacturing And Processing": "Manufacturing And Processing",
    "Microfinance Index": "Microfinance",
    "Mutual Fund": "Mutual Fund",
    "Non Life Insurance": "Non Life Insurance",
    "Others Index": "Others",
    "Trading Index": "Tradings",
}


def normalize_index_name(name: str) -> str:
    """Compare index names regardless of the trailing "Index"/"SubIndex"
    suffix the live API and the scraped history use inconsistently
    ("Hotels And Tourism Index" vs "Hotels And Tourism")."""
    s = str(name or "").strip()
    for suffix in ("Index", "SubIndex"):
        if s.endswith(suffix):
            s = s[: -len(suffix)]
    return s.strip().lower()


def canonical_index_map() -> dict[str, str]:
    """normalized-index-name -> canonical name from the `indices` table."""
    try:
        with engine.connect() as conn:
            names = conn.execute(
                text("SELECT DISTINCT index_name FROM indices")
            ).scalars().all()
        return {normalize_index_name(n): n for n in names}
    except Exception as exc:
        logger.warning("failed to load index names: %s", exc)
        return {}


def sync_securities() -> None:
    """Re-seed the catalog from local tables (no network)."""
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO securities (symbol, name, category, sector, updated_at)
                SELECT s.symbol, COALESCE(NULLIF(q.security_name, ''), s.symbol),
                       'stock', NULL, datetime('now')
                FROM (SELECT DISTINCT symbol FROM ohlcv WHERE symbol <> 'N/A') s
                LEFT JOIN (
                    SELECT m.symbol, m.security_name
                    FROM market_quotes m
                    JOIN (
                        SELECT symbol, MAX(fetched_at_utc) AS max_fetched
                        FROM market_quotes
                        WHERE security_name IS NOT NULL AND security_name <> ''
                        GROUP BY symbol
                    ) latest ON latest.symbol = m.symbol
                            AND latest.max_fetched = m.fetched_at_utc
                ) q ON q.symbol = s.symbol
                ON CONFLICT(symbol) DO UPDATE SET
                    name = COALESCE(excluded.name, securities.name),
                    category = 'stock',
                    updated_at = datetime('now')
                """
            )
        )
        for name in conn.execute(
            text("SELECT DISTINCT index_name FROM indices")
        ).scalars().all():
            category = "index" if name in META_INDEX_NAMES else "subindex"
            conn.execute(
                text(
                    """
                    INSERT INTO securities (symbol, name, category, sector, updated_at)
                    VALUES (:name, :name, :category, NULL, datetime('now'))
                    ON CONFLICT(symbol) DO UPDATE SET
                        name = excluded.name,
                        category = excluded.category,
                        updated_at = datetime('now')
                    """
                ),
                {"name": name, "category": category},
            )


def enrich_stock_sectors() -> bool:
    """Assign sector groups to stocks from the live NEPSE sector-scrips map.
    Returns False when the live API is unreachable (catalog stays useful)."""
    try:
        from .live import store as live_store

        client = live_store._get_client()
        scrips = client.getSectorScrips()
    except Exception as exc:
        logger.info("sector enrichment skipped: %s", exc)
        return False
    if not isinstance(scrips, dict):
        return False
    try:
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE securities SET sector = NULL WHERE category = 'stock'")
            )
            for group, symbols in scrips.items():
                for symbol in symbols or []:
                    conn.execute(
                        text(
                            """
                            UPDATE securities SET sector = :group
                            WHERE symbol = :symbol AND category = 'stock'
                            """
                        ),
                        {"group": str(group), "symbol": str(symbol).strip().upper()},
                    )
        return True
    except Exception as exc:
        logger.warning("failed to persist sector map: %s", exc)
        return False


def get_securities(db) -> list[dict]:
    rows = db.execute(
        text(
            """
            SELECT symbol, name, category, sector
            FROM securities
            ORDER BY
                CASE category
                    WHEN 'index' THEN 0
                    WHEN 'subindex' THEN 1
                    ELSE 2
                END,
                symbol
            """
        )
    ).all()
    return [
        {
            "symbol": r[0],
            "name": r[1],
            "category": r[2],
            "sector": r[3],
        }
        for r in rows
    ]


def is_index_symbol(symbol: str) -> bool:
    with engine.connect() as conn:
        return (
            conn.execute(
                text("SELECT 1 FROM securities WHERE symbol = :s COLLATE NOCASE AND category != 'stock'"),
                {"s": symbol},
            ).scalar()
            is not None
        )