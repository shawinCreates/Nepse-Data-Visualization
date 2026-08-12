"""Securities catalog endpoints.

- GET /api/securities    every stock, index, sub-index (sector) with its
                          canonical symbol, display name and category
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..crud import get_latest_all
from ..database import get_db
from ..services.securities import get_securities

router = APIRouter(
    prefix="/api/securities",
    tags=["Securities"],
)


@router.get("")
def securities(db: Session = Depends(get_db)):
    return get_securities(db)


@router.get("/latest")
def securities_latest(db: Session = Depends(get_db)):
    """Catalog joined with the latest recorded quote per stock, so the
    charts page can render one merged watchlist."""
    catalog = {s["symbol"]: s for s in get_securities(db)}
    for row in get_latest_all(db):
        symbol = row[0]
        entry = catalog.get(symbol)
        if entry is None:
            continue
        entry["quote"] = {
            "close": float(row[2]) if row[2] is not None else None,
            "change_pct": (
                round((float(row[2]) - float(row[3])) / float(row[3]) * 100, 2)
                if row[2] is not None and row[3]
                else None
            ),
            "volume": row[4],
            "turnover": row[5],
        }
    return list(catalog.values())
