"""Market screener (PLAN.md Module 3).

Score/rank every traded symbol in one pass using the analysis engine,
apply preset filter funnels, and emit rows for the table or CSV export.
The heavy lifting (indicator snapshot per symbol) is cached in SQLite by
the router for a few minutes so repeated funnel adjustments are cheap.
"""

from __future__ import annotations

from ..services.score import rating

PRESETS = {
    "oversold_bounce": {
        "label": "Oversold bounce",
        "filters": {"rsi_max": 35, "score_min": 30},
        "sort": "rsi",
    },
    "strong_trend": {
        "label": "Strong uptrend",
        "filters": {"score_min": 65, "adx_min": 22, "close_above": "ma50"},
        "sort": "score",
    },
    "high_volume": {
        "label": "High relative volume",
        "filters": {"rvol_min": 1.5},
        "sort": "rvol20",
    },
    "near_52w_high": {
        "label": "Near 52-week high",
        "filters": {"dist_52w_min": 90, "close_above": "ma200"},
        "sort": "dist_52w_pct",
    },
    "bearish": {
        "label": "Bearish setup",
        "filters": {"rsi_max": 45, "score_max": 45},
        "sort": "rsi",
    },
    "at_resistance": {
        "label": "At resistance",
        "filters": {"at_resistance_max": 2.5},
        "sort": "score",
    },
}

ROW_KEYS = [
    "symbol", "close", "change_pct", "score", "rating", "trend", "momentum",
    "volume", "structure", "rsi", "adx", "di_plus", "rvol20", "mfi",
    "stoch_k", "dist_52w_pct", "atr_pct", "macd_hist", "circuit_locked",
    "next_resistance",
]


def apply_filters(row, filters):
    f = filters
    if f.get("rsi_max") is not None and (row["rsi"] is None or row["rsi"] > f["rsi_max"]):
        return False
    if f.get("rsi_min") is not None and (row["rsi"] is None or row["rsi"] < f["rsi_min"]):
        return False
    if f.get("score_min") is not None and row["score"] < f["score_min"]:
        return False
    if f.get("score_max") is not None and row["score"] > f["score_max"]:
        return False
    if f.get("adx_min") is not None and (row["adx"] is None or row["adx"] < f["adx_min"]):
        return False
    if f.get("rvol_min") is not None and (row["rvol20"] is None or row["rvol20"] < f["rvol_min"]):
        return False
    if f.get("dist_52w_min") is not None and (row["dist_52w_pct"] is None or row["dist_52w_pct"] < f["dist_52w_min"]):
        return False
    if f.get("at_resistance_max") is not None:
        nr = row.get("next_resistance")
        if nr is None or not (row["close"] and (nr - row["close"]) / row["close"] * 100 <= f["at_resistance_max"]):
            return False
    if f.get("close_above") == "ma50" and not (row["close"] and row["ma50"] and row["close"] > row["ma50"]):
        return False
    if f.get("close_above") == "ma200" and not (row["close"] and row["ma200"] and row["close"] > row["ma200"]):
        return False
    return True


def build_rows(results):
    """Turn analysis payloads into screener rows (flat dicts for table/CSV)."""
    rows = []
    for r in results:
        i = r["indicators"]
        sr = r.get("sr") or {}
        next_res = sr.get("resistance")
        rows.append({
            "symbol": r["symbol"],
            "close": i.get("close"),
            "change_pct": i.get("change_pct"),
            "score": r["score"]["score"],
            "rating": r["rating"],
            "trend": r["score"]["factors"].get("trend"),
            "momentum": r["score"]["factors"].get("momentum"),
            "volume": r["score"]["factors"].get("volume"),
            "structure": r["score"]["factors"].get("structure"),
            "rsi": i.get("rsi"),
            "adx": i.get("adx"),
            "di_plus": i.get("di_plus"),
            "rvol20": i.get("rvol20"),
            "mfi": i.get("mfi"),
            "stoch_k": i.get("stoch_k"),
            "dist_52w_pct": i.get("dist_52w_pct"),
            "atr_pct": i.get("atr_pct"),
            "macd_hist": i.get("macd_hist"),
            "circuit_locked": i.get("circuit_locked"),
            "ma50": i.get("ma50"),
            "ma200": i.get("ma200"),
            "next_resistance": round(next_res, 2) if next_res else None,
        })
    return rows


def to_csv(rows):
    import csv
    import io

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=ROW_KEYS, extrasaction="ignore")
    writer.writeheader()
    for r in rows:
        writer.writerow(r)
    return buf.getvalue()