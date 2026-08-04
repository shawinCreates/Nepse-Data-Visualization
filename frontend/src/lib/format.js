export function fmtNumber(value, digits = 2) {
  return value == null
    ? "–"
    : Number(value).toLocaleString("en-US", {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      });
}

export function fmtInt(value) {
  return value == null
    ? "–"
    : Number(value).toLocaleString("en-US", { maximumFractionDigits: 0 });
}

export function fmtMoney(value) {
  if (value == null) return "–";
  const n = Number(value);
  const a = Math.abs(n);
  if (a >= 1e9) return `Rs. ${(n / 1e9).toFixed(2)} B`;
  if (a >= 1e6) return `Rs. ${Math.round(n / 1e6)} M`;
  if (a >= 1e3) return `Rs. ${Math.round(n / 1e3)} K`;
  return `Rs. ${Math.round(n)}`;
}

export function fmtCompact(value) {
  if (value == null) return "–";
  const n = Number(value);
  if (Math.abs(n) >= 1e9) return `${(n / 1e9).toFixed(2)} B`;
  if (Math.abs(n) >= 1e7) return `${(n / 1e7).toFixed(2)} Cr`;
  if (Math.abs(n) >= 1e5) return `${(n / 1e5).toFixed(2)} L`;
  if (Math.abs(n) >= 1e3) return `${(n / 1e3).toFixed(1)} K`;
  return String(Math.round(n));
}

export function fmtVolume(value) {
  if (value == null) return "–";
  const n = Number(value);
  const a = Math.abs(n);
  if (a >= 1e9) return `${(n / 1e9).toFixed(2)} B`;
  if (a >= 1e6) return `${(n / 1e6).toFixed(2)} M`;
  if (a >= 1e3) return `${(n / 1e3).toFixed(1)} K`;
  return fmtInt(n);
}

export function fmtPct(value) {
  return value == null ? "–" : `${value >= 0 ? "+" : ""}${value.toFixed(2)}%`;
}

export function fmtPts(value) {
  return value == null ? "–" : `${value >= 0 ? "+" : ""}${value.toFixed(2)}`;
}

export function pctTone(value) {
  if (value == null) return "";
  if (value > 0) return "up";
  if (value < 0) return "down";
  return "flat";
}
