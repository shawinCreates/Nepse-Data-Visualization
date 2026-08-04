# NEPSE Analytical Software — Market Research (2026)

**Scope:** Research on analytical software, platforms, apps, and data tools available for the Nepal Stock Exchange (NEPSE), with competitive analysis and evidence-based indicator research relevant to the SmartChart project (NEPSE analytical workstation).

**Date:** July 31, 2026 (updated August 4, 2026 — evidence base, NEPSE microstructure, indicator-engine research, EW/ACP assessment)

---

## 1. Market Overview

- NEPSE is Nepal's sole stock exchange: ~280–300 listed companies across 13+ sectors, ~91 member brokers, ~3M+ DEMAT holders.
- No analysis platform can place orders — trading happens **only** through broker-provided Trading Management Systems (TMS). Analysis software is a read-only companion layer.
- Market data is fragmented: live prices come from NEPSE's bulk files/API, trades come from the daily **floorsheet** (every transaction with broker codes), fundamentals come from company reports (often via MeroLagani), and IPO/DEMAT flows through **CDSC MeroShare**.
- Almost all local platforms scrape/aggregate these same sources; differentiation is in analysis depth, UI, and (recently) AI features.
- Trend in 2025–2026: a wave of "AI-powered" entrants (Nepalytix, Nepsense, Nepselytics, NepseQuant, Nepse Analyzer) and open data APIs (Nepalytix, yonepse).

---

## 2. Established Full Platforms (Web)

### 2.1 NepseAlpha — nepsealpha.com
- **Company:** Nepse Alpha Pvt. Ltd., Krishna Galli, Pulchowk, Lalitpur. Founded ~2017; the closest thing to a NEPSE terminal.
- **Features:** Live market watch, multi-timeframe automated technical charts (free tier), floorsheet analysis, fundamental/technical stock signals, Signal Explorer, backtesting ("My Algorithms"), Alpha Coder (create custom indicators), earnings season tracker (EPS/TTM/earnings surprise), sector rotation, mutual fund/NAV performance, share-loan & margin-trading screeners, promoter lock-in, debenture tracker, SIP Pro, macroeconomic indicators (interest rates, deposits/credit, remittance, hydropower, USD, tourism), commodity prices, 52-week hi-lo signals, relative volume, float turnover, candle signals, stock risk scores, Prime Picks, TradingView chart embed.
- **Pricing:** Free charts/signals; premium tiers **SastoShare** and **SastoShare Elite** (dashboard products).
- **Platforms:** Web, Android app (`com.nepse.app.nepsealpha`).
- **Relevance:** Strongest general-purpose competitor. Already does automated pattern-adjacent work (candle signals, zigzag-based tools) but not a full Elliott Wave / ACP suite.

### 2.2 ShareSansar — sharesansar.com
- **Company:** IMS Investment Management Services Pvt. Ltd., Dhalko Linkroad, Kathmandu.
- **Features:** Nepal's biggest financial news portal (market + economy + policy). Live trading data, stock heat map, sector-wise prices, indices, top brokers, built-in NEPSE candlestick chart. **SS Pro** (paid): portfolio tracker that auto-computes broker commissions and regulatory fees → net worth; advanced charts with indicators/drawings. **Share Kheladi**: virtual trading game on real data. IPO calendar.
- **Pricing:** Free core; SS Pro subscription.
- **Platforms:** Web, Android/iOS app (SS Pro redirects to web).
- **Weaknesses (user-reported):** app UX clunky; fundamental/technical/news not unified per stock.

### 2.3 MeroLagani — merolagani.com
- **Company:** Asterisk Technology; one of the oldest NEPSE data portals.
- **Features:** Live floorsheet, daily market summary (gainers/losers/actives), deep company profiles (financial statements, dividends, ratios), long historical price archive, portfolio tracker, Learning Center (beginner→advanced), investor forum.
- **Pricing:** Free (ads-supported).
- **Relevance:** Best free source of fundamentals and history; often scraped by other tools (e.g., NEPSE-AI-Analyzer).

### 2.4 NPStocks — npstocks.com
- **Company:** SMTM Capital — **officially licensed NEPSE data vendor** (data credibility edge).
- **Features:** Adjusted price charts (removes dividend/rights distortions), standardized cross-industry comparison methodology, real-time portfolio, custom watchlists, insight/price-target alerts, corporate-event reminders, scan tools on price/volume, free educational blog on floorsheet analytics.
- **Pricing:** Freemium.

