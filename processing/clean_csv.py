"""
clean_csv.py
------------
Reads every raw daily NEPSE CSV file, keeps only the columns required for
analysis/database loading, cleans numeric values, adds the trading date from
the filename, removes duplicate symbols, and writes cleaned CSVs.
"""

import logging
import re
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "Data" / "csv"
CLEANED_DIR = PROJECT_ROOT / "Data" / "cleaned_csv"
LOG_FILE = PROJECT_ROOT / "clean_csv.log"

FILENAME_DATE_RE = re.compile(r"(\d{4})_(\d{2})_(\d{2})")

# Raw column names -> standardized names
COLUMN_RENAME_MAP = {
    "Symbol": "symbol",
    "Open": "open",
    "High": "high",
    "Low": "low",
    "Close": "close",
    "Vol": "volume",
    "Turnover": "turnover",
}

REQUIRED_OUTPUT_COLUMNS = ["date", "symbol", "open", "high", "low", "close", "volume", "turnover",]

NUMERIC_COLUMNS = ["open", "high", "low", "close", "volume", "turnover",]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler(),
    ],
)

logger = logging.getLogger(__name__)

def extract_date_from_filename(path: Path) -> str:
    """Extract YYYY-MM-DD from filename."""
    match = FILENAME_DATE_RE.search(path.stem)

    if not match:
        raise ValueError(f"Could not parse date from {path.name}")

    year, month, day = match.groups()
    return f"{year}-{month}-{day}"


def clean_numeric_series(series: pd.Series) -> pd.Series:
    """Remove commas and convert to numeric."""
    return pd.to_numeric(
        series.astype("string")
        .str.replace(",", "", regex=False)
        .str.strip(),
        errors="coerce",
    )

def clean_single_file(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)

    # Rename only the columns we care about
    df = df.rename(columns=COLUMN_RENAME_MAP)

    # Add trading date
    df.insert(0, "date", extract_date_from_filename(path))

    # Ensure all required columns exist
    for col in REQUIRED_OUTPUT_COLUMNS:
        if col not in df.columns:
            df[col] = pd.NA

    # Keep only required columns
    df = df[REQUIRED_OUTPUT_COLUMNS]

    # Clean symbol
    df["symbol"] = (df["symbol"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    # Drop invalid symbols — must contain at least one letter or digit.
    # This filters out things like "-", "--", or purely punctuation symbols.
    invalid_mask = ~df["symbol"].str.contains(r"[A-Z0-9]", na=False)
    invalid_count = invalid_mask.sum()
    if invalid_count:
        logger.warning(
            "%s: dropped %d row(s) with invalid symbols: %s",
            path.name,
            invalid_count,
            df.loc[invalid_mask, "symbol"].unique().tolist(),
        )
        df = df[~invalid_mask]

    # Clean numeric columns
    for col in NUMERIC_COLUMNS:
        df[col] = clean_numeric_series(df[col])

    # Drop rows with missing symbols
    before = len(df)

    df = df.dropna(subset=["symbol"])
    df = df[df["symbol"] != ""]

    dropped = before - len(df)
    if dropped:
        logger.warning(
            "%s: dropped %d row(s) with missing symbols",
            path.name,
            dropped,
        )

    # Drop duplicate symbols
    dup_count = df.duplicated(subset=["symbol"]).sum()

    if dup_count:
        logger.warning(
            "%s: dropped %d duplicate symbol row(s)",
            path.name,
            dup_count,
        )
        df = df.drop_duplicates(
            subset=["symbol"],
            keep="first",
        )

    # Log rows with missing OHLCV values
    missing_core = (
        df[
            ["open", "high", "low", "close", "volume", "turnover"]
        ]
        .isna()
        .any(axis=1)
        .sum()
    )

    if missing_core:
        logger.warning(
            "%s: %d row(s) have missing OHLCV values",
            path.name,
            missing_core,
        )

    return df.reset_index(drop=True)

def main():
    CLEANED_DIR.mkdir(parents=True, exist_ok=True)

    raw_files = sorted(RAW_DIR.glob("*.csv"))

    if not raw_files:
        logger.error("No CSV files found in %s", RAW_DIR)
        return

    logger.info("Found %d CSV file(s)", len(raw_files))

    success = 0
    failed = 0

    for path in raw_files:
        logger.info("Cleaning %s", path.name)

        try:
            cleaned = clean_single_file(path)

            output_path = CLEANED_DIR / path.name
            cleaned.to_csv(output_path, index=False)

            success += 1

        except Exception as exc:
            logger.exception("Failed to clean %s: %s", path.name, exc)
            failed += 1

    logger.info("Finished. Cleaned=%d Failed=%d Output=%s", success, failed,CLEANED_DIR)

if __name__ == "__main__":
    main()

