import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import {
  CalendarBlank,
  CaretDown,
  CaretUp,
  Globe,
  Info,
  TrendDown,
  TrendUp,
} from "@phosphor-icons/react";

import { API_BASE_URL } from "../api/config";
import {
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
  "Banking SubIndex": { short: "Banking" },
  "Development Bank Index": { short: "Development" },
  "Finance Index": { short: "Finance" },
  "Hotels And Tourism": { short: "Hotels" },
  "HydroPower Index": { short: "Hydro" },
  "Investment": { short: "Investment" },
  "Life Insurance": { short: "Life Insurance" },
  "Manufacturing And Processing": { short: "Manufacturing" },
  "Microfinance Index": { short: "Microfinance" },
  "Mutual Fund": { short: "Mutual Funds" },
  "Non Life Insurance": { short: "Non-Life" },
  "Others Index": { short: "Others" },
  "Trading Index": { short: "Trading" },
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

function Hero({ derived }) {
  const navigate = useNavigate();
  const { last, prevClose, change, pct } = derived;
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
      <div className="hero__actions">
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
            return (
              <button
                type="button"
                role="row"
                className={`sector-row${i < 3 ? " sector-row--top" : ""}`}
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
      )}
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Lens card — one card, tabbed: smart flow / movers / volume          */
/* ------------------------------------------------------------------ */

const LENS_TABS = {
  flow: [
    { id: "buyers", label: "Top Net Buyers" },
    { id: "sellers", label: "Top Net Sellers" },
  ],
  movers: [
    { id: "gainers", label: "Top Gainers" },
    { id: "losers", label: "Top Losers" },
  ],
  volume: [
    { id: "turnover", label: "Top Turnover" },
    { id: "transactions", label: "Top Transactions" },
  ],
};

function LensRow({ symbol, company, value, tone, onClick }) {
  return (
    <button
      type="button"
      className="lens-row"
      onClick={onClick}
      title={`${company || symbol} — open chart`}
    >
      <span className="lens-row__sym">{symbol}</span>
      <span className={`lens-row__val lens-row__val--${tone}`}>{value}</span>
    </button>
  );
}

function LensCard({ title, tabs, panes }) {
  const [active, setActive] = useState(tabs[0].id);

  return (
    <section className="panel lens">
      <SectionHead title={title} />
      <div className="lens__tabs" role="tablist" aria-label={title}>
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={active === t.id}
            className={`lens__tab${active === t.id ? " lens__tab--active" : ""}`}
            onClick={() => setActive(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>
      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={active}
          className="lens__pane"
          role="tabpanel"
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -8 }}
          transition={{ duration: 0.22, ease: EASE }}
        >
          {panes[active]}
        </motion.div>
      </AnimatePresence>
    </section>
  );
}

function FlowRows({ rows, fill }) {
  const sorted = [...(rows || [])].sort((a, b) =>
    fill === "buyers" ? b.difference - a.difference : a.difference - b.difference
  );
  const top = sorted.slice(0, 5);
  const maxAbs = Math.max(1, ...top.map((b) => Math.abs(b.difference)));
  const tone = fill === "buyers" ? "buy" : "sell";
  return top.map((b) => (
    <div className="flow-row flow-row--lens" key={`${fill}-${b.broker_code}`}>
      <span className="flow-row__rank">{b.broker_code}</span>
      <div className="flow-row__main">
        <span className="flow-row__name">{b.broker_name}</span>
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
}

function MoverRows({ rows }) {
  const navigate = useNavigate();
  return (
    <div className="mover">
      <div className="mover__head">
        <span>SYMBOL</span>
        <span>OPEN</span>
        <span>HIGH</span>
        <span>LOW</span>
        <span>CLOSE</span>
        <span>CHG%</span>
      </div>
      {(rows || []).map((r) => {
        const tone = r.change_percent == null ? "flat" : r.change_percent >= 0 ? "up" : "down";
        return (
          <button
            type="button"
            className="mover-row"
            key={r.symbol}
            title={`${r.company_name || r.symbol} — open chart`}
            onClick={() => navigate(`/chart?symbol=${encodeURIComponent(r.symbol)}&kind=stock`)}
          >
            <span className="mover-row__sym">{r.symbol}</span>
            <span className="mover-row__cell">{fmtNumber(r.open)}</span>
            <span className="mover-row__cell">{fmtNumber(r.high)}</span>
            <span className="mover-row__cell">{fmtNumber(r.low)}</span>
            <span className={`mover-row__cell mover-row__cell--close ${tone}`}>{fmtNumber(r.close)}</span>
            <span className={`mover-row__pct mover-row__pct--${tone}`}>
              {r.change_percent != null ? `${r.change_percent >= 0 ? "+" : ""}${r.change_percent.toFixed(2)}%` : "–"}
            </span>
          </button>
        );
      })}
    </div>
  );
}

function VolumeRows({ rows, kind }) {
  const navigate = useNavigate();
  return (rows || []).map((r) => (
    <LensRow
      key={r.symbol}
      symbol={r.symbol}
      company={r.company_name}
      tone="flat"
      value={kind === "turnover" ? fmtMoney(r.turnover) : fmtInt(r.transactions)}
      onClick={() => navigate(`/chart?symbol=${encodeURIComponent(r.symbol)}&kind=stock`)}
    />
  ));
}

function EmptyRows() {
  return <p className="panel__empty">No data yet</p>;
}

function LensCards({ derived, reveal }) {
  const has = (rows) => (rows && rows.length ? rows : null);

  return (
    <>
      <Reveal className="col-4" variants={reveal}>
        <LensCard
          title="Smart Money Flow"
          tabs={LENS_TABS.flow}
          panes={{
            buyers: has(derived.brokerRows) ? (
              <FlowRows rows={derived.brokerRows} fill="buyers" />
            ) : (
              <EmptyRows />
            ),
            sellers: has(derived.brokerRows) ? (
              <FlowRows rows={derived.brokerRows} fill="sellers" />
            ) : (
              <EmptyRows />
            ),
          }}
        />
      </Reveal>
      <Reveal className="col-4" variants={reveal}>
        <LensCard
          title="Movers"
          tabs={LENS_TABS.movers}
          panes={{
            gainers: has(derived.topGainers) ? <MoverRows rows={derived.topGainers} /> : <EmptyRows />,
            losers: has(derived.topLosers) ? <MoverRows rows={derived.topLosers} /> : <EmptyRows />,
          }}
        />
      </Reveal>
      <Reveal className="col-4" variants={reveal}>
        <LensCard
          title="Activity"
          tabs={LENS_TABS.volume}
          panes={{
            turnover: has(derived.turnoverRows) ? (
              <VolumeRows rows={derived.turnoverRows} kind="turnover" />
            ) : (
              <EmptyRows />
            ),
            transactions: has(derived.transactionsRows) ? (
              <VolumeRows rows={derived.transactionsRows} kind="transactions" />
            ) : (
              <EmptyRows />
            ),
          }}
        />
      </Reveal>
    </>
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

/* ------------------------------------------------------------------ */
/* Dashboard                                                           */
/* ------------------------------------------------------------------ */

function Dashboard() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const reveal = useRevealVariants();

  useEffect(() => {
    let cancelled = false;
    let timer;
    const load = async () => {
      const [overviewRes, sectorsRes, gainersRes, losersRes, turnoversRes, transactionsRes, brokersRes] =
        await Promise.allSettled([
          fetch(`${API_BASE_URL}/market/overview`),
          fetch(`${API_BASE_URL}/market/indices/summary`),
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
        json(sectorsRes),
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

    const nsepse = (indices || []).find((s) => s.name === "NEPSE Index") || null;
    const last = nsepse ? { close: nsepse.close, high: nsepse.high, low: nsepse.low } : null;
    const pct = nsepse?.percent_change ?? null;
    const change = nsepse?.point_change ?? null;
    const prevClose = pct != null && last?.close != null ? last.close / (1 + pct / 100) : null;

    const sectorRows = (indices || [])
      .filter((s) => !META_INDICES.has(s.name))
      .map((s) => ({
        name: s.name,
        pct: s.percent_change ?? null,
        open: s.open ?? null,
        high: s.high ?? null,
        low: s.low ?? null,
        close: s.close ?? null,
      }))
      .filter((s) => s.pct != null)
      .sort((a, b) => Math.abs(b.pct) - Math.abs(a.pct));

    const topGainers = (gainers?.rows || []).slice(0, 10);
    const topLosers = (losers?.rows || []).slice(0, 10);
    const turnoverRows = (turnovers?.rows || []).slice(0, 10);
    const transactionsRows = (transactions?.rows || []).slice(0, 10);

    const brokerRows = brokers?.rows || [];

    return {
      date: overview.date,
      last,
      prevClose,
      change,
      pct,
      breadth: overview.breadth,
      turnover: overview.turnover,
      shares: overview.traded_shares,
      transactions: overview.transactions,
      scrips: overview.scrips_traded,
      sectors: sectorRows,
      topGainers,
      topLosers,
      turnoverRows,
      transactionsRows,
      brokerRows,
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
            <Hero derived={derived} />
          </Reveal>
          <Reveal className="col-12" variants={reveal}>
            <ReadoutRail derived={derived} />
          </Reveal>
          <Reveal className="col-12" variants={reveal}>
            <SectorPanel sectors={derived.sectors} />
          </Reveal>
          <LensCards derived={derived} reveal={reveal} />
        </motion.div>

        <DashFooter />
      </div>
    </div>
  );
}

export default Dashboard;