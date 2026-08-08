"""ACP backtest harness — run Trendoscope-ruleset pattern detection over every
currently-traded NEPSE script and measure breakout forward returns.

Method (walk-forward, no lookahead):
  * Universe: symbols present in the ohlcv table on the latest trade date
    (349 scripts), full history 2010-01-03 -> 2026-08-03.
  * Detection: services/patterns.detect_patterns() — causal threshold zigzag
    (k x rolling median ATR14) + 3-bar pivot degree, 5/6-pivot trend-line
    pairs, 13-type classification. Confirmed bars only.
  * Completion: close crossing the upper/lower trend line after formation
    (up to 2x pattern width).
  * Forward returns: +5/+10/+20/+40 trading days from the breakout close,
    gross and net of a 0.85% round-trip (0.40%+0.40% commission + 0.015%
    SEBON + DP). NEPSE has no retail shorting -> tradable verdict is the
    long-only (upward-breakout) set; bi-directional reported for the ACP
    native view.
  * Baselines: (a) event-matched random entries per symbol, bootstrap CI
    over symbols; (b) excess return vs an equal-weight universe index.

Outputs: Data/backtests/acp_results.json + acp_events.csv, summary prints.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.services.patterns import ACP_DEFAULTS, detect_patterns, rolling_median_atr  # noqa: E402

DB_PATH = ROOT / "Data" / "database" / "nepse.db"
OUT_DIR = ROOT / "Data" / "backtests"
WARMUP = 300  # bars before any pattern can form (ATR window + buffer)
ROUND_TRIP = 0.0085
HORIZONS = (5, 10, 20, 40)
SPLIT = "2015-01-01"
N_BOOT = 200
WORKERS = int(os.environ.get("ACP_WORKERS", "8"))


def load_symbols(conn):
    row = conn.execute("SELECT MAX(date) FROM ohlcv").fetchone()
    latest = row[0]
    rows = conn.execute(
        "SELECT DISTINCT symbol FROM ohlcv WHERE date = ? AND symbol <> 'N/A' ORDER BY symbol",
        (latest,),
    ).fetchall()
    return [r[0] for r in rows], latest


def load_series(conn, symbol):
    rows = conn.execute(
        """SELECT date, open, high, low, close, volume, prev_close, turnover
           FROM ohlcv WHERE symbol = ? ORDER BY date""",
        (symbol,),
    ).fetchall()
    if not rows:
        return None
    dates = [r[0] for r in rows]
    arr = {
        "open": np.array([r[1] for r in rows], dtype=float),
        "high": np.array([r[2] for r in rows], dtype=float),
        "low": np.array([r[3] for r in rows], dtype=float),
        "close": np.array([r[4] for r in rows], dtype=float),
        "volume": np.array([r[5] if r[5] is not None else 0.0 for r in rows], dtype=float),
        "prev_close": np.array([r[6] if r[6] is not None else np.nan for r in rows], dtype=float),
        "turnover": np.array([r[7] if r[7] is not None else 0.0 for r in rows], dtype=float),
    }
    return dates, arr


def forward_returns(close, idx, horizons=HORIZONS):
    n = len(close)
    out = {}
    for h in horizons:
        j = idx + h
        if j < n:
            out[h] = close[j] / close[idx] - 1.0
        else:
            out[h] = None
    return out


def run_symbol(conn_path, symbol):
    """Detect patterns + compute breakout events for one symbol."""
    conn = sqlite3.connect(conn_path, timeout=30)
    try:
        return _run_symbol(conn, symbol)
    finally:
        conn.close()


def _run_symbol(conn, symbol):
    data = load_series(conn, symbol)
    if data is None:
        return symbol, None
    dates, arr = data
    n = len(arr["close"])
    if n < WARMUP + 60:
        return symbol, None

    patterns = detect_patterns(
        arr["high"], arr["low"], arr["close"], arr["volume"],
        open_=arr["open"],
        params={**ACP_DEFAULTS, "zigzag_k": 2.0},
    )

    events = []
    vol_avg = np.convolve(np.nan_to_num(arr["volume"]), np.ones(20) / 20, mode="full")[:n]
    vol_avg = np.where(vol_avg == 0, np.nan, vol_avg)

    for p in patterns:
        if not p.is_broken or p.breakout_idx is None or p.breakout_idx < WARMUP:
            continue
        bi = p.breakout_idx
        rets = forward_returns(arr["close"], bi)
        direction = 1.0 if p.breakout_side == "up" else -1.0
        gross = {h: (direction * r if r is not None else None) for h, r in rets.items()}
        net = {h: (g - ROUND_TRIP if g is not None else None) for h, g in gross.items()}
        rv = None
        if vol_avg[bi] and vol_avg[bi] > 0:
            rv = float(arr["volume"][bi] / vol_avg[bi])
        gap_at_break = None
        if bi > 0 and np.isfinite(arr["prev_close"][bi]) and arr["prev_close"][bi] > 0:
            gap_at_break = float((arr["open"][bi] - arr["prev_close"][bi]) / arr["prev_close"][bi])
        events.append({
            "symbol": symbol,
            "date": dates[bi],
            "date_idx": bi,
            "pattern_type": p.pattern_type,
            "breakout_side": p.breakout_side,
            "width": p.width,
            "size_pct": round(p.size_pct, 3),
            "error_pct": round(p.error_pct, 3),
            "pair": p.pair,
            "circuit_flagged": int(p.circuit_flagged),
            "gap_flagged": int(p.gap_flagged),
            "rv": round(rv, 3) if rv is not None else None,
            "gap_at_break": round(gap_at_break, 4) if gap_at_break is not None else None,
            "gross": gross,
            "net": net,
            "close": float(arr["close"][bi]),
        })
    return symbol, {"dates": dates, "events": events, "n_patterns": len(patterns),
                    "n": n, "close": arr["close"]}


def build_universe_index(symbol_results):
    """Equal-weight universe close index over the union of dates."""
    date_set = set()
    per_symbol = {}
    for symbol, res in symbol_results:
        if not res:
            continue
        dates = res["dates"]
        date_set.update(dates)
        per_symbol[symbol] = (dates, res["close"])
    all_dates = sorted(date_set)
    pos = {d: i for i, d in enumerate(all_dates)}
    n = len(all_dates)
    mat = np.full((len(per_symbol), n), np.nan)
    for j, (symbol, (dates, close)) in enumerate(per_symbol.items()):
        idxs = [pos[d] for d in dates]
        mat[j, idxs] = close
    prev = np.roll(mat, 1, axis=1)
    prev[:, 0] = np.nan
    with np.errstate(all="ignore"):
        rets = mat / prev - 1.0
        rets[~np.isfinite(rets)] = np.nan
        mean_ret = np.nanmean(rets, axis=0)
    mean_ret = np.where(np.isfinite(mean_ret), mean_ret, 0.0)
    idx = np.cumprod(1.0 + mean_ret)
    return all_dates, pos, idx


def excess_returns(event, pos, idx, horizons=HORIZONS):
    i = pos.get(event["date"])
    if i is None:
        return {h: None for h in horizons}
    out = {}
    for h in horizons:
        j = i + h
        if j < len(idx):
            uni = idx[j] / idx[i] - 1.0
            g = event["gross"].get(h)
            out[h] = g - uni if g is not None else None
    return out


def bootstrap_ci(values, n_boot=N_BOOT, rng=None):
    """Bootstrap 95% CI of the mean over symbol-mean vectors (correlation-safe)."""
    values = np.asarray([v for v in values if v is not None and np.isfinite(v)], dtype=float)
    if values.size == 0:
        return None, None, None
    rng = rng or np.random.default_rng(42)
    means = np.empty(n_boot)
    for b in range(n_boot):
        s = rng.choice(values, size=values.size, replace=True)
        means[b] = s.mean()
    return float(values.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def main():
    t0 = time.time()
    conn = sqlite3.connect(DB_PATH)
    symbols, latest = load_symbols(conn)
    print(f"[acp] universe: {len(symbols)} symbols active at {latest}")

    results = []
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = {ex.submit(run_symbol, str(DB_PATH), s): s for s in symbols}
        done = 0
        for fut in as_completed(futs):
            symbol, res = fut.result()
            results.append((symbol, res))
            done += 1
            if done % 50 == 0:
                print(f"[acp] {done}/{len(symbols)} symbols done ({time.time()-t0:.0f}s)")
    conn.close()

    symbol_results = [(s, r) for s, r in results if r]
    print(f"[acp] symbols with enough history: {len(symbol_results)}")

    # ---- collect events -------------------------------------------------
    events = []
    for symbol, res in symbol_results:
        events.extend(res["events"])
    print(f"[acp] patterns detected: {sum(r['n_patterns'] for _, r in symbol_results)}")
    print(f"[acp] breakout events: {len(events)}")

    # universe index for excess returns
    all_dates, pos, idx = build_universe_index(symbol_results)

    # per-symbol means (correlation-safe aggregation unit)
    per_symbol = defaultdict(lambda: {h: {"gross": [], "net": [], "long": [], "uni": []} for h in HORIZONS})
    for ev in events:
        s = per_symbol[ev["symbol"]]
        ex = excess_returns(ev, pos, idx)
        is_long = ev["breakout_side"] == "up"
        for h in HORIZONS:
            if ev["net"].get(h) is not None:
                s[h]["net"].append(ev["net"][h])
            if ev["gross"].get(h) is not None:
                s[h]["gross"].append(ev["gross"][h])
            if is_long and ev["net"].get(h) is not None:
                s[h]["long"].append(ev["net"][h])
            if ex.get(h) is not None:
                s[h]["uni"].append(ex[h])

    def pooled_and_boot(key, h):
        vec = []
        for sym, res in symbol_results:
            v = per_symbol[sym][h][key]
            if v:
                vec.append(np.mean(v))
        return bootstrap_ci(vec)

    # random-entry baseline: per symbol, matched event count, random bars
    # (vectorized: no per-event python loops)
    rng = np.random.default_rng(7)
    base = defaultdict(lambda: defaultdict(list))  # h -> metric -> bootstrap draws
    prep = []  # (n, close, uni_pos, n_ev) per symbol
    for symbol, res in symbol_results:
        n_ev = sum(1 for e in events if e["symbol"] == symbol)
        if n_ev == 0:
            continue
        n = res["n"]
        uni_pos = None
        if res["dates"]:
            uni_pos = np.array([pos.get(d, -1) for d in res["dates"]], dtype=np.int64)
        prep.append((n, res["close"], uni_pos, n_ev))

    for h in HORIZONS:
        for key in ("net", "long", "uni"):
            draws = []
            for _ in range(N_BOOT):
                sym_means = []
                for n, close, uni_pos, n_ev in prep:
                    ends = n - 1 - h
                    if ends <= WARMUP:
                        continue
                    idxs = rng.integers(WARMUP, ends + 1, size=n_ev)
                    r = close[idxs + h] / close[idxs] - 1.0
                    fin = np.isfinite(r)
                    if not fin.any():
                        continue
                    r = r[fin]
                    if key == "net":
                        side = rng.random(r.size) < 0.5
                        rr = np.where(side, r, -r)
                    elif key == "long":
                        rr = r  # random long entries
                    else:  # "uni": gross excess vs equal-weight universe
                        side = rng.random(r.size) < 0.5
                        p0 = uni_pos[idxs[fin]] if uni_pos is not None else None
                        if p0 is None or np.any(p0 < 0):
                            continue
                        u = idx[p0 + h] / idx[p0] - 1.0
                        rr = np.where(side, r - u, -(r - u))
                    sym_means.append(np.mean(rr))
                if sym_means:
                    draws.append(float(np.mean(sym_means)))
            base[h][key] = (float(np.mean(draws)),
                            float(np.percentile(draws, 2.5)),
                            float(np.percentile(draws, 97.5)),
                            draws)

    # ---- aggregated tables ----------------------------------------------
    def table(metric, title):
        print(f"\n=== {title} (net-of-cost, per-symbol mean bootstrapped) ===")
        print(f"{'H':>4} {'n_ev':>7} {'mean':>8} {'ci_lo':>8} {'ci_hi':>8} {'rand':>8} {'rand_lo':>8} {'rand_hi':>8} {'p':>7}")
        for h in HORIZONS:
            mean, lo, hi = pooled_and_boot(metric, h)
            if mean is None:
                continue
            rmean, rlo, rhi, draws = base[h][metric]
            n_ev = sum(1 for e in events if e["net"].get(h) is not None and (metric != "long" or e["breakout_side"] == "up"))
            draws = np.asarray(draws)
            one_sided = np.mean(draws >= mean) if mean >= 0 else np.mean(draws <= mean)
            p = min(1.0, 2.0 * one_sided)
            print(f"{h:>4} {n_ev:>7} {mean:>8.4f} {lo:>8.4f} {hi:>8.4f} {rmean:>8.4f} {rlo:>8.4f} {rhi:>8.4f} {p:>7.4f}")

    table("net", "ALL breakouts, bi-directional")
    table("long", "UPWARD breakouts only (tradable long-only)")

    print("\n=== Excess vs equal-weight universe (gross) ===")
    for h in HORIZONS:
        mean, lo, hi = pooled_and_boot("uni", h)
        rmean, rlo, rhi, _ = base[h]["uni"]
        if mean is not None:
            print(f"H={h:>3} excess {mean:>8.4f} [{lo:>8.4f}, {hi:>8.4f}]  random {rmean:>8.4f} [{rlo:>8.4f}, {rhi:>8.4f}]")

    # per-type at +10/+20 (pooled, net, long-only view for longs; both dirs)
    print("\n=== Per-pattern-type (net of costs, pooled, H=10/20) ===")
    by_type = defaultdict(lambda: defaultdict(list))
    for ev in events:
        for h in (10, 20):
            v = ev["net"].get(h)
            if v is not None and np.isfinite(v):
                by_type[ev["pattern_type"]][h].append(v)
    rows = []
    for t, hs in by_type.items():
        for h in (10, 20):
            v = hs[h]
            if len(v) >= 10:
                rows.append((np.mean(v), np.median(v), len(v), t, h))
    rows.sort(reverse=True)
    print(f"{'type':<32} {'H':>3} {'n':>7} {'mean':>8} {'median':>8} {'win%':>6}")
    for mean, med, n, t, h in rows:
        v = by_type[t][h]
        win = np.mean([1.0 if x > 0 else 0.0 for x in v]) * 100
        print(f"{t:<32} {h:>3} {n:>7} {mean:>8.4f} {med:>8.4f} {win:>6.1f}")

    # flags analysis
    print("\n=== Flags (net H=10, pooled) ===")
    def _fin(vals):
        return [v for v in vals if v is not None and np.isfinite(v)]
    for flag, fv in (("circuit_flagged", True), ("gap_flagged", True)):
        v = _fin([e["net"].get(10) for e in events if e[flag] == fv])
        vn = _fin([e["net"].get(10) for e in events if e[flag] != fv])
        print(f"{flag}: flagged n={len(v)} mean={np.mean(v):.4f} | clean n={len(vn)} mean={np.mean(vn):.4f}")

    vconf = _fin([e["net"].get(10) for e in events if e["rv"] is not None and e["rv"] >= 1.5])
    vnoconf = _fin([e["net"].get(10) for e in events if (e["rv"] is None or e["rv"] < 1.5)])
    print(f"volume-confirmed (RV>=1.5): n={len(vconf)} mean={np.mean(vconf):.4f} | rest n={len(vnoconf)} mean={np.mean(vnoconf):.4f}")

    pre = _fin([e["net"].get(10) for e in events if e["date"] < SPLIT])
    post = _fin([e["net"].get(10) for e in events if e["date"] >= SPLIT])
    print(f"pre-2015: n={len(pre)} mean={np.mean(pre):.4f} | 2015+: n={len(post)} mean={np.mean(post):.4f}")

    # breakout side balance
    sides = Counter(e["breakout_side"] for e in events)
    print(f"\nbreakout sides: {dict(sides)}")
    types_all = Counter(e["pattern_type"] for e in events)
    print(f"event types: {dict(types_all)}")

    # ---- persist --------------------------------------------------------
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    summary = {
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "universe": len(symbol_results),
        "latest_date": latest,
        "round_trip_cost": ROUND_TRIP,
        "horizons": list(HORIZONS),
        "params": ACP_DEFAULTS,
        "totals": {
            "patterns": sum(r["n_patterns"] for _, r in symbol_results),
            "events": len(events),
            "by_type": dict(types_all),
            "by_side": dict(sides),
        },
        "net_all": {h: pooled_and_boot("net", h) for h in HORIZONS},
        "net_long": {h: pooled_and_boot("long", h) for h in HORIZONS},
        "excess": {h: pooled_and_boot("uni", h) for h in HORIZONS},
        "baselines": {h: base[h] for h in HORIZONS},
        "flags": {
            "circuit_mean10": float(np.mean(vconf)) if vconf else None,
            "clean_mean10": float(np.mean(vnoconf)) if vnoconf else None,
            "pre2015_mean10": float(np.mean(pre)) if pre else None,
            "post2015_mean10": float(np.mean(post)) if post else None,
        },
    }
    with open(OUT_DIR / "acp_results.json", "w") as f:
        json.dump(summary, f, indent=2, default=lambda x: None)

    with open(OUT_DIR / "acp_events.csv", "w") as f:
        def _f(x):
            return "" if x is None or not np.isfinite(x) else f"{x:.6f}"
        f.write("symbol,date,pattern_type,breakout_side,width,size_pct,error_pct,pair,circuit_flagged,gap_flagged,rv,gap_at_break,"
                "g5,g10,g20,g40,n5,n10,n20,n40\n")
        for e in sorted(events, key=lambda x: (x["date"], x["symbol"])):
            g = e["gross"]
            n = e["net"]
            f.write(
                f"{e['symbol']},{e['date']},{e['pattern_type']},{e['breakout_side']},{e['width']},{e['size_pct']},"
                f"{e['error_pct']},{e['pair']},{e['circuit_flagged']},{e['gap_flagged']},"
                f"{_f(e['rv'])},{_f(e['gap_at_break'])},"
                f"{_f(g.get(5))},{_f(g.get(10))},{_f(g.get(20))},{_f(g.get(40))},"
                f"{_f(n.get(5))},{_f(n.get(10))},{_f(n.get(20))},{_f(n.get(40))}\n"
            )

    print(f"\n[acp] results -> {OUT_DIR / 'acp_results.json'} ({time.time()-t0:.0f}s total)")


if __name__ == "__main__":
    main()
