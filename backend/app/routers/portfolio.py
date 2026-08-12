"""Portfolio endpoints — single-user holdings with live valuation.

- GET  /api/portfolio            summary + holdings computed (live quotes, P&L)
- POST /api/portfolio/holdings   add a holding
- PATCH /api/portfolio/holdings/{id}   edit a holding
- DELETE /api/portfolio/holdings/{id}  remove a holding
- POST /api/portfolio/import     bulk add from a CSV payload
"""

from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..crud import get_latest_all
from ..database import get_db
from ..services.live import store as live_store

router = APIRouter(
    prefix="/api/portfolio",
    tags=["Portfolio"],
)


class HoldingIn(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=20)
    quantity: float = Field(..., gt=0)
    avg_price: float = Field(..., gt=0)
    buy_date: str | None = None
    note: str | None = None


class HoldingOut(BaseModel):
    quantity: float | None = Field(None, gt=0)
    avg_price: float | None = Field(None, gt=0)
    buy_date: str | None = None
    note: str | None = None


class ImportIn(BaseModel):
    csv: str = Field(..., min_length=1)
    skip_header: bool = True


def _list(db):
    return db.execute(
        text(
            """
            SELECT id, symbol, quantity, avg_price, buy_date, note
            FROM holdings ORDER BY symbol
            """
        )
    ).all()


def _quote_map(db):
    """symbol -> {date, close, prev_close} — live LTP when fresh, else daily."""
    symbols = [r[1] for r in db.execute(text("SELECT id, symbol FROM holdings")).all()]
    out = {}
    live_quotes = live_store.live_quote_map(symbols)
    for symbol, quote in live_quotes.items():
        out[symbol] = {
            "date": quote["date"],
            "close": float(quote["close"]),
            "prev_close": float(quote["prev_close"]) if quote.get("prev_close") else None,
        }
    daily_symbols = [s for s in set(symbols) if s not in out]
    if daily_symbols:
        for r in get_latest_all(db):
            symbol, trade_date, close, prev_close = r[0], r[1], r[2], r[3]
            if close is None or symbol not in daily_symbols:
                continue
            out[symbol] = {
                "date": str(trade_date)[:10],
                "close": float(close),
                "prev_close": float(prev_close) if prev_close else None,
            }
    return out


def _evaluate(rows, quotes):
    invested = 0.0
    value = 0.0
    day_change = 0.0
    holdings = []
    for row in rows:
        hid, symbol, quantity, avg_price, buy_date, note = row
        q = quotes.get(symbol)
        close = q["close"] if q else None
        prev_close = q["prev_close"] if q else None
        cost = float(quantity) * float(avg_price)
        cur = cost * (close / avg_price) if close is not None else None
        pl = cur - cost if cur is not None else None
        pl_pct = (close / avg_price - 1) * 100 if close is not None else None
        day = float(quantity) * (close - prev_close) if close is not None and prev_close is not None else None
        day_pct = (close / prev_close - 1) * 100 if close is not None and prev_close is not None else None
        invested += cost
        if cur is not None:
            value += cur
        if day is not None:
            day_change += day
        holdings.append(
            {
                "id": hid,
                "symbol": symbol,
                "quantity": round(float(quantity), 4),
                "avg_price": round(float(avg_price), 2),
                "buy_date": buy_date,
                "note": note or "",
                "close": round(close, 2) if close is not None else None,
                "prev_close": round(prev_close, 2) if prev_close is not None else None,
                "value": round(cur, 2) if cur is not None else None,
                "change": round(pl, 2) if pl is not None else None,
                "change_pct": round(pl_pct, 2) if pl_pct is not None else None,
                "day_change": round(day, 2) if day is not None else None,
                "day_pct": round(day_pct, 2) if day_pct is not None else None,
                "weight": 0.0,
            }
        )
    for h in holdings:
        if h["value"] is not None and value > 0:
            h["weight"] = round(h["value"] / value * 100, 2)
    pl = value - invested
    date = next(iter(quotes.values()), {}).get("date")
    return {
        "date": date,
        "invested": round(invested, 2),
        "value": round(value, 2),
        "change": round(pl, 2),
        "change_pct": round((value / invested - 1) * 100, 2) if invested > 0 else None,
        "day_change": round(day_change, 2),
        "holdings": holdings,
    }


@router.get("")
def portfolio(db: Session = Depends(get_db)):
    return _evaluate(_list(db), _quote_map(db))


