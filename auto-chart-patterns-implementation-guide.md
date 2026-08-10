# Implementing "Auto Chart Patterns" on KLineCharts (NEPSE)

This recreates the logic behind Trendoscope's *Auto Chart Patterns [ACP]* indicator
as a custom overlay on top of KLineCharts. It is not a port of their Pine Script
(that's proprietary) — it's a from-scratch implementation of the published
algorithm and observed indicator behavior, adapted for your NEPSE OHLCV data.

The system has five stages:

1. **Base Zigzag** — find swing pivots using a minimum-bar-spacing rule
2. **Recursive Levels** — build higher-level zigzags on top of the base pivots
3. **Pattern Scan** — for each level, slide a 5- or 6-pivot window and test for a
   valid trend-line pair
4. **Classification** — label the pattern (channel, wedge, triangle, etc.)
5. **Render** — draw numbered pivots, dotted zigzag path, solid trend lines, and
   a pattern-name label, matching the look of the reference screenshot

---

## 1. Data prerequisites

You need clean OHLCV bars, sorted ascending by time, with no duplicate timestamps.
For NEPSE specifically:

- Fill or explicitly mark non-trading days (NEPSE doesn't trade weekends/holidays) —
  don't let the zigzag treat a gap as a pivot artifact.
- Many NEPSE counters are thinly traded; bars with zero volume or identical
  OHLC (no real trading) should be flagged, since flat candles distort trend-line
  slope calculations later.

```
Bar = { time, open, high, low, close, volume, index }
```

Keep `index` (integer bar position) — the algorithm works in bar-index space, not
timestamp space, since trend lines are defined by slope-per-bar.

---

## 2. Stage 1 — Base Zigzag (corrected)

**Correction from an earlier version of this guide:** `length` and `depth` do
**not** mean "lookback window" and "minimum spacing" respectively. Based on
Trendoscope's own parameter descriptions and the settings panel you shared:

- **`length`** — the minimum number of bars required between two consecutive
  confirmed pivots. This is the *only* thing that controls pivot spacing on the
  chart. Bigger `length` → sparser, smoother base zigzag.
- **`depth`** — the number of pivots kept in a buffer, which is then used to
  build **recursive** (multi-level) zigzags on top of the base one. It does
  **not** affect spacing between pivots at level 0 at all. Bigger `depth` →
  more raw pivots available → more/deeper recursive levels can be derived from
  them.

### 2.1 Base zigzag pseudocode (uses `length` only)

```
function computeBaseZigzag(bars, length):
    pivots = []
    lastPivotType = null      // "high" or "low"
    lastPivotIndex = null
    lastPivotPrice = null

    for i in range(0, bars.length):

        isCandidateHigh = bars[i].high is the max high among bars[i-length+1 .. i]  (or later bars not yet seen still allowed to override, per standard pivot logic)
        isCandidateLow  = bars[i].low  is the min low  among bars[i-length+1 .. i]

        if lastPivotType != "high" and isCandidateHigh
           and (lastPivotIndex is null or i - lastPivotIndex >= length):
                confirm pivot HIGH at i
                lastPivotType = "high"; lastPivotIndex = i; lastPivotPrice = bars[i].high

        else if lastPivotType != "low" and isCandidateLow
           and (lastPivotIndex is null or i - lastPivotIndex >= length):
                confirm pivot LOW at i
                lastPivotType = "low"; lastPivotIndex = i; lastPivotPrice = bars[i].low

        // extend/repaint the still-open last pivot if price makes a further extreme
        // in the same direction before the opposite pivot confirms
        else if lastPivotType == "high" and bars[i].high > lastPivotPrice:
                update pivots.last to (i, bars[i].high)
                lastPivotIndex = i; lastPivotPrice = bars[i].high
        else if lastPivotType == "low" and bars[i].low < lastPivotPrice:
                update pivots.last to (i, bars[i].low)
                lastPivotIndex = i; lastPivotPrice = bars[i].low

    return pivots   // list of { index, price, type: "high"|"low" }, this is "Level 0"
```

**Repainting note:** the last (most recent) pivot is always provisional — it can
move until `length` bars have confirmed the opposite type. Trendoscope exposes a
"repainting on/off" toggle for exactly this reason. For NEPSE's single daily bar,
treating only confirmed pivots as final (i.e. ignoring today's still-open pivot
for pattern detection) is the practical choice.

### 2.2 Recursive levels (uses `depth`)

```
function buildRecursiveLevels(basePivots, depth):
    levels = [ basePivots ]     // level 0
    currentLevel = basePivots

    while true:
        // keep only the most recent `depth` pivots as the working buffer
        buffer = currentLevel.slice(-depth)

        // treat the pivot PRICES themselves as a new bar series, and re-run
        // the same style of pivot detection on that series (zigzag-of-zigzag)
        nextLevel = computeZigzagOnPivotSeries(buffer)

        // stop when a level no longer has enough pivots to be meaningful
        // (need at least numberOfPivots, i.e. 5 or 6, to ever produce a pattern)
        if nextLevel.length < numberOfPivots:
            break

        levels.append(nextLevel)
        currentLevel = nextLevel

    return levels   // levels[0] = base, levels[1] = level 1, levels[2] = level 2, ...
```

`computeZigzagOnPivotSeries` applies the same alternating-extreme logic as
`computeBaseZigzag`, but the "bars" being scanned are the level-0 pivots
(already alternating high/low), so it's really just re-confirming which of
those pivots are *also* local extremes relative to their neighbors at that
coarser scale.

This is why bigger `depth` → more levels: a level-1 zigzag needs several
level-0 pivots to find its own extremes among, a level-2 zigzag needs several
level-1 pivots, and so on. Run out of pivots (fewer than `numberOfPivots`) and
recursion stops.

Run this whole two-step process (2.1 then 2.2) once per **row** in the Zigzag
settings table (see Section 3) — each row is its own independent family of
recursive levels.

---

## 3. Exact indicator settings (from the ACP [Trendoscope®] panel)

These are the real default values shown in the settings dialog, so you can
mirror them in your own settings UI and defaults object.

### 3.1 Source

| Field | Default |
|---|---|
| Open source | `Open` |
| High source | `High` |
| Low source | `Low` |
| Close source | `Close` |

Lets you run the scanner on a custom OHLC series (e.g. an oscillator's own
high/low) instead of price — not needed for a first pass, but worth exposing
later since it's a real feature of the indicator.

### 3.2 Zigzag (four rows, each independently toggleable)

| Enabled | Length | Depth |
|---|---|---|
| ✅ (default active row) | **8** | **55** |
| ☐ | 13 | 34 |
| ☐ | 21 | 21 |
| ☐ | 34 | 13 |

Note the Fibonacci-mirrored design: `length` increases (8→13→21→34) while
`depth` decreases (55→34→21→13) down the rows. A fine-grained row (small
`length`, many close-together base pivots) is paired with a large `depth`
buffer so the recursion has enough raw pivots to build several higher levels.
A coarse row (large `length`, few widely-spaced pivots) needs only a small
`depth` since each base pivot already represents a big swing. Enabling more
rows scans more scales simultaneously, at the cost of more computation.

### 3.3 Scanning

| Field | Default | Meaning |
|---|---|---|
| Number of Pivots | `5` | 5 or 6 — how many trailing pivots define a pattern window |
| Error Threshold | `20` | Tolerance for how closely pivots/candles must sit on the fitted trend lines (calibrate empirically — see note below) |
| Flat Threshold | (not shown in your screenshot, appears below Error Threshold) | Slope tolerance below which a trend line counts as "flat" |
| Last Pivot Direction | `both` | `up` \| `down` \| `both` \| `custom` |
| Verify Bar Ratio | `on` | Rejects patterns with disproportionate zigzag leg lengths |
| Avoid Overlap | `on` | Skips a new pattern if it starts inside an already-accepted pattern's range |

**On the `Error Threshold: 20` value:** the panel doesn't show a `%` symbol
next to it the way you'd expect for a percentage, so treat this as a value to
calibrate empirically against your own errorThreshold implementation rather
than assuming it's literally "20%" — it may be scaled internally (e.g. against
ATR, or expressed in a different unit like basis points or price ticks). Start
with something reasonable like 0.3–0.5% in your own implementation, render a
few patterns, and adjust until the fit visually matches what you'd expect a
"tight" trend line to look like.

### 3.4 Group Classification Filters

Three groups, each a simple on/off toggle bundling several individual pattern
types (as covered in the original walkthrough): **Wedges**, **Channels**,
**Triangles** — plus the direction-based and formation-dynamics-based
groupings (Rising / Falling / Flat-Bidirectional, Expanding / Contracting /
Parallel). All on by default.

### 3.5 Individual Pattern Filters

Per-pattern enable/disable + optional per-pattern "last pivot direction"
override (only used when the main Last Pivot Direction setting above is set
to `custom`). All 13 pattern types on by default.

### 3.6 Display

Line colors, line style, label visibility, and (per the release notes) a
custom color-set option, plus a toggle to limit the maximum number of patterns
shown on the chart at once.

### 3.7 Alerts

A single alert fires whenever a new pattern is detected on the chart.

---

## 4. Stage 3 — Sliding window pattern scan

For each recursive level (from every enabled zigzag row), look at the **last
`numberOfPivots` (5 or 6) pivots** — and, as new bars come in, at every
historical window of that size too, if you want to backfill history rather
than only detect forming-now patterns.

A window of 5 pivots looks like: `P1, P2, P3, P4, P5` alternating
high/low/high/low/high (or the reverse). Two of these points are always highs
and belong to the **upper trend line**, the other three (or vice-versa) belong
to the **lower trend line** — for 6 pivots it's 3-and-3. This 1–5 numbering is
exactly what you see labeled on the chart in the screenshot.

### 4.1 Fit the two trend lines

```
function fitLine(points):
    // points = [{index, price}, ...] all same type (all highs or all lows)
    // simple linear regression, or exact 2-point line if only 2 points
    return { slope, intercept }   // price = slope * index + intercept
```

- Upper line = fit through the pivot **highs** in the window
- Lower line = fit through the pivot **lows** in the window

### 4.2 Validate the pair

A window is a valid pattern only if **all** of these hold:

```
function isValidPattern(window, upperLine, lowerLine, errorThreshold):

    // 1. Every pivot HIGH must sit on (within errorThreshold of) the upper line
    for each pivotHigh in window.highs:
        if abs(upperLine.priceAt(pivotHigh.index) - pivotHigh.price) / pivotHigh.price
           > errorThreshold:
            return false

    // 2. Every pivot LOW must sit on the lower line, same tolerance
    for each pivotLow in window.lows:
        if abs(lowerLine.priceAt(pivotLow.index) - pivotLow.price) / pivotLow.price
           > errorThreshold:
            return false

    // 3. No candle between the first and last pivot of the window may
    //    poke outside the channel formed by the two lines
    for i in range(window.first.index, window.last.index):
        if bars[i].high > upperLine.priceAt(i) * (1 + errorThreshold):
            return false
        if bars[i].low < lowerLine.priceAt(i) * (1 - errorThreshold):
            return false

    // 4. The two trend lines must NOT cross between the start and end index
    //    (if they cross inside the window, it's not a clean channel/wedge/triangle)
    if linesIntersectWithin(upperLine, lowerLine, window.first.index, window.last.index):
        return false

    return true
```

If this passes, you have a **pattern candidate** spanning
`[window.first.index, window.last.index]`.

---

## 5. Stage 4 — Classification

Once a valid trend-line pair exists, classify it using slope + relationship.

### 5.1 Determine each line's direction

```
function direction(line, flatThreshold):
    if abs(line.slope) <= flatThreshold: return "flat"
    if line.slope > 0: return "rising"
    return "falling"
```

`flatThreshold` should scale with the instrument's average true range and the
window's bar span — e.g. `flatThreshold = k * ATR / barSpan` — not a fixed
pixel angle, otherwise it behaves inconsistently across NEPSE tickers with very
different price levels (e.g. NABIL vs a Rs. 100 microcap).

### 5.2 Determine relationship between the two lines

```
function relationship(upperSlope, lowerSlope):
    if upperSlope ≈ lowerSlope (within tolerance): return "parallel"
    if upperSlope < lowerSlope: return "converging"   // gap shrinking left→right
    else: return "diverging"                          // gap growing left→right
```

### 5.3 Pattern lookup table

| Upper dir | Lower dir | Relationship | Pattern |
|---|---|---|---|
| rising | rising | parallel | Ascending Channel |
| falling | falling | parallel | Descending Channel |
| flat | flat | parallel | Ranging Channel |
| rising | rising | diverging | Rising Wedge – Expanding |
| rising | rising | converging | Rising Wedge – Contracting |
| falling | falling | diverging | Falling Wedge – Expanding |
| falling | falling | converging | Falling Wedge – Contracting |
| rising | flat | diverging | Ascending Triangle – Expanding |
| flat | rising | converging | Ascending Triangle – Contracting |
| flat | falling | diverging | Descending Triangle – Expanding |
| falling | flat | converging | Descending Triangle – Contracting |
| falling | rising | converging | Converging Triangle |
| rising | falling | diverging | Diverging Triangle |

```
function classify(upperDir, lowerDir, relationship):
    return lookupTable[upperDir][lowerDir][relationship]  // one of the 13 above
```

You can also tag each result with the broader groups (geometric shape /
direction / formation dynamics — Section 3.4) so your UI filters can group by
"all wedges," "all rising patterns," etc.

---

## 6. Stage 5 — Filters (apply before or after classification)

| Filter | Logic |
|---|---|
| **Last pivot direction** | keep pattern only if its final pivot is a high ("up"), a low ("down"), or either ("both") |
| **Verify bar ratio** | reject if the ratio between the longest and shortest of the pivot-to-pivot legs exceeds some max (e.g. 4:1) — screens out absurdly lopsided zigzags |
| **Avoid overlap** | reject a new pattern if its start index falls inside `[start, end]` of an already-accepted pattern (on the same level) |
| **Group / individual pattern toggles** | simple enable/disable per classified type, checked right after Stage 4 |
| **Max patterns on chart** | keep only the N most recent accepted patterns, drop the oldest when exceeded |

```
function acceptedPatterns(candidates, filters):
    result = []
    for c in candidates (sorted by end index):
        if filters.lastPivotDirection != "both" and c.lastPivotType != filters.lastPivotDirection: continue
        if filters.verifyBarRatio and legRatio(c) > filters.maxRatio: continue
        if filters.avoidOverlap and overlapsAny(c, result): continue
        if not filters.enabledPatternTypes.includes(c.type): continue
        result.append(c)
        if result.length >= filters.maxPatternsOnChart:
            break
    return result
```

Run this once per level, then merge all levels' results together for display
(dedupe near-identical patterns across levels if they overlap heavily).

---

## 7. Stage 6 — Rendering on KLineCharts (matching the reference look)

The screenshot shows four visual elements per pattern, and you'll draw all
four as one overlay:

1. **Dotted zigzag path** connecting the raw pivots inside the window
2. **Numbered pivot markers** (`1`–`5` or `1`–`6`) at each pivot
3. **Two solid trend lines** (upper + lower) spanning the full pattern
4. **A colored label box** with the pattern name, anchored near the last pivot

KLineCharts doesn't have a built-in "pattern" primitive, so all four are drawn
as one custom **overlay** (KLineCharts' term for chart-drawn objects: lines,
shapes, text) rather than as a standard indicator (which is a sub-pane
line/histogram series).

### 7.1 Register the overlay type once, at app init

```
registerOverlay({
  name: "autoChartPattern",
  totalStep: 1,                    // points are supplied programmatically, not by click-drawing
  needDefaultPointFigure: false,
  needDefaultXAxisFigure: false,
  needDefaultYAxisFigure: false,

  createPointFigures: (context) => {
      pivotPoints = context.points.slice(0, numberOfPivots)   // the 5 or 6 raw pivots, in order
      upperLineEnds = context.points[numberOfPivots]           // {start, end} for upper trend line
      lowerLineEnds = context.points[numberOfPivots + 1]       // {start, end} for lower trend line
      patternType   = context.extendData.patternType
      patternColor  = colorForPattern(patternType)

      figures = []

      // 1. dotted zigzag path through the raw pivots
      figures.push({
        type: "line",
        attrs: { coordinates: pivotPoints },
        styles: { style: "dashed", size: 1, color: patternColor.faint }
      })

      // 2. numbered pivot markers
      for (i, p) in enumerate(pivotPoints):
          figures.push({ type: "circle", attrs: { x: p.x, y: p.y, r: 3 }, styles: { color: patternColor.solid } })
          figures.push({ type: "text",   attrs: { x: p.x, y: p.y - 12, text: String(i + 1) }, styles: { color: patternColor.solid } })

      // 3. solid upper + lower trend lines
      figures.push({ type: "line", attrs: { coordinates: [upperLineEnds.start, upperLineEnds.end] }, styles: { style: "solid", size: 1.5, color: patternColor.solid } })
      figures.push({ type: "line", attrs: { coordinates: [lowerLineEnds.start, lowerLineEnds.end] }, styles: { style: "solid", size: 1.5, color: patternColor.solid } })

      // 4. label box with pattern name, near the last pivot
      lastPivot = pivotPoints[pivotPoints.length - 1]
      figures.push({
        type: "rectText",             // or a "text" figure with a background rect drawn underneath
        attrs: { x: lastPivot.x, y: lastPivot.y - 30, text: patternType },
        styles: { backgroundColor: patternColor.solid, color: "#ffffff" }
      })

      return figures
  }
})
```

### 7.2 Color convention (matching the screenshot)

The reference chart uses a distinct color per pattern *instance*, not a fixed
color per pattern *type* — this makes overlapping/adjacent patterns easy to
tell apart visually rather than having every "Descending Triangle" look
identical to the eye. A simple approach:

```
function colorForPattern(patternId):
    palette = ["#2962ff", "#4caf50", "#e6c200", "#607d8b", ...]  // rotate through a fixed palette
    index = hash(patternId) mod palette.length
    return { solid: palette[index], faint: palette[index] + alpha(0.35) }
```

Optionally bias the palette by broader group (e.g. bullish-leaning patterns —
rising channels/wedges — default to a green family, bearish-leaning ones to
red/blue) if you want the color to carry directional meaning too. The
screenshot doesn't strictly do this (its "Rising Wedge" is yellow, its
"Descending Triangle" instances are teal and olive-green) — so a rotating
palette per instance is the safer default to copy.

