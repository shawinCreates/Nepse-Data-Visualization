"""Automatic Elliott Wave counter — EW_STUDY.md §5 blueprint.

Causal pipeline (no lookahead):
  1. Zigzag backbone: threshold zigzag at k x median ATR14 (reuses
     services.patterns.zigzag_threshold / rolling_median_atr).
  2. Wave grammar: sliding windows over the swing sequence; impulses
     {R1..R5} acceptance + weighting, corrective {A,B,C} acceptance.
  3. Retracement bands calibrated to NEPSE (EW_STUDY §3.3): strong
     {0.382, 0.5, 0.618}, weak {0.786}, tolerance 0.05.
  4. Confidence = 0.50*ruleScore + 0.30*stability + 0.20*fibAnchor (§5.3);
     ruleScore pre-scaled by a circuit/gap cleanliness factor.
  5. Degree handling: daily k = 2.0; weekly k = 1.5 (finding 6).
  6. Leg flags for circuit-locked bars (H=L=C) and >2% overnight gaps;
     the count exposes `in_progress` honestly.
"""
from __future__ import annotations

import numpy as np

from .patterns import rolling_median_atr, zigzag_threshold

IMPULSE_MAX_RE5 = (0.382, 2.618)
CORRECT_C_RANGE = (0.618, 1.618)

EW_DEFAULTS = {
    "atr_period": 14,
    "atr_median_window": 250,
    "daily_k": 2.0,
    "weekly_k": 1.5,
    "perturb": (1.5, 2.5),  # stability thresholds
    "min_swing_gap": 4,
    "retr_low": 0.236,
    "retr_high": 0.886,
    "strong_fibs": (0.382, 0.5, 0.618),
    "weak_fibs": (0.786,),
    "fib_tol": 0.05,
    "w_r1": 0.30,
    "w_r2": 0.15,
    "w_r3": 0.20,
    "w_r4": 0.20,
    "w_r5": 0.15,
    "w_boost": 0.10,
    "c_rule": 0.50,
    "c_stability": 0.30,
    "c_fib": 0.20,
    "clean_gap": 0.85,
    "clean_circuit": 0.35,
}


def _med_atr(high, low, close, p):
    return rolling_median_atr(high, low, close, p["atr_period"], p["atr_median_window"])


def _swings(high, low, k, med, min_gap):
    idx, vals, highs = [], [], []
    zigzag_threshold(high, low, k * med, idx, vals, highs)
    if min_gap > 1 and len(idx) > 1:
        kept = [0]
        for i in range(1, len(idx)):
            if idx[i] - idx[kept[-1]] >= min_gap:
                kept.append(i)
        idx = [idx[i] for i in kept]
        vals = [vals[i] for i in kept]
        highs = [highs[i] for i in kept]
    return list(zip(idx, vals, highs))


def _legs(swings):
    out = []
    for i in range(1, len(swings)):
        out.append({
            "start_idx": swings[i - 1][0],
            "end_idx": swings[i][0],
            "start_price": float(swings[i - 1][1]),
            "end_price": float(swings[i][1]),
            "length": float(swings[i][1]) - float(swings[i - 1][1]),
            "retr": None,
            "circuit_locked": False,
            "gap": False,
            "label": "",
        })
    return out


def _flag_legs(legs, high, low, open, close, gap_pct):
    if open is None:
        open = close
    for leg in legs:
        s, e = leg["start_idx"], min(leg["end_idx"], len(close) - 1)
        seg = np.arange(s, e + 1)
        if np.any((high[seg] == low[seg]) & (high[seg] == close[seg])):
            leg["circuit_locked"] = True
        for i in seg:
            if i == 0:
                continue
            prev = close[i - 1]
            if np.isfinite(prev) and prev > 0 and np.isfinite(open[i]):
                if abs(open[i] - prev) / prev * 100 > gap_pct:
                    leg["gap"] = True
                    break


