"""Live market endpoints — powered by the background poller + snapshot store.

- GET /api/live/status        poller state + market open/close
- GET /api/live/market        full live snapshot (quotes + indices + top lists)
- GET /api/live/quotes        quotes for specific symbols (portfolio/orders merge)
- GET /api/live/top/{kind}    gainers | losers | turnover | volume
"""

from __future__ import annotations

from fastapi import APIRouter, Query

from ..services.intraday import load_latest_snapshot_quotes
from ..services.live import store as live_store

router = APIRouter(
    prefix="/api/live",
    tags=["Live"],
)


def _first(row: dict, *keys):
    """First non-None value among the given keys (feed field aliases)."""
    for key in keys:
        value = row.get(key)
        if value is not None:
            return value
    return None


def _aggregate_broker_flow(flow, top: int = 10) -> list[dict]:
    """Per-broker net flow (buy − sell amounts) from supply/demand rows."""
    brokers: dict[str, dict] = {}
    for item in flow:
        for side in ("demand", "supply"):
            leg = item.get(side) or {}
            code = leg.get("broker_code")
            amount = leg.get("amount")
            if not code or amount is None:
                continue
            agg = brokers.setdefault(
                code,
                {
                    "broker_code": code,
                    "broker_name": leg.get("broker_name"),
                    "buy_amount": 0.0,
                    "sell_amount": 0.0,
                    "difference": 0.0,
                },
            )
            if not agg["broker_name"] and leg.get("broker_name"):
                agg["broker_name"] = leg["broker_name"]
            if side == "demand":
                agg["buy_amount"] += amount
            else:
                agg["sell_amount"] += amount
    for agg in brokers.values():
        agg["difference"] = agg["buy_amount"] - agg["sell_amount"]
    ranked = sorted(
        brokers.values(), key=lambda b: abs(b["difference"]), reverse=True
    )
    return ranked[:top]


def _top_lists(quotes, limit: int = 20):
    valid = [q for q in quotes.values() if q.get("last_traded_price")]
    valid.sort(key=lambda q: q["percentage_change"] or -1e9, reverse=True)
    gainers = valid[:limit]
    valid.sort(key=lambda q: q["percentage_change"] or 1e9)
    losers = valid[:limit]
    by_value = sorted(
        valid,
        key=lambda q: (q.get("total_trade_value") or 0),
        reverse=True,
    )
    by_volume = sorted(
        valid,
        key=lambda q: (q.get("total_trade_quantity") or 0),
        reverse=True,
    )
    return {
        "gainers": gainers,
        "losers": losers,
        "turnover": by_value[:limit],
        "volume": by_volume[:limit],
    }


def _quote_payload(q):
    return {
        "symbol": q["symbol"],
        "security_name": q.get("security_name"),
        "ltp": q.get("last_traded_price"),
        "close": q.get("close_price"),
        "prev_close": q.get("previous_close"),
        "change_pct": q.get("percentage_change"),
        "change": (
            round(q["last_traded_price"] - q["previous_close"], 2)
            if q.get("last_traded_price") and q.get("previous_close")
            else None
        ),
        "volume": q.get("total_trade_quantity"),
        "turnover": q.get("total_trade_value"),
        "high": q.get("high_price"),
        "low": q.get("low_price"),
        "open": q.get("open_price"),
    }


@router.get("/status")
def status():
    snap = live_store.snapshot()
    return {
        "is_open": snap["is_open"],
        "market_status": snap["market_status"],
        "last_poll_utc": snap["last_poll_utc"],
        "last_success_utc": snap["last_success_utc"],
        "last_error": snap["last_error"],
        "poll_count": snap["poll_count"],
        "quote_count": len(snap["quotes"]),
        "persisted_quote_count": snap["persisted_quote_count"],
    }