### 2.5 Smart Wealth Pro — smartwealthpro.com
- **Company:** Source Code (software company).
- **Features:** Professional advanced charting (indicator-heavy), market visualization, fundamental screening (financials, ratios, dividends). Positioned explicitly as **analysis software**, not news/portfolio app.
- **Users:** traders + finance students/faculty/researchers (often used for college projects).
- **Pricing:** Paid (trial-based).

---

## 3. Newer AI & Data-Driven Platforms (2024–2026)

| Platform | Positioning | Notable Features | Pricing |
|---|---|---|---|
| **Nepsense** (nepsense.com, Pulchowk) | "Institutional-grade" NEPSE charts | Footprint charts (order flow per candle), smart-money tracking, 70+ indicators, automated setup detection (accumulation, structural breaks, regime shifts), "Guru AI" explanations, "Pulse" AI-curated company summaries, portfolio risk/concentration insights, heatmap, screeners | Free start / 7-day trial → paid; iOS app |
| **Nepselytics** (nepselytics.app) | Real-time analytics dashboard | 15-second auto-refresh live data, advanced charts (SMA/EMA/RSI/MACD/Bollinger), broker intelligence across all 91 brokers (net positions, institutional flow), portfolio tracker with dividend adjustment, sector heatmaps, market depth, price alerts | Free forever |
| **Nepalytix** (nepalytix.com) | "Nepal's first open finance data hub" | AI signals (breakout/trend reversal), **open REST API — no key required** (floorsheets, indices, prices, 5-yr history, parsed financials), broker-level flows from floorsheet (50+ brokers), SocrateAI assistant, DCF/P-E valuations, multi-portfolio with tags, paper trading, macro articles | Freemium |
| **NepseQuant** (nepsequant.com) | "Research terminal" | 36-field stock screener, backtesting, simulation/trades/risk/attribution, daily ranked signal book, floorsheet & peer relative value, institutional read, corporate actions, capital-gains-tax calculator (FY 2082/83 & 2083/84), price history since 2015-12-03 (481k+ daily bars, 461 symbols) | Free terminal + paid |
| **NEPSE Trading** (nepsetrading.com) | AI-generated daily market briefs | Daily AI narrative (index, breadth, RSI/MACD, sector breakdown, next-session outlook with aggressive/moderate/conservative strategies), premium real-time signals, broker analysis, TradingView-powered charts, Android app | Free + Premium (Marketminds Investment Group) |
| **NepseUncle** (nepseuncle.com) | Market tools + mobile | Index chart, market summary, heatmap, screener, broker analysis, watchlist, portfolio, technical chart, IPO/right-share/dividend tracker (37 pages of issues), mobile app | Freemium |
| **Nepse Analyzer** (nepseanalyzer.com) | AI "prediction" marketing | ML-based predictions, smart alerts, historical comparison; marketing-heavy claims (99.9% accuracy) — treat with skepticism | Free trial |
| **Tathyanka** (tathyanka.org, Bansbari, Kathmandu) | Data-visualization consultancy | Paid stock analytics platform: **floorsheet analysis** (broker analysis, company analysis, hot topics) + **mutual fund analysis** (NAV dashboard, comparison sheets); sister products: banking analytics, economic analytics | Paid ("View Pricing Plan") |

---

## 4. Mobile Apps (Consumer-Facing)

| App | Developer | Standout Features |
|---|---|---|
| **Share Hub** | Softshala Nepal | Most-downloaded NEPSE app. Portfolio, watchlists, IPO/FPO/right alerts, promoter unlock tracking, MF unlock tracking, advanced charting, stock comparison on fundamentals, dark mode. Companion web product **NEPSE ShareHub** adds calculators: cost incl. broker/SEBON/DP fees, after-tax sale returns, bonus/right adjustment, Benjamin Graham valuation formula |
| **Hamro Share** | Siddhartha Joshi | ~150+ features: bulk IPO apply/result, live prices, advanced charts (Chart PRO), unlimited portfolios, TMS tradebook import (incl. NAASAx), SMS-parsed transaction import, broker holding charts & in-depth broker analysis, stock calculators (risk/reward, buy/sell, WACC, Graham), SMC screener, seasonality screener, candle scan, Nepse calendar, cross-device sync |
| **Nepal Stock Watch** | — | iOS-focused: live prices, portfolio gain/loss, quick charts |
| **StockYan** | — | NEPSE analysis app: 7 analysis views per stock, virtual-money practice trading |
| **Money Mitra** | Ideapreneur Nepal | "Super app": Guru Mantra (daily analysis), Broker Chirfaad (broker ratings + floorsheet), Vriddhi, economic data, bonds |
| **Nepse Portfolio Tracker** | Ashok | Clean iOS/Android portfolio tracker: multiple portfolios, widgets, market insights, scanner, candlestick pattern detection (15+ patterns with strength), strategy builder |
| **Zod NEPSE** | — | Paper trading for beginners |
| **Nepal Share** | — | Legacy portfolio app |