### 7.3 For each accepted pattern, build the point list and add the overlay

```
function pointsForPattern(pattern, bars):
    pivotPts = pattern.pivots.map(p => ({ timestamp: bars[p.index].time, value: p.price }))

    upperEnds = {
        start: { timestamp: bars[pattern.startIndex].time, value: pattern.upperLine.priceAt(pattern.startIndex) },
        end:   { timestamp: bars[pattern.endIndex].time,   value: pattern.upperLine.priceAt(pattern.endIndex)   }
    }
    lowerEnds = {
        start: { timestamp: bars[pattern.startIndex].time, value: pattern.lowerLine.priceAt(pattern.startIndex) },
        end:   { timestamp: bars[pattern.endIndex].time,   value: pattern.lowerLine.priceAt(pattern.endIndex)   }
    }

    return [...pivotPts, upperEnds, lowerEnds]

for pattern in acceptedPatterns:
    chart.createOverlay({
        name: "autoChartPattern",
        points: pointsForPattern(pattern, bars),
        extendData: { patternType: pattern.type, id: pattern.id },
    })
```

KLineCharts overlays accept `{timestamp, value}` points and handle the
index→pixel conversion for you, including on pan/zoom — that's the whole
reason to use the overlay API instead of drawing raw canvas shapes yourself.

