"""Support/resistance zones + rule-based signals (PLAN.md Modules 2/4).

S/R zones derive from the same zigzag backbone as the ACP/EW overlays:
recent swing pivots are clustered into price levels, and the nearest
support (below close) / resistance (above close) are reported with the
closest cluster to the price labeled primary.

Signals are deterministic rules evaluated on the indicator snapshot
plus optional pattern context; each carries a confidence and a list of
the satisfied rules so the UI can disclose "why".
"""

from __future__ import annotations

import numpy as np

from .indicators import _series


def _pivots(high, low, close, threshold_pct=0.02, window=50):
    """Simple windowed pivots: bar whose high/low exceeds neighbors."""
    n = len(close)
    piv = []
    h = np.asarray(high, float)
    l = np.asarray(low, float)
    c = np.asarray(close, float)
    half = window // 2
    for i in range(half, n - half, 2):
        seg_h = h[i - half : i + half + 1]
        seg_l = l[i - half : i + half + 1]
        if h[i] >= seg_h.max() and i > 0:
            piv.append(("high", i, float(h[i])))
        if l[i] <= seg_l.min() and i > 0:
            piv.append(("low", i, float(l[i])))
    return piv, c


def _cluster(levels, tolerance_pct=0.8):
    """Merge price levels within `tolerance_pct` of each other."""
    levels = sorted(levels)
    clusters = []
    for p in levels:
        if clusters and (p - clusters[-1][0]) / clusters[-1][0] * 100 <= tolerance_pct:
            clusters[-1].append(p)
        else:
            clusters.append([p])
    return [float(np.mean(g)) for g in clusters]


def support_resistance(high, low, close, pivot_window=50):
    """(sr_dict, all_levels) with nearest support/resistance below/above close."""
    pivots, c = _pivots(high, low, close, window=pivot_window)
    if len(pivots) < 2:
        return {"support": None, "resistance": None, "levels": []}, []
    highs = _cluster([p[2] for p in pivots if p[0] == "high"])
    lows = _cluster([p[2] for p in pivots if p[0] == "low"])
    close_v = float(c[-1])
    below = [lv for lv in lows + highs if lv < close_v]
    above = [lv for lv in lows + highs if lv > close_v]
    support = max(below) if below else None
    resistance = min(above) if above else None
    levels = sorted(set([round(lv, 2) for lv in lows + highs]))
    return {"support": support, "resistance": resistance, "levels": levels}, pivots


# ---------------------------------------------------------------------------
# Signals
# ---------------------------------------------------------------------------

def _above(i, key, base):
    v = i.get(key)
    return v is not None and base is not None and v > base


def signals_for(i, patterns=None, sr=None):
    """Evaluate rule-based signals over the snapshot.

    Each signal: {id, name, direction, confidence, rules:[str], note}.
    """
    out = []
    close, ma20, ma50 = i.get("close"), i.get("ma20"), i.get("ma50")
    adx = i.get("adx")

    # Trend continuation
    rules = []
    if _above(i, "close", ma50):
        rules.append("close > MA50")
    if _above(i, "ma20", ma50):
        rules.append("MA20 > MA50")
    if adx is not None and adx > 22:
        rules.append(f"ADX {adx:.0f} > 22")
    if i.get("macd_hist", 0) > 0:
        rules.append("MACD hist positive")
    if len(rules) >= 2:
        conf = min(0.9, 0.45 + 0.12 * (len(rules) - 1))
        out.append({"id": "trend_up", "name": "Uptrend continuation", "direction": "bullish",
                    "confidence": round(conf, 2), "rules": rules, "note": None})

    # Mean-reversion oversold
    rsi, st = i.get("rsi"), i.get("stoch_k")
    if (rsi is not None and rsi < 32) or (st is not None and st < 22):
        rules = []
        if rsi is not None and rsi < 32:
            rules.append(f"RSI {rsi:.0f} < 32")
        if st is not None and st < 22:
            rules.append(f"Stoch %K {st:.0f} < 22")
        if _above(i, "close", ma200 := i.get("ma200")):
            rules.append("close > MA200 (long-term support)")
        out.append({"id": "oversold", "name": "Oversold reversion", "direction": "bullish",
                    "confidence": round(0.5 + 0.15 * len(rules), 2), "rules": rules, "note": None})

    # Overbought / stretched
    if rsi is not None and rsi > 70:
        out.append({"id": "overbought", "name": "Overbought stretch", "direction": "bearish",
                    "confidence": 0.6, "rules": [f"RSI {rsi:.0f} > 70"], "note": None})

    # Volume expansion
    rv = i.get("rvol20")
    if rv is not None and rv > 1.6:
        rules = [f"RVOL {rv:.1f}x"]
        if _above(i, "close", ma20):
            rules.append("close > MA20")
        conf = min(0.85, 0.5 + 0.1 * (len(rules) - 1))
        out.append({"id": "volume_breakout", "name": "Volume expansion", "direction": "neutral",
                    "confidence": round(conf, 2), "rules": rules, "note": None})

    # Near resistance / support (structure)
    if sr:
        res, sup = sr.get("resistance"), sr.get("support")
        if close and res:
            dist = (res - close) / close * 100
            if dist is not None and 0 <= dist <= 1.5:
                out.append({"id": "at_resistance", "name": "At resistance", "direction": "bearish",
                            "confidence": 0.55, "rules": [f"price within {dist:.1f}% of resistance"],
                            "note": None})
        if close and sup:
            dist = (close - sup) / close * 100
            if dist is not None and 0 <= dist <= 1.5:
                out.append({"id": "at_support", "name": "At support", "direction": "bullish",
                            "confidence": 0.55, "rules": [f"price within {dist:.1f}% of support"],
                            "note": None})

    # Pattern confluence
    if patterns:
        strong = [p for p in patterns if p.get("confidence", 0) >= 0.55 and not p.get("broken")]
        if strong:
            sides = {p["type"] for p in strong}
            out.append({"id": "pattern_confluence", "name": "Pattern confluence", "direction": "neutral",
                        "confidence": round(0.5 + 0.05 * len(strong), 2),
                        "rules": [f"{p['type']} {p.get('confidence', 0):.0%}" for p in strong][:3],
                        "note": None})

    return out