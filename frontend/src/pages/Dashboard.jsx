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
import { useLiveMarket } from "../hooks/useLiveMarket";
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
/* Session strip                                                       */
/* ------------------------------------------------------------------ */

function SessionStrip({ date, live }) {
  const clock = useNptClock();
  const isOpen = Boolean(live?.is_open);

  const asOf = useMemo(() => {
    if (isOpen && live?.fetched_at_utc) {
      return `data as of ${NPT_CLOCK_FMT.format(new Date(live.fetched_at_utc))} NPT`;
    }
    return `data as of ${fmtDateTitle(date) || "—"}`;
  }, [isOpen, live, date]);

  return (
    <div className="session-strip">
      <div className="session-strip__meta">
        <span className="session-clock">
          <span className="session-clock__time">{clock.time}</span>
          <span className="session-clock__zone">NPT</span>
        </span>
        <span className="session-date">
          <span className={`session-status ${isOpen ? "session-status--open" : "session-status--closed"}`}>
            <span className="session-status__dot" />
            {isOpen ? "LIVE · OPEN" : "RECORDED SESSION"}
          </span>
          <span className="session-date__sep">·</span>
          {asOf}
        </span>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Live market                                                         */
/* ------------------------------------------------------------------ */

function LiveIndices({ indices }) {
  if (!indices || indices.length === 0) return null;
  // The hero already shows the main NEPSE index — keep the grid to the
  // sub-indices so the same value isn't rendered twice.
  const rows = indices.filter((i) => i.name !== "NEPSE Index").slice(0, 4);
  if (rows.length === 0) return null;
  return (
    <div className="live-indices" role="list" aria-label="Live indices">
      {rows.map((idx) => {
        const pct = idx.change_pct;
        const tone = pct > 0 ? "up" : pct < 0 ? "down" : "flat";
        return (
          <div className="live-indices__cell" role="listitem" key={idx.name}>
            <span className="live-indices__name">{idx.name.replace(/ Index$|SubIndex$/, "")}</span>
            <span className={`live-indices__value ${tone}`}>{fmtNumber(idx.value)}</span>
            <span className={`live-indices__pct ${tone}`}>{fmtPct(pct)}</span>
          </div>
        );
      })}
    </div>
  );
}

function LiveMarket({ live }) {
  if (!live || !live?.is_open) return null;

  return (
    <section className="panel live-movers" aria-label="Live market">
      <div className="panel__head">
        <h3 className="panel__title">LIVE MARKET</h3>
        <span className="panel__note">
          {live.fetched_at_utc
            ? `as of ${fmtDateTitle(live.fetched_at_utc.slice(0, 10))} · ${live.fetched_at_utc.slice(11, 19)} UTC`
            : ""}
        </span>
      </div>
      <LiveIndices indices={live.index} />
    </section>
  );
}

/* ------------------------------------------------------------------ */
/* Hero                                                                */
/* ------------------------------------------------------------------ */

function Hero({ derived, live }) {
  const navigate = useNavigate();

  // Live NEPSE index takes over the hero while the market is open; the
  // recorded session is used otherwise.
  const liveNepse = useMemo(() => {
    if (!live?.is_open) return null;
    return (live.index || []).find((i) => i.name === "NEPSE Index") || null;
  }, [live]);

  const { last, prevClose, change, pct, chip } = useMemo(() => {
    if (liveNepse) {
      const value = liveNepse.value;
      const lpct = liveNepse.change_pct;
      const lprev = lpct != null && value != null ? value / (1 + lpct / 100) : null;
      const time = live.fetched_at_utc ? NPT_CLOCK_FMT.format(new Date(live.fetched_at_utc)) : "";
      return {
        last: { close: value, high: liveNepse.high, low: liveNepse.low },
        prevClose: lprev,
        change: liveNepse.change,
        pct: lpct,
        chip: time ? `LIVE · ${time} NPT` : "LIVE",
      };
    }
    return {
      last: derived.last,
      prevClose: derived.prevClose,
      change: derived.change,
      pct: derived.pct,
      chip: fmtDateTitle(derived.date),
    };
  }, [liveNepse, live, derived]);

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
            {chip}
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

function BreadthPanel({ breadth, liveBreadth }) {
  const b = liveBreadth ?? breadth;
  if (!b) return null;
  const live = !!liveBreadth;
  const total = b.total ?? (b.advancers ?? 0) + (b.decliners ?? 0) + (b.unchanged ?? 0);
  return (
    <section className="panel breadth-panel" aria-label="Market breadth">
      <SectionHead
        title="Market Breadth"
        tag={live ? "LIVE" : null}
        note={live ? "From the live tick feed" : "Last recorded session"}
      />
      <div className="breadth">
        <div className="breadth__cell breadth__cell--up">
          <span className="breadth__num">{b.advancers ?? "–"}</span>
          <span className="breadth__label">ADVANCERS</span>
        </div>
        <div className="breadth__cell breadth__cell--down">
          <span className="breadth__num">{b.decliners ?? "–"}</span>
          <span className="breadth__label">DECLINERS</span>
        </div>
        <div className="breadth__cell breadth__cell--flat">
          <span className="breadth__num">{b.unchanged ?? "–"}</span>
          <span className="breadth__label">UNCHANGED</span>
        </div>
        <div className="breadth__cell breadth__cell--total">
          <span className="breadth__num">{total != null ? fmtInt(total) : "–"}</span>
          <span className="breadth__label">TOTAL TRADED</span>
        </div>
      </div>
    </section>
  );
}

function ReadoutRail({ derived, live }) {
  const open = Boolean(live?.is_open);
  const liveTotals = live?.totals ?? null;
  const hasLiveTurnover = open && liveTotals && liveTotals.turnover > 0;
  const hasLiveVolume = open && liveTotals && liveTotals.volume > 0;
  const liveHint = "Live session totals from the NEPSE tick feed.";
  const recHint = open ? "Last recorded session summary — updates when the market closes." : RECORDED_HINT;
  return (
    <div className="readout" aria-label="Session readout">
      <ReadoutCell
        label="TURNOVER"
        value={hasLiveTurnover ? liveTotals.turnover : derived.turnover}
        format={fmtMoney}
        hint={hasLiveTurnover ? liveHint : recHint}
      />
      <ReadoutCell
        label="SHARES TRADED"
        value={hasLiveVolume ? liveTotals.volume : derived.shares}
        format={fmtVolume}
        hint={hasLiveVolume ? liveHint : recHint}
      />
      <ReadoutCell label="TRANSACTIONS" value={derived.transactions} format={fmtInt} hint={recHint} />
      <ReadoutCell label="SCRIPS TRADED" value={derived.scrips} format={fmtInt} hint={recHint} />
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Panels                                                              */
/* ------------------------------------------------------------------ */

function SectionHead({ title, note, live }) {
  return (
    <div className="panel__head">
      <h3 className="panel__title">{title}</h3>
      {note && (
        <span className={`panel__note${live ? " panel__note--live" : ""}`}>{note}</span>
      )}
    </div>
  );
}

function SectorPanel({ sectors, liveSectors, isOpen }) {
  const navigate = useNavigate();
  const rows = isOpen && liveSectors?.length ? liveSectors : sectors;
  const live = isOpen && !!liveSectors?.length;
  return (
    <section className="panel">
      <SectionHead
        title="Sector Performance"
        note={`${rows.length} sectors · ${live ? "live" : "last recorded close"}`}
        live={live}
      />
      {rows.length === 0 ? (
        <p className="panel__empty">No sector data yet</p>
      ) : (
        <div className="sector-table" role="table" aria-label="Sector performance">
          <div className="sector-table__head" role="row">
            <span role="columnheader">Sector</span>
            <span role="columnheader">Open</span>
            <span role="columnheader">High</span>
            <span role="columnheader">Low</span>
            <span role="columnheader">Close</span>
            <span role="columnheader">Turnover</span>
            <span role="columnheader">Shares</span>
            <span role="columnheader">Chg%</span>
          </div>
          {rows.map((s, i) => {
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
                <span className="sector-row__num">{s.open != null ? fmtNumber(s.open) : "–"}</span>
                <span className="sector-row__num">{s.high != null ? fmtNumber(s.high) : "–"}</span>
                <span className="sector-row__num">{s.low != null ? fmtNumber(s.low) : "–"}</span>
                <span className="sector-row__num sector-row__num--close">{fmtNumber(s.close)}</span>
                <span className="sector-row__num">{s.turnover != null ? fmtMoney(s.turnover) : "–"}</span>
                <span className="sector-row__num">{s.volume != null ? fmtVolume(s.volume) : "–"}</span>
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
  activity: [
    { id: "turnover", label: "Top Turnover" },
    { id: "volume", label: "Top Volume" },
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

function LensCard({ title, note, tabs, panes }) {
  const [active, setActive] = useState(tabs[0].id);

  return (
    <section className="panel lens">
      <SectionHead title={title} note={note} />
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
      <span className="flow-row__main">
        <span className="flow-row__name">{b.broker_name || `Broker ${b.broker_code}`}</span>
        <span className="flow-row__track" aria-hidden="true">
          <span
            className={`flow-row__fill flow-row__fill--${tone}`}
            style={{ transform: `scaleX(${Math.abs(b.difference) / maxAbs})` }}
          />
        </span>
      </span>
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
        const changePct = r.change_percent ?? r.change_pct;
        const tone = changePct == null ? "flat" : changePct >= 0 ? "up" : "down";
        const name = r.company_name || r.security_name || r.symbol;
        const close = r.close ?? r.ltp;
        return (
          <button
            type="button"
            className="mover-row"
            key={r.symbol}
            title={`${name} — open chart`}
            onClick={() => navigate(`/chart?symbol=${encodeURIComponent(r.symbol)}&kind=stock`)}
          >
            <span className="mover-row__sym">{r.symbol}</span>
            <span className="mover-row__cell">{fmtNumber(r.open)}</span>
            <span className="mover-row__cell">{fmtNumber(r.high)}</span>
            <span className="mover-row__cell">{fmtNumber(r.low)}</span>
            <span className={`mover-row__cell mover-row__cell--close ${tone}`}>{fmtNumber(close)}</span>
            <span className={`mover-row__pct mover-row__pct--${tone}`}>
              {changePct != null ? `${changePct >= 0 ? "+" : ""}${changePct.toFixed(2)}%` : "–"}
            </span>
          </button>
        );
      })}
    </div>
  );
}

function VolumeRows({ rows, kind }) {
  const navigate = useNavigate();
  const fmt = (r) =>
    kind === "turnover" ? fmtMoney(r.turnover) : fmtVolume(r.volume);  return (rows || []).map((r) => (
    <LensRow
      key={r.symbol}
      symbol={r.symbol}
      company={r.company_name}
      tone="flat"
      value={fmt(r)}
      onClick={() => navigate(`/chart?symbol=${encodeURIComponent(r.symbol)}&kind=stock`)}
    />
  ));
}

function EmptyRows() {
  return (
    <div className="panel__empty">
      <p>No data yet</p>
      <p className="panel__empty-hint">A recorded snapshot appears after the first market poll.</p>
    </div>
  );
}

function LensCards({ derived, live, reveal }) {
  const has = (rows) => (rows && rows.length ? rows : null);
  const isOpen = Boolean(live?.is_open);
  const liveTop = live?.top;
  const movers = isOpen
    ? { gainers: has(liveTop?.gainers), losers: has(liveTop?.losers) }
    : { gainers: has(derived.topGainers), losers: has(derived.topLosers) };
  const activity = isOpen
    ? { turnover: has(liveTop?.turnover), volume: has(liveTop?.volume) }
    : { turnover: has(derived.turnoverRows), volume: has(derived.volumeRows) };
  const flow = has(derived.brokerRows);

  return (
    <>
      <Reveal className="col-4" variants={reveal}>
        <LensCard
          title="Smart Money Flow"
          note={derived?.date ? `As of ${derived.date}` : undefined}
          tabs={LENS_TABS.flow}
          panes={{
            buyers: flow ? (
              <FlowRows rows={flow} fill="buyers" />
            ) : (
              <EmptyRows />
            ),
            sellers: flow ? (
              <FlowRows rows={flow} fill="sellers" />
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
            gainers: movers.gainers ? <MoverRows rows={movers.gainers} /> : <EmptyRows />,
            losers: movers.losers ? <MoverRows rows={movers.losers} /> : <EmptyRows />,
          }}
        />
      </Reveal>
      <Reveal className="col-4" variants={reveal}>
        <LensCard
          title="Activity"
          tabs={LENS_TABS.activity}
          panes={{
            turnover: activity.turnover ? (
              <VolumeRows rows={activity.turnover} kind="turnover" />
            ) : (
              <EmptyRows />
            ),
            volume: activity.volume ? (
              <VolumeRows rows={activity.volume} kind="volume" />
            ) : (
              <EmptyRows />
            ),
          }}
        />
      </Reveal>
    </>
  );
}

function DashFooter({ isOpen }) {
  return (
    <footer className="dash-footer">
      <div className="dash-footer__zone">
        <Globe size={14} aria-hidden="true" />
        <span>www.smartchart.com.np</span>
      </div>
      <div className="dash-footer__zone">
        {isOpen ? "Live market data · Source: NEPSE" : "Recorded session data · Source: NEPSE"}
      </div>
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
  const { live, liveError } = useLiveMarket();
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const reveal = useRevealVariants();

  useEffect(() => {
    let cancelled = false;
    let timer;
    const load = async () => {
      const [overviewRes, sectorsRes, gainersRes, losersRes, turnoversRes, volumeRes, brokersRes] =
        await Promise.allSettled([
          fetch(`${API_BASE_URL}/market/overview`),
          fetch(`${API_BASE_URL}/market/indices/summary`),
          fetch(`${API_BASE_URL}/market/top/gainers`),
          fetch(`${API_BASE_URL}/market/top/losers`),
          fetch(`${API_BASE_URL}/market/top/turnovers`),
          fetch(`${API_BASE_URL}/market/top/volume`),
          fetch(`${API_BASE_URL}/market/brokers`),
        ]);

      const ok = (r) => r.status === "fulfilled" && r.value.ok;
      const json = async (r) => (ok(r) ? r.value.json() : null);
      const [overview, indices, gainers, losers, turnovers, volume, brokers] = await Promise.all([
        json(overviewRes),
        json(sectorsRes),
        json(gainersRes),
        json(losersRes),
        json(turnoversRes),
        json(volumeRes),
        json(brokersRes),
      ]);

      if (cancelled) return;
      if (!overview || !indices) {
        setError("Market data is currently unavailable. Try again shortly.");
        return;
      }
      setData({ overview, indices, gainers, losers, turnovers, volume, brokers });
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
    const { overview, indices, gainers, losers, turnovers, volume, brokers } = data;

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
        turnover: s.turnover ?? null,
        volume: s.volume ?? null,
      }))
      .filter((s) => s.pct != null)
      .sort((a, b) => Math.abs(b.pct) - Math.abs(a.pct));

    const topGainers = (gainers?.rows || []).slice(0, 10);
    const topLosers = (losers?.rows || []).slice(0, 10);
    const turnoverRows = (turnovers?.rows || []).slice(0, 10);
    const volumeRows = (volume?.rows || []).slice(0, 10);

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
      volumeRows,
      brokerRows,
    };
  }, [data]);

  // Live sector performance (sub-indices) takes over the sector panel
  // while the market is open; falls back to the recorded session. The live
  // feed only carries value/change, so recorded OHLC fills the gaps.
  const liveSectors = useMemo(() => {
    if (!live?.is_open || !live?.sectors?.length) return null;
    const recorded = new Map((derived?.sectors ?? []).map((s) => [s.name, s]));
    return live.sectors
      .map((s) => {
        const rec = recorded.get(s.name) ?? {};
        return {
          name: s.name,
          pct: s.change_pct ?? null,
          open: s.open ?? rec.open ?? null,
          high: s.high ?? rec.high ?? null,
          low: s.low ?? rec.low ?? null,
          close: s.value ?? rec.close ?? null,
          turnover: s.turnover ?? rec.turnover ?? null,
          volume: s.volume ?? rec.volume ?? null,
        };
      })
      .filter((s) => s.pct != null && s.close != null)
      .sort((a, b) => Math.abs(b.pct) - Math.abs(a.pct));
  }, [live, derived]);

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
        <SessionStrip date={derived.date} live={live} />

        <motion.div
          className="dash-cols"
          initial="hidden"
          animate="show"
          variants={{ hidden: {}, show: { transition: { staggerChildren: 0.045 } } }}
        >
          <Reveal className="col-12" variants={reveal}>
            <Hero derived={derived} live={live} />
          </Reveal>
          <Reveal className="col-12" variants={reveal}>
            <ReadoutRail derived={derived} live={live} />
          </Reveal>
          <Reveal className="col-12" variants={reveal}>
            <BreadthPanel breadth={derived.breadth} liveBreadth={live?.is_open ? live?.breadth : null} />
          </Reveal>
          {!liveError && live?.is_open && live?.index && (
            <Reveal className="col-12" variants={reveal}>
              <LiveMarket live={live} />
            </Reveal>
          )}
          <Reveal className="col-12" variants={reveal}>
            <SectorPanel sectors={derived.sectors} liveSectors={liveSectors} isOpen={Boolean(live?.is_open)} />
          </Reveal>
          <LensCards derived={derived} live={live} reveal={reveal} />
        </motion.div>

        <DashFooter isOpen={Boolean(live?.is_open)} />
      </div>
    </div>
  );
}

export default Dashboard;