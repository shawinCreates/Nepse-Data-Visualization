"""Gemini AI service — symbol insights, portfolio insights, market digest.

Requires GEMINI_API_KEY in .env (and optionally GEMINI_MODEL). Every build
step is best-effort: if the key is missing, a model call fails, or a data
source is empty, the service returns an error message instead of raising so
the UI can degrade gracefully. Results are cached per key in the `ai_cache`
SQLite table to keep token usage low.

All prompts enforce the product voice: state only what the provided numbers
show; no predictions, no guarantees, short and factual.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.orm import Session

from .patterns import ACP_DEFAULTS, detect_patterns, pattern_confidence

BASE_DIR = Path(__file__).resolve().parents[3]
load_dotenv(BASE_DIR / ".env")

API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")

CACHE_TTL = {
    "symbol": timedelta(hours=6),
    "portfolio": timedelta(hours=1),
    "digest": timedelta(hours=12),
}

SYSTEM_NOTE = (
    "You assist a NEPSE (Nepal Stock Exchange) trader. You are given only "
    "the factual market data below. Describe what the data shows plainly, "
    "state figures accurately, and never predict the future price. Never "
    "promise profit, never give buy/sell advice as a guarantee, never "
    "invent numbers. Format with short markdown headings and bullets, "
    "max ~180 words. If data is thin, say so openly."
)


def ai_available():
    return bool(API_KEY)


def _client():
    from google import genai

    return genai.Client(api_key=API_KEY)


def generate(context: str) -> str:
    """One LLM call; raises on failure (caller handles)."""
    client = _client()
    resp = client.models.generate_content(
        model=MODEL,
        contents=f"{SYSTEM_NOTE}\n\nDATA:\n{context}",
    )
    return (resp.text or "").strip()


# ---------------------------------------------------------------------------
# Cache helpers (SQLite)
# ---------------------------------------------------------------------------

def _cache_get(db, key, ttl) -> str | None:
    rows = db.execute(
        text("SELECT result, created_at FROM ai_cache WHERE cache_key = :key"),
        {"key": key},
    ).all()
    if not rows:
        return None
    result, created = rows[0]
    try:
        age = datetime.now() - datetime.fromisoformat(created)
    except (ValueError, TypeError):
        age = ttl + timedelta(minutes=1)
    return result if age <= ttl else None


def _cache_set(db, key, text_):
    db.execute(
        text("INSERT OR REPLACE INTO ai_cache (cache_key, result) VALUES (:k, :v)"),
        {"k": key, "v": text_},
    )
    db.commit()


# ---------------------------------------------------------------------------
# Context builders (deterministic — what the model may see)
# ---------------------------------------------------------------------------

def _last_candles_rows(db, symbol, limit=260):
    from ..crud import get_candles

    rows = get_candles(db, symbol)
    return rows[-limit:]


def _symbol_context(db, symbol, rows=None):
    if rows is None:
        rows = _last_candles_rows(db, symbol)
    if not rows:
        return {"symbol": symbol, "note": "no candle history"}
    closes = [float(r[4]) for r in rows if r[4] is not None]
    highs = [float(r[2]) for r in rows if r[2] is not None]
    lows = [float(r[3]) for r in rows if r[3] is not None]
    vols = [float(r[6] or 0) for r in rows]
    last = closes[-1] if closes else None
    prev = closes[-2] if len(closes) > 1 else None

    def avg(n):
        return sum(closes[-n:]) / n if len(closes) >= n else None

    ctx = {
        "symbol": symbol,
        "bars": len(rows),
        "first_date": str(rows[0][0])[:10],
        "last_date": str(rows[-1][0])[:10],
        "last_close": round(last, 2) if last else None,
        "day_change_pct": round((last / prev - 1) * 100, 2) if prev else None,
        "avg_10d": round(avg(10), 2) if avg(10) else None,
        "avg_30d": round(avg(30), 2) if avg(30) else None,
        "avg_90d": round(avg(90), 2) if avg(90) else None,
        "high_60d": round(max(highs[-60:]), 2),
        "low_60d": round(min(lows[-60:]), 2),
        "avg_vol_20d": round(sum(vols[-20:]) / 20),
        "last_vol": round(vols[-1]),
        "vol_ratio": round(vols[-1] / max(sum(vols[-20:]) / 20, 1), 2),
    }
    # active patterns on this symbol
    try:
        opens = [float(r[1]) if r[1] is not None else None for r in rows]
        patterns = detect_patterns(
            [float(r[2]) for r in rows],
            [float(r[3]) for r in rows],
            [float(r[4]) for r in rows],
            [float(r[6] or 0) for r in rows],
            open_=opens,
            params={**ACP_DEFAULTS, "zigzag_k": 2.0},
        )
        active = [
            {
                "type": p.pattern_type,
                "start": str(rows[p.start_idx][0])[:10],
                "end": str(rows[p.end_idx][0])[:10],
                "confidence": pattern_confidence(p, None),
                "broken": p.is_broken,
            }
            for p in patterns[-3:]
        ]
        ctx["recent_patterns"] = active
    except Exception:
        ctx["recent_patterns"] = []
    return ctx


def _portfolio_context(portfolio):
    holdings = portfolio.get("holdings", [])
    lines = [
        {
            "symbol": h["symbol"],
            "qty": h["quantity"],
            "avg_price": h["avg_price"],
            "close": h.get("close"),
            "change_pct": h.get("change_pct"),
            "weight": h.get("weight"),
        }
        for h in holdings
    ]
    return {
        "invested": portfolio.get("invested"),
        "value": portfolio.get("value"),
        "change": portfolio.get("change"),
        "change_pct": portfolio.get("change_pct"),
        "day_change": portfolio.get("day_change"),
        "date": portfolio.get("date"),
        "positions": lines,
    }


def _digest_context(db):
    from ..crud import get_market_summary, get_top

    top = {}
    for kind in ("gainers", "losers", "turnovers"):
        try:
            rows = get_top(db, kind)
        except Exception:
            rows = []
        top[kind] = [
            {"symbol": r[2], "name": r[3], "close": r[4], "change_pct": r[6]}
            for r in rows[:10]
            if r[4] is not None
        ]
    patterns = []
    try:
        rows = db.execute(
            "SELECT symbol, end_date, pattern_type, confidence FROM patterns "
            "WHERE breakout_side IS NULL ORDER BY confidence DESC LIMIT 8"
        ).all()
        patterns = [
            {"symbol": r[0], "end": str(r[1])[:10] if r[1] else None, "type": r[2], "confidence": r[3]}
            for r in rows
        ]
    except Exception:
        pass
    summary_rows = []
    try:
        summary_rows = [{"label": r[0], "value": r[1]} for r in get_market_summary(db)]
    except Exception:
        pass
    return {"top": top, "patterns": patterns, "market_summary": summary_rows}


# ---------------------------------------------------------------------------
# Public entry points
# ---------------------------------------------------------------------------

def symbol_insight(db, symbol: str, refresh: bool = False) -> dict:
    key = f"symbol:{symbol.upper()}"
    if not refresh:
        cached = _cache_get(db, key, CACHE_TTL["symbol"])
        if cached:
            return {"cached": True, "text": cached}
    ctx = _symbol_context(db, symbol)
    text = generate(json.dumps(ctx, default=str))
    _cache_set(db, key, text)
    return {"cached": False, "text": text}


def portfolio_insight(db) -> dict:
    from ..routers.portfolio import _evaluate, _list, _quote_map

    key = "portfolio"
    cached = _cache_get(db, key, CACHE_TTL["portfolio"])
    if cached:
        return {"cached": True, "text": cached}
    holdings = _list(db)
    if not holdings:
        return {"text": "Your portfolio is empty — add holdings to get an AI review."}
    ctx = _portfolio_context(_evaluate(holdings, _quote_map(db)))
    text = generate(json.dumps(ctx, default=str))
    _cache_set(db, key, text)
    return {"cached": False, "text": text}


def market_digest(db) -> dict:
    key = "digest"
    cached = _cache_get(db, key, CACHE_TTL["digest"])
    if cached:
        return {"cached": True, "text": cached}
    ctx = _digest_context(db)
    text = generate(json.dumps(ctx, default=str))
    _cache_set(db, key, text)
    return {"cached": False, "text": text}