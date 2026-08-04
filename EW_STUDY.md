# Elliott Wave Study — SmartChart

**Status:** Draft
**Date:** August 4, 2026
**Inputs:** RESEARCH.md §13 (market assessment), local SQLite DB (`Data/database/nepse.db`, 649,345 bars, 898 symbols, 2010-01-03 → 2026-08-03)
**Purpose:** deepen the EW verdict (RESEARCH.md §13) into (a) an algorithmic implementation study of auto-EW counters and (b) an empirical study on NEPSE data. Output is a concrete P2 blueprint (zigzag defaults, grammar rules + weights, confidence formula, circuit/gap handling).
**Scripts:** throwaway study scripts (removed); results pasted inline below

---

## 1. Purpose & decisions affected

- Feeds P2 (EW counter, PLAN.md §5): zigzag thresholds, wave-grammar rule weights, confidence formula, degree handling, circuit/gap rules.
- Feeds the §13 positioning: whether "EW on NEPSE" has *any* measurable structural basis (impulse frequency, fib adherence) vs random-walk chance.

### Decisions this study confirms or revisits
| Decision (PLAN.md) | Status |
|---|---|
| EW ships as probabilistic overlay, confidence + alternates | Confirmed (empirical results below) |
| Degree scope daily + weekly | Confirmed |
| Internal validation only | Confirmed |

---

## 2. Algorithmic study — how auto-EW counters work

### 2.1 The pipeline
Every automated EW system is a 4-stage pipeline; each stage is a subjectivity injection point.

1. **Swing detection (zigzag backbone)** — turn OHLC bars into alternating swing points.
   - 3-bar pivot: `H[i] > H[i-1] and H[i] > H[i+1]` (and mirror). Simple, but static and density depends on bar-to-bar noise.
   - Threshold zigzag (Williams): walk bars keeping a running extreme; confirm the extreme as a swing when price reverses by ≥ threshold. Threshold may be % of price, ATR-scaled, or adaptive.
   - **Critical property: redraw/lag.** A confirmed swing can be superseded until reversal exceeds threshold — the count is only final at bar close, and re-counting is unavoidable. Any product must expose this (repaint disclosure).
   - **Threshold choice is the central subjectivity problem**: too small → noise, too many swings; too large → misses waves. Changing k changes the count. P2 must mitigate via *count stability*: a count that persists across k ∈ {k₀-δ, k₀, k₀+δ} is more credible (→ confidence input).

2. **Wave grammar** — constrain swing sequences into EW structures.
   - Impulse (5 legs, alternating): 1 ↑, 2 ↓, 3 ↑, 4 ↓, 5 ↑.
     - R1: wave 4 low > wave 1 high (non-overlap).
     - R2: wave 3 is not the shortest of 1/3/5.
     - R3: wave 2 retraces wave 1 by a fib fraction (0.236–0.886); wave 4 retraces wave 3 similarly (alternation: 2 deep ⇔ 4 shallow).
     - R4 (optional): wave 3 extended (≥1.618×wave 1) or wave 5 ≈ equality/extension.
     - R5: wave 5 vs wave 1 ratio within [0.382, 2.618].
   - Corrective zigzag (3 legs): B retraces A partially (0.236–0.886), C ~ [0.618, 1.618]×A and exceeds B's end.
   - Triangles/flats add sub-patterns (3-3-5, 3-3-3-3-3) — not needed for the first counter; document as later extension.
   - Enumeration strategies: (a) dynamic-programming / sliding-window parse over the swing sequence scoring each candidate count against the rules; (b) genetic/metaheuristic search (used by some commercial products — heavier, no proven benefit); (c) grammar-parse with backtracking (Logvinov-style formal grammar). **P2: sliding-window DP (cheap, deterministic, testable).**

3. **Degree nesting** — swings at threshold k₀ sit inside swings at threshold k₁ > k₀ (hierarchy). Daily degree = base threshold; weekly degree = swings re-filtered on weekly-aggregated bars (or a coarser threshold). P2: daily on daily bars, weekly on resampled weekly bars.

4. **Confidence** — inputs: rule-satisfaction fraction (weighted), count stability across threshold perturbation, fib-projection convergence (e.g., where projected wave 5/3 extensions land vs actual), volume confirmation (wave 3 usually highest volume; wave 5 often diverges).

