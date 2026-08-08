import { registerIndicator, registerOverlay } from "klinecharts";
import { API_BASE_URL } from "../../api/config";

const NPT_OFFSET_MS = (5 * 60 + 45) * 60 * 1000;

export const PATTERN_INTERVALS = {
  day: "1D",
  week: "1W",
  month: "1M",
};

const PALETTES = {
  dark: {
    upper: "#4aa3ff",
    lower: "#ffb454",
    boxFill: "rgba(74, 163, 255, 0.10)",
    boxBorder: "rgba(74, 163, 255, 0.30)",
    zigzag: "rgba(154, 165, 177, 0.55)",
    label: "#c9d1d9",
    breakout: "#e23b3b",
  },
  light: {
    upper: "#1e63c9",
    lower: "#c77400",
    boxFill: "rgba(30, 99, 201, 0.08)",
    boxBorder: "rgba(30, 99, 201, 0.28)",
    zigzag: "rgba(90, 100, 115, 0.5)",
    label: "#3a4556",
    breakout: "#e23b3b",
  },
};

const SETTINGS_KEY = "smartchart.acp";

export const ACP_SETTINGS_DEFAULTS = {
  zigzagK: 2.0, // threshold zigzag: reversal by k × median ATR14
  minPivotGap: 3, // depth: minimum bars between adjacent pivots
  zigzagLevels: 2, // multi-level recursive zigzag depth (1..3)
  numPivots: "both", // "5" | "6" | "both"
  errorAtr: 0.25, // trend-line fit tolerance in ×ATR
  flatDeg: 5, // flat angle threshold in degrees
  minWidth: 3, // bars between start and end pivot
  maxWidth: 120, // bars
  minRangeAtr: 1.5, // pattern price span in ×ATR
  minConfidence: 0, // hide patterns below this confidence
  checkBarRatio: true, // leg bar-length proportion check
  barRatioLimit: 3, // max ratio between adjacent zigzag legs
  lastPivotDirection: "both", // "up" | "down" | "both"
  allowWedges: true, // pattern type groups (reference allowedPatterns)
  allowChannels: true,
  allowTriangles: true,
  allowIndeterminate: true,
  overlap: "score", // "score" | "first" | "latest" | "none"
  overlapTolerance: 0.5, // conflict fraction of the shorter span
  showZigzag: true, // draw the zigzag inside each pattern
  showLabels: true, // draw the type · confidence label
};

export const ACP_TYPE_GROUPS = {
  allowWedges: ["RISING WEDGE EXPANDING", "RISING WEDGE CONTRACTING", "FALLING WEDGE EXPANDING", "FALLING WEDGE CONTRACTING"],
  allowChannels: ["ASCENDING CHANNEL", "DESCENDING CHANNEL", "RANGING CHANNEL"],
  allowTriangles: ["CONVERGING TRIANGLE", "DIVERGING TRIANGLE", "ASCENDING TRIANGLE EXPANDING", "ASCENDING TRIANGLE CONTRACTING", "DESCENDING TRIANGLE EXPANDING", "DESCENDING TRIANGLE CONTRACTING"],
  allowIndeterminate: ["INDETERMINATE"],
};

export function loadAcpSettings() {
  try {
    const raw = localStorage.getItem(SETTINGS_KEY);
    if (!raw) return { ...ACP_SETTINGS_DEFAULTS };
    return { ...ACP_SETTINGS_DEFAULTS, ...JSON.parse(raw) };
  } catch {
    return { ...ACP_SETTINGS_DEFAULTS };
  }
}

export function saveAcpSettings(settings) {
  try {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
  } catch {
    // ignore persistence errors
  }
}

export function acpSettingsToParams(settings) {
  const s = { ...ACP_SETTINGS_DEFAULTS, ...(settings || {}) };
  const p = new URLSearchParams();
  p.set("zigzag_k", String(s.zigzagK));
  p.set("min_pivot_gap", String(s.minPivotGap));
  p.set("zigzag_levels", String(Math.max(1, Math.min(3, Number(s.zigzagLevels) || 2))));
  p.set("pivots", ["5", "6", "both"].includes(s.numPivots) ? s.numPivots : "both");
  p.set("error_atr", String(s.errorAtr));
  p.set("flat_deg", String(s.flatDeg));
  p.set("min_width", String(s.minWidth));
  p.set("max_width", String(s.maxWidth));
  p.set("min_range_atr", String(s.minRangeAtr));
  p.set("min_confidence", String(s.minConfidence));
  p.set("check_bar_ratio", String(Boolean(s.checkBarRatio)));
  p.set("bar_ratio_limit", String(s.barRatioLimit));
  p.set("last_pivot_direction", ["up", "down", "both"].includes(s.lastPivotDirection) ? s.lastPivotDirection : "both");
  const include = Object.keys(ACP_TYPE_GROUPS)
    .filter((g) => s[g])
    .flatMap((g) => ACP_TYPE_GROUPS[g]);
  p.set("include_types", include.join(","));
  p.set("overlap_strategy", ["score", "first", "latest", "none"].includes(s.overlap) ? s.overlap : "score");
  p.set("max_overlap", String(s.overlapTolerance));
  return p;
}

