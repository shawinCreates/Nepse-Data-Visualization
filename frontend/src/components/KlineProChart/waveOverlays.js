import { registerIndicator, registerOverlay } from "klinecharts";
import { API_BASE_URL } from "../../api/config";

const NPT_OFFSET_MS = (5 * 60 + 45) * 60 * 1000;

const PALETTES = {
  dark: {
    up: "#3ddc84",
    down: "#ff5c77",
    retr: "#ffb454",
    label: "#c9d1d9",
    title: "#8b949e",
    warn: "#f08d49",
  },
  light: {
    up: "#1a7f4b",
    down: "#d63d5c",
    retr: "#c77400",
    label: "#3a4556",
    title: "#6b7688",
    warn: "#d97706",
  },
};

export function dateToTs(dateStr) {
  const [y, m, d] = String(dateStr)
    .slice(0, 10)
    .split("-")
    .map(Number);
  return Date.UTC(y, m - 1, d) - NPT_OFFSET_MS;
}

// ---------------------------------------------------------------------------
// "EW" indicator — surfaces the wave toggle in the pro widget's indicator
// picker (same stand-in trick as ACP). Renders nothing itself.
// ---------------------------------------------------------------------------

let ewIndicatorRegistered = false;

export function ensureEwIndicatorRegistered() {
  if (ewIndicatorRegistered) return;
  registerIndicator({
    name: "EW",
    shortName: "EW",
    series: "price",
    calcParams: [],
    figures: [{ key: "ew", type: "line" }],
    styles: { lines: [{ color: "transparent" }] },
    calc: (dataList) => dataList.map(() => ({ ew: null })),
  });
  ewIndicatorRegistered = true;
}

// ---------------------------------------------------------------------------
// waveLine custom overlay
// ---------------------------------------------------------------------------

let waveOverlayRegistered = false;

export function ensureWaveOverlayRegistered() {
  if (waveOverlayRegistered) return;
  registerOverlay({
    name: "waveLine",
    totalStep: 0,
    needDefaultPointFigure: false,
    needDefaultXAxisFigure: false,
    needDefaultYAxisFigure: false,
    createPointFigures: ({ overlay, coordinates }) => {
      if (coordinates.length < 2) return [];
      const meta = overlay.extendData || {};
      const palette = PALETTES[meta.theme === "light" ? "light" : "dark"];
      const labels = Array.isArray(meta.labels) ? meta.labels : [];
      const legCount = meta.legCount || coordinates.length - 1;
      const figures = [];

      // Zigzag through the leg boundaries with per-leg coloring.
      for (let i = 0; i < legCount && i + 1 < coordinates.length; i++) {
        const isUp = (meta.upFlags && meta.upFlags[i]) || (i % 2 === 0);
        figures.push({
          type: "line",
          attrs: [{ coordinates: [coordinates[i], coordinates[i + 1]] }],
          styles: {
            style: "solid",
            color: isUp ? palette.up : palette.down,
            size: 1.75,
          },
          ignoreEvent: true,
        });
      }

      // Wave labels at the midpoint of each leg.
      for (let i = 0; i < legCount && i < labels.length; i++) {
        const a = coordinates[i];
        const b = Math.min(i + 1, coordinates.length - 1);
        const c = coordinates[b];
        if (!a || !c) continue;
        figures.push({
          type: "text",
          isCheckEvent: false,
          attrs: {
            x: (a.x + c.x) / 2,
            y: (a.y + c.y) / 2 - 8,
            text: labels[i],
          },
          styles: {
            color: labels[i].startsWith("1")
              ? palette.up
              : labels[i].startsWith("A")
                ? palette.down
                : palette.label,
            size: 12,
            weight: "bold",
          },
        });
        // Retracement notes on wave 2 / 4 / B legs.
        const retr = meta.retrs && meta.retrs[i];
        if (retr != null) {
          figures.push({
            type: "text",
            isCheckEvent: false,
            attrs: {
              x: (a.x + c.x) / 2,
              y: (a.y + c.y) / 2 + 12,
              text: `R ${retr}`,
            },
            styles: { color: palette.retr, size: 10 },
          });
        }
      }

      // Summary tag at the start of the count.
      if (meta.tag) {
        figures.push({
          type: "text",
          isCheckEvent: false,
          attrs: { x: coordinates[0].x, y: coordinates[0].y - 14, text: meta.tag },
          styles: { color: palette.title, size: 11, weight: "bold" },
        });
      }
      if (meta.warn) {
        figures.push({
          type: "text",
          isCheckEvent: false,
          attrs: { x: coordinates[0].x, y: coordinates[0].y - 30, text: meta.warn },
          styles: { color: palette.warn, size: 10 },
        });
      }
      return figures;
    },
  });
  waveOverlayRegistered = true;
}

// ---------------------------------------------------------------------------
// Renderer
// ---------------------------------------------------------------------------

const renderTokens = new Map();
let currentId = null;

function chartKey(chart) {
  try {
    return chart.id();
  } catch {
    return String(chart);
  }
}

export function clearWaveOverlay(chart) {
  if (!chart) return;
  const key = chartKey(chart);
  renderTokens.set(key, (renderTokens.get(key) || 0) + 1);
  if (currentId) {
    try {
      chart.removeOverlay(currentId);
    } catch {
      // already gone (teardown)
    }
    currentId = null;
  }
}

export async function renderWaveOverlay(chart, { symbol, interval, theme }) {
  if (!chart || !symbol) return;
  const key = chartKey(chart);
  clearWaveOverlay(chart);
  const token = (renderTokens.get(key) || 0) + 1;
  renderTokens.set(key, token);

  ensureWaveOverlayRegistered();
  ensureEwIndicatorRegistered();

  let payload = null;
  try {
    const res = await fetch(
      `${API_BASE_URL}/patterns/${encodeURIComponent(symbol)}/wave?interval=${interval}`
    );
    if (!res.ok) return;
    payload = await res.json();
  } catch {
    return;
  }
  if (renderTokens.get(key) !== token) return;

  const wave = payload && payload.wave;
  const legs = (wave && wave.legs) || [];
  if (legs.length < 2) return;

  const points = [];
  const labels = [];
  for (const leg of legs) {
    points.push({ timestamp: dateToTs(leg.start_date), value: leg.start_price });
    labels.push(leg.label);
  }
  // Ensure the closing boundary of the last leg is present.
  const last = legs[legs.length - 1];
  if (
    points.length === 0 ||
    points[points.length - 1].timestamp !== dateToTs(last.end_date)
  ) {
    points.push({ timestamp: dateToTs(last.end_date), value: last.end_price });
  }

  const retrs = legs.map((l) => (l.retr != null ? l.retr.toFixed(3) : null));
  const conf = wave.confidence != null ? Math.round(wave.confidence * 100) : null;
  const tag = [
    wave.structure?.toUpperCase() || "WAVE",
    conf != null ? `${conf}%` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  const warn = wave.flags?.circuit_locked
    ? "circuit-locked leg"
    : wave.flags?.gap
      ? "gap on a leg"
      : null;

  try {
    currentId = chart.createOverlay({
      name: "waveLine",
      points,
      lock: true,
      zLevel: 2,
      needDefaultPointFigure: false,
      needDefaultXAxisFigure: false,
      needDefaultYAxisFigure: false,
      extendData: {
        theme,
        labels,
        retrs,
        legCount: labels.length,
        tag,
        warn,
      },
    });
  } catch {
    // ignore render failures
  }
}

// Register at module load so the pro widget indicator picker lists "EW".
ensureEwIndicatorRegistered();
ensureWaveOverlayRegistered();