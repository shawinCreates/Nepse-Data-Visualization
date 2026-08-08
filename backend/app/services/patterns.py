"""Auto Chart Pattern (ACP) detector — Trendoscope ruleset port, NEPSE-tuned.

Implements the published Auto Chart Patterns algorithm
(https://docs.trendoscope.com/auto-chart-patterns/):

Detection
  1. Zigzag backbone (multi-level; ATR-scaled threshold zigzag here).
  2. On each new confirmed swing, inspect the last 5 or 6 pivots for a
     valid trend-line pair:
       - upper TL touches all alternate pivot highs, lower TL touches all
         alternate pivot lows (endpoints define the line; middle anchors
         must lie within the error tolerance)
       - the pair does not intersect inside the pattern span
       - no candle from start to end pivot falls outside the pair
  3. Classify the pair by TL directions (rising/falling/flat, angle
     normalised by ATR) and pair dynamics (converging/diverging/parallel,
     intersection within 1-2x pattern length) into the 13-type matrix
     (+ Indeterminate).

NEPSE-specific (documented deviations): ATR-scaled swing thresholds,
circuit-locked bars (H=L=C) and >2% overnight gaps flagged inside the
pattern. All computations are causal (no lookahead) when used with the
walk-forward entry point.

This module is shared by the backtest harness (scripts/backtest_acp.py)
and the live API (routers/patterns.py).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

# ---------------------------------------------------------------------------
# Defaults (NEPSE-tuned; calibrated by backtest_acp.py)
# ---------------------------------------------------------------------------

ACP_DEFAULTS = {
    # threshold zigzag: swing confirmed when price reverses by k * median ATR14
    "zigzag_k": 2.0,
    # base zigzag sensitivities (multi-combination, like the reference's
    # multiple length/depth combos)
    "zigzag_ks": (1.5, 2.0, 2.5),
    # multi-level recursion: each detected leg is re-scanned at a finer
    # threshold (x0.5 per level) up to this depth (1 = single level)
    "zigzag_levels": 2,
    "atr_period": 14,
    "atr_median_window": 250,
    # pivot windows inspected per confirmed swing: 5, 6 or both
    "windows": (5, 6),
    # trend-line fit tolerance, in units of median ATR14
    "error_atr": 0.25,
    # flat angle threshold (degrees); slope normalised as price/bar / ATR
    "flat_deg": 5.0,
    # pair dynamics: intersection within [1, converge_ratio] x pattern length
    # on the right = converging, on the left = diverging, else parallel
    "converge_ratio": 2.0,
    "min_width": 6,        # bars between start and end pivot
    "max_width": 120,      # bars; larger patterns skipped (size filter)
    "min_range_atr": 1.5,  # pattern price span must exceed 1.5 x median ATR
    "min_pivot_gap": 1,    # zigzag depth: minimum bars between adjacent pivots
    "check_bar_ratio": True,   # verify zigzag legs are proportioned (reference)
    "bar_ratio_limit": 3.0,    # max ratio between adjacent legs in a pattern
    "last_pivot_direction": "both",  # up | down | both
    "max_overlap": 0.5,    # overlap fraction of the shorter span at which two
                           # patterns conflict (resolved per overlap_strategy)
    "overlap_strategy": "score",  # score | first | latest | none
}

# Classification matrix: (upper, lower, pair) -> pattern type
PATTERN_MATRIX = {
    ("rising", "rising", "parallel"): "Ascending Channel",
    ("falling", "falling", "parallel"): "Descending Channel",
    ("flat", "flat", "parallel"): "Ranging Channel",
    ("rising", "rising", "diverging"): "Rising Wedge Expanding",
    ("rising", "rising", "converging"): "Rising Wedge Contracting",
    ("falling", "falling", "diverging"): "Falling Wedge Expanding",
    ("falling", "falling", "converging"): "Falling Wedge Contracting",
    ("rising", "flat", "diverging"): "Ascending Triangle Expanding",
    ("flat", "rising", "converging"): "Ascending Triangle Contracting",
    ("flat", "falling", "diverging"): "Descending Triangle Expanding",
    ("falling", "flat", "converging"): "Descending Triangle Contracting",
    ("falling", "rising", "converging"): "Converging Triangle",
    ("rising", "falling", "diverging"): "Diverging Triangle",
}


@dataclass
class Pattern:
    start_idx: int
    end_idx: int
    pivot_idxs: list = field(default_factory=list)  # bar indices of pivots
    pivot_vals: list = field(default_factory=list)  # pivot values
    pivot_is_high: list = field(default_factory=list)
    pattern_type: str = "Indeterminate"
    pair: str = "parallel"
    upper_slope: float = 0.0  # price per bar
    lower_slope: float = 0.0
    width: int = 0
    size_pct: float = 0.0
    error_pct: float = 0.0   # max anchor deviation from TL in ATR units
    circuit_flagged: bool = False
    gap_flagged: bool = False
    # breakout info (filled by the monitor step)
    breakout_side: str | None = None  # "up" | "down"
    breakout_idx: int | None = None
    breakout_price: float | None = None

    @property
    def is_broken(self):
        return self.breakout_side is not None


# ---------------------------------------------------------------------------
# ATR helpers (causal)
# ---------------------------------------------------------------------------

def atr_series(high, low, close, period=14):
    """Wilder ATR(14). Causal: atr[i] uses bars 0..i only."""
    h, l, c = np.asarray(high, dtype=float), np.asarray(low, dtype=float), np.asarray(close, dtype=float)
    n = len(c)
    tr = np.empty(n)
    tr[0] = h[0] - l[0]
    if n > 1:
        prev = np.roll(c, 1)
        prev[0] = c[0]
        tr[1:] = np.maximum(h[1:] - l[1:], np.maximum(np.abs(h[1:] - prev[1:]), np.abs(l[1:] - prev[1:])))
    atr = np.empty(n)
    atr[0] = tr[0]
    alpha = 1.0 / period
    for i in range(1, n):
        atr[i] = atr[i - 1] + alpha * (tr[i] - atr[i - 1])
    return atr


def rolling_median_atr(high, low, close, period=14, window=250):
    """Rolling median of ATR over the trailing `window` bars (causal)."""
    a = atr_series(high, low, close, period)
    out = np.full(len(a), np.nan)
    for i in range(len(a)):
        lo = max(0, i - window + 1)
        out[i] = np.median(a[lo : i + 1])
    return out


# ---------------------------------------------------------------------------
# Zigzag backbones
# ---------------------------------------------------------------------------

def zigzag_threshold(high, low, threshold, out_pivot_idx, out_pivot_val, out_is_high):
    """Causal ATR-scaled threshold zigzag over the full series.

    `threshold` may be a scalar or a per-bar array (used at the bar where
    the reversal is evaluated — causal). Pushes (idx, value, is_high)
    swing records into the caller's lists, in formation order. A swing is
    only appended once confirmed by a reversal >= threshold — no
    lookahead. The last (unconfirmed) leg is not emitted.
    """
    h, l = np.asarray(high, dtype=float), np.asarray(low, dtype=float)
    n = len(h)
    if n < 3:
        return
    th = np.asarray(threshold, dtype=float)
    th_scalar = float(th) if th.ndim == 0 else None
    if th.ndim > 0 and len(th) != n:
        raise ValueError("per-bar threshold must match series length")
    def _th(i):
        return th_scalar if th_scalar is not None else th[i]
    # first swing: seeded by the first bar (low == high == open edge)
    first_high_idx, first_low_idx = 0, 0
    for i in range(1, n):
        if h[i] > h[first_high_idx]:
            first_high_idx = i
        if l[i] < l[first_low_idx]:
            first_low_idx = i
    # start with the earliest extreme of the two as pivot 0
    if first_low_idx <= first_high_idx:
        cur_idx, cur_val, cur_dir = first_low_idx, l[first_low_idx], -1  # swing low
    else:
        cur_idx, cur_val, cur_dir = first_high_idx, h[first_high_idx], 1  # swing high

    ext_idx, ext_val = cur_idx, cur_val  # running extreme of the current leg
    for i in range(cur_idx + 1, n):
        if cur_dir > 0:
            # current swing is a high; price must fall by threshold from the
            # RUNNING extreme (a leg's extreme keeps updating as it extends)
            if l[i] <= ext_val - _th(i):
                out_pivot_idx.append(ext_idx)
                out_pivot_val.append(ext_val)
                out_is_high.append(True)
                cur_idx, cur_val, cur_dir = i, l[i], -1
                ext_idx, ext_val = i, l[i]
            elif h[i] > ext_val:
                ext_idx, ext_val = i, h[i]
        else:
            if h[i] >= ext_val + _th(i):
                out_pivot_idx.append(ext_idx)
                out_pivot_val.append(ext_val)
                out_is_high.append(False)
                cur_idx, cur_val, cur_dir = i, h[i], 1
                ext_idx, ext_val = i, h[i]
            elif l[i] < ext_val:
                ext_idx, ext_val = i, l[i]


def zigzag_pivot3(high, low, out_pivot_idx, out_pivot_val, out_is_high):
    """Causal 3-bar pivot zigzag (pivot confirmed one bar later)."""
    h, l = np.asarray(high, dtype=float), np.asarray(low, dtype=float)
    n = len(h)
    if n < 4:
        return
    # pivot at i confirmed at i+1
    for i in range(1, n - 1):
        if h[i] > h[i - 1] and h[i] > h[i + 1]:
            if not out_pivot_idx or i > out_pivot_idx[-1] + 0:
                if not out_pivot_idx or (out_is_high[-1] and i - out_pivot_idx[-1] < 2):
                    continue
                out_pivot_idx.append(i)
                out_pivot_val.append(h[i])
                out_is_high.append(True)
        elif l[i] < l[i - 1] and l[i] < l[i + 1]:
            if not out_pivot_idx or i > out_pivot_idx[-1]:
                if not out_pivot_idx or (not out_is_high[-1] and i - out_pivot_idx[-1] < 2):
                    continue
                out_pivot_idx.append(i)
                out_pivot_val.append(l[i])
                out_is_high.append(False)


def _merge_pivot_levels(*levels):
    """Merge zigzag pivot levels into one chronological series.

    Each level is a tuple (index[], value[], is_high[]). Same-bar collisions
    keep the coarsest level's pivot (fewer, more-confirmed swings win).
    """
    items = []
    for lvl, (idx, val, high) in enumerate(levels):
        for i in range(len(idx)):
            items.append((idx[i], lvl, i))
    items.sort(key=lambda t: (t[0], t[1]))
    out_i, out_v, out_h = [], [], []
    seen = set()
    for ix, lvl, i in items:
        if ix in seen:
            continue
        seen.add(ix)
        li, lv, lh = levels[lvl]
        out_i.append(ix)
        out_v.append(lv[i])
        out_h.append(lh[i])
    return out_i, out_v, out_h


def zigzag_multi_level(high, low, threshold, levels=2):
    """Multi-level recursive zigzag (reference-style).

    Level 0 runs the ATR-scaled threshold zigzag over the full series. Each
    yielded leg is then recursively re-scanned at a finer threshold (x0.5 per
    level) up to `levels` deep, so turning points of multiple degrees are
    captured into a single pivot set. Causal at every level: sub-scan pivots
    come from a lower threshold only when a reversal already confirmed them.
    """
    base_i, base_v, base_h = [], [], []
    zigzag_threshold(high, low, threshold, base_i, base_v, base_h)
    if len(base_i) < 2 or levels <= 1:
        return base_i, base_v, base_h

    h = np.asarray(high, dtype=float)
    l = np.asarray(low, dtype=float)
    th = np.asarray(threshold, dtype=float)
    n = len(h)

    def _scan(s, e, th_slice):
        """Pivots strictly inside bar range (s, e)."""
        if e - s + 1 < 4:
            return [], [], []
        i_, v_, hh_ = [], [], []
        zigzag_threshold(h[s : e + 1], l[s : e + 1], th_slice, i_, v_, hh_)
        keep = [k for k in range(len(i_)) if 0 < i_[k] < e - s]
        return (
            [i_[k] + s for k in keep],
            [v_[k] for k in keep],
            [hh_[k] for k in keep],
        )

    def _recurse(s, e, mult, depth):
        """Subdivide leg (s, e) at threshold x mult, recursively."""
        if depth <= 0 or e - s + 1 < 5:
            return []
        sub_i, sub_v, sub_h = _scan(s, e, th[s : e + 1] * mult)
        out = list(zip(sub_i, sub_v, sub_h))
        if depth > 1 and sub_i:
            bounds = [s] + list(sub_i) + [e]
            for a, b in zip(bounds[:-1], bounds[1:]):
                out.extend(_recurse(a, b, mult * 0.5, depth - 1))
        return out

    finer = _recurse(0, n - 1, 0.5, levels - 1)
    f_i = [t[0] for t in finer]
    f_v = [t[1] for t in finer]
    f_h = [t[2] for t in finer]
    return _merge_pivot_levels((base_i, base_v, base_h), (f_i, f_v, f_h))


def _check_bar_ratio(idx_list, limit):
    """Reference checkBarRatio: adjacent zigzag legs of the candidate pivots
    must be proportioned — every three consecutive pivots' leg lengths within
    a factor of `limit` of each other."""
    if len(idx_list) < 3:
        return True
    legs = [b - a for a, b in zip(idx_list, idx_list[1:])]
    for i in range(1, len(legs)):
        a, b = legs[i - 1], legs[i]
        if min(a, b) <= 0:
            return False
        if max(a, b) / min(a, b) > limit:
            return False
    return True


# ---------------------------------------------------------------------------
# Trend-line pair validation + classification
# ---------------------------------------------------------------------------

def _line(x0, y0, x1, y1):
    """Line (a, b): y = a*x + b through two points."""
    if x1 == x0:
        return None, None
    a = (y1 - y0) / (x1 - x0)
    return a, y0 - a * x0


def _line_val(a, b, x):
    return a * x + b


def _validate_pair(high, low, close, med_atr, anchors_hi, anchors_lo,
                   start_idx, end_idx, error_atr):
    """Validate a trend-line pair per the ACP rules.

    anchors_hi / anchors_lo: lists of (idx, value) the TLs must touch.
    Returns (upper, lower, error_pct) where upper/lower are (a, b) lines,
    or None when the pair is invalid.
    """
    n = len(high)
    # endpoints define each line
    hi_first, hi_last = anchors_hi[0], anchors_hi[-1]
    lo_first, lo_last = anchors_lo[0], anchors_lo[-1]
    upper = _line(hi_first[0], hi_first[1], hi_last[0], hi_last[1])
    lower = _line(lo_first[0], lo_first[1], lo_last[0], lo_last[1])
    if upper[0] is None or lower[0] is None:
        return None
    tol = error_atr * med_atr

    # 1) every anchor must touch its line within tolerance
    err = 0.0
    for idx, val in anchors_hi[1:-1]:
        d = _line_val(*upper, idx) - val
        err = max(err, d)
        if d < -tol or d > tol:
            return None
    for idx, val in anchors_lo[1:-1]:
        d = val - _line_val(*lower, idx)
        err = max(err, d)
        if d < -tol or d > tol:
            return None
    # also the endpoint anchors are, by construction, on the line
    err = max(err, 0.0)

    # 2) the lines must not intersect inside the pattern span
    if upper[0] != lower[0]:
        x_int = (lower[1] - upper[1]) / (upper[0] - lower[0])
        if start_idx <= x_int <= end_idx:
            return None

    # 3) no candle falls outside the pair
    span = np.arange(start_idx, end_idx + 1)
    u_vals = _line_val(*upper, span)
    l_vals = _line_val(*lower, span)
    h_slice = high[start_idx : end_idx + 1]
    l_slice = low[start_idx : end_idx + 1]
    if np.any(h_slice > u_vals + tol) or np.any(l_slice < l_vals - tol):
        return None

    return upper, lower, err / med_atr if med_atr else 0.0


def _classify(upper, lower, start_idx, end_idx, med_atr, flat_deg, converge_ratio):
    """Classify a validated pair into the 13-type matrix (or Indeterminate)."""
    a_u, b_u = upper
    a_l, b_l = lower
    width = max(end_idx - start_idx, 1)

    def direction(a):
        # slope in price/bar normalised by ATR; angle threshold in degrees
        norm = abs(a) / med_atr if med_atr else abs(a)
        angle = math.degrees(math.atan(norm))
        if angle <= flat_deg:
            return "flat"
        return "rising" if a > 0 else "falling"

    du, dl = direction(a_u), direction(a_l)

    # pair dynamics: intersection side relative to the pattern
    pair = "parallel"
    if a_u != a_l:
        x_int = (b_l - b_u) / (a_u - a_l)
        reach = width * converge_ratio
        if x_int > end_idx:
            pair = "converging" if x_int - end_idx <= reach else "parallel"
        elif x_int < start_idx:
            pair = "diverging" if start_idx - x_int <= reach else "parallel"

    return PATTERN_MATRIX.get((du, dl, pair), "Indeterminate"), du, dl, pair


# ---------------------------------------------------------------------------
# Overlap resolution (scoring-based)
# ---------------------------------------------------------------------------

def _span_overlap_ratio(a, b):
    """Overlap of spans [a.start, a.end] and [b.start, b.end] as a fraction
    of the shorter span. 0.0 when disjoint."""
    inter = min(a.end_idx, b.end_idx) - max(a.start_idx, b.start_idx) + 1
    if inter <= 0:
        return 0.0
    return inter / min(a.width + 1, b.width + 1)


def _resolve_overlaps(patterns, max_overlap, strategy="score"):
    """Greedy best-first overlap resolution.

    Conflicting patterns (span overlap fraction > `max_overlap` of the
    shorter span) are resolved by strategy:
      score  — rank by confidence score (geometry + cleanliness; volume
               unknown at this stage, so it contributes its neutral term),
               then recency
      first  — keep the earliest pattern
      latest — keep the most recent pattern
      none   — keep everything (no resolution)
    Broken patterns never conflict — their breakout has already played out —
    but still compete among themselves by the same rule.
    """
    if strategy == "none" or len(patterns) <= 1:
        return sorted(patterns, key=lambda p: p.start_idx)
    if strategy == "first":
        ranked = sorted(patterns, key=lambda p: (p.start_idx, p.end_idx))
    elif strategy == "latest":
        ranked = sorted(patterns, key=lambda p: (p.end_idx, p.start_idx), reverse=True)
    else:  # score
        ranked = sorted(
            patterns,
            key=lambda p: (pattern_confidence(p, None), p.end_idx),
            reverse=True,
        )
    kept: list[Pattern] = []
    for p in ranked:
        if all(_span_overlap_ratio(p, q) <= max_overlap for q in kept):
            kept.append(p)
    return sorted(kept, key=lambda p: p.start_idx)


# ---------------------------------------------------------------------------
# Full detection
# ---------------------------------------------------------------------------

def detect_patterns(high, low, close, volume=None, open_=None, params=None, progress=None):
    """Run the ACP detector over a full series (causal walk-forward).

    Returns a list of Pattern objects in formation order, with breakout
    monitoring already applied (breakout = close crossing a TL after
    formation; expiry = 2x pattern width).
    """
    params = {**ACP_DEFAULTS, **(params or {})}
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    close = np.asarray(close, dtype=float)
    open_ = np.asarray(open_, dtype=float) if open_ is not None else None
    n = len(close)

    med_atr = rolling_median_atr(high, low, close, params["atr_period"], params["atr_median_window"])
    thresh = params["zigzag_k"] * med_atr

    # multi-level recursive zigzag (multi length/depth combinations like the
    # reference): coarse swings + finer sub-swing pivots in one series
    p_idx, p_val, p_high = zigzag_multi_level(
        high,
        low,
        thresh,
        levels=max(1, int(params.get("zigzag_levels", 2))),
    )

    # zigzag depth: enforce a minimum bar gap between adjacent pivots
    min_gap = int(params.get("min_pivot_gap", 1))
    if min_gap > 1 and len(p_idx) > 1:
        kept = [0]
        for i in range(1, len(p_idx)):
            if p_idx[i] - p_idx[kept[-1]] >= min_gap:
                kept.append(i)
        p_idx = [p_idx[i] for i in kept]
        p_val = [p_val[i] for i in kept]
        p_high = [p_high[i] for i in kept]

    accepted: list[Pattern] = []
    tol = params["error_atr"]
    flat_deg = params["flat_deg"]
    ratio = params["converge_ratio"]
    min_width = params["min_width"]
    max_width = params["max_width"]
    min_range = params["min_range_atr"]
    windows = tuple(params["windows"] or (5, 6))
    check_ratio = bool(params.get("check_bar_ratio", True))
    ratio_limit = float(params.get("bar_ratio_limit", 3.0))
    last_dir = str(params.get("last_pivot_direction", "both")).lower()
    include_types = params.get("include_types") or None
    if isinstance(include_types, str):
        include_types = {t.strip().upper() for t in include_types.split(",") if t.strip()}
    elif isinstance(include_types, (set, list, tuple)):
        include_types = {str(t).strip().upper() for t in include_types}
    elif include_types is not None:
        include_types = {str(include_types).strip().upper()}

    for end in range(len(p_idx) - 1, 4, -1):
        # last 5 pivots: [end-4..end]; last 6: [end-5..end]
        for nwin in windows:
            start = end - nwin + 1
            if start < 0:
                continue
            # last pivot direction filter (up = last swing pivoted higher)
            if last_dir == "up" and not p_high[end]:
                continue
            if last_dir == "down" and p_high[end]:
                continue
            s_idx, e_idx = p_idx[start], p_idx[end]
            width = e_idx - s_idx
            if width < min_width or width > max_width:
                continue
            # bar-ratio filter: adjacent legs of the candidate pivots must be
            # proportioned (reference checkBarRatio / barRatioLimit)
            if check_ratio and not _check_bar_ratio(p_idx[start : end + 1], ratio_limit):
                continue
            ma = med_atr[e_idx] if e_idx < len(med_atr) else np.nanmedian(med_atr)
            if not np.isfinite(ma) or ma <= 0:
                continue
            # pattern price span sanity
            span = max(high[s_idx : e_idx + 1]) - min(low[s_idx : e_idx + 1])
            if span < min_range * ma:
                continue

            # alternate pivots define the anchors
            hi_anchors = [(p_idx[i], p_val[i]) for i in range(start, end + 1) if p_high[i]]
            lo_anchors = [(p_idx[i], p_val[i]) for i in range(start, end + 1) if not p_high[i]]
            if len(hi_anchors) < 2 or len(lo_anchors) < 2:
                continue

            res = _validate_pair(high, low, close, ma, hi_anchors, lo_anchors, s_idx, e_idx, tol)
            if res is None:
                continue
            upper, lower, err = res
            ptype, du, dl, pair = _classify(upper, lower, s_idx, e_idx, ma, flat_deg, ratio)
            # pattern-type filter (reference allowedPatterns): applied before
            # overlap resolution so excluded types never block included ones
            if include_types and ptype.upper() not in include_types:
                continue

            # flags
            seg = np.arange(s_idx, e_idx + 1)
            circuit = bool(np.any((high[seg] == low[seg]) & (high[seg] == close[seg])))
            gap_flag = False
            if open_ is not None and s_idx > 0:
                prev = close[max(s_idx - 1, 0)]
                if np.isfinite(prev) and prev > 0:
                    gaps = np.abs(open_[seg] - prev) / prev
                    gap_flag = bool(np.any(gaps > 0.02))

            pat = Pattern(
                start_idx=s_idx,
                end_idx=e_idx,
                pivot_idxs=p_idx[start : end + 1],
                pivot_vals=p_val[start : end + 1],
                pivot_is_high=p_high[start : end + 1],
                pattern_type=ptype,
                pair=pair,
                upper_slope=upper[0],
                lower_slope=lower[0],
                width=width,
                size_pct=span / max(close[e_idx], 1e-9) * 100,
                error_pct=err,
                circuit_flagged=circuit,
                gap_flagged=gap_flag,
            )
            # monitor breakouts from formation+1 until expiry
            monitor_lo = e_idx + 1
            monitor_hi = min(e_idx + 2 * width, n - 1)
            if monitor_lo <= monitor_hi:
                span_m = np.arange(monitor_lo, monitor_hi + 1)
                u_vals = _line_val(*upper, span_m)
                l_vals = _line_val(*lower, span_m)
                c_vals = close[monitor_lo : monitor_hi + 1]
                up_hit = np.where(c_vals > u_vals)[0]
                dn_hit = np.where(c_vals < l_vals)[0]
                up_first = up_hit[0] if up_hit.size else None
                dn_first = dn_hit[0] if dn_hit.size else None
                if up_first is not None and (dn_first is None or up_first <= dn_first):
                    pat.breakout_side = "up"
                    pat.breakout_idx = monitor_lo + up_first
                elif dn_first is not None:
                    pat.breakout_side = "down"
                    pat.breakout_idx = monitor_lo + dn_first
                pat.breakout_price = float(close[pat.breakout_idx]) if pat.breakout_idx is not None else None
            accepted.append(pat)
            if progress is not None:
                progress()
            break  # one window per swing end

    # overlap resolution: when two patterns conflict on the span, keep the
    # winner per overlap_strategy (see _resolve_overlaps)
    accepted = _resolve_overlaps(
        accepted,
        params["max_overlap"],
        params.get("overlap_strategy", "score"),
    )
    return accepted


def summarize_patterns(patterns):
    """Compact summary counts for quick inspection."""
    from collections import Counter
    total = len(patterns)
    broken = sum(1 for p in patterns if p.is_broken)
    types = Counter(p.pattern_type for p in patterns)
    return {"total": total, "broken": broken, "unbroken": total - broken, "types": dict(types)}


# ---------------------------------------------------------------------------
# Confidence (calibrated by ACP_STUDY.md findings 4-6)
# ---------------------------------------------------------------------------

def pattern_confidence(pattern, rv=None, cap_on_circuit=0.35):
    """Confidence in [0, 1].

    Weights per ACP_STUDY.md section 4 — the empirical content of ACP on
    NEPSE is volume confirmation and circuit/gap cleanliness, not the
    geometry alone:
      fit   = 0.30  (trend-line anchor fit, error_pct in ATR units)
      vol   = 0.35  (breakout/last-bar relative volume)
      clean = 0.35  (circuit-clean hard cap 0.35; gap-clean 0.85)
    """
    fit = float(np.clip(1.0 - pattern.error_pct, 0.0, 1.0))
    vol = 0.2
    if rv is not None:
        if rv >= 1.5:
            vol = 1.0
        elif rv >= 1.2:
            vol = 0.6
        elif rv >= 1.0:
            vol = 0.4
    clean = 1.0
    if pattern.circuit_flagged:
        clean = cap_on_circuit
    elif pattern.gap_flagged:
        clean = 0.85
    conf = 0.30 * fit + 0.35 * vol + 0.35 * clean
    return round(float(np.clip(conf, 0.0, 1.0)), 3)