// ---------------------------------------------------------------------------
// "ACP" indicator — surfaces the pattern toggle in the pro widget's indicator
// picker like a professional chart. The geometry is drawn via the patternBox
// overlay, so the indicator itself renders nothing.
// ---------------------------------------------------------------------------

let acpIndicatorRegistered = false;

export function ensureAcpIndicatorRegistered() {
  if (acpIndicatorRegistered) return;
  registerIndicator({
    name: "ACP",
    shortName: "ACP",
    series: "price",
    calcParams: [],
    figures: [{ key: "acp", type: "line" }],
    styles: { lines: [{ color: "transparent" }] },
    calc: (dataList) => dataList.map(() => ({ acp: null })),
  });
  acpIndicatorRegistered = true;
}

// ---------------------------------------------------------------------------
// patternBox custom overlay
// ---------------------------------------------------------------------------

let overlayRegistered = false;

export function ensurePatternOverlayRegistered() {
  if (overlayRegistered) return;
  registerOverlay({
    name: "patternBox",
    totalStep: 4,
    needDefaultPointFigure: false,
    needDefaultXAxisFigure: false,
    needDefaultYAxisFigure: false,
    // Points: the pattern pivots in chronological order (zigzag) or 4 box
    // corners [startHi, endHi, endLo, startLo]; a trailing breakout point may
    // follow. extendData carries the anchor indices and display options.
    createPointFigures: ({ overlay, coordinates }) => {
      if (coordinates.length < 4) return [];
      const meta = overlay.extendData || {};
      const palette = PALETTES[meta.theme === "light" ? "light" : "dark"];
      const figures = [];

      // Pattern points only (excludes the trailing breakout marker).
      const patternLen = meta.patternPointCount || coordinates.length;
      const pattern = coordinates.slice(0, patternLen);

      // Box corners: first/last high anchor, last/first low anchor.
      const upIdx = meta.upperIdx && meta.upperIdx.length > 1 ? meta.upperIdx : [0, 1];
      const loIdx = meta.lowerIdx && meta.lowerIdx.length > 1 ? meta.lowerIdx : [2, 3];
      const up = upIdx.map((i) => pattern[i]);
      const lo = loIdx.map((i) => pattern[i]);

      figures.push({
        type: "polygon",
        attrs: [{ coordinates: [up[0], up[up.length - 1], lo[lo.length - 1], lo[0]] }],
        styles: {
          style: "stroke_fill",
          color: palette.boxFill,
          borderColor: palette.boxBorder,
          borderSize: 1,
        },
        ignoreEvent: true,
      });

      figures.push({
        type: "line",
        attrs: [{ coordinates: [up[0], up[up.length - 1]] }],
        styles: { style: "solid", color: palette.upper, size: 1.5 },
        ignoreEvent: true,
      });
      figures.push({
        type: "line",
        attrs: [{ coordinates: [lo[0], lo[lo.length - 1]] }],
        styles: { style: "solid", color: palette.lower, size: 1.5 },
        ignoreEvent: true,
      });

      if (meta.showZigzag && pattern.length >= 4) {
        figures.push({
          type: "line",
          attrs: [{ coordinates: pattern }],
          styles: { style: "solid", color: palette.zigzag, size: 1 },
          ignoreEvent: true,
        });
      }

      if (coordinates.length > patternLen) {
        figures.push({
          type: "text",
          isCheckEvent: false,
          attrs: {
            x: coordinates[patternLen].x,
            y: coordinates[patternLen].y - 4,
            text: meta.breakout_side === "up" ? "▲ breakout" : "▼ breakdown",
          },
          styles: { color: palette.breakout, size: 11, weight: "bold" },
        });
      }

      if (meta.label) {
        const anchor = up[0];
        figures.push({
          type: "text",
          isCheckEvent: false,
          attrs: {
            x: anchor.x,
            y: anchor.y - 8,
            text: meta.label,
          },
          styles: { color: palette.label, size: 11, weight: "bold" },
        });
      }
      return figures;
    },
  });
  overlayRegistered = true;
}

// ---------------------------------------------------------------------------
// Renderer
// ---------------------------------------------------------------------------

const overlayIds = new Map();
const renderTokens = new Map();

function chartKey(chart) {
  try {
    return chart.id();
  } catch {
    return String(chart);
  }
}

function dateToTs(dateStr) {
  const [y, m, d] = String(dateStr)
    .slice(0, 10)
    .split("-")
    .map(Number);
  return Date.UTC(y, m - 1, d) - NPT_OFFSET_MS;
}

