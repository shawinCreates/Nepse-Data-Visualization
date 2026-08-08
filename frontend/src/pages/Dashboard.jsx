import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion, useReducedMotion } from "framer-motion";
import {
  Bank,
  Building,
  Buildings,
  CalendarBlank,
  CaretDown,
  CaretUp,
  ChartLine,
  ChartPieSlice,
  Coins,
  Equals,
  Globe,
  HardDrive,
  Info,
  Money,
  ShieldCheck,
  Sparkle,
  Storefront,
  TrendDown,
  TrendUp,
  Umbrella,
  Waveform,
} from "@phosphor-icons/react";

import { API_BASE_URL } from "../api/config";
import AiPanel from "../components/AiPanel";
import {
  fmtCompact,
  fmtInt,
  fmtMoney,
  fmtNumber,
  fmtPct,
  fmtPts,
  fmtVolume,
} from "../lib/format";

const EASE = [0.23, 1, 0.32, 1];

const META_INDICES = new Set([
  "NEPSE Index",
  "Float Index",
  "Sensitive Index",
  "Sensitive Float Index",
]);

const MONTHS = [
  "JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE",
  "JULY", "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER",
];

const MONTHS_TITLE = MONTHS.map((m) => m[0] + m.slice(1).toLowerCase());

const SECTOR_META = {
  "Banking SubIndex": { short: "Banking", icon: Bank },
  "Development Bank Index": { short: "Development", icon: Buildings },
  "Finance Index": { short: "Finance", icon: ChartLine },
  "Hotels And Tourism": { short: "Hotels", icon: Building },
  "HydroPower Index": { short: "Hydro", icon: Waveform },
  "Investment": { short: "Investment", icon: Coins },
  "Life Insurance": { short: "Life Insurance", icon: ShieldCheck },
  "Manufacturing And Processing": { short: "Manufacturing", icon: HardDrive },
  "Microfinance Index": { short: "Microfinance", icon: Storefront },
  "Mutual Fund": { short: "Mutual Funds", icon: Equals },
  "Non Life Insurance": { short: "Non-Life", icon: Umbrella },
  "Others Index": { short: "Others", icon: ChartPieSlice },
  "Trading Index": { short: "Trading", icon: Money },
};

const NPT_CLOCK_FMT = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kathmandu",
  hour12: false,
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
});

const NPT_DAY_FMT = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kathmandu",
  weekday: "short",
  day: "numeric",
  month: "short",
});

/* ------------------------------------------------------------------ */
/* Date helpers                                                        */
/* ------------------------------------------------------------------ */

function fmtDateTitle(iso) {
  if (!iso) return "";
  const [y, m, d] = String(iso).split("-");
  return `${Number(d)} ${MONTHS_TITLE[Number(m) - 1] ?? ""} ${y}`.trim();
}

/* ------------------------------------------------------------------ */
/* Motion primitives                                                   */
/* ------------------------------------------------------------------ */

function useRevealVariants(distance = 12) {
  const reduce = useReducedMotion();
  return useMemo(() => {
    if (reduce) {
      return {
        hidden: { opacity: 0 },
        show: { opacity: 1, transition: { duration: 0.01 } },
        exit: { opacity: 0, transition: { duration: 0.01 } },
      };
    }
    return {
      hidden: { opacity: 0, y: distance },
      show: { opacity: 1, y: 0, transition: { duration: 0.4, ease: EASE } },
      exit: { opacity: 0, y: -distance, transition: { duration: 0.16, ease: EASE } },
    };
  }, [reduce, distance]);
}

