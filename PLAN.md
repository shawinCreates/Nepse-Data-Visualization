# SmartChart — Product & Build Plan

**Status:** Draft · **Date:** August 4, 2026
**Companion docs:** `RESEARCH.md` (market + evidence research), `PRODUCT.md` (positioning/design), `Project_idea.md` (original PRD — superseded in parts by this plan)

---

## 1. Product

**SmartChart** is a NEPSE analytical workstation: a calm, credible, chart-first web app that pairs **Elliott Wave + Auto Chart Pattern overlays** (explicit client requirement) with an **evidence-backed indicator engine** and **NEPSE-specific market-structure intelligence** — on top of the existing React (klinecharts) + FastAPI + SQLite codebase.

**Positioning line:** the only NEPSE tool where pattern intelligence, validated indicators, and market-structure context live on one trusted surface.

**Differentiators (what makes us not-me-too):**
1. **Explainability** — every indicator, pattern, and wave discloses its rule/factors on click (NepseAlpha's Technical Summary is opaque; ours is transparent).
2. **NEPSE-tuning** — circuit-aware, gap-aware, float-relative, sector-aware parameters (no competitor publishes these).
3. **Confidence + alternate counts** for EW (subjective tools shown honestly).
4. **Fusion** — patterns connected to the evidence-based core (circuit flags, volume-price divergence, sector rotation) on the same surface.
5. **Internal validation rigor** — backtest-driven defaults; we tune from NEPSE history, never overclaim.

---

## 2. Goals

- Deliver EW + ACP overlays (client requirement) presented as probabilistic analysis, never as predictions.
- Build an evidence-backed indicator engine (Karki 2023 / Vaidya evidence base).
- Ship NEPSE-specific intelligence nobody else has.
- Keep the existing design principles (charts first, data density with composure, credible numbers, calm motion, WCAG 2.1 AA).

**Non-goals (v1):** trade execution, backtesting-as-a-user-feature, public pattern hit rates, intraday EW degrees, non-NEPSE markets, mobile apps, monetization decisions (deferred).

---

## 3. Architecture

All analysis computed **server-side** in Python (pandas/numpy) and cached per symbol in SQLite, so the chart, screener, signals, and visualizations all consume one engine.

```
backend/app/
  services/
    indicators.py   # Tier-1/2/3 indicator computations (NEPSE-tuned)
    patterns.py     # zigzag backbone + EW counter + ACP detectors
    signals.py      # rule-based signal engine + SmartChart Score + Entry Risk
    backtest.py     # internal validation harness (not exposed as product)
  routers/
    analysis.py     # GET /api/analysis/{symbol}/indicators , /summary
    patterns.py     # GET /api/patterns/{symbol} , /patterns/scan
    screener.py     # GET /api/screener
    signals.py      # GET /api/signals
  models.py         # + indicator/pattern cache tables

frontend/src/
  pages/
    Screener.jsx    # new
    Signals.jsx     # new
    Scanner.jsx     # new (pattern scanner)
  components/KlineProChart/
    proChartOptions.js   # indicator toggles + overlay styles
    patternOverlays.js   # render EW/ACP overlays from API (new)
```

**Data inputs (existing):** daily OHLCV + VWAP + 52W + 120/180-day averages already in `Data/database/nepse.db`; add floorsheet for broker-flow (phase as needed).

---

## 4. Modular Build Plan

### Module 1 — Evidence-backed indicator engine
- Tier 1 computations: MA ladder + crosses, Stochastic(14,3,3), MACD, Bollinger/%B/bandwidth, volume suite (OBV, A/D, MFI, Relative Volume, VPD), ATR/ATR%, ADX/DI, RSI (confluence)
- Tier 3 NEPSE-specific: circuit flags, float-relative volume, seasonality curves, sector rotation detector, ATR-relative range, gap stats
- Caching per symbol; endpoint `GET /api/analysis/{symbol}/indicators`

### Module 2 — EW / ACP pattern intelligence (client requirement)
- Zigzag backbone: ATR-scaled swings, 3-bar pivots, circuit/gap-aware legs (also feeds S/R zones + Fib)
- EW counter: daily + weekly degrees; primary count + ranked alternates with confidence
- ACP: H&S ±, double top/bottom, triangles, flags/pennants, wedges + volume-profile validation
- Endpoints `GET /api/patterns/{symbol}` + `GET /api/patterns/scan`
- Every label discloses its rule on click

### Module 3 — Composite & screener
- SmartChart Score (transparent factor breakdown) + Entry Risk + Technical Summary label
- Screener: technical + broker-flow fields, ~12 presets, live narrowing funnel, CSV export

### Module 4 — Market-structure visualization & signals
- Circuit board (stocks at/near upper/lower circuit), sector rotation map, breadth internals (McClellan + new highs/lows), broker-flow matrix
- Rule-based signals with confidence + factor disclosure; watchlist + alerts

---

## 5. Roadmap

| Phase | Scope | Est. duration | Exit criteria |
|---|---|---|---|
| P0 | Indicator engine core (Tier 1) + cache + endpoints + **internal backtest harness** | 4 wk | Karki-style backtests reproduced on local data; defaults evidence-trained |
| P1 | Zigzag + S/R zones + Fib auto-plot (pattern backbone) | 2 wk | Overlays render correctly incl. circuit/gap handling |
| P2 | EW counter (daily + weekly, primary + alternates, confidence) | 3 wk | Counts render with alternates + rationale |
| P3 | ACP suite + volume validation + pattern scanner | 3 wk | 6 pattern types detect + scan completes daily |
| P4 | SmartChart Score + Entry Risk + factor UI | 2 wk | Score shows parent factors on click |
| P5 | Screener + market-structure viz (circuit board, rotation, VPD, breadth internals) | 3 wk | Screener funnel + CSV; viz widgets live on Dashboard |
| P6 | Signals engine + watchlist alerts + polish | 2 wk | Signals with confidence + alerts fire |

**Total ≈ 19 weeks of phased work.** Order is deliberate: indicators first (evidence core), then patterns (client requirement), then composite/screener/viz/signals (surface layers).

---

## 6. Decisions Log

| Date | Decision | Rationale |
|---|---|---|
| 2026-08-04 | Scope = upgrade existing SmartChart web app (not Pine Script plugin) | Client choice; codebase exists |
| 2026-08-04 | Flagship = evid-based engine + NEPSE-specific intelligence; patterns required but secondary to credibility | Karki 2023 / Vaidya evidence; market structure |
| 2026-08-04 | EW + ACP ship as **probabilistic overlays with confidence + alternates + rule disclosure**, never as signals | Honest, defensible; internal validation only |
| 2026-08-04 | EW degree scope = daily + weekly | Pragmatic, performant; intraday data thin |
| 2026-08-04 | Validation transparency = **internal only** (no public hit rates); UI shows confidence + rationale | Client choice |
| 2026-08-04 | Server-side indicator engine, cached in SQLite | One engine feeds chart + screener + signals + viz |
| 2026-08-04 | Monetization: **not decided** — pricing research pending (SS Pro tiers, SWP ~Rs 400/mo, NepseAlpha SastoShare/Elite, NepseQuant free-terminal) | Client choice |
| 2026-08-04 | Tier-3 NEPSE-specific set (circuit, seasonality, rotation, VPD) = the moat | Nobody ships them; computable from local data |

---

## 7. Risks & Mitigations

| Risk | Mitigation |
|---|---|
| EW/ACP edge unproven on NEPSE | Confidence-first framing, alternate counts, internal validation guides tuning, never presented as prediction |
| Competitors already draw EW/ACP (NepseAlpha Elite, Hamro Share) | Differentiate on transparency, NEPSE-tuning, and fusion with the indicator core — not the feature itself |
| Indicator-parameter overfitting | Backtest from local 10-yr history net of fees; defaults evidence-trained, not curated |
| Data gaps / circuit-truncated sessions in history | Circuit tagging first; patterns/gaps handled explicitly |
| Client expectation of EW/ACP as "predictions" | Clear product framing + in-app caveats; confidence over certainty |

---

## 8. Next steps
1. This plan + research approved → freeze scope.
2. Further research: pricing model, floorsheet sourcing, sector-aware parameter study.
3. Begin P0: indicator engine + internal backtest harness.