---

## 5. Developer / Open-Source / API Layer

- **Nepalytix REST API** — open JSON endpoints (no key): floorsheets, indices, prices, broker analytics, 5-yr history, parsed financials. Best public API today for builders.
- **yonepse** (github.com/Shubhamnpk/yonepse, MIT) — open NEPSE dashboard + static API, GitHub Actions auto-updates, 881 commits, v2.
- **NEPSE-AI-Analyzer** (github.com/Mr-Kripesh) — Next.js/Tailwind/Groq LLaMA platform: multi-source scraping (MeroLagani, NepseAlpha, ShareHub, NEPSE bulk API) with parallel fallback cascade (`Promise.any`), BUY/SELL/HOLD with confidence + risk rating, portfolio/watchlist in localStorage, IPO center, news board, PWA.
- **NEPSE Research Toolkit** (community gist) — Claude Code skill + Python ledger for cross-platform NEPSE analysis; `sip.nepse.link` fund analytics side-project.
- Community scrapers of NEPSE bulk files, floorsheet CSVs, MeroShare, MeroLagani.

### Data-source landscape (what everything is built on)
1. **Official NEPSE** — bulk price/indices files, live API endpoints (nepalstock.com), notices/announcements.
2. **Daily Floorsheet** — per-trade log with buyer/seller broker codes; basis of all broker-intelligence features.
3. **CDSC MeroShare** — IPO/FPO/right-share applications, results, DEMAT stats.
4. **MeroLagani / ShareSansar / NepseAlpha** — fundamentals, company profiles, news (scraped by most builders).
5. **TradingView widget** — embedded charting on many sites (NepseAlpha, NEPSE Trading, Nepse Portfolio Tracker).

---

## 6. International Tools in Use (Not NEPSE-Native)

- **TradingView** — most popular charting environment among Nepali traders; NEPSE symbols available; used via embedded widgets or directly. Home of the SmartChart product.
- **AmiBroker** — some power users import NEPSE EOD data manually for AFL-based backtesting; no native NEPSE feed.
- **MetaTrader / forex tools** — irrelevant to NEPSE equities directly.
- **CEIC / ISI Markets** — global macro database with NEPSE index time series (institutional/analyst use, paid).

---

## 7. Feature-Gap Analysis vs. SmartChart

SmartChart's scope: auto zigzag, Elliott Wave counts, S/R zones, buy/sell zones, ACP (H&S, double tops/bottoms, triangles, flags, wedges), Fibonacci auto-plot — on TradingView daily charts, tuned for NEPSE volatility.

| Capability | Existing NEPSE tools | Gap SmartChart fills |
|---|---|---|
| Auto zigzag | NepseAlpha has swing-based tools; Hamro Share has candle scan | No dedicated, tunable zigzag overlay product for NEPSE |
| **Elliott Wave auto-count** | **None found** (only manual drawing or generic indicator packs on TradingView) | **Clear whitespace** — flagship differentiator |
| S/R zones (ranked, dynamic) | NepseAlpha pivot points; generic TradingView indicators | NEPSE-tuned, confluence-ranked zone detection |
| Buy/sell zones | Zone-like shading in Nepsense "setups"; generic scripts | Rule-transparent confluence zones (S/R + Fib + structure) |
| **ACP pattern detection (multi-pattern, labeled)** | Nepse Portfolio Tracker detects 15+ candle patterns; NepseAlpha candle signals; Nepsense structural-break detection | Full classical-pattern geometry (H&S, triangles, flags, wedges) with trendlines/necklines + confidence — not just single-candle patterns |
| Fibonacci auto-plot | Common in every charting tool (manual or scripted) | Automatic, swing-based placement + NEPSE-tuned swing selection |
| Explainability/audit | Nepsense "Guru AI" explanations (paid) | Built-in per-pattern rule disclosure |
| Backtesting | NepseAlpha ("My Algorithms"), NepseQuant | Out of scope v1 (explicitly) |
| Alerts | TradingView-native on all sites; Nepsense signals | TradingView-native alert triggers on pattern completion (v1.1) |

