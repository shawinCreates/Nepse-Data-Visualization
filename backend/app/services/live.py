"""NEPSE live market client + snapshot store.

Wraps the unofficial `nepse` package (NepseUnofficialApi) with:

- Lazy client singleton (TLS verification off — NEPSE's cert chain is broken)
- Snapshot fetch: live market (fallback price/volume), status, index + sub-indices
- Persistence of every snapshot to SQLite (market_quotes / market_status_snapshots /
  live_indices) so intraday candles can be bucketed later (services/intraday.py)
- A thread-safe in-memory store of the latest snapshot served to API routers

Endpoints probed (Aug 2026):
  getLiveMarket() -> list[{symbol, securityId, securityName, lastTradedPrice,
      percentageChange, previousClose, openPrice, highPrice, lowPrice,
      totalTradeQuantity, totalTradeValue, lastUpdatedDateTime, ...}]
  getMarketStatus() -> {"isOpen": "OPEN"|"CLOSED", "asOf": iso}
  getNepseIndex() -> list of index objects {index, currentValue, close, high,
      low, previousClose, change, perChange, generatedTime}
  getNepseSubIndices() -> list {index, currentValue, change, perChange}
"""

from __future__ import annotations

import logging
import threading
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import text

from ..database import engine

logger = logging.getLogger(__name__)

LIVE_MARKET_CACHE_SECS = 10


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _as_float(value: Any) -> Optional[float]:
    if value in (None, ""):
        return None
    try:
        return float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _first(row: dict, *keys) -> Any:
    """First non-None value among the given keys (feed field aliases)."""
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return value
    return None


def _normalize_quote(row: Dict[str, Any], fetched_at_utc: str) -> Optional[Dict[str, Any]]:
    symbol = str(row.get("symbol") or "").strip().upper()
    if not symbol or symbol == "N/A":
        return None

    last_traded_price = None
    for key in ("lastTradedPrice", "ltp", "lastPrice", "closePrice", "close"):
        price = _as_float(row.get(key))
        if price is not None and price > 0:
            last_traded_price = price
            break
    if last_traded_price is None:
        return None

    close_price = _as_float(row.get("closePrice")) or last_traded_price
    previous_close = _as_float(row.get("previousClose"))
    percentage_change = _as_float(row.get("percentageChange"))
    if percentage_change is None and previous_close and previous_close > 0:
        percentage_change = (last_traded_price / previous_close - 1) * 100.0

    total_trade_quantity = None
    for key in ("totalTradeQuantity", "volume", "totalVolume"):
        quantity = _as_float(row.get(key))
        if quantity is not None:
            total_trade_quantity = quantity
            break

    return {
        "symbol": symbol,
        "security_id": str(row.get("securityId") or "") or None,
        "security_name": str(row.get("securityName") or "") or None,
        "last_traded_price": last_traded_price,
        "close_price": close_price,
        "previous_close": previous_close,
        "percentage_change": percentage_change,
        "total_trade_quantity": total_trade_quantity,
        "total_trade_value": _as_float(row.get("totalTradeValue")),
        "open_price": _as_float(row.get("openPrice")),
        "high_price": _as_float(row.get("highPrice")),
        "low_price": _as_float(row.get("lowPrice")),
        "fetched_at_utc": fetched_at_utc,
    }


