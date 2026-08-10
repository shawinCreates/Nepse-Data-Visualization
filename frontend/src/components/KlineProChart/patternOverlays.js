import { registerIndicator, registerOverlay } from "klinecharts";
import { API_BASE_URL } from "../../api/config";

const NPT_OFFSET_MS = (5 * 60 + 45) * 60 * 1000;

export const PATTERN_INTERVALS = {
  day: "1D",
  week: "1W",
  month: "1M",
};

// Per-instance color convention (guide §7.2): rotate through a fixed palette
// via a hash of the pattern id so overlapping patterns stay distinct, instead
// of giving every pattern of the same type one color.
const DARK_PALETTE = [
  "#4aa3ff", "#4ade80", "#e6c200", "#a78bfa",
  "#fb923c", "#22d3ee", "#f472b6", "#94a3b8",
];
const LIGHT_PALETTE = [
  "#1e63c9", "#15803d", "#b58900", "#6d28d9",
  "#c2410c", "#0e7490", "#be185d", "#475569",
];

function hashString(str) {
  let h = 0;
  for (let i = 0; i < str.length; i += 1) {
    h = (h * 31 + str.charCodeAt(i)) | 0;
  }
  return Math.abs(h);
}

export function colorForPattern(id, theme) {
  const palette = theme === "light" ? LIGHT_PALETTE : DARK_PALETTE;
  const solid = palette[hashString(String(id)) % palette.length];
  return { solid, faint: `${solid}59` }; // 35% alpha
}

const SETTINGS_KEY = "smartchart.acp";

// Default settings mirroring the guide's settings panel (§3) + §8 defaults.
export const ACP_SETTINGS_DEFAULTS = {
  zigzagRows: [
    { enabled: true, length: 8, depth: 55 },
    { enabled: false, length: 13, depth: 34 },
    { enabled: false, length: 21, depth: 21 },
    { enabled: false, length: 34, depth: 13 },
  ],
  numPivots: 5, // 5 or 6 — pivots in a pattern window
  errorThreshold: 0.003, // relative trend-line fit tolerance (~0.3%)
  flatThreshold: 0.15, // k in flatThreshold = k * ATR / barSpan
  lastPivotDirection: "both", // up | down | both
  verifyBarRatio: true, // leg bar-length proportion check
  maxLegRatio: 4, // longest/shortest zigzag leg ratio limit
  avoidOverlap: true, // skip patterns starting inside accepted ones
  maxPatterns: 20,
  allowWedges: true,
  allowChannels: true,
  allowTriangles: true,
};

const ACP_TYPE_GROUPS = {
  allowWedges: [
    "Rising Wedge Expanding",
    "Rising Wedge Contracting",
    "Falling Wedge Expanding",
    "Falling Wedge Contracting",
  ],
  allowChannels: [
    "Ascending Channel",
    "Descending Channel",
    "Ranging Channel",
  ],
  allowTriangles: [
    "Ascending Triangle Expanding",
    "Ascending Triangle Contracting",
    "Descending Triangle Expanding",
    "Descending Triangle Contracting",
    "Converging Triangle",
    "Diverging Triangle",
  ],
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
  const rows = (s.zigzagRows || []).map((r) => ({
    enabled: Boolean(r.enabled),
    length: Math.max(1, Number(r.length) || 8),
    depth: Math.max(5, Number(r.depth) || 55),
  }));
  const p = new URLSearchParams();
  p.set("zigzag_rows", JSON.stringify(rows));
  p.set("num_pivots", String([5, 6].includes(Number(s.numPivots)) ? s.numPivots : 5));
  p.set("error_threshold", String(Number(s.errorThreshold) || 0.003));
  p.set("flat_threshold", String(Number(s.flatThreshold) || 0.15));
  p.set(
    "last_pivot_direction",
    ["up", "down", "both"].includes(s.lastPivotDirection) ? s.lastPivotDirection : "both"
  );
  p.set("verify_bar_ratio", String(Boolean(s.verifyBarRatio)));
  p.set("max_leg_ratio", String(Number(s.maxLegRatio) || 4));
  p.set("avoid_overlap", String(Boolean(s.avoidOverlap)));
  p.set("max_patterns", String(Math.max(1, Number(s.maxPatterns) || 20)));
  const include = Object.keys(ACP_TYPE_GROUPS)
    .filter((g) => s[g])
    .flatMap((g) => ACP_TYPE_GROUPS[g]);
  p.set("enabled_pattern_types", include.join(","));
  return p;
}

// ---------------------------------------------------------------------------
// "ACP" indicator — surfaces the pattern toggle in the pro widget's indicator
// picker like a professional chart. The geometry is drawn via the
// autoChartPattern overlay, so the indicator itself renders nothing.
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
// autoChartPattern custom overlay (guide §7.1)
// Point layout: [pivot1..pivotN, upperStart, upperEnd, lowerStart, lowerEnd]
// ---------------------------------------------------------------------------