def _retr(prev_leg, cur_leg):
    a = abs(prev_leg["length"])
    return abs(cur_leg["length"]) / a if a > 0 else None


def _fib(v, p):
    """Proximity score to the calibrated NEPSE retracement bands (0..1)."""
    if v is None:
        return 0.0
    best = 0.0
    for band in p["strong_fibs"]:
        d = abs(v - band)
        if d <= 0.40:
            best = max(best, 1.0 - d / 0.40)
    for band in p["weak_fibs"]:
        if abs(v - band) <= p["fib_tol"]:
            best = max(best, 0.45)
    return min(1.0, best)


def _impulse(legs, p):
    """Best qualifying 5-leg impulse near the end; None if none qualifies."""
    best = None
    start_lo = max(0, len(legs) - 10)
    for start in range(len(legs) - 5, start_lo - 1, -1):
        five = legs[start : start + 5]
        l1, l2, l3, l4, l5 = five
        if l1["length"] <= 0:
            continue
        r2 = _retr(l1, l2)
        r4 = _retr(l3, l4)
        r5_ratio = abs(l5["length"]) / abs(l1["length"]) if l1["length"] else None
        r1_ok = l4["end_price"] > l1["start_price"]
        r2_ok = r2 is not None and p["retr_low"] <= r2 <= p["retr_high"]
        r3_ok = l3["length"] >= l1["length"] and l3["length"] >= abs(l5["length"])
        r4_ok = r4 is not None and p["retr_low"] <= r4 <= p["retr_high"]
        r5_ok = r5_ratio is not None and IMPULSE_MAX_RE5[0] <= r5_ratio <= IMPULSE_MAX_RE5[1]
        if not (r1_ok and r2_ok and r3_ok and r4_ok and r5_ok):
            continue
        score = 0.0
        rules = {}
        for name, ok, w in (
            ("R1", r1_ok, p["w_r1"]),
            ("R2", r2_ok, p["w_r2"]),
            ("R3", r3_ok, p["w_r3"]),
            ("R4", r4_ok, p["w_r4"]),
            ("R5", r5_ok, p["w_r5"]),
        ):
            rules[name] = bool(ok)
            if ok:
                score += w
        if abs(l3["length"]) >= 1.618 * abs(l1["length"]):
            score += p["w_boost"]
            rules["R4_EXT"] = True
        score = min(1.0, score)
        fib = (_fib(r2, p) + _fib(r4, p)) / 2
        if best is None or score > best[1]:
            best = (five, score, fib, {"retr2": r2, "retr4": r4, "rules": rules})
    if best is None:
        return None
    five, score, fib, rationale = best
    for i, leg in enumerate(five):
        leg["label"] = str(i + 1)
    if rationale["retr2"] is not None:
        five[1]["retr"] = round(rationale["retr2"], 3)
    if rationale["retr4"] is not None:
        five[3]["retr"] = round(rationale["retr4"], 3)
    return five, score, fib, rationale


def _corrective(legs, p):
    """3-leg zigzag correction near the end; None if none qualifies."""
    best = None
    start_lo = max(0, len(legs) - 8)
    for start in range(len(legs) - 3, start_lo - 1, -1):
        a, b, c = legs[start : start + 3]
        if a["length"] == 0:
            continue
        retr_b = _retr(a, b)
        c_ratio = abs(c["length"]) / abs(a["length"])
        b_ok = retr_b is not None and p["retr_low"] <= retr_b <= p["retr_high"]
        c_ok = CORRECT_C_RANGE[0] <= c_ratio <= CORRECT_C_RANGE[1]
        if not (b_ok and c_ok):
            continue
        score = 0.5 * float(b_ok) + 0.5 * float(c_ok)
        fib = (_fib(retr_b, p) + _fib(c_ratio, p)) / 2
        if best is None or score > best[1]:
            best = (
                [a, b, c],
                score,
                fib,
                {"retr_b": retr_b, "c_ratio": c_ratio, "rules": {"B": b_ok, "C": c_ok}},
            )
    if best is None:
        return None
    three, score, fib, rationale = best
    for leg, label in zip(three, ("A", "B", "C")):
        leg["label"] = label
    if rationale["retr_b"] is not None:
        three[1]["retr"] = round(rationale["retr_b"], 3)
    return three, score, fib, rationale