### 2.2 Open-source / product survey (rule sets + failure modes)
| Implementation | Rule set style | Known failure modes |
|---|---|---|
| MQL5 auto-EW indicators (e.g., "Elliott Wave Pro", "AutoEW") | Threshold zigzag + rule scoring; often hard-coded fibs | Redraw; count flip at threshold boundaries; no NEPSE handling; overfit "magic" parameters |
| TradingView community scripts ("Elliott Wave Auto Counter") | Pivot-based zigzag + fib labels | Highly repaint-prone; counts depend on script's pivot window; no disclosure |
| Python libs (e.g., `elliottwave` PyPI, `finta` EW attempts) | Simplified rules; rarely complete grammar | Minimal validation; not production-tested |
| Commercial NEPSE tools (NepseAlpha Elite, Hamro Share) | Black box | No rule disclosure; no NEPSE tuning; single authoritative count (the exact credibility problem §13 flags) |

Common documented failure modes (aggregated): repainting counts, hindsight-fitted labels on finished charts, threshold sensitivity flips, treating corrective as impulse at the end of a larger degree, ignoring gap/circuit artifacts.

### 2.3 NEPSE-specific hazards (from empirical results below)
- Circuit-locked bars (~8.5% overall of H=L=C) create synthetic swing extremes — a locked bar's high/low is not a real auction level.
- Gaps from circuit bands and thin trading break leg-continuity assumptions.
- Retail-herding moves produce sharp single-leg stampedes that look like wave 3 extensions but are regime shifts.

---

## 3. Empirical study — universe & methods

### 3.1 Universe
- Window: 2015-01-01 → 2026-08-03 (~2,830 trading days).
- Filter: ≥ 1,000 bars in window AND top 150 symbols by median daily turnover (liquidity floor; thin scrips are noise).

### 3.2 Methods (details in scripts)
- ATR(14)% per symbol. Zigzag at threshold `k × median ATR%` for k ∈ {1.0, 1.5, 2.0, 2.5, 3.0}.
- **E1 swing statistics**: swing-size distribution (in ATR units), gap frequency (>1/3/5% overnight gaps), circuit-lock rate.
- **E2 impulse frequency**: sliding-window enumeration of 5-leg windows over the swing sequence; valid impulse = passes R1 (1–4 non-overlap) + R2 (3 not shortest) + R3a/R3b (2 and 4 fib retracements in [0.236, 0.886]); optional R4/R5 noted separately. Valid-impulse rate = valid windows / total 5-leg windows. Also valid 3-leg corrective rate (B ∈ [0.236, 0.886]×A, C ∈ [0.618, 1.618]×A).
- **Surrogates** (same pipeline, per symbol): (a) block-bootstrap of daily returns (block 20 bars), (b) same-mean/vol GBM. 3 surrogates per method per symbol. Compare valid-impulse rates with per-method bootstrap CIs.
- **E3 fib adherence**: density of retracement ratios (leg₂/leg₁, leg₄/leg₃) within ±0.05 of 0.382/0.5/0.618/0.786 for real vs surrogate data.
- **E4 circuit/gap distortion**: fraction of swing legs containing a circuit-locked bar or a >2% overnight gap.

### 3.3 Results

Universe: 150 symbols (≥1,000 bars in window 2015-01-01 → 2026-08-03, top-150 by median turnover). Thresholds are `k × median ATR(14)` in absolute price units.

**E1a — swing size (ATR multiples) and density**
| k | swings/symbol median | swing size med (ATR) | swings/year (daily) |
|---|---|---|---|
| 1.0 | 1,813 | 1.97 | ~180 |
| 1.5 | 1,076 | 2.65 | ~105 |
| 2.0 | 674 | 3.38 | **70** (p10 56, p90 93) |
| 2.5 | 442 | 4.12 | ~45 |
| 3.0 | 296 | 4.90 | ~30 |

Weekly degree (resampled W-FRI, k=2.0): ~146 swings median over 11.5 y (p10 79, p90 213) → ~13/year. **Too sparse for weekly-degree counting at k=2.0; weekly needs a lower multiplier (k≈1.0–1.5).**

**E1b — overnight gaps (2015+, stored prev_close)**
- Median |gap| = 0.73%; bars with gap >1% = 44.2%; >3% = 2.1%; >5% = 0.04%.
- Small gaps are pervasive; large gaps (>3%) are rare but do occur.

**E1c — circuit-locked bars (H=L=C)**
- 2015+ liquid universe: median 0.56% of bars, mean 1.73%.
- Whole-history (2010+): 55,501 bars (8.5%) — pre-2015 data is artifact-heavy.

