"""Order-target endpoints — price triggers + TMS handoff cards.

- GET    /api/orders/alerts            list alerts with latest price context
- POST   /api/orders/alerts            create an alert (side, target, qty)
- PATCH  /api/orders/alerts/{id}       re-arm (active) or dismiss
- DELETE /api/orders/alerts/{id}
- GET    /api/orders/alerts/check      evaluate active alerts vs latest quotes
- GET    /api/orders/alerts/{id}/card  pre-filled TMS order card (copy-ready)

Trigger rule ("price reaches *near* target"):
  buy  -> latest close <= target * (1 + near_pct/100)
  sell -> latest close >= target * (1 - near_pct/100)
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..crud import get_latest_all
from ..database import get_db
from ..services.live import store as live_store

router = APIRouter(
    prefix="/api/orders",
    tags=["Orders"],
)

# NEPSE estimate rates (display-only; verify in your TMS)
BROKERAGE_RATE = 0.004
SEBON_RATE = 0.00015
CDS_RATE = 0.00007
DP_CHARGE = 25.0

DEFAULT_NEAR_PCT = 1.0


class AlertIn(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=20)
    side: str = Field(..., pattern="^(buy|sell)$")
    target_price: float = Field(..., gt=0)
    quantity: float | None = Field(None, gt=0)
    near_pct: float = Field(DEFAULT_NEAR_PCT, ge=0, le=10)


class AlertPatch(BaseModel):
    status: str = Field(..., pattern="^(active|dismissed)$")


def _quote_map(db):
    # Live LTP first (fresh in-memory snapshot); daily close as fallback.
    out = {}
    symbols = [r[1] for r in db.execute(text("SELECT id, symbol FROM order_alerts")).all()]
    live_quotes = live_store.live_quote_map(symbols)
    for symbol, quote in live_quotes.items():
        out[symbol] = {"date": quote["date"], "close": float(quote["close"])}
    daily_symbols = [s for s in set(symbols) if s not in out]
    if daily_symbols:
        for r in get_latest_all(db):
            symbol, trade_date, close = r[0], r[1], r[2]
            if close is None or symbol not in daily_symbols:
                continue
            out[symbol] = {"date": str(trade_date)[:10], "close": float(close)}
    return out


def _alert_row(r, quote):
    aid, symbol, side, target, quantity, near_pct, status, created_at, triggered_at, trigger_price = r
    return {
        "id": aid,
        "symbol": symbol,
        "side": side,
        "target_price": round(float(target), 2),
        "quantity": round(float(quantity), 4) if quantity else None,
        "near_pct": float(near_pct),
        "status": status,
        "created_at": created_at,
        "triggered_at": triggered_at,
        "trigger_price": round(float(trigger_price), 2) if trigger_price else None,
        "close": quote["close"] if quote else None,
        "price_date": quote["date"] if quote else None,
        "distance_pct": (
            round((target / quote["close"] - 1) * 100, 2)
            if quote and quote["close"]
            else None
        ),
    }


def _list(db, where="1=1", params=None):
    rows = db.execute(
        text(
            f"""
            SELECT id, symbol, side, target_price, quantity, near_pct, status,
                   created_at, triggered_at, trigger_price
            FROM order_alerts WHERE {where} ORDER BY id DESC
            """
        ),
        params or {},
    ).all()
    quotes = _quote_map(db)
    return [_alert_row(r, quotes.get(r[1])) for r in rows]


def _triggered(alert, quote):
    if not quote or quote["close"] is None or alert["status"] != "active":
        return False
    tolerance = 1 + alert["near_pct"] / 100
    if alert["side"] == "buy":
        return quote["close"] <= alert["target"] * tolerance
    return quote["close"] >= alert["target"] / tolerance


@router.get("/alerts")
def alerts(db: Session = Depends(get_db)):
    return _list(db)


@router.post("/alerts", status_code=201)
def create_alert(payload: AlertIn, db: Session = Depends(get_db)):
    symbol = payload.symbol.upper().strip()
    if not symbol or symbol == "N/A":
        raise HTTPException(status_code=422, detail="invalid symbol")
    db.execute(
        text(
            """
            INSERT INTO order_alerts (symbol, side, target_price, quantity, near_pct)
            VALUES (:symbol, :side, :target_price, :quantity, :near_pct)
            """
        ),
        {
            "symbol": symbol,
            "side": payload.side,
            "target_price": payload.target_price,
            "quantity": payload.quantity,
            "near_pct": payload.near_pct,
        },
    )
    db.commit()
    return _list(db)


@router.patch("/alerts/{alert_id}")
def patch_alert(alert_id: int, payload: AlertPatch, db: Session = Depends(get_db)):
    if payload.status == "active":
        # re-arm: clear trigger state
        db.execute(
            text(
                """
                UPDATE order_alerts
                SET status = 'active', triggered_at = NULL, trigger_price = NULL
                WHERE id = :id
                """
            ),
            {"id": alert_id},
        )
    else:
        db.execute(
            text("UPDATE order_alerts SET status = 'dismissed' WHERE id = :id"),
            {"id": alert_id},
        )
    db.commit()
    return _list(db)


@router.delete("/alerts/{alert_id}")
def delete_alert(alert_id: int, db: Session = Depends(get_db)):
    db.execute(text("DELETE FROM order_alerts WHERE id = :id"), {"id": alert_id})
    db.commit()
    return _list(db)


@router.get("/alerts/check")
def check_alerts(db: Session = Depends(get_db)):
    """Evaluate active alerts against latest quotes; mark triggers."""
    now = datetime.now().isoformat(timespec="seconds")
    rows = db.execute(
        text(
            """
            SELECT id, symbol, side, target_price, near_pct, status
            FROM order_alerts WHERE status = 'active'
            """
        )
    ).all()
    quotes = _quote_map(db)
    triggered_ids = []
    for aid, symbol, side, target, near_pct, status in rows:
        quote = quotes.get(symbol)
        if not quote or quote["close"] is None:
            continue
        hi = float(target) * (1 + float(near_pct) / 100)
        lo = float(target) / (1 + float(near_pct) / 100)
        hit = (side == "buy" and quote["close"] <= hi) or (
            side == "sell" and quote["close"] >= lo
        )
        if hit:
            db.execute(
                text(
                    """
                    UPDATE order_alerts
                    SET status = 'triggered', triggered_at = :now, trigger_price = :price
                    WHERE id = :id
                    """
                ),
                {"now": now, "price": quote["close"], "id": aid},
            )
            triggered_ids.append(aid)
    db.commit()
    return {"checked_at": now, "triggered": triggered_ids, "alerts": _list(db)}


@router.get("/alerts/{alert_id}/card")
def order_card(alert_id: int, db: Session = Depends(get_db)):
    """Pre-filled order card for manual submission in the broker TMS."""
    rows = db.execute(
        text(
            """
            SELECT id, symbol, side, target_price, quantity, triggered_at, trigger_price
            FROM order_alerts WHERE id = :id
            """
        ),
        {"id": alert_id},
    ).all()
    if not rows:
        raise HTTPException(status_code=404, detail="alert not found")
    aid, symbol, side, target, quantity, triggered_at, trigger_price = rows[0]
    quote = _quote_map(db).get(symbol)
    price = float(trigger_price) if trigger_price else float(target)
    qty = float(quantity) if quantity else None
    gross = price * qty if qty else None
    fees = None
    total = None
    if gross is not None:
        brokerage = gross * BROKERAGE_RATE
        sebon = gross * SEBON_RATE
        cds = gross * CDS_RATE
        dp = DP_CHARGE
        fees = brokerage + sebon + cds + dp
        total = gross + fees if side == "buy" else gross - fees
    lines = [
        "SMARTCHART ORDER CARD",
        "------------------------------",
        f"Symbol:      {symbol}",
        f"Side:        {'BUY' if side == 'buy' else 'SELL'}",
        f"Quantity:    {qty:g}" if qty else "Quantity:    —",
        f"Price (Rs):  {price:,.2f}",
        "------------------------------",
        f"Gross:       Rs {gross:,.2f}" if gross is not None else "Gross:          —",
        f"Est. fees:   Rs {fees:,.2f}" if fees is not None else "Est. fees:     —",
        f"Total:       Rs {total:,.2f}" if total is not None else "Total:         —",
        "------------------------------",
        "Estimated at 0.40% brokerage, 0.015% SEBON, 0.007% CDS + Rs 25 DP.",
        "Verify all values in your TMS before submitting — estimates only.",
    ]
    return {
        "id": aid,
        "symbol": symbol,
        "side": side,
        "quantity": qty,
        "price": round(price, 2),
        "gross": round(gross, 2) if gross is not None else None,
        "fees": round(fees, 2) if fees is not None else None,
        "total": round(total, 2) if total is not None else None,
        "rates": {
            "brokerage": BROKERAGE_RATE,
            "sebon": SEBON_RATE,
            "cds": CDS_RATE,
            "dp": DP_CHARGE,
        },
        "triggered_at": triggered_at,
        "text": "\n".join(l for l in lines if l),
    }