def _stab(high, low, close, k, p):
    """Fraction of perturbed thresholds reproducing the last-two-swing edges."""
    med = _med_atr(high, low, close, p)

    def edges(kk):
        piv = _swings(high, low, kk, med, p["min_swing_gap"])
        if len(piv) < 2:
            return None
        return {(bool(s[2]), round(float(s[1]), 4), s[0]) for s in piv[-2:]}

    base = edges(k)
    if base is None:
        return 0.0
    hits, total = 0, 0
    for kk in p["perturb"]:
        if abs(kk - k) < 1e-9:
            continue
        total += 1
        if edges(kk) == base:
            hits += 1
    return hits / total if total else 0.0


def count_waves(high, low, close, open_=None, degree="daily", k=None, params=None, _depth=0):
    """Count the most recent wave structure; entry point (causal).

    Returns a dict per EW_STUDY.md §5.5 output contract, or None when the
    series is too short or nothing qualifies.
    """
    p = {**EW_DEFAULTS, **(params or {})}
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    close = np.asarray(close, dtype=float)
    open_ = np.asarray(open_, dtype=float) if open_ is not None else None
    n = len(close)
    if n < 300:
        return None

    if k is None:
        k = p["weekly_k"] if degree == "weekly" else p["daily_k"]
    med = _med_atr(high, low, close, p)
    legs = _legs(_swings(high, low, k, med, p["min_swing_gap"]))
    if len(legs) < 3:
        return None
    _flag_legs(legs, high, low, open_, close, 2.0)

    imp = _impulse(legs, p)
    cor = _corrective(legs, p)

    if imp is not None and (cor is None or imp[1] >= 0.85 * cor[1]):
        structure = "impulse"
        kept, score, fib, rationale = imp
    elif cor is not None:
        structure = "corrective"
        kept, score, fib, rationale = cor
    else:
        return None

    flags = {
        "circuit_locked": any(l["circuit_locked"] for l in kept),
        "gap": any(l["gap"] for l in kept),
    }
    clean = (
        p["clean_circuit"] if flags["circuit_locked"]
        else p["clean_gap"] if flags["gap"] else 1.0
    )
    stab = _stab(high, low, close, k, p)
    confidence = min(
        1.0,
        p["c_rule"] * score * clean + p["c_stability"] * stab + p["c_fib"] * fib,
    )

    alternates = []
    if _depth < 1:
        for kk in p["perturb"]:
            alt = count_waves(high, low, close, None if open_ is None else open_,
                              degree=degree, k=kk, params=p, _depth=_depth + 1)
            if alt and alt["structure"] != structure:
                alternates.append({"k": kk, "structure": alt["structure"],
                                   "confidence": alt["confidence"]})
                if len(alternates) >= 2:
                    break

    return {
        "degree": degree,
        "k": k,
        "structure": structure,
        "confidence": round(confidence, 3),
        "rule_score": round(score, 3),
        "stability": round(stab, 3),
        "fib_anchor": round(fib, 3),
        "flags": flags,
        "rationale": {"rules": rationale["rules"],
                      "retr2": rationale.get("retr2"),
                      "retr4": rationale.get("retr4")},
        "in_progress": kept[-1]["end_idx"] >= n - 1,
        "alternates": alternates,
        "legs": [
            {
                "label": l["label"],
                "start_idx": l["start_idx"],
                "end_idx": l["end_idx"],
                "start_price": round(l["start_price"], 2),
                "end_price": round(l["end_price"], 2),
                "retr": l["retr"],
                "circuit_locked": l["circuit_locked"],
                "gap": l["gap"],
            }
            for l in kept
        ],
    }