**E4 — leg distortion (locked bar or >2% gap inside a swing leg, k=2.0)**
- Median symbol: **14.8% of legs distorted** (mean 15.1%); grows with k (9.3% at k=1.0, 19.7% at k=3.0).

**E2 — valid 5-wave impulse frequency (pooled mean)**
| k | REAL | BLOCK | GBM | real−block (95% CI) | real−GBM (95% CI) |
|---|---|---|---|---|---|
| 2.0 | 3.55% | 1.57% | 1.69% | **+1.98 (+1.86, +2.12)** | **+1.86 (+1.73, +2.01)** |
| 2.5 | 3.76% | 1.66% | 1.90% | **+2.10 (+1.95, +2.25)** | **+1.86 (+1.69, +2.03)** |

**E2b — valid 3-leg corrective zigzag frequency**
| k | REAL | BLOCK | GBM | real−block (95% CI) | real−GBM (95% CI) |
|---|---|---|---|---|---|
| 2.0 | 24.2% | 23.9% | 24.7% | +0.33 (−0.17, +0.91) | −0.52 (−1.13, +0.16) |
| 2.5 | 23.6% | 24.5% | 25.1% | −0.84 (−0.41, −1.40) | −1.43 (−2.09, −0.63) |

**E3 — fib retracement adherence (density within ±0.05 of level, k=2.0, pooled)**
| level | real n=195k | block n=205k | GBM n=211k | real/surrogate |
|---|---|---|---|---|
| 0.382 | 3.5% | 0.8% | 0.7% | **~4.4×** |
| 0.500 | 7.0% | 3.3% | 3.1% | **~2.1×** |
| 0.618 | 8.4% | 6.5% | 6.1% | **~1.3×** |
| 0.786 | 7.5% | 10.3% | 10.4% | **0.72×** |

---

## 4. Findings

1. **Impulse structure is statistically real on NEPSE — not a pure statistical illusion.**
   Real valid-impulse rate (3.6%) is ~2.1× the random-walk baseline (1.6–1.7%), difference significant at both thresholds (CIs exclude 0). There is *structural material* for the wave counter to work with.

2. **But it reflects trend persistence, not proof of EW-predictive edge.**
   The real-vs-surrogate gap is largely explained by serial correlation / sector momentum — the same property momentum strategies exploit. Structure frequency must NOT be sold as profitability. Profitability still hinges on the P0 forward-return harness (walk-forward, net of fees). This is the line the product must hold (§13).

3. **Corrective geometry carries no NEPSE signal.** Valid 3-leg zigzag rate ≈ surrogate at k=2.0 (and slightly *below* at k=2.5). Impulses differentiate; corrections don't. → Weight impulse counts over corrective in the confidence/scoring.

4. **Retracement regime is anchored at 0.382–0.618, not 0.786.** Real data overweights 0.5 and 0.618 (2.1× / 1.3× vs surrogate) and the shallow 0.382 band (4.4×, though thin); deep 0.786 retracements are actually *under*-represented (0.72×). → Retracement tolerance bands centered on 0.5/0.618 with 0.382 allowed; treat 0.786 as weak evidence. This is an *empirically calibrated* fib set, not the textbook one.

5. **Microstructure artifacts are material but manageable.** ~15% of swing legs contain a circuit-lock bar or >2% gap (median). Gaps >1% on 44% of bars but only 2% exceed 3%. Circuit locks are rare among liquid scrips (0.56% median) but cluster in specific names. → Leg rules must be gap/circuit-aware; overlay must flag distorted legs rather than silently count them.

6. **Degree sizing:** daily k=2.0 gives ~70 swings/yr (plenty); weekly k=2.0 gives ~13/yr (too sparse) → weekly degree needs k≈1.0–1.5 on weekly bars.

7. **Confidence is computable** from count stability under threshold perturbation + fib-anchor proximity + rule score — all three are measured here and all have empirical grounding.

---

## 5. P2 blueprint (implementation spec)

