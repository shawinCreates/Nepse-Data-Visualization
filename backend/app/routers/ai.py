"""AI endpoints — Gemini-powered insight summaries.

- POST /api/ai/insights/{symbol}?refresh=bool  one-symbol natural-language summary
- POST /api/ai/portfolio                        holdings risk/observation summary
- GET  /api/ai/market-digest?refresh=bool       short digest of the latest session

Every response carries `available` — when the API key or model is not
configured the endpoints still answer 200 with a helpful message so the UI
never hard-fails.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..services import ai as ai_service

router = APIRouter(
    prefix="/api/ai",
    tags=["AI"],
)


def _unavailable(func, *args, **kwargs):
    if not ai_service.ai_available():
        return {
            "available": False,
            "message": "GEMINI_API_KEY is not configured. Add it to .env to enable AI insights.",
        }
    try:
        return {"available": True, **func(*args, **kwargs)}
    except Exception as exc:  # noqa: BLE001 — degrade gracefully
        return {
            "available": False,
            "message": f"AI unavailable right now ({exc.__class__.__name__}). Try again later.",
        }


@router.post("/insights/{symbol}")
def insights(
    symbol: str,
    refresh: bool = Query(False),
    db: Session = Depends(get_db),
):
    return _unavailable(ai_service.symbol_insight, db, symbol.upper(), refresh)


@router.post("/portfolio")
def portfolio_insight(db: Session = Depends(get_db)):
    return _unavailable(ai_service.portfolio_insight, db)


@router.get("/market-digest")
def market_digest(db: Session = Depends(get_db)):
    return _unavailable(ai_service.market_digest, db)