function patternPivots(p) {
  if (!Array.isArray(p.pivots) || p.pivots.length < 4) return null;
  const pivots = p.pivots.filter((x) => x.date && x.value != null && !Number.isNaN(x.value));
  if (pivots.length < 4) return null;
  return pivots;
}

function buildLabel(p) {
  const conf = p.confidence != null ? Math.round(p.confidence * 100) : null;
  const parts = [p.type || "Pattern"];
  if (conf != null) parts.push(`${conf}%`);
  if (p.rv != null && p.rv >= 1.5) parts.push(`RV ${p.rv}`);
  if (p.flags?.circuit_locked) parts.push("CIRCUIT");
  return parts.join(" · ");
}

export function clearPatternOverlays(chart) {
  const key = chartKey(chart);
  renderTokens.set(key, (renderTokens.get(key) || 0) + 1);
  const ids = overlayIds.get(key);
  if (!ids || ids.length === 0) return;
  for (const id of ids) {
    try {
      chart.removeOverlay(id);
    } catch {
      // overlay may already be gone (chart teardown)
    }
  }
  overlayIds.delete(key);
}

// Build the overlay point list for one pattern.
//  - showZigzag: all pivots in chronological order (the zigzag),
//    with upperIdx/lowerIdx marking the high/low anchors.
//  - else: the 4 box corners, upperIdx=[0,1], lowerIdx=[2,3].
function buildPatternPoints(p, pivots, settings) {
  const breakout = p.broken && p.breakout_date && p.breakout_price != null;
  if (settings.showZigzag) {
    const upperIdx = [];
    const lowerIdx = [];
    const points = pivots.map((c, i) => {
      if (c.is_high) upperIdx.push(i);
      else lowerIdx.push(i);
      return { timestamp: dateToTs(c.date), value: c.value };
    });
    if (upperIdx.length < 2 || lowerIdx.length < 2) return null;
    if (breakout) {
      points.push({ timestamp: dateToTs(p.breakout_date), value: p.breakout_price });
    }
    const patternPointCount = points.length - (breakout ? 1 : 0);
    return { points, upperIdx, lowerIdx, patternPointCount };
  }

  const highs = pivots.filter((x) => x.is_high);
  const lows = pivots.filter((x) => !x.is_high);
  if (highs.length < 2 || lows.length < 2) return null;
  const points = [highs[0], highs[highs.length - 1], lows[lows.length - 1], lows[0]].map(
    (c) => ({ timestamp: dateToTs(c.date), value: c.value })
  );
  if (breakout) {
    points.push({ timestamp: dateToTs(p.breakout_date), value: p.breakout_price });
  }
  return {
    points,
    upperIdx: [0, 1],
    lowerIdx: [2, 3],
    patternPointCount: points.length - (breakout ? 1 : 0),
  };
}

export async function renderPatternOverlays(
  chart,
  { symbol, interval, theme, settings = {} }
) {
  const s = { ...ACP_SETTINGS_DEFAULTS, ...settings };
  const key = chartKey(chart);
  clearPatternOverlays(chart);
  const token = (renderTokens.get(key) || 0) + 1;
  renderTokens.set(key, token);
  if (!symbol) return;

  ensurePatternOverlayRegistered();
  ensureAcpIndicatorRegistered();

  const params = acpSettingsToParams(s);
  let payload = null;
  try {
    const res = await fetch(
      `${API_BASE_URL}/patterns/${encodeURIComponent(symbol)}?interval=${interval}&${params.toString()}&limit=40`
    );
    if (!res.ok) return;
    payload = await res.json();
  } catch {
    return;
  }
  if (renderTokens.get(key) !== token) return;

  const patterns = (payload && payload.patterns) || [];
  const ids = [];
  for (const p of patterns) {
    const pivots = patternPivots(p);
    if (!pivots) continue;
    const built = buildPatternPoints(p, pivots, s);
    if (!built) continue;
    try {
      const id = chart.createOverlay({
        name: "patternBox",
        points: built.points,
        lock: true,
        zLevel: 2,
        needDefaultPointFigure: false,
        needDefaultXAxisFigure: false,
        needDefaultYAxisFigure: false,
        extendData: {
          theme,
          upperIdx: built.upperIdx,
          lowerIdx: built.lowerIdx,
          patternPointCount: built.patternPointCount,
          showZigzag: Boolean(s.showZigzag),
          label: s.showLabels ? buildLabel(p) : null,
          breakout_side: p.broken ? p.breakout_side : null,
        },
      });
      if (id) ids.push(id);
    } catch {
      // skip pattern if the overlay cannot be created
    }
  }
  overlayIds.set(key, ids);
}

// Register at module load so the pro widget's indicator picker lists "ACP"
// from the first render, before the user ever toggles it.
ensureAcpIndicatorRegistered();
ensurePatternOverlayRegistered();