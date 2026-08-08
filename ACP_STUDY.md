![Neofetch Stats](https://neofetch-profile.vercel.app/api?username=shawinCreates)
# Auto Chart Pattern (ACP) Study — SmartChart

**Status:** Complete (v1) · **Date:** August 4, 2026
**Purpose:** (a) document the Trendoscope Auto Chart Patterns ruleset as ported, (b) empirically test whether the same ruleset has any measurable edge on NEPSE data, (c) derive product decisions (params, filters, confidence) for the ACP overlay + scanner.
**Inputs:** local SQLite DB (`Data/database/nepse.db`, 649,345 bars, 2010-01-03 → 2026-08-03); Trendoscope published algorithm (docs.trendoscope.com/auto-chart-patterns, "Algorithmic Identification and Classification of Chart Patterns", Jan 2024).
**Harness:** `backend/scripts/backtest_acp.py` → `Data/backtests/acp_results.json` + `acp_events.csv`.

---

## 1. Ruleset study — Trendoscope ACP (as ported)

### 1.1 Detection pipeline
1. **Zigzag backbone** (multi-level, multiple length/depth combos).
2. On each new **confirmed swing**, inspect the **last 5 or 6 pivots**.
3. Fit a **trend-line pair**; a pattern exists iff:
   - the two lines **do not intersect between the start and end pivots**,
   - the **upper line touches all pivot highs** (alternate pivots) and the **lower line touches all pivot lows** (endpoints define each line; middle anchors must sit on it within the error tolerance — Trendoscope allows minor wick adjustment),
   - **no candle** from start to end pivot falls outside the pair (above upper / below lower, within tolerance).

### 1.2 Classification
- Per-line direction: **rising / falling / flat** — angle threshold on ATR-normalised slope (flat threshold setting; Trendoscope suggests ±10°, we use 5° default).
- Pair dynamics: **converging / diverging / parallel** — intersection within 1–2× pattern length of the span (we use 2× default).
- **13-type matrix** (channels: both lines same direction + parallel; wedges: same direction + converging/diverging; triangles: opposite directions + converging/diverging; ascending/descending triangle variants include one flat line). Unmatched valid pairs → `Indeterminate`.

### 1.3 Settings mapped
| ACP setting | Our port |
|---|---|
| Multi zigzag combos | threshold zigzag k ∈ {1.5, 2.0, 2.5} × rolling median ATR14 + 3-bar pivot degree |
| Number of pivots (5/6) | both, one pattern per swing end (5 first, else 6) |
| Error threshold | 0.25 × median ATR14 |
| Flat threshold | 5° |
| Verify bar ratio | pattern span ≥ 1.5 × median ATR; width ∈ [6, 120] bars |
| Avoid overlap | new pattern overlapping an accepted one → ignored |
| Repaint | **off** (confirmed bars only — required for honest backtesting) |
| Last pivot direction filter | not used (documented; both directions tested) |

### 1.4 NEPSE-specific adaptations (documented deviations)
- **Circuit-locked bars** (`H == L == C`) inside a pattern → `circuit_flagged`; the bar is a data artifact, not an auction level.
- **Overnight gap > 2%** (`|open − prev_close| / prev_close`) inside a pattern → `gap_flagged`.
- Breakout completion = **close crossing a trend line** after formation (up to 2× width expiry); breakout-bar **relative volume** (vs 20-bar average) recorded for the volume-confirmation test.

---

## 2. Empirical study — NEPSE

### 2.1 Universe & method
- Universe: **349 symbols present on the latest trade date (2026-08-03)**, full history (282 qualify with ≥ 360 bars). Pre-2015 data included but separately split-checked.
- Walk-forward, no lookahead: zigzag confirmation is causal; patterns are validated at the bar a swing confirms; breakouts are monitored from the confirmation bar.
- Cost model: **0.85% round trip** (0.40% buy + 0.40% sell commission + 0.015% SEBON + DP fee). CGT (5–7.5%) not applied.
- Returns: +5/+10/+20/+40 trading days from the breakout close, gross and net.
- NEPSE has **no retail shorting** → the tradable verdict is the **long-only (upward-breakout)** subset; bi-directional numbers are reported for the ACP-native view only.
- Baselines: (a) **random-entry** — same symbol, matched event counts, random bars (200 bootstrap iterations, per-symbol means to absorb within-symbol correlation); (b) **excess return vs equal-weight universe** of the 349 scripts.

### 2.2 Results

**Detection:** 4,350 patterns over 282 symbols (≈15.4/symbol over ~16 yr), 3,495 completed breakouts (up 1,994 / down 1,501). Pattern frequency is low per symbol — the strict no-candle-outside rule is the binding constraint, as in Trendoscope.

**Table A — net-of-cost, per-symbol-mean bootstrapped:**

| Set | H | n | mean | 95% CI | random mean | p (vs random) |
|---|---|---|---|---|---|---|
| All (bi-dir) | 5 | 3,482 | −0.82% | [−1.11, −0.47] | −0.01% | <0.001 |
| All (bi-dir) | 10 | 3,456 | −0.33% | [−0.75, +0.14] | +0.01% | 0.02 |
| All (bi-dir) | 20 | 3,402 | +0.12% | [−0.53, +0.83] | +0.03% | 0.70 |
| All (bi-dir) | 40 | 3,307 | −0.20% | [−1.06, +0.86] | +0.04% | 0.51 |
| **Long-only** | 5 | 1,985 | **−0.76%** | [−1.14, −0.30] | +0.14% | <0.001 |
| **Long-only** | 10 | 1,960 | **+0.05%** | [−0.53, +0.72] | +0.28% | 1.00 |
| **Long-only** | 20 | 1,935 | **+0.74%** | [−0.04, +1.66] | +0.57% | 0.44 |
| **Long-only** | 40 | 1,905 | **+0.84%** | [−0.35, +2.03] | +1.19% | 1.00 |

**Table B — excess vs equal-weight universe (gross):**

| H | excess | 95% CI | random |
|---|---|---|---|
| 5 | −0.64% | [−0.93, −0.26] | 0.00% |
| 10 | −0.61% | [−1.06, −0.10] | −0.01% |
| 20 | −0.80% | [−1.45, +0.02] | −0.02% |
| 40 | −2.22% | [−3.18, −1.15] | −0.02% |

**Table C — filters (net H=10, pooled):**

| Subset | n | mean |
|---|---|---|
| volume-confirmed (RV ≥ 1.5) | 1,332 | **+0.66%** |
| no volume confirmation | 2,124 | −0.91% |
| circuit-flagged | 597 | −1.60% |
| circuit-clean | 2,859 | −0.04% |
| pre-2015 | 115 | −0.29% |
| 2015+ | 3,341 | −0.31% |

**Per-type highlights (net, pooled, H=20, n ≥ 10):** Converging Triangle +5.5% (n=57, median −0.1%), Falling Wedge Expanding +3.8% (n=79, median +1.4%), Diverging Triangle +2.6% (n=19); Ranging Channel (the most common, n≈1,022) +0.03%, Descending Channel −1.6% (n=271), Ascending Channel +0.2% (n=205). Medians are near zero for most types — the means are driven by a right tail.

---

## 3. Findings

1. **As a generic breakout signal, ACP has NO net-of-cost edge on NEPSE daily data.** Long-only completions are statistically indistinguishable from random entries at H10/H20/H40 (p = 1.0 / 0.44 / 1.0) and significantly *worse* at H5 (p < 0.001). The ACP-native bi-directional view is negative at every horizon except H20 (zero).
2. **ACP completions systematically underperform the market.** Excess vs the equal-weight universe is negative at all horizons (−0.6% to −2.2%), significant at H5/H10/H40. On NEPSE, breaking out of a trend-line pair is a *crowded-retail continuation* signal, not a catalyst.
3. **Short-horizon fade dominates.** The H5 negative edge (−0.76% long-only vs random) means post-breakout reversion is the strongest reliable effect — consistent with NEPSE's retail-driven, gap-heavy microstructure.
4. **Volume confirmation is the single strongest filter (+1.6% spread at H10).** RV ≥ 1.5 flips the average from −0.91% to +0.66%. This matches RESEARCH.md §11.2 (volume-confirmed breakouts are the community's most reliable filter) — the ACP geometry itself adds little, but the volume filter carries signal.
5. **Circuit-locked bars destroy pattern value (−1.6% vs −0.04%).** Patterns containing lock bars are decisively worse; the circuit flag must gate pattern confidence (and ideally exclude lock bars from pattern spans).
6. **Per-type means are unreliable** (small n, medians ≈ 0). Only Ranging Channel has a large sample, and it shows nothing. No pattern type can be marketed as profitable; the earlier-positive types (Converging Triangle, Falling Wedge Expanding) are tails.
7. **No regime effect** between pre-2015 and 2015+ data.

---

## 4. Verdict & product decisions (feed PLAN.md P3)

**Verdict: ACP geometry alone is not effective as a signal on NEPSE. It ships as a probabilistic, context-free overlay — exactly as RESEARCH.md §13 and the client decision require — with confidence informed by these results, and with volume/circuit filters surfaced as the real content.**

| Decision | Value | Source |
|---|---|---|
| Ship ACP overlay | Yes — probabilistic, with rule disclosure + confidence | client requirement |
| Confidence formula | `fit quality (0.30) + volume confirmation RV≥1.5 (0.35) + circuit/gap cleanliness (0.35)`; per-type empirical boost from Table C types only where n ≥ 100 | Findings 4–6 |
| Volume confirmation | First-class display on every pattern (breakout RV badge); scanner default filter RV ≥ 1.5 | Finding 4 |
| Circuit handling | Patterns with circuit-flagged bars get max confidence 0.35 and a warning badge | Finding 5 |
| Default zigzag | k = 2.0 × rolling median ATR14, 5-pivot primary / 6-pivot alternate | EW_STUDY consistency |
| Scanner (P3) | rank by confidence = volume × cleanliness; never by per-type "profitability" | Findings 4–6 |
| H5 fade | Do NOT emit breakout signals; if alerts ship later they must be delayed/reversal-aware | Finding 3 |
| Non-goal reaffirmed | no hit-rate marketing, no "top patterns" claims | PLAN.md §2 |

---

## 5. Limitations & open questions

1. **Universe survivorship:** symbols active on 2026-08-03 only; delisted/scrapped scripts excluded (client choice).
2. **No intraday:** completion measured on daily closes; the ±3% order band and ±5% pre-open limit could truncate real breakout candles (documented, not corrected).
3. **Cost model:** 0.85% fixed round trip; negotiated broker rates and CGT (5–7.5%) are excluded — results are conservative on commission but ignore CGT.
4. **Per-type stats underpowered:** n < 100 for most types; the type ranking should be re-run after ~1 more year of data.
5. **Zigzag sensitivity sweep** (k ∈ {1.5, 2.5} full backtest, weekly degree) was not run — only the k = 2.0 headline; pattern *count* stability was the intent, forward-return stability across k is untested.
6. **RV baseline mismatch:** the volume-confirmed subset is compared against the un-filtered random baseline; the RV≥1.5 random-entry baseline should be computed before hard-coding the confidence weight.
7. **Breakout overlap:** multiple overlapping patterns from the 3-bar-pivot degree inflate correlated events; per-symbol means mitigate but do not eliminate.

---

## 6. How to reproduce

```bash
python backend/scripts/backtest_acp.py
# -> Data/backtests/acp_results.json, acp_events.csv
```