class LiveMarketStore:
    """Thread-safe in-memory cache of the latest live market snapshot."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._client = None
        self._quotes: Dict[str, Dict[str, Any]] = {}
        self._indices: List[Dict[str, Any]] = []
        self._sub_indices: List[Dict[str, Any]] = []
        self._broker_flow: List[Dict[str, Any]] = []
        self._is_open: Optional[bool] = None
        self._market_status_raw: Optional[Dict[str, Any]] = None
        self._last_poll_utc: Optional[str] = None
        self._last_success_utc: Optional[str] = None
        self._last_error: Optional[str] = None
        self._poll_count = 0
        self._persisted_quote_count = 0

    # -- client ------------------------------------------------------------

    def _get_client(self):
        if self._client is None:
            from nepse import Nepse

            client = Nepse()
            client.setTLSVerification(False)
            self._client = client
        return self._client

    # -- fetch + persist ---------------------------------------------------

    def fetch_status(self) -> Dict[str, Any]:
        client = self._get_client()
        raw = client.getMarketStatus()
        is_open = str(raw.get("isOpen") or "").upper() == "OPEN"
        with self._lock:
            self._is_open = is_open
            self._market_status_raw = raw
        try:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        INSERT INTO market_status_snapshots (is_open, status_text, as_of, fetched_at_utc)
                        VALUES (:is_open, :status, :as_of, :fetched_at)
                        """
                    ),
                    {
                        "is_open": 1 if is_open else 0,
                        "status": str(raw.get("isOpen") or "")[:20],
                        "as_of": str(raw.get("asOf") or ""),
                        "fetched_at": utc_now_iso(),
                    },
                )
        except Exception as exc:  # persistence must never break polling
            logger.warning("failed to persist market status: %s", exc)
        return raw

    def fetch_indices(self) -> None:
        client = self._get_client()
        indices = client.getNepseIndex()
        sub_indices = client.getNepseSubIndices()
        if not isinstance(indices, list) or not isinstance(sub_indices, list):
            return
        fetched_at = utc_now_iso()
        indices = [i for i in indices if isinstance(i, dict)]
        sub_indices = [s for s in sub_indices if isinstance(s, dict)]

        # The live sub-index feed names sometimes carry an extra "Index"
        # suffix ("Hotels And Tourism Index") — resolve to the canonical
        # names stored in the `indices`/`securities` tables so sectors map
        # cleanly to their recorded history and chart data.
        try:
            from .securities import canonical_index_map, normalize_index_name

            canonical = canonical_index_map()
            sub_indices = [
                dict(s, index=canonical.get(normalize_index_name(s.get("index")), s.get("index")))
                for s in sub_indices
            ]
        except Exception as exc:
            logger.warning("sub-index name normalization failed: %s", exc)

        with self._lock:
            self._indices = deepcopy(indices)
            self._sub_indices = deepcopy(sub_indices)
        try:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        INSERT INTO live_indices (index_name, value, open, high, low, change, change_pct, fetched_at_utc)
                        VALUES (:name, :value, :open, :high, :low, :change, :change_pct, :fetched_at)
                        """
                    ),
                    [
                        {
                            "name": str(idx.get("index") or "")[:80],
                            "value": _as_float(idx.get("currentValue")) or _as_float(idx.get("close")),
                            "open": _as_float(idx.get("open")),
                            "high": _as_float(idx.get("high")),
                            "low": _as_float(idx.get("low")),
                            "change": _as_float(idx.get("change")),
                            "change_pct": _as_float(idx.get("perChange")),
                            "fetched_at": fetched_at,
                        }
                        for idx in indices
                    ],
                )
                conn.execute(
                    text(
                        """
                        INSERT INTO live_indices (index_name, value, change, change_pct, fetched_at_utc)
                        VALUES (:name, :value, :change, :change_pct, :fetched_at)
                        """
                    ),
                    [
                        {
                            "name": str(sub.get("index") or "")[:80],
                            "value": _as_float(sub.get("currentValue")),
                            "change": _as_float(sub.get("change")),
                            "change_pct": _as_float(sub.get("perChange")),
                            "fetched_at": fetched_at,
                        }
                        for sub in sub_indices
                    ],
                )
        except Exception as exc:
            logger.warning("failed to persist live indices: %s", exc)

    def fetch_quotes(self) -> Dict[str, Dict[str, Any]]:
        """Fetch the full live market snapshot and persist it to SQLite."""
        client = self._get_client()
        fetched_at = utc_now_iso()
        rows: List[Any] = []
        try:
            live_rows = client.getLiveMarket()
            if isinstance(live_rows, list):
                rows = live_rows
        except Exception as exc:
            logger.warning("nepalstock live market failed: %s", exc)
        if not rows:
            try:
                rows = client.getPriceVolume()
            except Exception as exc:
                logger.warning("nepalstock price/volume fallback failed: %s", exc)
            if not isinstance(rows, list):
                rows = []

        quotes: Dict[str, Dict[str, Any]] = {}
        normalized_rows: List[Dict[str, Any]] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            quote = _normalize_quote(row, fetched_at)
            if quote is None:
                continue
            quotes[quote["symbol"]] = quote
            normalized_rows.append(quote)

        self._persist_quotes(normalized_rows, fetched_at)

        with self._lock:
            if quotes:
                self._quotes = quotes
            self._last_poll_utc = fetched_at
            if quotes:
                self._last_success_utc = fetched_at
            self._poll_count += 1
        return quotes

    def fetch_broker_flow(self) -> List[Dict[str, Any]]:
        """Fetch the live supply/demand feed and normalize it for broker
        net-flow aggregation (defensive against feed shape changes)."""
        client = self._get_client()
        rows: List[Any] = []
        try:
            raw = client.getSupplyDemand()
            if isinstance(raw, list):
                rows = raw
        except Exception as exc:
            logger.warning("supply/demand feed failed: %s", exc)
        if not rows:
            return []

        quotes = self.get_quotes()
        parsed: List[Dict[str, Any]] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            symbol = str(row.get("symbol") or row.get("scrip") or "").upper().strip()
            if not symbol:
                continue
            demand = row.get("demand") or row.get("buyer") or {}
            supply = row.get("supply") or row.get("supplier") or {}
            if not isinstance(demand, dict):
                demand = {}
            if not isinstance(supply, dict):
                supply = {}
            d_broker = _first(demand, "broker", "brokerCode", "code") or _first(
                row, "demandBroker", "buyerBroker", "buyBroker", "demandMemberCode"
            )
            d_qty = _first(demand, "quantity", "qty") or _first(
                row, "demandQuantity", "buyerQuantity", "buyQuantity"
            )
            d_name = _first(demand, "memberName", "brokerName", "name") or _first(
                row, "demandMemberName", "buyerMemberName", "demandBrokerName"
            )
            s_broker = _first(supply, "broker", "brokerCode", "code") or _first(
                row, "supplyBroker", "sellerBroker", "sellBroker", "supplyMemberCode"
            )
            s_qty = _first(supply, "quantity", "qty") or _first(
                row, "supplyQuantity", "sellerQuantity", "sellQuantity"
            )
            s_name = _first(supply, "memberName", "brokerName", "name") or _first(
                row, "supplyMemberName", "sellerMemberName", "supplyBrokerName"
            )
            if not d_broker and not s_broker:
                continue
            ltp = _as_float(quotes.get(symbol, {}).get("last_traded_price"))
            d_qty_f, s_qty_f = _as_float(d_qty), _as_float(s_qty)
            parsed.append(
                {
                    "symbol": symbol,
                    "demand": {
                        "broker_code": str(d_broker) if d_broker else None,
                        "broker_name": d_name,
                        "quantity": d_qty_f,
                        "amount": d_qty_f * ltp if d_qty_f is not None and ltp else None,
                    },
                    "supply": {
                        "broker_code": str(s_broker) if s_broker else None,
                        "broker_name": s_name,
                        "quantity": s_qty_f,
                        "amount": s_qty_f * ltp if s_qty_f is not None and ltp else None,
                    },
                }
            )

        with self._lock:
            if parsed:
                self._broker_flow = parsed
        return parsed

    def _persist_quotes(self, rows: List[Dict[str, Any]], fetched_at: str) -> None:
        if not rows:
            return
        try:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        INSERT INTO market_quotes (
                            symbol, security_id, security_name,
                            last_traded_price, close_price, previous_close,
                            percentage_change, total_trade_quantity, source, fetched_at_utc
                        )
                        VALUES (
                            :symbol, :security_id, :security_name,
                            :ltp, :close, :prev_close,
                            :chg, :volume, 'nepalstock', :fetched_at
                        )
                        """
                    ),
                    [
                        {
                            "symbol": q["symbol"],
                            "security_id": q["security_id"],
                            "security_name": q["security_name"],
                            "ltp": q["last_traded_price"],
                            "close": q["close_price"],
                            "prev_close": q["previous_close"],
                            "chg": q["percentage_change"],
                            "volume": q["total_trade_quantity"],
                            "fetched_at": fetched_at,
                        }
                        for q in rows
                    ],
                )
            self._persisted_quote_count += len(rows)
        except Exception as exc:
            logger.warning("failed to persist market quotes: %s", exc)

    # -- reads -------------------------------------------------------------

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "quotes": dict(self._quotes),
                "indices": deepcopy(self._indices),
                "sub_indices": deepcopy(self._sub_indices),
                "broker_flow": deepcopy(self._broker_flow),
                "is_open": self._is_open,
                "market_status": deepcopy(self._market_status_raw),
                "last_poll_utc": self._last_poll_utc,
                "last_success_utc": self._last_success_utc,
                "last_error": self._last_error,
                "poll_count": self._poll_count,
                "persisted_quote_count": self._persisted_quote_count,
            }

    def get_quotes(self, symbols: Optional[List[str]] = None) -> Dict[str, Dict[str, Any]]:
        """Latest quotes for the given symbols (or all symbols when None)."""
        with self._lock:
            quotes = dict(self._quotes)
        if symbols:
            wanted = {str(s).strip().upper() for s in symbols if str(s).strip()}
            return {s: q for s, q in quotes.items() if s in wanted}
        return quotes

    def get_is_open(self) -> Optional[bool]:
        with self._lock:
            return self._is_open

    def mark_error(self, message: str) -> None:
        with self._lock:
            self._last_error = message

    def live_quote_map(
        self,
        symbols,
        *,
        max_age_minutes: int = 120,
    ) -> Dict[str, Dict[str, Any]]:
        """symbol -> {date, close, prev_close} preferring live LTP over daily.

        Used by orders/portfolio so alerts + valuations move with the live
        tape when the market is open; falls back to whatever the in-memory
        store holds only if it is fresh enough.
        """
        quotes = self.get_quotes(symbols)
        if not quotes:
            return {}
        last_success = self._last_success_utc
        fresh = False
        if last_success:
            try:
                last = datetime.fromisoformat(last_success)
                fresh = (datetime.now(timezone.utc) - last).total_seconds() <= max_age_minutes * 60
            except ValueError:
                fresh = False
        if not fresh:
            return {}
        out = {}
        for symbol, q in quotes.items():
            ltp = q.get("last_traded_price")
            if ltp is None:
                continue
            out[symbol] = {
                "date": str(q.get("fetched_at_utc") or "")[:10],
                "close": ltp,
                "prev_close": q.get("previous_close"),
            }
        return out


store = LiveMarketStore()