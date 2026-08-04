# Market_Scrape

Scrapy scraper for daily NEPSE trading data from [ShareSansar](https://www.sharesansar.com/today-share-price). Writes date-stamped CSVs to `Data/csv/YYYY_MM_DD.csv`.

## Spiders

| Spider | Purpose |
|---|---|
| `market` | Fetch today's session; duplicate-checked against the latest CSV |
| `market_missing` | Backfill/gap-fill: iterate every date from the earliest existing file (or 2010-01-01) to today and fetch any missing session, then rebuild the Excel workbook |

## Usage

```bash
scrapy crawl market              # daily scrape
scrapy crawl market_missing      # backfill / fill gaps
```

## Layout

- `spiders/market.py` — daily spider (token handshake → AJAX POST → table parse → CSV save)
- `spiders/market_missing.py` — historical backfill / gap filler
- `utils/` — dates, paths, ShareSansar request/parse, CSV storage, Excel workbook builder
- `settings.py` — Scrapy settings (rate limits, encoding)

Outputs: `Data/csv/*.csv` (raw daily tables) and `Data/excel/combined_excel.xlsx` (one sheet per day, built by `utils/excel.py`).

The live app database (`Data/database/nepse.db`) is populated from Neon Postgres via `backend/scripts/sync_neon_to_sqlite.py`, not from these CSVs.