function useCountUp(target, duration = 700) {
  const reduce = useReducedMotion();
  const [value, setValue] = useState(target ?? 0);
  const prevRef = useRef(target ?? 0);

  useEffect(() => {
    if (target == null) return;
    const from = prevRef.current;
    prevRef.current = target;
    if (reduce || from === target) {
      setValue(target);
      return;
    }
    let raf;
    const start = performance.now();
    const tick = (now) => {
      const p = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      setValue(from + (target - from) * eased);
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, duration, reduce]);

  return value;
}

function useDeltaFlash(dep) {
  const [dir, setDir] = useState(null);
  const prevRef = useRef(dep);

  useEffect(() => {
    const prev = prevRef.current;
    prevRef.current = dep;
    if (dep == null || prev == null || prev === dep) return;
    setDir(dep > prev ? "up" : "down");
    const t = setTimeout(() => setDir(null), 700);
    return () => clearTimeout(t);
  }, [dep]);

  return dir;
}

function Reveal({ children, ...rest }) {
  return <motion.div {...rest}>{children}</motion.div>;
}

/* ------------------------------------------------------------------ */
/* Session clock (display-only, no live-session claims)                */
/* ------------------------------------------------------------------ */

function useNptClock() {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(id);
  }, []);

  return useMemo(
    () => ({
      time: NPT_CLOCK_FMT.format(now),
      date: NPT_DAY_FMT.format(now),
    }),
    [now]
  );
}

/* ------------------------------------------------------------------ */
/* Sparkline                                                           */
/* ------------------------------------------------------------------ */