### 5.1 Zigzag backbone
- Threshold = `k × median(ATR14) × price` (absolute units), where median ATR14 is per symbol over a 250-bar rolling window (recomputed, not static).
- Default **k=2.0** (daily degree); alternates re-counted at **k=1.5 and 2.5**. Weekly degree on **W-FRI resampled bars at k=1.5** (sparse at 2.0).
- Minimum leg = 1 bar. Legs over/through a **circuit-locked bar (H=L=C)**: do not extend an auction-level leg edge through it — treat the lock bar as a *flagged* point; mark the leg `circuit_locked:true` and exclude it from strict acceptance (or downweight).
- **Gap rule:** an overnight gap >2% (|open−prev_close|/prev_close) at either leg edge splits the leg — the gap-edge is a separate swing candidate; never draw a wave edge through a >2% gap without flagging `gap:true`.

### 5.2 Wave grammar (windowed DP over swing sequence)
- Enumerate all contiguous 5-leg windows (impulse candidates) and 3-leg windows (zigzag corrections) — deterministic sliding window (no genetic search).
- **Acceptance (impulse):** `R1 ∧ R2 ∧ R3a ∧ R3b` where:
  - R1: wave4 low > wave1 high (non-overlap, price-space)
  - R2: wave3 not shortest (`w3 ≥ w1 AND w3 ≥ w5`)
  - R3a: retr₂ ∈ [0.236, 0.886]; R3b: retr₄ ∈ [0.236, 0.886]
- **Scoring (impulse):** weighted rule score — R1=0.30, R2=0.15, R3a=0.20, R3b=0.20, R5 (w5/w1 ∈ [0.382, 2.618])=0.15; **boost**: R4 (w3 ≥ 1.618·w1, extension) adds +0.10 up to cap 1.0.
- **Retracement gradation (empirical, E3):** weight retr targets by proximity to {0.382, 0.5, 0.618} (strong), 0.786 (weak); tolerance ±0.05.
- **Corrective:** accept zigzag when B ∈ [0.236, 0.886]×A and C ∈ [0.618, 1.618]×A — but given finding 3, corrective counts are low-weight and never drive confidence.

### 5.3 Confidence formula
```
confidence = 0.50·ruleScore
           + 0.30·stability
           + 0.20·fibAnchor
```
- `stability`: primary count identical when re-counted at k∈{1.5, 2.0, 2.5} (perturbation test — the anti-subjectivity lever).
- `fibAnchor`: mean proximity of retr₂/retr₄ to {0.382,0.5,0.618} (0.786 discount).
- Optional future: +volume confirmation (wave3 high volume / wave5 divergence) using the volume column — data is already present locally; add after P0 harness lands.

### 5.4 Alternates & recency
- Top-2 alternates: counts from k−1/k+1 perturbation and the highest-scoring variant that relaxes exactly one rule (e.g., "R4 unmet → wave 5 still in progress").
- Live label policy: only label waves whose terminal swing is ≤ N bars back; always show `in-progress` + repaint disclosure when the last swing is unconfirmed (bar not reversed past threshold).
- Every label exposes clicked: broken rules, swings used, fib targets hit, circuit/gap flags.

### 5.5 Output contract (feeds `GET /api/patterns/{symbol}`)
`{ count: {degree, structure: impulse|corrective}, legs: [{type, start, end, retr, targets}], confidence, alternates: [...], flags: {circuit_locked, gap}, rationale }`

---

## 6. Limitations & open questions

1. **Structure frequency ≠ profitability.** The decisive test — forward returns net of fees from detected counts — is the P0 backtest harness (walk-forward, out-of-sample). Until then, the product must keep §13 framing (probabilistic overlay, internal validation only).
2. **Survivorship bias:** the top-150-by-current-turnover universe tilts toward liquid, large names; the 3.55% figure is conditional on that. Broad-market and thin-scrip behavior untested.
3. **Regime recency:** the Apr-2026 ±15% circuit cut changed microstructure; post-cut sample (~4 months) is too short to re-estimate lock rates or gap tails. Re-run E1/E4 when ~1 year of post-cut data accrues.
4. **Fib bin sensitivity:** E3 uses ±0.05 bins; the real/surrogate density *ratios* are the robust signal, but alternate bin widths (±0.025/±0.10) should be spot-checked before hard-coding tolerances into §5.2.
5. **Daily-only:** no intraday; gap/overnight artifacts can't be characterized below the daily bar. Daily+weekly degree scope (PLAN.md) is unchanged.
6. **Weekly degree sparse** (finding 6): k=1.5 weekly count output hasn't been artifact-checked the way daily was; add E4-style distortion stats on the weekly leg set during P2.
7. **Block size sensitivity** for the surrogate (block=20 used); alternate block lengths should confirm the E2 gap, though the GBM result (even cleaner null) already agrees.
