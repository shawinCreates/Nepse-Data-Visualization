import { registerIndicator } from "klinecharts";

function atr(dataList, period = 14) {
  const result = new Array(dataList.length).fill(null);
  if (dataList.length < 2) return result;

  const trs = new Array(dataList.length).fill(0);
  for (let i = 1; i < dataList.length; i += 1) {
    const prev = dataList[i - 1];
    const cur = dataList[i];
    trs[i] = Math.max(
      cur.high - cur.low,
      Math.abs(cur.high - prev.close),
      Math.abs(cur.low - prev.close)
    );
  }

  let sum = 0;
  for (let i = 1; i <= period; i += 1) sum += trs[i];
  result[period] = sum / period;

  for (let i = period + 1; i < dataList.length; i += 1) {
    result[i] = (result[i - 1] * (period - 1) + trs[i]) / period;
  }

  return result;
}

registerIndicator({
  name: "VWAP",
  shortName: "VWAP",
  series: "price",
  calcParams: [],
  figures: [{ key: "vwap", type: "line" }],
  styles: {
    lines: [{ color: "#1aa34a" }],
  },
  calc: (dataList) =>
    dataList.map((d) => ({
      // The DB stores the recorded session VWAP per bar; bars without one
      // (e.g. very old history) simply render nothing rather than fabricating
      // a running average that would jump around between real values.
      vwap: d.vwap ?? null,
    })),
});

registerIndicator({
  name: "52W H/L",
  shortName: "52W",
  series: "price",
  calcParams: [],
  figures: [
    { key: "h52", type: "line" },
    { key: "l52", type: "line" },
  ],
  styles: {
    lines: [
      { color: "#2fbf4f" },
      { color: "#e23b3b" },
    ],
  },
  calc: (dataList) =>
    dataList.map((d) => ({
      h52: d.week52_high ?? null,
      l52: d.week52_low ?? null,
    })),
});

registerIndicator({
  name: "DB Averages",
  shortName: "AVG",
  series: "price",
  calcParams: [],
  figures: [
    { key: "a120", type: "line" },
    { key: "a180", type: "line" },
  ],
  styles: {
    lines: [
      { color: "#e6b64f" },
      { color: "#e0863a" },
    ],
  },
  calc: (dataList) =>
    dataList.map((d) => ({
      a120: d.avg_120_days ?? null,
      a180: d.avg_180_days ?? null,
    })),
});

registerIndicator({
  name: "TRX",
  shortName: "TRX",
  calcParams: [],
  figures: [
    {
      key: "trx",
      type: "bar",
      styles: (data) => {
        const prev = data.prev?.kLineData;
        const cur = data.current?.kLineData;
        return {
          color: cur && prev && cur.close >= prev.close ? "#2fbf4f" : "#e23b3b",
        };
      },
    },
  ],
  calc: (dataList) =>
    dataList.map((d) => ({ trx: d.transactions ?? null })),
});

registerIndicator({
  name: "Pivot Points",
  shortName: "PVT",
  series: "price",
  calcParams: [],
  figures: [
    { key: "p", type: "line" },
    { key: "r1", type: "line" },
    { key: "r2", type: "line" },
    { key: "s1", type: "line" },
    { key: "s2", type: "line" },
  ],
  styles: {
    lines: [
      { color: "#7c8a81" },
      { color: "#2fbf4f" },
      { color: "#2fbf4f" },
      { color: "#e23b3b" },
      { color: "#e23b3b" },
    ],
  },
  calc: (dataList) => {
    let prev = null;
    return dataList.map((d) => {
      if (!prev) {
        prev = d;
        return { p: null, r1: null, r2: null, s1: null, s2: null };
      }
      const p = (prev.high + prev.low + prev.close) / 3;
      const r1 = 2 * p - prev.low;
      const r2 = p + (prev.high - prev.low);
      const s1 = 2 * p - prev.high;
      const s2 = p - (prev.high - prev.low);
      prev = d;
      return { p, r1, r2, s1, s2 };
    });
  },
});

registerIndicator({
  name: "SuperTrend",
  shortName: "ST",
  series: "price",
  calcParams: [10, 3],
  figures: [{ key: "line", type: "line" }],
  styles: {
    lines: [{ color: "#2fbf4f" }],
  },
  calc: (dataList, { calcParams }) => {
    const period = calcParams[0] || 10;
    const multiplier = calcParams[1] || 3;
    const atrs = atr(dataList, period);
    const result = new Array(dataList.length).fill(null);

    if (dataList.length < period + 1) return result;

    let upper = 0;
    let lower = 0;
    let trend = 1;

    for (let i = period; i < dataList.length; i += 1) {
      const d = dataList[i];
      const atrVal = atrs[i];
      if (atrVal == null) continue;

      const mid = (d.high + d.low) / 2;
      const u = mid + multiplier * atrVal;
      const l = mid - multiplier * atrVal;

      upper = u < upper || dataList[i - 1].close > upper ? u : upper;
      lower = l > lower || dataList[i - 1].close < lower ? l : lower;

      if (trend === 1 && d.close <= lower) {
        trend = -1;
        upper = u;
      } else if (trend === -1 && d.close >= upper) {
        trend = 1;
        lower = l;
      }

      result[i] = {
        line: trend === 1 ? lower : upper,
        trend,
      };
    }

    return result;
  },
});

registerIndicator({
  name: "ATR",
  shortName: "ATR",
  calcParams: [14],
  figures: [{ key: "atr", type: "line" }],
  styles: {
    lines: [{ color: "#e6b64f" }],
  },
  calc: (dataList, { calcParams }) => {
    const period = calcParams[0] || 14;
    const values = atr(dataList, period);
    return values.map((v) => ({ atr: v }));
  },
});
