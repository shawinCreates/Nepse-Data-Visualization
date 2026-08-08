"""SmartChart composite score + entry risk (PLAN.md Module 3).

Transparent factor-weighted 0-100 score. Consumes the indicator snapshot
from `services.indicators.indicators_latest`; nothing forward-looking.
Entry Risk reads current structure: volatility band, headroom to the
nearest resistance, cushion to the nearest support.
"""

from __future__ import annotations

WEIGHTS = {"trend": 0.30, "momentum": 0.25, "volume": 0.20, "structure": 0.25}


def _clip(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def _scale(value, lo, hi):
    """Map value in [lo..hi] -> [0..1], clipped outside the band."""
    if value is None or hi <= lo:
        return 0.0
    return _clip((value - lo) / (hi - lo))


def _avg(parts):
    parts = [p for p in parts if p is not None]
    return sum(parts) / len(parts) if parts else 0.0


def trend_factor(i):
    """MA ladder stack, distance to MA50, 20/50 cross, ADX strength."""
    close, ma20, ma50, adx = i.get("close"), i.get("ma20"), i.get("ma50"), i.get("adx")
    parts = []
    if close is not None and ma50 is not None:
        parts.append(1.0 if close > ma50 else 0.0)
        parts.append(_scale((close - ma50) / ma50, -0.06, 0.06))
    if close is not None and ma20 is not None and ma50 is not None:
        parts.append(1.0 if ma20 > ma50 else 0.0)
    x = i.get("ma_cross_20_50")
    if x is not None:
        parts.append(1.0 if x > 0 else 0.0 if x < 0 else 0.5)
    if adx is not None:
        parts.append(_scale(adx, 15, 40))
    return _avg(parts)


def momentum_factor(i):
    """RSI zone, MACD histogram sign, stochastic position, 21d drift."""
    parts = []
    r = i.get("rsi")
    if r is not None:
        if 50 <= r <= 68:
            parts.append(1.0)
        elif 40 <= r < 50 or 68 < r <= 75:
            parts.append(0.5)
        else:
            parts.append(0.0)
    h = i.get("macd_hist")
    if h is not None:
        parts.append(1.0 if h > 0 else 0.0)
    k = i.get("stoch_k")
    if k is not None:
        parts.append(1.0 if 50 <= k <= 85 else 0.5 if 20 <= k < 50 else 0.0)
    m = i.get("streak_21d_pct")
    if m is not None:
        parts.append(_scale(m, -8, 10))
    return _avg(parts)


def volume_factor(i):
    """RVOL(20), MFI zone, OBV 14d slope sign, A/D line sign."""
    parts = []
    rv = i.get("rvol20")
    if rv is not None:
        parts.append(_scale(rv, 0.2, 2.0))
    m = i.get("mfi")
    if m is not None:
        parts.append(1.0 if 45 <= m <= 70 else 0.5 if 30 <= m < 45 else 0.2)
    ob = i.get("obv_diff14")
    if ob is not None:
        parts.append(1.0 if ob > 0 else 0.0)
    ad = i.get("adl")
    if ad is not None:
        parts.append(1.0 if ad > 0 else 0.0)
    return _avg(parts)


def structure_factor(i):
    """52-wk position, circuit lock penalty, gap cleanliness, BB width."""
    parts = []
    d = i.get("dist_52w_pct")
    if d is not None:
        parts.append(_scale(d, 35, 105))
    parts.append(0.0 if i.get("circuit_locked") else 1.0)
    g = i.get("max_gap_20d_pct")
    if g is not None:
        parts.append(1.0 if g < 4 else _scale(12 - g, 0, 10))
    bw = i.get("bb_width")
    if bw is not None:
        parts.append(_scale(40 - bw, 0, 35))
    return _avg(parts)


def smartchart_score(i):
    """Composite 0-100 with disclosed per-factor breakdown."""
    factors = {
        "trend": round(100 * trend_factor(i), 1),
        "momentum": round(100 * momentum_factor(i), 1),
        "volume": round(100 * volume_factor(i), 1),
        "structure": round(100 * structure_factor(i), 1),
    }
    total = sum(factors[k] * WEIGHTS[k] for k in WEIGHTS)
    return {"score": round(total, 1), "factors": factors, "weights": dict(WEIGHTS)}


def rating(score):
    if score >= 70:
        return "Bullish"
    if score >= 55:
        return "Tentative Bullish"
    if score >= 45:
        return "Neutral"
    if score >= 30:
        return "Tentative Bearish"
    return "Bearish"


def entry_risk(i, sr=None):
    """Position-entry viability from volatility + nearest S/R obstacles."""
    close = i.get("close") or 0
    atr = i.get("atr") or 0
    atr_pct = (atr / close * 100) if close else None
    sr = sr or {}
    res, sup = sr.get("resistance"), sr.get("support")
    to_res = (res - close) / close * 100 if res and close else None
    to_sup = (close - sup) / close * 100 if sup and close else None
    band = atr_pct or 0
    if band > 4 or (to_res is not None and to_res < band):
        label = "HIGH"
    elif band < 1.2 and (to_res is None or to_res >= 2 * band):
        label = "LOW"
    else:
        label = "MEDIUM"
    return {
        "volatility_pct": round(atr_pct, 2) if atr_pct is not None else None,
        "distance_to_resistance_pct": round(to_res, 2) if to_res is not None else None,
        "distance_to_support_pct": round(to_sup, 2) if to_sup is not None else None,
        "risk_label": label,
    }