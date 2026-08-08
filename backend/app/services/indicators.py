"""Evidence-backed indicator engine (PLAN.md Module 1).

Tier 1 — classic technicals over the daily series (all causal):
    MA ladder, EMA(9), RSI, Stochastic, MACD, Bollinger, ATR/ATR%,
    ADX/DI, OBV, A/D line, MFI, RVOL(20).

Tier 3 — NEPSE-specific structure (the moat, PLAN.md §4.3):
    circuit proximity, gap stats, ATR-relative range, float-relative
    volume, 52-wk percentile, drift streaks.

`indicators_latest()` is the single entry point the analysis router /
screener consume; it returns a flat snapshot dict.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def _series(values):
    return pd.Series(np.asarray(values, dtype=float))


def _scalar(x):
    if x is None or (isinstance(x, (float, np.floating)) and not np.isfinite(x)):
        return None
    y = float(x) if not isinstance(x, (int, float)) else float(x)
    return None if not np.isfinite(y) else round(y, 6)


# ---------------------------------------------------------------------------
# Tier 1
# ---------------------------------------------------------------------------

def sma(x, n):
    return _series(x).rolling(n, min_periods=n).mean()


def ema(x, n):
    return _series(x).ewm(span=n, adjust=False).mean()


def rsi(close, period=14):
    c = _series(close)
    delta = c.diff()
    ru = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    rd = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    rs = ru / rd.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    return out.where(rd != 0, 100.0)


def stochastic(high, low, close, k_period=14, k_smooth=3):
    h = _series(high); lo = _series(low); c = _series(close)
    ll = lo.rolling(k_period, min_periods=k_period).min()
    hh = h.rolling(k_period, min_periods=k_period).max()
    pctk = (c - ll) / (hh - ll).replace(0, np.nan) * 100
    return pctk.rolling(k_smooth, min_periods=1).mean()


def macd(close, fast=12, slow=26, signal=9):
    c = _series(close)
    line = ema(c, fast) - ema(c, slow)
    sig = line.ewm(span=signal, adjust=False).mean()
    return line, sig, 2 * (line - sig)


def bollinger(close, period=20, mult=2):
    c = _series(close)
    mid = c.rolling(period, min_periods=period).mean()
    sd = c.rolling(period, min_periods=period).std()
    return mid + mult * sd, mid, mid - mult * sd


def _true_range(h, lo, c):
    prev = c.shift(1)
    return pd.concat([(h - lo), (h - prev).abs(), (lo - prev).abs()], axis=1).max(axis=1)


def atr(high, low, close, period=14):
    return _true_range(_series(high), _series(low), _series(close)).ewm(
        alpha=1 / period, adjust=False
    ).mean()


def adx(high, low, close, period=14):
    h = _series(high); lo = _series(low); c = _series(close)
    up = h.diff(); dn = -lo.diff()
    plus_dm = up.where((up > dn) & (up > 0), 0.0)
    minus_dm = dn.where((dn > up) & (dn > 0), 0.0)
    atr_s = _true_range(h, lo, c).ewm(alpha=1 / period, adjust=False).mean()
    pos = plus_dm.ewm(alpha=1 / period, adjust=False).mean()
    neg = minus_dm.ewm(alpha=1 / period, adjust=False).mean()
    pdi = 100 * pos / atr_s.replace(0, np.nan)
    mdi = 100 * neg / atr_s.replace(0, np.nan)
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return pdi, mdi, dx.ewm(alpha=1 / period, adjust=False).mean()


def obv(close, volume):
    c = _series(close)
    sign = np.sign(c.diff().fillna(0))
    return (_series(volume) * sign).cumsum()


def ad_line(high, low, close, volume):
    h = _series(high); lo = _series(low); c = _series(close); v = _series(volume)
    hl = (h - lo)
    mfv = ((c - lo) - (h - c)) / hl.replace(0, np.nan) * v
    return mfv.fillna(0).cumsum()


def mfi(high, low, close, volume, period=14):
    h = _series(high); lo = _series(low); c = _series(close); v = _series(volume)
    mf = ((h + lo + c) / 3) * v
    raw = mf.diff().fillna(0)
    pos = raw.clip(lower=0).rolling(period, min_periods=period).sum()
    neg = (-raw.clip(upper=0)).rolling(period, min_periods=period).sum()
    return 100 - 100 / (1 + pos / neg.replace(0, np.nan))


def rvol(volume, window=20):
    v = _series(volume)
    base = v.shift(1).rolling(window, min_periods=window).mean()
    return v / base.replace(0, np.nan)


# ---------------------------------------------------------------------------
# Tier 3 — NEPSE-specific
# ---------------------------------------------------------------------------

def gap_stats(open_arr, prev_close, pct_threshold=2.0):
    """(gap_today_pct_or_None, count_gaps_5d, largest_gap_pct_20d)."""
    if len(open_arr) < 2:
        return None, 0, 0.0
    o = np.asarray(open_arr, float)
    pc = np.asarray(prev_close, float)
    gaps = np.abs(o[1:] / np.where(pc[:-1] > 0, pc[:-1], np.nan) - 1) * 100
    gaps = gaps[np.isfinite(gaps)]
    today = float(gaps[-1]) if len(gaps) else None
    return today, int(np.sum(gaps[-5:] >= pct_threshold)), float(np.max(gaps[-20:])) if len(gaps) else 0.0


def atr_percent(atr_series, close_series):
    return atr_series / _series(close_series) * 100


def distance_from_52w(close, period=252):
    c = _series(close)
    n = min(period, len(c))
    hi = c.rolling(n, min_periods=20).max()
    return (c / hi.replace(0, np.nan) * 100).fillna(100.0)


def momentum_21d(close):
    """21-trading-day drift (latest close vs close 21 bars ago, %)."""
    c = _series(close)
    if len(c) < 2:
        return 0.0
    base = c.iloc[-21] if len(c) > 21 else c.iloc[0]
    if base == 0:
        return 0.0
    return float((c.iloc[-1] / base - 1) * 100)


# ---------------------------------------------------------------------------
# Flat snapshot for one symbol (single entry point)
# ---------------------------------------------------------------------------

def indicators_latest(high, low, close, open_arr, volume, prev_close=None):
    """Return the latest indicator snapshot as a flat dict of scalars.

    Missing bars (young listings) yield None instead of raising, so the
    screener / score can run over everything in one pass.
    """
    h = np.asarray(high, float)
    lo = np.asarray(low, float)
    c = np.asarray(close, float)
    o = np.asarray(open_arr, float)
    v = np.asarray(volume, float)
    up = None
    if prev_close is not None:
        up = np.array([float(x) if x is not None else np.nan for x in prev_close])

    def cond(series, n):
        return len(series) >= n

    r_ma5 = sma(c, 5); r_ma10 = sma(c, 10); r_ma20 = sma(c, 20)
    r_ma50 = sma(c, 50); r_ma100 = sma(c, 100); r_ma200 = sma(c, 200)
    r_e9 = ema(c, 9)
    r_rsi = rsi(c)
    r_sto = stochastic(h, lo, c)
    r_macd, r_macd_sig, r_macd_hist = macd(c)
    r_bb_up, r_bb_mid, r_bb_lo, = bollinger(c)
    r_bb_width = (r_bb_up - r_bb_lo) / r_bb_mid.replace(0, np.nan) * 100
    r_pctb = (c - r_bb_lo) / (r_bb_up - r_bb_lo).replace(0, np.nan) * 100
    r_atr = atr(h, lo, c)
    r_adx_p, r_adx_n, r_adx = adx(h, lo, c)
    r_obv = obv(c, v)
    r_obv_d = r_obv.diff(14)
    r_adl = ad_line(h, lo, c, v)
    r_mfi = mfi(h, lo, c, v)
    r_rvol = rvol(v)
    r_dist = distance_from_52w(c)
    gap_today, gaps_5d, gap20 = gap_stats(o, up) if up is not None else (None, 0, 0.0)
    circuit = bool(len(c) and h[-1] == lo[-1] == c[-1])
    mom = momentum_21d(c)

    def s(x):
        if hasattr(x, "iloc"):
            return _scalar(x.iloc[-1]) if len(x) else None
        return _scalar(np.asarray(x)[-1]) if len(x) else None

    ma20v, ma50v = s(r_ma20), s(r_ma50)
    return {
        "close": s(c),
        "ma5": s(r_ma5), "ma10": s(r_ma10), "ma20": ma20v, "ma50": ma50v,
        "ma100": s(r_ma100), "ma200": s(r_ma200), "ema9": s(r_e9),
        "rsi": s(r_rsi), "stoch_k": s(r_sto),
        "macd": s(r_macd), "macd_signal": s(r_macd_sig), "macd_hist": s(r_macd_hist),
        "bb_up": s(r_bb_up), "bb_mid": s(r_bb_mid), "bb_low": s(r_bb_lo),
        "bb_width": s(r_bb_width), "pctb": s(r_pctb),
        "atr": s(r_atr), "atr_pct": s(r_atr / c * 100),
        "adx": s(r_adx), "di_plus": s(r_adx_p), "di_minus": s(r_adx_n),
        "obv": s(r_obv), "obv_diff14": s(r_obv_d),
        "adl": s(r_adl), "mfi": s(r_mfi), "rvol20": s(r_rvol),
        "dist_52w_pct": s(r_dist),
        "streak_21d_pct": mom,
        "gap_today_pct": gap_today,
        "gaps_5d": gaps_5d, "max_gap_20d_pct": round(gap20, 3) if gap20 else 0.0,
        "circuit_locked": circuit,
        "ma_cross_20_50": _cross(r_ma20, r_ma50),
    }


def _cross(short, long):
    if len(short) < 2 or pd.isna(short.iloc[-2]) or pd.isna(short.iloc[-1]):
        return 0
    prev = round(float(short.iloc[-2]) > float(long.iloc[-2]))
    now = round(float(short.iloc[-1]) > float(long.iloc[-1]))
    if prev != now:
        return 1 if now else -1
    return 0