"""Background poller for live NEPSE data.

Runs as an asyncio task inside the FastAPI lifespan. Cycle:

1. Fetch market status (open/close, as-of).
2. While open: fetch full live market every ~15s + indices every ~60s,
   persist snapshots, and evaluate active order alerts against live LTP.
3. When closed: slow-poll status (~60s) during the trading-day window to
   catch open/close transitions, deep-sleep (~10 min) outside it.

NPT = UTC+5:45. NEPSE trades Sun-Thu (weekday 0..4 in UTC terms since
NPT is ahead), continuous session ~11:00-15:00 NPT.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from .database import engine
from .services.live import store as live_store
from .services.live import utc_now_iso

logger = logging.getLogger(__name__)

POLL_OPEN_SECS = 15
POLL_CLOSED_DAY_SECS = 60
POLL_CLOSED_NIGHT_SECS = 600

_sectors_enriched = False

_NPT_OFFSET = timedelta(hours=5, minutes=45)


def _npt_now() -> datetime:
    return datetime.now(timezone.utc) + _NPT_OFFSET


def _is_expected_trading_window() -> bool:
    now = _npt_now()
    if now.weekday() >= 5:
        return False
    minutes = now.hour * 60 + now.minute
    return 10 * 60 <= minutes <= 16 * 60


def _check_order_alerts() -> list[int]:
    """Trigger active alerts whose live LTP crossed the target (near-pct band)."""
    quotes = live_store.get_quotes()
    if not quotes:
        return []
    triggered: list[int] = []
    with engine.begin() as conn:
        rows = conn.execute(
            text(
                """
                SELECT id, symbol, side, target_price, near_pct
                FROM order_alerts WHERE status = 'active'
                """
            )
        ).all()
        for aid, symbol, side, target, near_pct in rows:
            quote = quotes.get(str(symbol).strip().upper())
            if quote is None:
                continue
            ltp = quote.get("last_traded_price")
            if ltp is None or ltp <= 0:
                continue
            tolerance = 1 + float(near_pct or 0) / 100
            if side == "buy":
                hit = ltp <= float(target) * tolerance
            else:
                hit = ltp >= float(target) / tolerance
            if hit:
                conn.execute(
                    text(
                        """
                        UPDATE order_alerts
                        SET status = 'triggered', triggered_at = :now, trigger_price = :price
                        WHERE id = :id
                        """
                    ),
                    {"now": utc_now_iso(), "price": ltp, "id": aid},
                )
                triggered.append(aid)
    if triggered:
        logger.info("order alerts triggered: %s", triggered)
    return triggered


async def _poll_once() -> None:
    global _sectors_enriched
    try:
        status = await asyncio.to_thread(live_store.fetch_status)
    except Exception as exc:
        live_store.mark_error(f"status: {exc}")
        logger.warning("live status fetch failed: %s", exc)
        return

    is_open = str(status.get("isOpen") or "").upper() == "OPEN"
    try:
        quotes = await asyncio.to_thread(live_store.fetch_quotes)
    except Exception as exc:
        live_store.mark_error(f"quotes: {exc}")
        logger.warning("live quotes fetch failed: %s", exc)
        return

    if quotes and not _sectors_enriched:
        # First successful live pull: attach sector groups to the securities
        # catalog so sub-index volume aggregation has constituents to sum.
        try:
            from .services.securities import enrich_stock_sectors

            _sectors_enriched = await asyncio.to_thread(enrich_stock_sectors)
        except Exception as exc:
            logger.warning("sector enrichment failed: %s", exc)

    if is_open:
        try:
            _check_order_alerts()
        except Exception as exc:
            logger.warning("order alert check failed: %s", exc)
        try:
            await asyncio.to_thread(live_store.fetch_broker_flow)
        except Exception as exc:
            logger.warning("live broker flow fetch failed: %s", exc)

    try:
        await asyncio.to_thread(live_store.fetch_indices)
    except Exception as exc:
        logger.warning("live indices fetch failed: %s", exc)


async def _poll_loop() -> None:
    logger.info("live market poller started")
    last_catalog_sync = 0.0
    while True:
        await _poll_once()

        # Refresh the securities catalog hourly so new listings/sectors show
        # up without a server restart.
        if time.monotonic() - last_catalog_sync > 3600:
            try:
                from .services.securities import sync_securities

                await asyncio.to_thread(sync_securities)
                last_catalog_sync = time.monotonic()
            except Exception as exc:
                logger.warning("securities catalog refresh failed: %s", exc)

        await asyncio.sleep(
            POLL_OPEN_SECS
            if live_store.get_is_open()
            else (
                POLL_CLOSED_DAY_SECS
                if _is_expected_trading_window()
                else POLL_CLOSED_NIGHT_SECS
            )
        )


async def run_poller() -> None:
    await _poll_loop()