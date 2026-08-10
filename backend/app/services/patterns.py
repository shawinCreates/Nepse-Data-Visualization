"""Auto Chart Patterns (ACP) detector — implementation of
auto-chart-patterns-implementation-guide.md.

Five stages, all operating in bar-index space (trend lines are defined by
slope-per-bar):

  1. Base zigzag  — swing pivots from a minimum-bar-spacing rule (`length`)
  2. Recursive levels — zigzag-of-zigzag built on a trailing `depth`-pivot
     buffer
  3. Pattern scan — slide a `num_pivots`-wide window over each level's
     pivots and test for a valid trend-line pair
  4. Classification — 13-type lookup from line directions + pair dynamics
  5. Filters — last-pivot direction, leg bar ratio, overlap, type toggles,
     max patterns on chart

Everything is deterministic and computed over the full series (no live
repainting concerns for daily NEPSE bars).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

import numpy as np

# ---------------------------------------------------------------------------
# Defaults (guide §8)
# ---------------------------------------------------------------------------

PATTERN_DEFAULTS = {
    "zigzag_rows": [
        {"enabled": True, "length": 8, "depth": 55},
        {"enabled": False, "length": 13, "depth": 34},
        {"enabled": False, "length": 21, "depth": 21},
        {"enabled": False, "length": 34, "depth": 13},
    ],
    "num_pivots": 5,             # 5 or 6 — how many trailing pivots define a window
    "error_threshold": 0.003,    # ~0.3%, calibrate empirically (guide §3.3)
    "flat_threshold": 0.15,      # k in `flatThreshold = k * ATR / barSpan` (guide §5.1)
    "last_pivot_direction": "both",  # up | down | both
    "verify_bar_ratio": True,
    "max_leg_ratio": 4,          # longest/shortest zigzag leg ratio limit
    "avoid_overlap": True,
    "max_patterns": 20,
    "ignore_zero_volume": True,  # NEPSE tuning: flat no-trade bars can't break rule 3
    "min_bars": 60,
}

# All 13 pattern types (guide §5.3), with their broader group tags (§3.4).
PATTERN_GROUPS = {
    "Wedges": [
        "Rising Wedge Expanding",
        "Rising Wedge Contracting",
        "Falling Wedge Expanding",
        "Falling Wedge Contracting",
    ],
    "Channels": [
        "Ascending Channel",
        "Descending Channel",
        "Ranging Channel",
    ],
    "Triangles": [
        "Ascending Triangle Expanding",
        "Ascending Triangle Contracting",
        "Descending Triangle Expanding",
        "Descending Triangle Contracting",
        "Converging Triangle",
        "Diverging Triangle",
    ],
}

ALL_PATTERN_TYPES = [
    t for group in ("Wedges", "Channels", "Triangles") for t in PATTERN_GROUPS[group]
]

GROUP_OF_TYPE = {t: g for g, types in PATTERN_GROUPS.items() for t in types}

# (upper dir, lower dir, relationship) -> pattern type (guide §5.3)
PATTERN_TABLE = {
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
class Pivot:
    index: int
    price: float
    is_high: bool


@dataclass
class Pattern:
    level: int
    pivots: list = field(default_factory=list)  # list[Pivot], window order
    pattern_type: str = "Indeterminate"
    group: str = ""
    upper_slope: float = 0.0
    lower_slope: float = 0.0
    error_pct: float = 0.0
    circuit_flagged: bool = False

    @property
    def start_idx(self):
        return self.pivots[0].index

    @property
    def end_idx(self):
        return self.pivots[-1].index

    @property
    def width(self):
        return self.end_idx - self.start_idx


# ---------------------------------------------------------------------------
# ATR helper (causal, matches the guide's ATR-scaled flat threshold)
# ---------------------------------------------------------------------------

def atr_series(high, low, close, period=14):
    """Wilder ATR(period). Causal: atr[i] uses bars 0..i only."""
    h, l, c = np.asarray(high, float), np.asarray(low, float), np.asarray(close, float)
    n = len(c)
    tr = np.empty(n)
    tr[0] = h[0] - l[0]
    if n > 1:
        prev = np.roll(c, 1)
        prev[0] = c[0]
        tr[1:] = np.maximum(
            h[1:] - l[1:],
            np.maximum(np.abs(h[1:] - prev[1:]), np.abs(l[1:] - prev[1:])),
        )
    atr = np.empty(n)
    atr[0] = tr[0]
    alpha = 1.0 / period
    for i in range(1, n):
        atr[i] = atr[i - 1] + alpha * (tr[i] - atr[i - 1])
    return atr


def _median_atr(atr, lo, hi):
    """Median ATR over bar indices [lo, hi], or a trailing fallback."""
    lo = max(0, lo)
    hi = min(len(atr) - 1, hi)
    if lo > hi:
        return None
    values = atr[lo : hi + 1]
    values = values[np.isfinite(values)]
    if values.size == 0:
        return None
    return float(np.median(values))


# ---------------------------------------------------------------------------
# Stage 1 — base zigzag (guide §2.1)
# ---------------------------------------------------------------------------

def compute_base_zigzag(high, low, length):
    """Swing pivots from the minimum-bar-spacing rule.

    `length` = minimum bars between two consecutive confirmed pivots (this
    is the only thing that controls pivot spacing). A pivot high confirms at
    `i` when `high[i]` is the max of the trailing `length` window and the
    previous confirmed pivot is a low (and vice versa). While the last
    confirmed pivot keeps making further extremes in its own direction it
    extends (repaints) to the newest bar.

    Returns a list of Pivot records in formation order (alternating
    high/low).
    """
    n = len(high)
    pivots: list[Pivot] = []
    last_type = None  # "high" | "low"
    last_index = None
    last_price = None

    for i in range(n):
        lo = max(0, i - length + 1)
        is_candidate_high = high[i] >= np.max(high[lo : i + 1])
        is_candidate_low = low[i] <= np.min(low[lo : i + 1])

        spaced = last_index is None or i - last_index >= length

        if last_type != "high" and is_candidate_high and spaced:
            pivots.append(Pivot(i, float(high[i]), True))
            last_type, last_index, last_price = "high", i, float(high[i])
        elif last_type != "low" and is_candidate_low and spaced:
            pivots.append(Pivot(i, float(low[i]), False))
            last_type, last_index, last_price = "low", i, float(low[i])
        elif last_type == "high" and high[i] > last_price:
            pivots[-1] = Pivot(i, float(high[i]), True)
            last_index, last_price = i, float(high[i])
        elif last_type == "low" and low[i] < last_price:
            pivots[-1] = Pivot(i, float(low[i]), False)
            last_index, last_price = i, float(low[i])

    return pivots


# ---------------------------------------------------------------------------
# Stage 2 — recursive levels (guide §2.2)
# ---------------------------------------------------------------------------

def compute_zigzag_on_pivot_series(buffer):
    """Zigzag-of-zigzag over a level's pivot series.

    Base pivots already alternate high/low and every pivot is a local
    extreme relative to its opposite-type neighbours, so the only thing
    that can separate a coarser scale is dominance over the adjacent
    same-type pivots: a high survives only if it is at least as high as
    the highs two positions away (the previous and next high), and a low
    survives only if it is at most as low as the neighbouring lows. The
    result is a strict subset of the input that still alternates
    (guide §2.2).
    """
    n = len(buffer)
    if n < 2:
        return list(buffer)
    kept: list[Pivot] = []
    for i, p in enumerate(buffer):
        prev_same = buffer[i - 2].price if i >= 2 else None
        next_same = buffer[i + 2].price if i + 2 < n else None
        if p.is_high:
            ok = True
            if prev_same is not None and p.price < prev_same:
                ok = False
            if next_same is not None and p.price < next_same:
                ok = False
        else:
            ok = True
            if prev_same is not None and p.price > prev_same:
                ok = False
            if next_same is not None and p.price > next_same:
                ok = False
        if ok:
            kept.append(p)
    # drop the weaker of any same-type pair produced by removals so the
    # alternation property survives into deeper levels
    out: list[Pivot] = []
    for p in kept:
        if out and out[-1].is_high == p.is_high:
            if p.is_high:
                if p.price > out[-1].price:
                    out[-1] = p
            elif p.price < out[-1].price:
                out[-1] = p
        else:
            out.append(p)
    return out


def build_recursive_levels(base_pivots, depth, num_pivots):
    """levels[0] = base; each higher level is the zigzag of the last
    `depth` pivots of the level below. Recursion stops when a level has
    fewer than `num_pivots` pivots (nothing a pattern window could use)
    or no longer shrinks (everything is already a local extreme).
    """
    levels = [base_pivots]
    current = base_pivots
    while True:
        buffer = current[-depth:]
        next_level = compute_zigzag_on_pivot_series(buffer)
        if len(next_level) < num_pivots or len(next_level) >= len(current):
            break
        levels.append(next_level)
        current = next_level
    return levels


# ---------------------------------------------------------------------------
# Stage 3 — sliding-window pattern scan (guide §4)
# ---------------------------------------------------------------------------

def fit_line(points):
    """Least-squares fit over (index, price) points, in bar-index space.

    Returns (slope, intercept) with price = slope * index + intercept. An
    exact 2-point line when only two points are given.
    """
    n = len(points)
    if n == 0:
        return 0.0, 0.0
    xs = np.array([p[0] for p in points], dtype=float)
    ys = np.array([p[1] for p in points], dtype=float)
    if n == 1:
        return 0.0, float(ys[0])
    if n == 2:
        dx = xs[1] - xs[0]
        if dx == 0:
            return 0.0, float(ys[0])
        a = (ys[1] - ys[0]) / dx
        return float(a), float(ys[0] - a * xs[0])
    x_mean, y_mean = xs.mean(), ys.mean()
    sxy = np.sum((xs - x_mean) * (ys - y_mean))
    sxx = np.sum((xs - x_mean) ** 2)
    if sxx == 0:
        return 0.0, float(y_mean)
    a = sxy / sxx
    return float(a), float(y_mean - a * x_mean)


def _price_at(line, index):
    return line[0] * index + line[1]


def _lines_intersect_within(upper, lower, lo, hi):
    """True when the two lines cross at a bar index inside (lo, hi)."""
    au, bu = upper
    al, bl = lower
    if au == al:
        return False
    x_int = (bl - bu) / (au - al)
    return lo < x_int < hi


def is_valid_pattern(high, low, volume, pivots, upper, lower, error_threshold,
                     ignore_zero_volume=True):
    """Guide §4.2 — all four rules must hold for the window to be a
    pattern candidate. `pivots` are the window's Pivot records in order.
    Returns the max relative anchor error, or None when invalid.
    """
    highs = [p for p in pivots if p.is_high]
    lows = [p for p in pivots if not p.is_high]
    if len(highs) < 2 or len(lows) < 2:
        return None

    # 1+2. every pivot high sits on the upper line, every low on the lower
    #      line, within the relative error threshold
    err = 0.0
    for p in highs:
        if p.price <= 0:
            return None
        e = abs(_price_at(upper, p.index) - p.price) / p.price
        if e > error_threshold:
            return None
        err = max(err, e)
    for p in lows:
        if p.price <= 0:
            return None
        e = abs(_price_at(lower, p.index) - p.price) / p.price
        if e > error_threshold:
            return None
        err = max(err, e)

    lo, hi = pivots[0].index, pivots[-1].index

    # 3. no candle between first and last pivot pokes outside the channel
    #    (zero-volume NEPSE bars excluded per guide §9 unless disabled)
    for i in range(lo, hi + 1):
        if ignore_zero_volume and volume[i] == 0:
            continue
        if high[i] > _price_at(upper, i) * (1 + error_threshold):
            return None
        if low[i] < _price_at(lower, i) * (1 - error_threshold):
            return None

    # 4. the two trend lines must not cross inside the pattern span
    if _lines_intersect_within(upper, lower, lo, hi):
        return None

    return err


# ---------------------------------------------------------------------------
# Stage 4 — classification (guide §5)
# ---------------------------------------------------------------------------

def direction(slope, span, atr, flat_threshold):
    """flat when the slope is small against `k * ATR / barSpan` — the
    guide's ATR-scaled flat threshold (price/bar units on both sides).
    """
    if span <= 0 or atr is None or atr <= 0:
        limit = flat_threshold
    else:
        limit = flat_threshold * atr / span
    if abs(slope) <= limit:
        return "flat"
    return "rising" if slope > 0 else "falling"


def relationship(upper_slope, lower_slope, span, atr, flat_threshold):
    if span <= 0 or atr is None or atr <= 0:
        tol = flat_threshold
    else:
        tol = flat_threshold * atr / span
    if abs(upper_slope - lower_slope) <= tol:
        return "parallel"
    return "converging" if upper_slope < lower_slope else "diverging"


def classify(upper, lower, span, atr, flat_threshold):
    du = direction(upper[0], span, atr, flat_threshold)
    dl = direction(lower[0], span, atr, flat_threshold)
    rel = relationship(upper[0], lower[0], span, atr, flat_threshold)
    ptype = PATTERN_TABLE.get((du, dl, rel), "Indeterminate")
    return ptype, GROUP_OF_TYPE.get(ptype, "")


# ---------------------------------------------------------------------------
# Stage 5 — filters (guide §6)
# ---------------------------------------------------------------------------

def _leg_ratio(pivots):
    """longest / shortest pivot-to-pivot leg (in bars)."""
    legs = [b.index - a.index for a, b in zip(pivots, pivots[1:])]
    legs = [l for l in legs if l > 0]
    if len(legs) < 2:
        return None
    return max(legs) / min(legs)


def _overlaps_any(candidate, accepted):
    """Avoid overlap: reject a pattern whose start index falls inside an
    already-accepted pattern's span (same level, guide §6).
    """
    for p in accepted:
        if p.start_idx <= candidate.start_idx <= p.end_idx:
            return True
    return False


def accepted_patterns(candidates, filters):
    """Stage 5 — apply the filters in guide §6 order, keep at most
    `max_patterns` of the most recent."""
    last_dir = filters.get("last_pivot_direction", "both")
    verify = bool(filters.get("verify_bar_ratio", True))
    max_ratio = float(filters.get("max_leg_ratio", 4))
    avoid = bool(filters.get("avoid_overlap", True))
    max_patterns = int(filters.get("max_patterns", 20))
    enabled = filters.get("enabled_pattern_types")
    if enabled:
        enabled = {str(t).strip().lower() for t in enabled}
    else:
        enabled = None

    accepted: list[Pattern] = []
    for c in candidates:
        if last_dir != "both":
            want_high = last_dir == "up"
            if c.pivots[-1].is_high != want_high:
                continue
        if verify:
            ratio = _leg_ratio(c.pivots)
            if ratio is not None and ratio > max_ratio:
                continue
        if avoid and _overlaps_any(c, accepted):
            continue
        if enabled and c.pattern_type.lower() not in enabled:
            continue
        accepted.append(c)
        if len(accepted) >= max_patterns:
            break
    return accepted


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def detect_patterns(high, low, close, volume, params=None):
    """Run Stages 1–5 over a full series.

    Returns accepted Pattern objects, newest-last (sorted by end index).
    """
    params = {**PATTERN_DEFAULTS, **(params or {})}
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    close = np.asarray(close, dtype=float)
    volume = np.asarray(volume, dtype=float)
    n = len(close)
    if n < params["min_bars"]:
        return []

    atr = atr_series(high, low, close)
    num_pivots = int(params["num_pivots"])
    error_threshold = float(params["error_threshold"])
    flat_threshold = float(params["flat_threshold"])
    ignore_zero_volume = bool(params.get("ignore_zero_volume", True))

    rows = params["zigzag_rows"] or [{"enabled": True, "length": 8, "depth": 55}]
    candidates: list[Pattern] = []

    for row in rows:
        if not row.get("enabled", True):
            continue
        length = max(1, int(row.get("length", 8)))
        depth = max(num_pivots, int(row.get("depth", 55)))

        base = compute_base_zigzag(high, low, length)
        if len(base) < num_pivots:
            continue

        # each zigzag row is its own independent family of recursive levels
        for level, pivots in enumerate(build_recursive_levels(base, depth, num_pivots)):
            # slide a num_pivots-wide window over every historical window
            for start in range(0, len(pivots) - num_pivots + 1):
                window = pivots[start : start + num_pivots]
                lo, hi = window[0].index, window[-1].index
                if hi - lo < num_pivots - 1:
                    continue
                upper = fit_line([(p.index, p.price) for p in window if p.is_high])
                lower = fit_line([(p.index, p.price) for p in window if not p.is_high])
                err = is_valid_pattern(
                    high, low, volume, window, upper, lower,
                    error_threshold, ignore_zero_volume,
                )
                if err is None:
                    continue
                span = hi - lo
                med_atr = _median_atr(atr, lo, hi)
                ptype, group = classify(upper, lower, span, med_atr, flat_threshold)
                if ptype == "Indeterminate":
                    continue
                circuit = bool(np.any((high[lo : hi + 1] == low[lo : hi + 1])
                                      & (high[lo : hi + 1] == close[lo : hi + 1])))
                candidates.append(Pattern(
                    level=level,
                    pivots=list(window),
                    pattern_type=ptype,
                    group=group,
                    upper_slope=upper[0],
                    lower_slope=lower[0],
                    error_pct=err,
                    circuit_flagged=circuit,
                ))

    if not candidates:
        return []

    # per-level overlap filter, then merge levels and dedupe near-identical
    # patterns across levels (heavily overlapping spans keep the tighter fit)
    merged = []
    for level in range(max(c.level for c in candidates) + 1):
        level_candidates = [c for c in candidates if c.level == level]
        level_candidates.sort(key=lambda c: (c.end_idx, c.start_idx))
        for c in accepted_patterns(level_candidates, params):
            merged.append(c)

    merged.sort(key=lambda c: c.end_idx)
    deduped: list[Pattern] = []
    for c in merged:
        conflict = None
        for k in deduped:
            inter = min(c.end_idx, k.end_idx) - max(c.start_idx, k.start_idx) + 1
            if inter <= 0:
                continue
            overlap = inter / min(c.width + 1, k.width + 1)
            if overlap > 0.7:
                conflict = k
                break
        if conflict is None:
            deduped.append(c)
        elif c.error_pct < conflict.error_pct:
            deduped.remove(conflict)
            deduped.append(c)
    return deduped