@router.post("/holdings", status_code=201)
def add_holding(payload: HoldingIn, db: Session = Depends(get_db)):
    symbol = payload.symbol.upper().strip()
    if not symbol or symbol == "N/A":
        raise HTTPException(status_code=422, detail="invalid symbol")
    db.execute(
        text(
            """
            INSERT INTO holdings (symbol, quantity, avg_price, buy_date, note)
            VALUES (:symbol, :quantity, :avg_price, :buy_date, :note)
            """
        ),
        {
            "symbol": symbol,
            "quantity": payload.quantity,
            "avg_price": payload.avg_price,
            "buy_date": payload.buy_date,
            "note": (payload.note or "").strip(),
        },
    )
    db.commit()
    return portfolio(db)


@router.patch("/holdings/{hold_id}")
def update_holding(hold_id: int, payload: HoldingOut, db: Session = Depends(get_db)):
    sets = []
    params = {"id": hold_id}
    for key in ("quantity", "avg_price", "buy_date", "note"):
        value = getattr(payload, key)
        if value is not None:
            sets.append(f"{key} = :{key}")
            params[key] = value
    if not sets:
        raise HTTPException(status_code=422, detail="nothing to update")
    db.execute(text(f"UPDATE holdings SET {', '.join(sets)} WHERE id = :id"), params)
    db.commit()
    return portfolio(db)


@router.delete("/holdings/{hold_id}")
def delete_holding(hold_id: int, db: Session = Depends(get_db)):
    db.execute(text("DELETE FROM holdings WHERE id = :id"), {"id": hold_id})
    db.commit()
    return portfolio(db)


# Recognised CSV column names (lower-case) for /import
_SRC_ALIASES = {
    "symbol": ("symbol", "code", "scrip", "stock", "company", "script"),
    "quantity": ("quantity", "qty", "shares", "amount", "no. of shares", "no of shares",
                 "transaction quantity", "traded qty", "transaction qty", "net quantity", "net qty"),
    "price": ("avg_price", "cost", "price", "rate", "average cost", "avg cost",
              "average rate", "buy rate", "transaction rate", "cost price", "purchase price"),
    "buy_date": ("buy_date", "date", "transaction date", "trade date", "purchase date", "execution date", "dated"),
    "note": ("note", "remarks", "comments"),
}

# Positional fallback when the first row is not a recognisable header
_POSITIONAL_FIELDS = ("symbol", "quantity", "price", "buy_date", "note")


def _map_columns(header):
    """Map {field: col_index} for the recognised fields in a header row."""
    mapping = {}
    lowered = [h.lower() for h in header]
    for field, aliases in _SRC_ALIASES.items():
        for i, name in enumerate(lowered):
            if name in aliases:
                mapping[field] = i
                break
    return mapping


def _cell(row, mapping, field):
    i = mapping.get(field)
    if i is None or i >= len(row):
        return ""
    return (row[i] or "").strip()


@router.post("/import")
def import_holdings(payload: ImportIn, db: Session = Depends(get_db)):
    """Bulk-add holdings from a CSV payload (added as new rows)."""
    rows = list(csv.reader(io.StringIO(payload.csv)))
    if not rows:
        raise HTTPException(status_code=422, detail="empty rows")
    mapping = _map_columns(rows[0])
    if not mapping:
        # Unrecognised header: fall back to positional symbol,qty,price,date,note
        mapping = {field: i for i, field in enumerate(_POSITIONAL_FIELDS)}
        data_rows = rows
    else:
        data_rows = rows[1 if payload.skip_header else 0 :]

    inserted = []
    skipped = 0
    for row in data_rows:
        symbol = _cell(row, mapping, "symbol").upper()
        quantity = _cell(row, mapping, "quantity")
        price = _cell(row, mapping, "price")
        buy_date = _cell(row, mapping, "buy_date") or None
        note = _cell(row, mapping, "note")
        try:
            qty = float(quantity.replace(",", ""))
            cost = float(price.replace(",", ""))
        except (ValueError, AttributeError):
            skipped += 1
            continue
        if not symbol or symbol == "N/A" or qty <= 0 or cost <= 0:
            skipped += 1
            continue
        inserted.append(
            {
                "symbol": symbol,
                "quantity": qty,
                "avg_price": cost,
                "buy_date": buy_date,
                "note": note,
            }
        )
    for params in inserted:
        db.execute(
            text(
                """
                INSERT INTO holdings (symbol, quantity, avg_price, buy_date, note)
                VALUES (:symbol, :quantity, :avg_price, :buy_date, :note)
                """
            ),
            params,
        )
    db.commit()
    return {"added": len(inserted), "skipped": skipped, "portfolio": portfolio(db)}