function Sparkline({ bars, gradientId }) {
  const geometry = useMemo(() => {
    const closes = bars.map((b) => b.close).filter((v) => v != null);
    if (closes.length < 2) return null;
    const w = 320;
    const h = 76;
    const pad = 8;
    const min = Math.min(...closes);
    const max = Math.max(...closes);
    const span = max - min || 1;
    const pts = closes.map((c, i) => [
      pad + (i * (w - pad * 2)) / (closes.length - 1),
      h - pad - ((c - min) / span) * (h - pad * 2),
    ]);
    let d = `M ${pts[0][0]} ${pts[0][1]}`;
    for (let i = 0; i < pts.length - 1; i += 1) {
      const p0 = pts[Math.max(0, i - 1)];
      const p1 = pts[i];
      const p2 = pts[i + 1];
      const p3 = pts[Math.min(pts.length - 1, i + 2)];
      d += ` C ${p1[0] + (p2[0] - p0[0]) / 6} ${p1[1] + (p2[1] - p0[1]) / 6}, ${p2[0] - (p3[0] - p1[0]) / 6} ${p2[1] - (p3[1] - p1[1]) / 6}, ${p2[0]} ${p2[1]}`;
    }
    return { line: d, area: `${d} L ${pts[pts.length - 1][0]} ${h} L ${pts[0][0]} ${h} Z` };
  }, [bars]);

  if (!geometry) return null;

  return (
    <svg
      className="sparkline"
      viewBox="0 0 320 76"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="var(--accent-strong)" stopOpacity="0.32" />
          <stop offset="100%" stopColor="var(--accent-strong)" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={geometry.area} fill={`url(#${gradientId})`} />
      <path
        d={geometry.line}
        fill="none"
        stroke="var(--accent-strong)"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}

/* ------------------------------------------------------------------ */
/* Session strip + ticker                                              */
/* ------------------------------------------------------------------ */

function Ticker({ items }) {
  if (!items || items.length === 0) return null;
  const run = items.concat(items);
  return (
    <div className="ticker" aria-hidden="true">
      <div className="ticker__track">
        {run.map((item, i) => (
          <span className="ticker__item" key={`${item.symbol}-${i}`}>
            <span className="ticker__symbol">{item.symbol}</span>
            <span className={`ticker__pct ticker__pct--${item.tone}`}>
              {item.pct >= 0 ? "+" : ""}{item.pct.toFixed(2)}%
            </span>
            <span className="ticker__sep">·</span>
          </span>
        ))}
      </div>
    </div>
  );
}

function SessionStrip({ date, gainers, losers }) {
  const clock = useNptClock();

  const items = useMemo(() => {
    const build = (rows) =>
      (rows || [])
        .filter((r) => r.change_percent != null)
        .slice(0, 7)
        .map((r) => ({
          symbol: r.symbol,
          pct: Number(r.change_percent),
          tone: r.change_percent > 0 ? "up" : r.change_percent < 0 ? "down" : "flat",
        }));
    return [...build(gainers), ...build(losers)];
  }, [gainers, losers]);

  return (
    <div className="session-strip">
      <div className="session-strip__meta">
        <span className="session-clock">
          <span className="session-clock__time">{clock.time}</span>
          <span className="session-clock__zone">NPT</span>
        </span>
        <span className="session-date">
          <span className="session-status session-status--closed">
            <span className="session-status__dot" />
            RECORDED SESSION
          </span>
          <span className="session-date__sep">·</span>
          data as of {fmtDateTitle(date) || "—"}
        </span>
      </div>
      <Ticker items={items} />
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Hero                                                                */
/* ------------------------------------------------------------------ */

function Hero({ derived, onDigest }) {
  const navigate = useNavigate();
  const { last, prevClose, change, pct, series } = derived;
  const up = (pct ?? 0) >= 0;
  const tone = pct == null ? "flat" : up ? "up" : "down";
  const counted = useCountUp(last?.close);
  const flash = useDeltaFlash(last?.close);

  return (
    <section className="hero" aria-label="NEPSE index summary">
      <div className="hero__main">
        <span className="hero__label">
          NEPSE INDEX
          <span className="hero__date-chip">
            <CalendarBlank size={12} weight="fill" aria-hidden="true" />
            {fmtDateTitle(derived.date)}
          </span>
        </span>
        <div className="hero__row">
          <span className={`hero__value${flash ? ` hero__value--flash-${flash}` : ""}`}>
            {last?.close != null ? fmtNumber(counted) : "–"}
          </span>
          <span className={`hero__change hero__change--${tone}`}>
            {up ? <CaretUp size={15} weight="bold" aria-hidden="true" /> : <CaretDown size={15} weight="bold" aria-hidden="true" />}
            {fmtPts(change)} ({fmtPct(pct)})
          </span>
          <span className={`hero__bias hero__bias--${tone}`}>
            {up ? <TrendUp size={13} weight="bold" aria-hidden="true" /> : <TrendDown size={13} weight="bold" aria-hidden="true" />}
            {pct == null ? "—" : up ? "BULLISH" : "BEARISH"}
          </span>
        </div>
        <div className="hero__hl">
          <span className="hero__hl-cell">
            <span className="hero__hl-label">HIGH</span>
            <span className="hero__hl-value">{fmtNumber(last?.high)}</span>
          </span>
          <span className="hero__hl-divider" aria-hidden="true" />
          <span className="hero__hl-cell">
            <span className="hero__hl-label">LOW</span>
            <span className="hero__hl-value">{fmtNumber(last?.low)}</span>
          </span>
          <span className="hero__hl-divider" aria-hidden="true" />
          <span className="hero__hl-cell">
            <span className="hero__hl-label">PREV CLOSE</span>
            <span className="hero__hl-value">{fmtNumber(prevClose)}</span>
          </span>
        </div>
      </div>
      <div className="hero__spark">
        <Sparkline bars={series} gradientId="dash-spark" />
      </div>
      <div className="hero__actions">
        <button
          type="button"
          className="hero__digest"
          onClick={onDigest}
          title="AI market digest"
        >
          <Sparkle size={13} weight="fill" aria-hidden="true" />
          AI digest
        </button>
        <button
          type="button"
          className="hero__chart"
          onClick={() => navigate(`/chart?symbol=${encodeURIComponent("NEPSE Index")}`)}
          aria-label="Open NEPSE Index chart"
        >
          Open chart
        </button>
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Readout rail                                                        */
/* ------------------------------------------------------------------ */

function ReadoutCell({ label, value, tone, format, hint }) {
  const counted = useCountUp(value);
  const flash = useDeltaFlash(value);
  const shown = useMemo(() => {
    if (value == null) return "–";
    return (format ?? fmtInt)(counted);
  }, [value, counted, format]);
  return (
    <div className="readout__cell">
      <span className="readout__label">
        {label}
        {hint && (
          <span className="readout__hint" title={hint} aria-label={hint}>
            <Info size={11} weight="fill" aria-hidden="true" />
          </span>
        )}
      </span>
      <span
        className={`readout__value${tone ? ` readout__value--${tone}` : ""}${flash ? ` readout__value--flash-${flash}` : ""}`}
      >
        {shown}
      </span>
    </div>
  );
}

const RECORDED_HINT = "From the recorded NEPSE session summary — not live data.";

function ReadoutRail({ derived }) {
  return (
    <div className="readout" aria-label="Session readout">
      <ReadoutCell label="TURNOVER" value={derived.turnover} format={fmtMoney} hint={RECORDED_HINT} />
      <ReadoutCell label="SHARES TRADED" value={derived.shares} format={fmtVolume} hint={RECORDED_HINT} />
      <ReadoutCell label="TRANSACTIONS" value={derived.transactions} hint={RECORDED_HINT} />
      <ReadoutCell label="SCRIPS" value={derived.scrips} hint={RECORDED_HINT} />
      <ReadoutCell
        label="ADVANCERS"
        value={derived.breadth.advancers}
        tone="up"
        hint="Symbols whose recorded close was above their previous close."
      />
      <ReadoutCell
        label="UNCHANGED"
        value={derived.breadth.unchanged}
        hint="Symbols whose recorded close matched their previous close."
      />
      <ReadoutCell
        label="DECLINERS"
        value={derived.breadth.decliners}
        tone="down"
        hint="Symbols whose recorded close was below their previous close."
      />
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Panels                                                              */
/* ------------------------------------------------------------------ */

function SectionHead({ title, note }) {
  return (
    <div className="panel__head">
      <h3 className="panel__title">{title}</h3>
      {note && <span className="panel__note">{note}</span>}
    </div>
  );
}

function SectorPanel({ sectors }) {
  const navigate = useNavigate();
  return (
    <section className="panel">
      <SectionHead title="Sector Performance" note={`${sectors.length} sectors · recorded close`} />
      {sectors.length === 0 ? (
        <p className="panel__empty">No sector data yet</p>
      ) : (
        <div className="sector-scroll">
          <div className="sector-table" role="table" aria-label="Sector performance">
            <div className="sector-table__head" role="row">
              <span role="columnheader">Sector</span>
              <span role="columnheader">Open</span>
              <span role="columnheader">High</span>
              <span role="columnheader">Low</span>
              <span role="columnheader">Close</span>
              <span role="columnheader">Chg%</span>
            </div>
            {sectors.map((s, i) => {
              const positive = s.pct >= 0;
              const top = i < 7;
              return (
                <button
                  type="button"
                  role="row"
                  className={`sector-row${top ? " sector-row--top" : ""}`}
                  key={s.name}
                  title={`${SECTOR_META[s.name]?.short ?? s.name}: ${fmtPct(s.pct)} — open chart`}
                  onClick={() => navigate(`/chart?symbol=${encodeURIComponent(s.name)}`)}
                >
                  <span className="sector-row__name">
                    {SECTOR_META[s.name]?.short ?? s.name}
                  </span>
                  <span className="sector-row__num">{fmtNumber(s.open)}</span>
                  <span className="sector-row__num">{fmtNumber(s.high)}</span>
                  <span className="sector-row__num">{fmtNumber(s.low)}</span>
                  <span className="sector-row__num sector-row__num--close">{fmtNumber(s.close)}</span>
                  <span className={`sector-row__pct sector-row__pct--${positive ? "up" : "down"}`}>
                    {fmtPct(s.pct)}
                  </span>
                </button>
              );
            })}
          </div>
          {sectors.length > 7 && (
            <span className="sector-scroll__fade" aria-hidden="true" />
          )}
        </div>
      )}
    </section>
  );
}

const TABLE_COLS = {
  ohlcv: [
    { key: "open", label: "OPEN", format: fmtNumber },
    { key: "high", label: "HIGH", format: fmtNumber, hl: true },
    { key: "low", label: "LOW", format: fmtNumber, hl: true },
    { key: "close", label: "CLOSE", format: fmtNumber },
    { key: "volume", label: "VOLUME", format: fmtCompact },
  ],
  traded: [
    { key: "close", label: "CLOSE", format: fmtNumber },
    { key: "volume", label: "VOLUME", format: fmtCompact },
    { key: "turnover", label: "TURNOVER", format: fmtCompact },
  ],
  transactions: [
    { key: "close", label: "CLOSE", format: fmtNumber },
    { key: "volume", label: "VOLUME", format: fmtCompact },
    { key: "transactions", label: "TRANSACTIONS", format: fmtInt },
  ],
};

function TopTable({ title, rows, note, cols = "ohlcv" }) {
  const navigate = useNavigate();
  const columns = TABLE_COLS[cols] || TABLE_COLS.ohlcv;
  return (
    <section className={`panel top-table top-table--cols-${columns.length}`}>
      <SectionHead title={title} note={note} />
      {!rows || rows.length === 0 ? (
        <p className="panel__empty">No data</p>
      ) : (
        <>
          <div className="top-list__head" aria-hidden="true">
            <span />
            <span className="top-list__head-label top-list__head-label--left">SYMBOL</span>
            {columns.map((c) => (
              <span key={c.key} className="top-list__head-label">
                {c.label}
              </span>
            ))}
            <span className="top-list__head-label">CHANGE</span>
          </div>
          <ol className="top-list">
            {rows.map((row, i) => {
              const chgTone =
                row.change_percent == null ? "flat" : row.change_percent >= 0 ? "up" : "down";
              return (
                <motion.li
                  className="top-row"
                  key={row.symbol}
                  layout
                  transition={{ type: "spring", bounce: 0.15, duration: 0.45 }}
                  title={`${row.company_name || row.symbol} — open chart`}
                  onClick={() => navigate(`/chart?symbol=${encodeURIComponent(row.symbol)}`)}
                >
                  <span className="top-row__badge">{i + 1}</span>
                  <div className="top-row__id">
                    <span className="top-row__symbol">{row.symbol}</span>
                    <span className="top-row__company">{row.company_name || ""}</span>
                  </div>
                  {columns.map((c) => (
                    <span
                      key={c.key}
                      className={`top-row__num${c.hl ? " top-row__num--hl" : ""}`}
                    >
                      {c.format(row[c.key])}
                    </span>
                  ))}
                  <span className={`top-row__chg top-row__chg--${chgTone}`}>
                    {row.change_percent != null ? (
                      <>
                        {chgTone === "up" ? (
                          <CaretUp size={10} weight="bold" aria-hidden="true" />
                        ) : (
                          <CaretDown size={10} weight="bold" aria-hidden="true" />
                        )}
                        {fmtPct(row.change_percent)}
                      </>
                    ) : (
                      "–"
                    )}
                  </span>
                </motion.li>
              );
            })}
          </ol>
        </>
      )}
    </section>
  );
}

function FlowPanel({ buyers, sellers }) {
  const maxAbs = Math.max(
    1,
    ...(buyers || []).map((b) => Math.abs(b.difference)),
    ...(sellers || []).map((s) => Math.abs(s.difference))
  );
  const rows = (list, tone) =>
    list.map((b) => (
      <div className="flow-row" key={`${tone}-${b.broker_code}`}>
        <span className="flow-row__rank">{b.broker_code}</span>
        <div className="flow-row__main">
          <span className="flow-row__broker">
            <span className="flow-row__name">{b.broker_name}</span>
          </span>
          <span className="flow-row__track" aria-hidden="true">
            <span
              className={`flow-row__fill flow-row__fill--${tone}`}
              style={{ transform: `scaleX(${Math.abs(b.difference) / maxAbs})` }}
            />
          </span>
        </div>
        <span className={`flow-row__amount flow-row__amount--${tone}`}>
          {fmtMoney(Math.abs(b.difference))}
        </span>
      </div>
    ));

  return (
    <section className="panel">
      <SectionHead title="Smart Money Flow" note="broker net position" />
      <div className="flow-grid">
        <div>
          <div className="flow-table__head flow-table__head--buy">TOP NET BUYERS</div>
          {rows(buyers, "buy")}
        </div>
        <div>
          <div className="flow-table__head flow-table__head--sell">TOP NET SELLERS</div>
          {rows(sellers, "sell")}
        </div>
      </div>
    </section>
  );
}

function DashFooter() {
  return (
    <footer className="dash-footer">
      <div className="dash-footer__zone">
        <Globe size={14} aria-hidden="true" />
        <span>www.smartchart.com.np</span>
      </div>
      <div className="dash-footer__zone">Recorded session data · Source: NEPSE</div>
      <div className="dash-footer__zone">
        <span className="dash-footer__pill">SMART CHART</span>
      </div>
    </footer>
  );
}

function StructureWidgets() {
  const navigate = useNavigate();
  const reveal = useRevealVariants();
  const [breadth, setBreadth] = useState(null);
  const [circuit, setCircuit] = useState(null);
  const [leaders, setLeaders] = useState(null);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const [b, c, l] = await Promise.all([
          fetch(`${API_BASE_URL}/structure/breadth`).then((r) => (r.ok ? r.json() : null)),
          fetch(`${API_BASE_URL}/structure/circuit`).then((r) => (r.ok ? r.json() : null)),
          fetch(`${API_BASE_URL}/structure/score?view=top&limit=5`).then((r) => (r.ok ? r.json() : null)),
        ]);
        if (!cancelled) {
          setBreadth(b);
          setCircuit(c);
          setLeaders(l);
        }
      } catch {
        if (!cancelled) {
          setBreadth(null);
          setCircuit(null);
          setLeaders(null);
        }
      }
    };
    load();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <>
      <Reveal className="col-5" variants={reveal}>
        <section className="panel str-panel">
          <h3 className="panel__title">Market breadth</h3>
          {breadth ? (
            <div className="str-breadth">
              <div className="str-breadth__row">
                <span className="str-breadth__num mkt-text--up">{breadth.advancers}</span>
                <span className="str-breadth__label">advancers</span>
                <span className="str-breadth__num mkt-text--down">{breadth.decliners}</span>
                <span className="str-breadth__label">decliners</span>
                <span className="str-breadth__num">{breadth.unchanged}</span>
                <span className="str-breadth__label">flat</span>
              </div>
              <div className="str-breadth__bar" aria-hidden="true">
                <span
                  className="str-breadth__fill str-breadth__fill--up"
                  style={{ width: `${breadth.advancers / (breadth.advancers + Math.max(breadth.decliners, 1)) * 100}%` }}
                />
              </div>
              <p className="str-breadth__note">
                net advance {breadth.net_advance >= 0 ? "+" : ""}{breadth.net_advance}
                {" · "}
                {breadth.near_52w_high} symbols within 5% of 52-week high
              </p>
            </div>
          ) : (
            <p className="str-empty">breadth unavailable</p>
          )}
        </section>
      </Reveal>

      <Reveal className="col-4" variants={reveal}>
        <section className="panel str-panel">
          <h3 className="panel__title">Top SmartChart scores</h3>
          {leaders && leaders.rows.length > 0 ? (
            <ul className="str-list">
              {leaders.rows.map((r) => (
                <li
                  key={r.symbol}
                  className="str-row"
                  onClick={() => navigate(`/chart?symbol=${encodeURIComponent(r.symbol)}&kind=stock`)}
                >
                  <span className="str-row__sym">{r.symbol}</span>
                  <span className="str-row__val">{r.score?.toFixed(0)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="str-empty">no scores yet</p>
          )}
        </section>
      </Reveal>

      <Reveal className="col-12" variants={reveal}>
        <section className="panel str-panel">
          <h3 className="panel__title">Circuit watch</h3>
          {circuit && circuit.symbols.length > 0 ? (
            <div className="str-chip-row">
              {circuit.symbols.slice(0, 12).map((c) => (
                <button
                  key={c.symbol}
                  type="button"
                  className="str-chip"
                  onClick={() => navigate(`/chart?symbol=${encodeURIComponent(c.symbol)}&kind=stock`)}
                >
                  <span className="str-chip__sym">{c.symbol}</span>
                  <span className="str-chip__chg">{c.change_pct != null ? `${c.change_pct.toFixed(1)}%` : "–"}</span>
                </button>
              ))}
            </div>
          ) : (
            <p className="str-empty">no circuit-locked sessions today</p>
          )}
        </section>
      </Reveal>
    </>
  );
}

/* ------------------------------------------------------------------ */
/* Dashboard                                                           */
/* ------------------------------------------------------------------ */

function Dashboard() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [aiOpen, setAiOpen] = useState(false);
  const reveal = useRevealVariants();

  useEffect(() => {
    let cancelled = false;
    let timer;
    const load = async () => {
      const [overviewRes, indicesRes, gainersRes, losersRes, turnoversRes, transactionsRes, brokersRes] =
        await Promise.allSettled([
          fetch(`${API_BASE_URL}/market/overview`),
          fetch(`${API_BASE_URL}/market/indices`),
          fetch(`${API_BASE_URL}/market/top/gainers`),
          fetch(`${API_BASE_URL}/market/top/losers`),
          fetch(`${API_BASE_URL}/market/top/turnovers`),
          fetch(`${API_BASE_URL}/market/top/transactions`),
          fetch(`${API_BASE_URL}/market/brokers`),
        ]);

      const ok = (r) => r.status === "fulfilled" && r.value.ok;
      const json = async (r) => (ok(r) ? r.value.json() : null);
      const [overview, indices, gainers, losers, turnovers, transactions, brokers] = await Promise.all([
        json(overviewRes),
        json(indicesRes),
        json(gainersRes),
        json(losersRes),
        json(turnoversRes),
        json(transactionsRes),
        json(brokersRes),
      ]);

      if (cancelled) return;
      if (!overview || !indices) {
        setError("Market data is currently unavailable. Try again shortly.");
        return;
      }
      setData({ overview, indices, gainers, losers, turnovers, transactions, brokers });
      setError(null);
    };
    load();
    timer = setInterval(load, 60_000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  const derived = useMemo(() => {
    if (!data) return null;
    const { overview, indices, gainers, losers, turnovers, transactions, brokers } = data;

    const series = indices.indices?.["NEPSE Index"] || [];
    const last = series[series.length - 1] || null;
    const prev = series.length > 1 ? series[series.length - 2] : null;
    const change = last && prev ? last.close - prev.close : null;
    const pct = last && prev ? (change / prev.close) * 100 : null;

    const sectors = Object.entries(indices.indices || {})
      .filter(([name]) => !META_INDICES.has(name))
      .map(([name, bars]) => {
        const b = bars[bars.length - 1];
        return {
          name,
          pct: b?.percent_change ?? null,
          open: b?.open ?? null,
          high: b?.high ?? null,
          low: b?.low ?? null,
          close: b?.close ?? null,
        };
      })
      .filter((s) => s.pct != null)
      .sort((a, b) => Math.abs(b.pct) - Math.abs(a.pct));

    const topGainers = (gainers?.rows || []).slice(0, 10);
    const topLosers = (losers?.rows || []).slice(0, 10);
    const turnoverRows = (turnovers?.rows || []).slice(0, 10);
    const transactionsRows = (transactions?.rows || []).slice(0, 10);

    const brokerRows = brokers?.rows || [];
    const buyers = [...brokerRows].sort((a, b) => b.difference - a.difference).slice(0, 5);
    const sellers = [...brokerRows].sort((a, b) => a.difference - b.difference).slice(0, 5);

    return {
      date: overview.date,
      last,
      prevClose: prev?.close ?? null,
      change,
      pct,
      breadth: overview.breadth,
      turnover: overview.turnover,
      shares: overview.traded_shares,
      transactions: overview.transactions,
      scrips: overview.scrips_traded,
      sectors,
      topGainers,
      topLosers,
      turnoverRows,
      transactionsRows,
      buyers,
      sellers,
      series,
    };
  }, [data]);

  if (error && !derived) {
    return (
      <div className="dashboard-page">
        <div className="dash-inner">
          <div className="dash-banner" role="alert">{error}</div>
        </div>
      </div>
    );
  }

  if (!derived) {
    return (
      <div className="dashboard-page">
        <div className="dash-inner">
          <div className="dash-skeleton" aria-hidden="true">
            <div className="skeleton dash-skeleton__strip" />
            <div className="skeleton dash-skeleton__hero" />
            <div className="skeleton dash-skeleton__row" />
            <div className="skeleton dash-skeleton__row" />
            <div className="dash-skeleton__cols">
              <div className="skeleton dash-skeleton__col" />
              <div className="skeleton dash-skeleton__col" />
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="dashboard-page">
      <div className="dash-inner">
        <SessionStrip date={derived.date} gainers={derived.topGainers} losers={derived.topLosers} />

        <motion.div
          className="dash-cols"
          initial="hidden"
          animate="show"
          variants={{ hidden: {}, show: { transition: { staggerChildren: 0.045 } } }}
        >
          <Reveal className="col-12" variants={reveal}>
            <Hero derived={derived} onDigest={() => setAiOpen(true)} />
          </Reveal>
          <Reveal className="col-12" variants={reveal}>
            <ReadoutRail derived={derived} />
          </Reveal>
          <Reveal className="col-7" variants={reveal}>
            <SectorPanel sectors={derived.sectors} />
          </Reveal>
          <Reveal className="col-5" variants={reveal}>
            <FlowPanel buyers={derived.buyers} sellers={derived.sellers} />
          </Reveal>
          <Reveal className="col-6" variants={reveal}>
            <TopTable
              title="Top Gainers"
              rows={derived.topGainers}
              note="top 10 · close vs previous close"
            />
          </Reveal>
          <Reveal className="col-6" variants={reveal}>
            <TopTable
              title="Top Losers"
              rows={derived.topLosers}
              note="top 10 · close vs previous close"
            />
          </Reveal>
          <Reveal className="col-6" variants={reveal}>
            <TopTable
              title="Top Traded"
              cols="traded"
              rows={derived.turnoverRows}
              note="top 10 · value & shares traded"
            />
          </Reveal>
          <Reveal className="col-6" variants={reveal}>
            <TopTable
              title="Most Transactions"
              cols="transactions"
              rows={derived.transactionsRows}
              note="top 10 · trades executed"
            />
          </Reveal>
        </motion.div>

        <StructureWidgets />

        <DashFooter />
      </div>

      {aiOpen && (
        <div className="ord-backdrop" onClick={() => setAiOpen(false)}>
          <div className="ai-panel-wrap" onClick={(e) => e.stopPropagation()}>
            <AiPanel mode="digest" onClose={() => setAiOpen(false)} />
          </div>
        </div>
      )}
    </div>
  );
}

export default Dashboard;