### 7.4 Re-run on new bars

- On each new confirmed bar (or new tick if you go real-time): re-run Stages
  1–2 incrementally (most zigzag implementations only need to look back a
  small window, not recompute from scratch) → re-run Stages 3–5 → diff the new
  pattern set against currently-rendered overlays → add new ones, remove ones
  that no longer validate (this is what the "repainting" toggle controls),
  update ones whose endpoint just extended (i.e. move pivot `5` to the new bar
  and re-fit the trend lines if the pattern is still open-ended).
- Keep a `Map<patternId, overlayId>` so you can update/remove precisely instead
  of clearing and redrawing everything every bar (redrawing everything is fine
  for daily NEPSE bars but wasteful if you ever go intraday).

---

## 8. Suggested module layout

```
/patterns
  zigzag.js          // Stage 1+2: computeBaseZigzag(bars, length), buildRecursiveLevels(basePivots, depth)
  scan.js            // Stage 3: slideWindows(pivots, numberOfPivots) -> candidates
  trendline.js       // fitLine, priceAt, linesIntersectWithin
  classify.js        // Stage 4: classify(upperDir, lowerDir, relationship) + lookup table
  filters.js         // Stage 5: acceptedPatterns(candidates, filters)
  overlay.js         // Stage 6: registerOverlay + colorForPattern + sync logic
  settings.js        // default settings object mirroring Section 3
  index.js           // orchestrates: bars -> zigzag levels -> candidates -> accepted -> render
```