let overlayRegistered = false;

export function ensurePatternOverlayRegistered() {
  if (overlayRegistered) return;
  registerOverlay({
    name: "autoChartPattern",
    totalStep: 1, // points are supplied programmatically, not by click-drawing
    needDefaultPointFigure: false,
    needDefaultXAxisFigure: false,
    needDefaultYAxisFigure: false,
    createPointFigures: ({ overlay, coordinates }) => {
      const meta = overlay.extendData || {};
      const numPivots = meta.numPivots || Math.max(0, coordinates.length - 4);
      const pivots = coordinates.slice(0, numPivots);
      const upperEnds = coordinates.slice(numPivots, numPivots + 2);
      const lowerEnds = coordinates.slice(numPivots + 2, numPivots + 4);
      if (pivots.length < 4 || upperEnds.length < 2 || lowerEnds.length < 2) return [];
      const color = meta.color || { solid: "#4aa3ff", faint: "#4aa3ff59" };
      const figures = [];

      // 1. dotted zigzag path through the raw pivots
      figures.push({
        type: "line",
        attrs: [{ coordinates: pivots }],
        styles: { style: "dashed", dashedValue: [4, 3], size: 1, color: color.faint },
        ignoreEvent: true,
      });

      // 2. numbered pivot markers (1..N)
      pivots.forEach((p, i) => {
        figures.push({
          type: "circle",
          attrs: { x: p.x, y: p.y, r: 3 },
          styles: { color: color.solid },
          ignoreEvent: true,
        });
        figures.push({
          type: "text",
          isCheckEvent: false,
          attrs: { x: p.x, y: p.y - 12, text: String(i + 1) },
          styles: { color: color.solid, size: 11, weight: "bold" },
        });
      });

      // 3. solid upper + lower trend lines
      figures.push({
        type: "line",
        attrs: [{ coordinates: upperEnds }],
        styles: { style: "solid", size: 1.5, color: color.solid },
        ignoreEvent: true,
      });
      figures.push({
        type: "line",
        attrs: [{ coordinates: lowerEnds }],
        styles: { style: "solid", size: 1.5, color: color.solid },
        ignoreEvent: true,
      });

      // 4. label box with the pattern name, anchored near the last pivot.
      //    rectText is a deprecated alias that does not draw in klinecharts
      //    9.8.x, so render the box (rect) and the name (text) separately.
      const last = pivots[pivots.length - 1];
      if (meta.type) {
        const labelSize = 11;
        const padX = 6;
        const padY = 3;
        const textWidth = Math.ceil(String(meta.type).length * labelSize * 0.62);
        const lx = last.x + 8;
        const ly = last.y - 30;
        figures.push({
          type: "rect",
          attrs: {
            x: lx,
            y: ly,
            width: textWidth + padX * 2,
            height: labelSize + padY * 2,
          },
          styles: {
            style: "fill",
            color: color.solid,
            borderRadius: 3,
            borderSize: 0,
          },
          ignoreEvent: true,
        });
        figures.push({
          type: "text",
          attrs: { x: lx + padX, y: ly + padY, text: meta.type },
          styles: { color: "#ffffff", size: labelSize, weight: "bold" },
          ignoreEvent: true,
        });
      }
      return figures;
    },
  });
  overlayRegistered = true;
}

// ---------------------------------------------------------------------------
// Renderer (guide §7.3–7.4: build the point list per pattern, diff & redraw)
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

function buildPatternPoints(p) {
  const pivots = (p.pivots || []).filter(
    (c) => c.date && c.value != null && !Number.isNaN(c.value)
  );
  if (pivots.length < 4) return null;
  const lineEnds = [p.upper, p.lower].flatMap((line) => {
    if (!line?.start?.date || !line?.end?.date) return [];
    return [
      { timestamp: dateToTs(line.start.date), value: line.start.value },
      { timestamp: dateToTs(line.end.date), value: line.end.value },
    ];
  });
  if (lineEnds.length < 4) return null;
  return {
    points: [
      ...pivots.map((c) => ({ timestamp: dateToTs(c.date), value: c.value })),
      ...lineEnds,
    ],
    numPivots: pivots.length,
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
    const built = buildPatternPoints(p);
    if (!built) continue;
    try {
      const id = chart.createOverlay({
        name: "autoChartPattern",
        points: built.points,
        lock: true,
        zLevel: 2,
        needDefaultPointFigure: false,
        needDefaultXAxisFigure: false,
        needDefaultYAxisFigure: false,
        extendData: {
          numPivots: built.numPivots,
          type: p.type,
          color: colorForPattern(p.id || `${p.type}-${p.start}-${p.end}`, theme),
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
