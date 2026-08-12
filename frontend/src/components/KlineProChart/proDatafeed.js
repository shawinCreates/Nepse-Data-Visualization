import { API_BASE_URL } from "../../api/config";

const PERIOD_TO_INTERVAL = {
  minute: "1m",
  day: "1D",
  week: "1W",
  month: "1M",
};

function intervalFor(period) {
  if (period.timespan === "minute") {
    const mult = Number(period.multiplier) || 1;
    return `${mult}m`;
  }
  return PERIOD_TO_INTERVAL[period.timespan] ?? "1D";
}

const barCache = new Map();
const BAR_CACHE_LIMIT = 60;

// Asia/Kathmandu is UTC+05:45 — convert a "YYYY-MM-DD" bar date to the epoch
// ms of midnight that day *in Kathmandu* so rendering is identical on every
// browser regardless of its local timezone.
const NPT_OFFSET_MS = (5 * 60 + 45) * 60 * 1000;
const NPT_DATE_FORMATTER = new Intl.DateTimeFormat("en-CA", {
  timeZone: "Asia/Kathmandu",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

function cacheKey(ticker, timespan, isIndex = false, multiplier = 1) {
  return `${isIndex ? "index" : "stock"}|${ticker}|${timespan}|${multiplier}`;
}

function trimCache() {
  while (barCache.size > BAR_CACHE_LIMIT) {
    const oldest = barCache.keys().next().value;
    if (oldest === undefined) break;
    barCache.delete(oldest);
  }
}

function toDate(ms) {
  if (!ms || ms <= 0) return null;
  // The widget computes its request windows in raw epoch ms; interpret them
  // in the chart's own timezone so from/to dates always match the bars.
  return NPT_DATE_FORMATTER.format(new Date(ms));
}

function toKLineData(rows) {
  return rows.map((r) => {
    const t = String(r.time);
    return {
      timestamp: nptToEpochMs(t),
      open: r.open,
      high: r.high,
      low: r.low,
      close: r.close,
      volume: r.volume ?? 0,
      turnover: r.turnover ?? 0,
      vwap: r.vwap ?? undefined,
      transactions: r.transactions ?? undefined,
      previous_close: r.previous_close ?? undefined,
      avg_120_days: r.avg_120_days ?? undefined,
      avg_180_days: r.avg_180_days ?? undefined,
      week52_high: r.week52_high ?? undefined,
      week52_low: r.week52_low ?? undefined,
    };
  });
}

// "YYYY-MM-DD" -> midnight NPT; "YYYY-MM-DD HH:MM" -> that minute in NPT.
// Weekly/monthly bars arrive as "YYYY-MM-DDTHH:MM:SS" — normalize the "T"
// separator before splitting.
function nptToEpochMs(t) {
  const [datePart, timePart = "00:00"] = t.replace("T", " ").split(" ");
  const [y, m, d] = datePart.split("-").map(Number);
  const [hh, mm] = timePart.split(":").map(Number);
  return Date.UTC(y, m - 1, d, hh || 0, mm || 0) - NPT_OFFSET_MS;
}

function mergeBars(existing, incoming) {
  const map = new Map();
  for (const b of existing) map.set(b.timestamp, b);
  for (const b of incoming) map.set(b.timestamp, b);
  return [...map.values()].sort((a, b) => a.timestamp - b.timestamp);
}

export function getCachedBars(ticker, timespan = "day", isIndex = false, multiplier = 1) {
  return barCache.get(cacheKey(ticker, timespan, isIndex, multiplier)) || [];
}

export async function getFullBars(ticker, timespan = "day", multiplier = 1) {
  const key = cacheKey(ticker, timespan, false, multiplier);
  const cached = barCache.get(key);
  if (cached && cached.length > 0) return cached;
  const interval = intervalFor({ timespan, multiplier });
  const res = await fetch(
    `${API_BASE_URL}/stocks/${encodeURIComponent(ticker)}/candles?interval=${interval}`
  );
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  const payload = await res.json();
  const rows = Array.isArray(payload) ? payload : payload.bars || [];
  const bars = toKLineData(rows);
  barCache.set(key, bars);
  trimCache();
  return bars;
}

let stockSymbolsPromise = null;

function getStockSymbolList() {
  if (!stockSymbolsPromise) {
    stockSymbolsPromise = fetch(`${API_BASE_URL}/stocks`)
      .then((res) => {
        if (!res.ok) throw new Error(`API error: ${res.status}`);
        return res.json();
      })
      .catch((err) => {
        stockSymbolsPromise = null;
        throw err;
      });
  }
  return stockSymbolsPromise;
}

export function createDatafeed({ isIndex = false, indexNames = [], onPeriodChange } = {}) {
  const candlesUrl = (ticker, params) =>
    isIndex
      ? `${API_BASE_URL}/market/indices/${encodeURIComponent(ticker)}/candles?${params}`
      : `${API_BASE_URL}/stocks/${ticker}/candles?${params}`;

  // Timestamps already handed to the widget for the current (symbol, period).
  // klinecharts' loadMore (Forward) load blindly prepends without dedup, so
  // overlapping or out-of-range windows must be filtered here or the chart
  // shows the same candles repeatedly.
  let deliveredSymbol = null;
  let deliveredTimespan = null;
  let deliveredMultiplier = null;
  let deliveredSet = null;
  let lastPeriodTimespan = null;

  return {
    async searchSymbols(search = "") {
      if (isIndex) {
        const q = search.trim().toUpperCase();
        const list = q ? indexNames.filter((n) => n.toUpperCase().includes(q)) : indexNames;
        return list.map((name) => ({ ticker: name, shortName: name, name }));
      }
      const symbols = await getStockSymbolList();
      const q = search.trim().toUpperCase();
      const list = q ? symbols.filter((s) => s.includes(q)) : symbols;
      return list.slice(0, 500).map((ticker) => ({
        ticker,
        shortName: ticker,
        name: ticker,
      }));
    },

    async getHistoryKLineData(symbol, period, from, to) {
      if (
        lastPeriodTimespan !== null &&
        period.timespan !== lastPeriodTimespan &&
        typeof onPeriodChange === "function"
      ) {
        onPeriodChange(period.timespan);
      }
      lastPeriodTimespan = period.timespan;

      const multiplier = period.multiplier || 1;
      if (
        deliveredSymbol !== symbol.ticker ||
        deliveredTimespan !== period.timespan ||
        deliveredMultiplier !== multiplier
      ) {
        // New symbol or period: the widget replaces its data (applyNewData),
        // so the delivered set restarts with this request.
        deliveredSymbol = symbol.ticker;
        deliveredTimespan = period.timespan;
        deliveredMultiplier = multiplier;
        deliveredSet = new Set();
      }

      const interval = intervalFor(period);
      const params = new URLSearchParams({ interval });
      const fromDate = toDate(from);
      const toDateStr = toDate(to);
      if (fromDate) params.set("from_date", fromDate);
      if (toDateStr) params.set("to_date", toDateStr);

      const res = await fetch(candlesUrl(symbol.ticker, params));
      if (!res.ok) throw new Error(`API error: ${res.status}`);
      const payload = await res.json();
      // Intraday endpoints return { bars: [...] }; daily returns the array.
      const rows = isIndex ? payload.bars : Array.isArray(payload) ? payload : payload.bars || [];
      const bars = toKLineData(rows);

      // Keep the windowed result in the shared cache (getFullBars / period
      // switches benefit), but return only the requested window — the widget
      // manages its own bar list and appends on loadMore.
      const key = cacheKey(symbol.ticker, period.timespan, isIndex, period.multiplier || 1);
      barCache.set(key, mergeBars(getCachedBars(symbol.ticker, period.timespan, isIndex, period.multiplier || 1), bars));
      trimCache();

      // Drop bars this widget has already received. A subsequent (loadMore)
      // response may overlap the loaded range at its boundary, and an
      // out-of-range window would otherwise come back as a repeat of the
      // whole dataset.
      const fresh = deliveredSet.size
        ? bars.filter((b) => !deliveredSet.has(b.timestamp))
        : bars;
      for (const b of bars) deliveredSet.add(b.timestamp);
      return fresh;
    },

    subscribe() {},
    unsubscribe() {},
  };
}