### Default settings object (mirrors the real indicator's defaults, Section 3)

```js
{
  source: { open: "open", high: "high", low: "low", close: "close" },

  zigzagRows: [
    { enabled: true,  length: 8,  depth: 55 },
    { enabled: false, length: 13, depth: 34 },
    { enabled: false, length: 21, depth: 21 },
    { enabled: false, length: 34, depth: 13 },
  ],

  numberOfPivots: 5,          // 5 or 6
  errorThreshold: 0.003,      // start ~0.3%, calibrate against the panel's "20" empirically
  flatThreshold: 0.15,        // relative, tune against NEPSE volatility
  lastPivotDirection: "both", // "up" | "down" | "both" | "custom"
  verifyBarRatio: true,
  maxLegRatio: 4,
  avoidOverlap: true,
  maxPatternsOnChart: 20,

  enabledPatternTypes: [ /* all 13 by default */ ],
  repaint: false,
}
```

---

## 9. NEPSE-specific tuning notes

- **Daily-bar-only market**: with one bar/day and NEPSE closed on Fri/Sat, even
  the finest default row (`length: 8`) already spans roughly two trading weeks
  before a pivot confirms — don't go much shorter or you'll mostly get noise
  from illiquid ticks.
- **Circuit bands**: NEPSE has daily price circuit limits (e.g. ±10%), which
  means gaps rarely blow through a trend line violently — `errorThreshold` can
  be tighter (0.3–0.5%) than you'd use for crypto or forex.