### Competitive summary
- **No existing product** offers NEPSE-tuned Elliott Wave counting or a full ACP geometry suite as a TradingView-native plugin — the market has moved to web platforms with AI narratives, not deeper pattern analytics on the chart itself.
- Direct substitutes are generic TradingView community indicators (unfiltered for NEPSE's low-liquidity, high-volatility daily bars) — SmartChart's NEPSE-specific tuning (ATR-based thresholds, zone strength ranking) is the defensible edge.
- Competitors to watch for feature overlap: **NepseAlpha** (fastest feature releaser), **Nepsense** (premium institutional positioning + AI explanations), **Hamro Share** (mobile-first pattern/candle scanning).

---

## 8. Recommendations for SmartChart

1. **Lead with Elliott Wave + ACP** — zero direct competition found in the local market.
2. **Position as "TradingView-native"** — every competitor pushes users to their own web app; SmartChart lives where traders already chart (no signup migration).
3. **Public data, private product** — use NEPSE's TradingView feed directly; optionally add floorsheet-aware extras later via Nepalytix/yonsepe APIs if broker-flow context is ever needed.
4. **Watch NepseAlpha's release cadence** — their "Alpha Coder" and signal engine could ship a similar feature; speed to market matters.
5. **NEPSE tuning is the moat** — publish thresholds tuned to NEPSE daily volatility (low float, circuit-filter moves, sector-wide momentum) rather than generic defaults.

---

## 9. Sources

- nepsestock.com — "Best Stock Market Analysis Software in Nepal: Top 10 Platforms" (Jun 2026)
- shantibhandari.com.np — "Best NEPSE Apps & Websites in Nepal" (Feb 2026)
- Platform homepages: nepsealpha.com, sharesansar.com, merolagani.com, npstocks.com, smartwealthpro.com, nepsense.com, nepselytics.app, nepalytix.com, nepsequant.com, nepsetrading.com, nepseuncle.com, nepseanalyzer.com, tathyanka.org
- App stores: Share Hub, Hamro Share, Nepal Stock Watch, StockYan, Money Mitra, Nepse Portfolio Tracker, ShareSansar
- GitHub: Mr-Kripesh/NEPSE-AI-Analyzer, Shubhamnpk/yonepse
- slashdot.org/software (Nepse Alpha profile), saasworthy.com, nepsekhabar.com (SS Pro launch history)

---

## 10. NEPSE Market Microstructure (the basis for "NEPSE-tuned")

Current rules as of April 2026 (amendment to Securities Trading Operation Bylaws 2082) — these are the facts that make generic indicator defaults wrong for NEPSE:

| Rule | Value | Indicator implication |
|---|---|---|
| Daily price limit (per scrip) | **±15%** (raised Apr 2026 from 10%) | Circuit-locked bars (close at band edge) are data artifacts → must be tagged, not interpreted as trend |
| Pre-open session limit | **±5%** vs prev close | Gap/open-price surprises at 10:45 open |
| Regular-session order band | **±3%** vs last traded price | Restricts intraday fills; wide daily candles are the norm |
| Index circuit breaker 1 | **±5%** within first 2 hours → 15-min halt | Daily bars can represent truncated sessions |
| Index circuit breaker 2 | **±8%** anytime → market closed for the day | Full-day suspension days contaminate history |
| Market structure | ~280–300 scrips, ~91 brokers, retail-dominated, low float, sector-wide momentum waves | Volume baselines must be per-scrip/float-relative, not market-wide |
| Volatility profile | Hydropower / insurance / microfinance far more volatile than banks | ATR/Stoch/BB parameters need sector-aware defaults |

**Key takeaway:** no competitor publishes NEPSE-tuned thresholds — all ship generic TradingView defaults. NEPSE-tuning (circuit awareness, ATR-scaled swings, float-relative volume, sector-aware params) is the defensible core of the product.

---

## 11. Evidence Base: Which Indicators Actually Work on NEPSE

### 11.1 Peer-reviewed / published NEPSE studies

**Karki, Dahal, Bhattarai, Balla & Lama (2023)** — *Performance Evaluation of Technical Analysis in the Nepalese Stock Market*, Quest Journal of Management & Social Sciences 5(1). Backtested SMA, MACD, RSI, Stochastic Oscillator, Bollinger Bands on the NEPSE index + 6 sub-indices, Sep 2012–Aug 2022, with bootstrap significance tests.
- **All indicators except RSI beat buy-and-hold** on the indices tested.
- **Stochastic Oscillator = strongest performer** — highest annualized return; e.g. Life Insurance sub-index **+69.77%/yr** via Stoch.
- **RSI underperformed badly** (negative returns down to −9.95%; only ~44.7% of RSI buy-signal returns positive). RSI should be treated as **confluence-only**, not a standalone signal, on NEPSE.
- SMA, RSI, BB not statistically significant on certain sub-indices; bootstrap results question strong-form forecasting. No single indicator is a standalone edge — confluence and regime context matter.

**Vaidya (2020)** — *MACD Trading Rule: An Application in NEPSE*. MACD + signal line useful as a **trend-direction filter** (bullish/bearish regime), not entry timing (slow).

**Vaidya (2021)** — *NEPSE in Bollinger Bands*, National Accounting Review 3(4). 22 years of NEPSE index data: **BB weak on the NEPSE index itself** (modest deviations, brief volatility); better on individual high-volatility scrips; Band-Width (squeeze) is the more useful of the BB family.

**Vaidya (2018)** — *Use of Technical Analysis Tools in Nepalese Stock Market* (general support for TA use in NEPSE).

**Joshi et al. (2023)** — combined BB + MACD + candlestick analysis for Buy/Sell/Hold decisions on NEPSE (community + combined-tool evidence).

**Seasonality studies (2026):**
- ShareSansar historical analysis + NEPSE index studies: **July/Shrawan is the strongest month** across the NEPSE index and most sectoral indices (highest probability of positive monthly returns and strongest average gains).
- *Trading Day Effect and Volatility Clustering in NEPSE* (KMCJ, 2026): day-of-week seasonality and GARCH-style volatility clustering confirmed on 4,504 trading days (2005–2024).

### 11.2 Practitioner/community consensus (2024–2026)

Sources: Nepse Trading, Sarbaguna Investment, NEPSE Simplified newsletters, NepseAlpha technical-signal methodology.
- **Volume confirmation is the dominant filter** — volume-confirmed breakouts ~72% accurate vs ~54% without (VT Markets-style findings echoed in NEPSE education content).
- **Volume-price divergence** (turnover collapsing while price rises/falls) is considered the market's most reliable early-warning signal.
- **Sector rotation** (money flowing between banking, hydropower, insurance, microfinance) is the recurring structural theme driving NEPSE moves.
- **Golden/death cross** treated as a regime filter, not an entry signal (whipsaws in chop).
- **Risk management** (ATR-based stops, position sizing) emphasized above all single indicators given NEPSE's volatility + low liquidity.

### 11.3 Indicator verdict summary

| Indicator | NEPSE evidence | Verdict for product |
|---|---|---|
| Stochastic (14,3,3) | Strongest academic performer | **Flagship**; tuned levels |
| Moving averages + crosses | Profitable (beat benchmark) | Tier 1; regime filter + signal with volume confirmation |
| MACD | Trend-direction filter (Vaidya 2020) | Tier 1; direction/regime, not timing |
| Bollinger Bands | Weak on index; ok on scrips; squeeze useful | Tier 1; %B + bandwidth/squeeze |
| Volume suite (OBV, A/D, MFI, RV) | Community's #1 filter | Tier 1; Relative Volume + VPD are NEPSE-critical |
| ATR / ATR% | Implied (volatility + circuit bands) | Tier 1; all risk/stop/scan normalization |
| ADX/DI | Community-recommended trend-strength filter | Tier 1; regime (avoid chop) |
| RSI | **Underperformed standalone (Karki 2023)** | Include as **confluence-only**, show caveat |
| Elliott Wave | No NEPSE validation; subjective | Client-required overlay; confidence + alternates, internal validation only |
| Auto Chart Patterns (ACP) | No NEPSE validation | Client-required overlay; volume-validated, confidence-scored |

---

## 12. Strategy Landscape on NEPSE (what works, ranked)

1. **Sector rotation / relative strength** — recurring hydro↔banking↔insurance rotations; sector-level momentum is the cleanest, most reliable theme. Requires per-sector indices + RS measurement + rotation detector.
2. **Stochastic swing entries (mean-reversion in high-vol sectors)** — best academic result (esp. life insurance). High-vol sectors: hydropower, insurance, microfinance.
3. **Volume-confirmed breakouts** — S/R, BB squeeze, pivot breakout filtered by Relative Volume. Accuracy gap of volume vs no-volume is the single strongest empirical filter.
4. **MA-trend regime timing** — 10/50, 20/100, 50/200 golden/death crosses; ADX filter to avoid chop.
5. **Volume-price divergence warnings** — community's most-trusted early signal.
6. **Seasonality overlay** — Shrawan (July) strength, month-of-year mean returns, day-of-week effects; computable entirely from local history.
7. **MACD as direction filter + RSI confluence-only** — disciplined use of the lagging tools.

---

## 13. Assessment: Elliott Wave & Auto Chart Pattern on NEPSE

**Verdict: no credible evidence they produce an edge on NEPSE scrips, and market structure works against them — but they are a client requirement, so they ship as probabilistic overlays, not signals.**

Why they are weak on NEPSE:
- **No local validation** — zero NEPSE studies support EW or geometric pattern detection; global ACP/EW research shows marginal-to-zero edge after costs; detection code is prone to lookahead bias/overfitting (the famous Bollinger Bands edge also degraded after publication — "Popularity versus Profitability", Fang/Jacobsen/Qin).
- **Market structure breaks assumptions** — thin trading + 15% circuit bands produce gaps, limit-locked bars, one-broker trades; pattern geometry built on such bars is noise. Retail herding produces sector-wide stampedes, not clean 5-wave impulses. EW crowd-psychology theory was developed in institutional, liquid markets.
- **Subjectivity** — no two analysts agree on a wave count; presenting one authoritative count invites the exact criticism competitors receive and contradicts the "every number is credible" brand principle.

**How they ship (client requirement, done credibly):**
- Zigzag backbone with ATR-scaled swing thresholds + circuit/gap-aware leg rules (feeds S/R zones + Fib too).
- EW counter: daily + weekly degrees; **primary count + ranked alternates with confidence**; rule-based classification (impulse/corrective, 1–4 non-overlap, fib ratio validation, channel tests, alternation).
- ACP: H&S ±, double top/bottom, triangles, flags/pennants, wedges; geometry + **volume-profile validation**; confidence from fit + volume + breakout status.
- Every label discloses its rule (which pivots/legs/fibs fired) on click.
- **Validation is internal only** — backtest harness measures detection → forward returns net of fees; used to tune thresholds, calibrate confidence, and choose which patterns to feature. **No published hit rates.** UI shows confidence + rationale, never predictions.

**Differentiation vs competitors that already draw EW/ACP** (NepseAlpha Elite "Elliott Wave Chart and Wave Analytics", Hamro Share EW/harmonics/ICT, generic TradingView scripts):
- Primary-count + alternates + confidence (vs single black-box count)
- Volume/liquidity validation of detected patterns (vs pure geometry)
- NEPSE-tuned swing logic (circuit-aware, gap-aware, sector-aware)
- Rule disclosure on every label (explainability)
- **Fusion with the evidence-based core** on one surface (circuit flags, VPD, rotation context) — nobody does this; this is the actual moat.

---

## 14. Focus-Area Competitive Deep Dive (indicators / screeners / market visualization / technical signals)

### 14.1 Technical indicators
- **NepseAlpha:** benchmark — Technical Summary (composite of RSI14, MACD vs signal, %B, MFI14, Sto14, CCI14, StochRSI, SMA ladder, Volume Trend, 3-mo Beta) + Technical Entry Risk. Paid (SastoShare Elite) adds volume footprint charts, 10/50/100-tick charts, bar replay, Weinstein Stage analysis, Minervini/CANSLIM methods.
- **Hamro Share:** TradingView-licensed chart engine + SMC (BOS/CHoCH/FVG), harmonics, Elliott Wave, ICT, seasonal forecasts.
- **Nepsense:** 70+ indicators, footprint (order-flow) charts, structural-break / regime detection, "Guru AI" explanations.
- **Nepalytix:** 50+ technical indicators with live scanning.
- **SmartChart today:** VWAP (DB-sourced), 52W H/L, 120/180-day averages, TRX (transactions), Pivot Points, SuperTrend, ATR (frontend/src/components/KlineProChart/smartIndicators.js).

### 14.2 Screeners
- **NepseQuant:** gold standard — 36 fields (valuation/quality/momentum/dividends/broker-flow), 17 presets, live narrowing funnel, CSV export. Keyboard-first "research terminal".
- **NepseAlpha:** technical screener, candlestick screener, fundamental screener.
- **Hamroshare Pro:** end-of-day screeners over every scrip — momentum, volume, volatility, pattern conditions.
- **Nepalytix / NepseIQ:** scanning + natural-language AI screening.
- **SmartChart gap:** none today — build technical + fundamental + broker-flow screener with presets, funnel, CSV; visually clean (vs NepseQuant's keyboard-first terminal).

### 14.3 Market visualization
- **Heatmaps are table stakes** — Nepalytix, NepseQuant, NepseIQ, NEPSE Trading, ShareSansar all ship them. Not a differentiator.
- **Sector rotation:** NepseAlpha (rotation data + model portfolios), Nepalytix (rotation maps).
- **Broker-flow viz:** NepseAlpha (floorsheet charts, operator pool, smart-money dashboard), Nepalytix (broker accumulation/distribution), Nepselytics (91-broker net positions), Nepsense.
- **Untapped whitespace:** circuit-board view (stocks at/near upper & lower circuit), breadth *internals* (McClellan-style oscillator, new highs/lows — nobody exposes these), sector momentum / rotation map, volume-price divergence board, ATR-relative excitement gauge.

### 14.4 Technical signals
- **NepseAlpha:** Signal Explorer, candle signals, floorsheet signals (stocks underplay, stock before rally, operator pool), Stage analysis, model portfolios, Alpha Coder.
- **NepseQuant:** daily ranked signal book with **stated reasoning + confidence** (transparency precedent).
- **Nepalytix / NepseIQ / NEPSE Trading:** AI signals with entry/exit targets; NepseIQ auto-tracks an honest signal track-record (rare; most don't publish hit rates).
- **SmartChart plan:** transparent rule-based signal engine with confidence + factor disclosure; honest internal validation (see §13); scanner + watchlist + alerts.

---

## 15. SmartChart Indicator Engine — Required Computation Set

**Tier 1 — evidence-backed core:**
1. MA suite — SMA/EMA 10/20/50/200 + golden/death cross events + price-vs-MA status scoring
2. Stochastic (14,3,3) — crosses + NEPSE-tuned overbought/oversold
3. MACD (12,26,9) — line/signal/histogram + cross + divergence scan
4. Bollinger Bands (20,2) — %B, bandwidth, squeeze detection
5. Volume suite — OBV, A/D line, MFI(14), Relative Volume (vs 20-day base), volume-price divergence detector
6. ATR(14) + ATR% — circuit-aware volatility scaling, risk/stops
7. ADX/DI(14) — trend-strength regime filter
8. RSI(14) — confluence-only scoring with NEPSE caveat

**Tier 2 — composite & differentiation:**
9. SmartChart Score — transparent weighted confluence (trend + momentum + volume + volatility) with factor breakdown
10. Entry Risk — ATR%, liquidity, circuit-distance based
11. Pivot Points (weekly/monthly), Fibonacci auto-retracements (swing-based), S/R zone clustering
12. Beta (3-mo) + Relative Strength vs sector + sector momentum

**Tier 3 — NEPSE-specific moat:**
13. Circuit flags — upper/lower circuit tagging, streak counter, proximity-to-band %
14. Float-relative volume / turnover rate (vs public float)
15. Seasonality curves per symbol/sector (month-of-year, Shrawan effect)
16. Volume-price divergence score
17. Sector rotation detector (accumulation/distribution per sector)
18. ATR-relative bar range (excitement gauge)
19. Gap statistics (open vs prev close, respecting the ±3% order band rules)

**Composite outputs:** Technical Summary label (transparent, unlike NepseAlpha's opaque one), SmartChart Score, Entry Risk, divergence flags, cross alerts.

**Validation:** reproduce Karki-style results on the local 10-year daily database (net of broker+SEBON fees) before shipping defaults; evidence drives parameter tuning. Internal by default.