@router.get("/market")
def live_market(
    top_limit: int = Query(10, ge=1, le=100),
    include_quotes: bool = Query(True, description="Include the full quote list"),
):
    snap = live_store.snapshot()
    quotes = snap["quotes"]
    top = {
        kind: [_quote_payload(q) for q in rows]
        for kind, rows in _top_lists(quotes, top_limit).items()
    }

    # Fall back to persisted snapshots when the in-memory store is empty
    # (e.g. server started after the session ended).
    if not quotes:
        persisted = load_latest_snapshot_quotes()["quotes"]
        top = {
            kind: [_quote_payload(q) for q in rows]
            for kind, rows in _top_lists(
                {
                    symbol: {
                        "symbol": symbol,
                        "last_traded_price": q["last_traded_price"],
                        "previous_close": q["previous_close"],
                        "percentage_change": q["percentage_change"],
                        "total_trade_quantity": q["total_trade_quantity"],
                        "total_trade_value": None,
                    }
                    for symbol, q in persisted.items()
                },
                top_limit,
            ).items()
        }

    indices = []
    for idx in snap["indices"]:
        indices.append(
            {
                "name": idx.get("index"),
                "value": idx.get("currentValue") or idx.get("close"),
                "open": idx.get("open"),
                "high": idx.get("high"),
                "low": idx.get("low"),
                "change": idx.get("change"),
                "change_pct": idx.get("perChange"),
                "generated_time": idx.get("generatedTime"),
            }
        )

    # Live sector performance from the sub-indices feed (names are already
    # canonicalized by the store so they match the recorded `indices` table).
    sectors = []
    for sub in snap["sub_indices"]:
        sectors.append(
            {
                "name": sub.get("index"),
                "value": sub.get("currentValue"),
                "open": sub.get("open"),
                "high": sub.get("high"),
                "low": sub.get("low"),
                "change": sub.get("change"),
                "change_pct": sub.get("perChange"),
                "turnover": _first(sub, "totalTradedAmount", "turnover", "totalTradeValue"),
                "volume": _first(sub, "totalTradedShares", "volume", "totalTradeQuantity"),
                "transactions": _first(sub, "totalTrades", "transactions", "noOfTrades"),
            }
        )

    # Live market breadth + session totals derived from the quote list.
    breadth = {"advancers": 0, "decliners": 0, "unchanged": 0, "total": len(quotes)}
    totals = {"turnover": 0.0, "volume": 0.0, "transactions": None, "scripts": None}
    for q in quotes.values():
        pct = q.get("percentage_change")
        if pct is None:
            breadth["unchanged"] += 1
        elif pct > 0:
            breadth["advancers"] += 1
        elif pct < 0:
            breadth["decliners"] += 1
        else:
            breadth["unchanged"] += 1
        totals["turnover"] += q.get("total_trade_value") or 0.0
        totals["volume"] += q.get("total_trade_quantity") or 0.0
    if not quotes:
        breadth = None

    broker_flow = _aggregate_broker_flow(snap["broker_flow"]) if snap["broker_flow"] else []

    return {
        "is_open": snap["is_open"],
        "market_status": snap["market_status"],
        "fetched_at_utc": snap["last_success_utc"],
        "index": indices,
        "sectors": sectors,
        "breadth": breadth,
        "totals": totals,
        "broker_flow": broker_flow,
        "top": top,
        "quotes": [_quote_payload(q) for q in quotes.values()] if include_quotes else [],
    }


@router.get("/quotes")
def quotes(
    symbols: str = Query("", description="Comma-separated symbols, max 100"),
):
    wanted = [s.strip() for s in symbols.split(",") if s.strip()][:100]
    in_memory = live_store.get_quotes(wanted)
    payload = {s: _quote_payload(q) for s, q in in_memory.items()}
    missing = [s for s in wanted if s not in payload]
    if missing:
        persisted = load_latest_snapshot_quotes(missing)["quotes"]
        for symbol, q in persisted.items():
            if symbol not in payload:
                payload[symbol] = {
                    "symbol": symbol,
                    "ltp": q["last_traded_price"],
                    "prev_close": q["previous_close"],
                    "change_pct": q["percentage_change"],
                    "volume": q["total_trade_quantity"],
                    "change": (
                        round(q["last_traded_price"] - q["previous_close"], 2)
                        if q["last_traded_price"] and q["previous_close"]
                        else None
                    ),
                }
    return {"quotes": payload}


@router.get("/top/{kind}")
def top(kind: str, limit: int = Query(10, ge=1, le=100)):
    if kind not in ("gainers", "losers", "turnover", "volume"):
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail=f"unknown kind: {kind}")
    snap = live_store.snapshot()
    top = _top_lists(snap["quotes"], limit)[kind]
    return {
        "kind": kind,
        "fetched_at_utc": snap["last_success_utc"],
        "rows": [_quote_payload(q) for q in top],
    }