- **Illiquid counters**: for stocks with many zero-volume days, consider
  excluding zero-volume bars from the "no candle should fall outside the trend
  lines" check (Section 4.2, rule 3), since a flat no-trade bar shouldn't be
  able to invalidate an otherwise valid pattern.
- **Backfill vs. live**: since you're scraping data rather than getting a push
  feed, decide whether pattern detection reruns on every scrape (simplest) or
  only appends the newest bar and reuses cached zigzag state (faster, worth it
  once you're scanning many tickers at once).

---

## 10. Testing checklist

1. Verify the base zigzag alone (Section 2.1) visually before adding anything
   else — plot pivot markers on a few known NEPSE tickers and sanity-check
   against a manual read of the chart.
2. Verify one recursive level (Section 2.2) on top of that — confirm the
   level-1 pivots are a strict subset of level-0 pivots and still alternate
   high/low correctly.
3. Feed a synthetic, hand-built ascending channel (5 points you construct
   exactly on two parallel rising lines) through Sections 4–5 and confirm it
   classifies correctly — this catches classification-table bugs fast.
4. Turn off `avoidOverlap` and `verifyBarRatio` first, confirm raw candidate
   count is reasonable, then re-enable filters one at a time and watch the
   count drop sensibly.
5. Only wire up rendering (Section 7) once 1–4 pass — debugging geometry bugs
   through the chart UI is much slower than debugging them in a console log.
6. Once rendering works, compare your output side-by-side against the actual
   ACP indicator on TradingView (add it to a shared symbol/timeframe) to
   calibrate `errorThreshold` and `flatThreshold` against real behavior.
