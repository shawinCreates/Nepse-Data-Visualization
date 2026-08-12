import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { BrowserRouter, NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { Check, Moon, Sun, X } from "@phosphor-icons/react";

import Dashboard from "./pages/Dashboard";
import Portfolio from "./pages/Portfolio";
import Screener from "./pages/Screener";
import BrandMark from "./components/BrandMark";
import Ticker from "./components/Ticker";
import { API_BASE_URL } from "./api/config";
import { useLiveMarket } from "./hooks/useLiveMarket";
import { ThemeProvider, useTheme } from "./theme";

const Charts = lazy(() => import("./pages/Charts"));

const STATUS_INTERVAL = 60_000;
const ALERT_CHECK_INTERVAL = 45_000;

function AlertToasts({ toasts, onClose, onCopy }) {
  return (
    <div className="app-toasts" role="region" aria-live="polite">
      <AnimatePresence>
        {toasts.map((t) => (
          <motion.div
            key={t.id}
            className="app-toast"
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 10 }}
            transition={{ duration: 0.25, ease: [0.23, 1, 0.32, 1] }}
          >
            <div className="app-toast__head">
              <span className={`app-toast__side app-toast__side--${t.side}`}>{t.side.toUpperCase()}</span>
              <span className="app-toast__title">
                {t.symbol} target reached · {t.price}
              </span>
              <button type="button" className="app-toast__close" onClick={() => onClose(t.id)} aria-label="Dismiss">
                <X size={12} />
              </button>
            </div>
            {t.copied ? (
              <p className="app-toast__body app-toast__body--ok">
                <Check size={12} weight="bold" /> order card copied
              </p>
            ) : (
              <p className="app-toast__body">
                Price reached your {t.side} target. Open the TMS order card,
                paste it into your broker, and submit manually.
              </p>
            )}
            <div className="app-toast__foot">
              <button type="button" className="app-toast__btn" onClick={() => onCopy(t)}>
                {t.copied ? "Copied" : "Copy order card"}
              </button>
              <span className="app-toast__hint">verify in TMS before submitting</span>
            </div>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
}

function NotFound() {
  return (
    <div className="not-found">
      <p className="not-found__code">404</p>
      <h1 className="not-found__title">Page not found</h1>
      <p className="not-found__hint">This page does not exist or has been moved.</p>
      <NavLink to="/" className="not-found__link">Back to dashboard</NavLink>
    </div>
  );
}

function ThemeToggle() {
  const { theme, toggle } = useTheme();
  const isDark = theme === "dark";
  return (
    <button
      type="button"
      className="app-theme-toggle"
      onClick={toggle}
      aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
      title={isDark ? "Switch to light theme" : "Switch to dark theme"}
    >
      <span className="app-theme-toggle__icon">
        {isDark ? <Sun size={15} weight="fill" /> : <Moon size={15} weight="fill" />}
      </span>
    </button>
  );
}

function AppLink({ to, end = false, children }) {
  return (
    <NavLink to={to} end={end} className="app-nav__link">
      {({ isActive }) => (
        <>
          <span className="app-nav__label">{children}</span>
          {isActive && (
            <motion.span
              layoutId="nav-pill"
              className="app-nav__pill"
              transition={{ type: "spring", bounce: 0.1, duration: 0.4 }}
            />
          )}
        </>
      )}
    </NavLink>
  );
}

function indexItem(name, price, pct) {
  if (pct == null || price == null) return null;
  return {
    symbol: name.replace(/ Index$|SubIndex$/, ""),
    nav: name,
    price,
    pct,
    tone: pct > 0 ? "up" : pct < 0 ? "down" : "flat",
  };
}

function TickerTape() {
  const navigate = useNavigate();
  const { live, liveError } = useLiveMarket({ includeQuotes: false });
  const [recorded, setRecorded] = useState(null);
  const recordedRef = useRef(null);

  // Latest recorded session: indices + top movers (used once the market
  // closes, and as a fallback when the live feed hasn't delivered yet).
  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const [indicesRes, gainersRes, losersRes] = await Promise.all([
          fetch(`${API_BASE_URL}/market/indices/summary`),
          fetch(`${API_BASE_URL}/market/top/gainers`),
          fetch(`${API_BASE_URL}/market/top/losers`),
        ]);
        if (!indicesRes.ok || !gainersRes.ok || !losersRes.ok) return;
        const [indices, gainers, losers] = await Promise.all([
          indicesRes.json(),
          gainersRes.json(),
          losersRes.json(),
        ]);
        if (cancelled) return;
        setRecorded({ indices, gainers: gainers.rows || [], losers: losers.rows || [] });
      } catch {
        /* recorded feed unavailable — ticker falls back to live-only */
      }
    };
    load();
    const timer = setInterval(load, STATUS_INTERVAL);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  const isOpen = Boolean(live?.is_open);
  const hasLive = isOpen && live?.index?.length;

  const items = useMemo(() => {
    // Live session: indices + movers straight off the tape.
    if (hasLive) {
      const out = [];
      for (const idx of live.index.slice(0, 6)) {
        const item = indexItem(idx.name, idx.value, idx.change_pct);
        if (item) out.push({ ...item, nav: idx.name });
      }
      const push = (rows) =>
        (rows || []).slice(0, 5).forEach((r) => {
          if (r.change_pct == null || r.ltp == null) return;
          out.push({
            symbol: r.symbol,
            nav: r.symbol,
            price: r.ltp,
            pct: r.change_pct,
            tone: r.change_pct > 0 ? "up" : r.change_pct < 0 ? "down" : "flat",
          });
        });
      push(live.top?.gainers);
      push(live.top?.losers);
      return out;
    }

    // Last recorded session (NEPSE first, then other indices + movers).
    const rec = recorded || recordedRef.current;
    const out = [];
    const names = (rec?.indices || [])
      .slice()
      .sort((a, b) => (a.name === "NEPSE Index") - (b.name === "NEPSE Index") || 0);
    for (const idx of names.slice(0, 8)) {
      const item = indexItem(idx.name, idx.close, idx.percent_change);
      if (item) out.push({ ...item, nav: idx.name });
    }
    const push = (rows) =>
      (rows || []).slice(0, 5).forEach((r) => {
        if (r.change_percent == null || r.close == null) return;
        out.push({
          symbol: r.symbol,
          nav: r.symbol,
          price: r.close,
          pct: Number(r.change_percent),
          tone: Number(r.change_percent) > 0 ? "up" : Number(r.change_percent) < 0 ? "down" : "flat",
        });
      });
    push(rec?.gainers);
    push(rec?.losers);
    return out;
  }, [live, recorded, hasLive]);

  // Keep the last non-empty recorded list around so the tape never goes
  // blank while the recorded refresh is in flight.
  useEffect(() => {
    if (recorded) recordedRef.current = recorded;
  }, [recorded]);

  if (items.length === 0) return null;
  const status = !liveError && isOpen ? "LIVE" : "RECORDED";

  return (
    <Ticker
      items={items}
      status={status}
      onSelect={(item) => navigate(`/chart?symbol=${encodeURIComponent(item.nav || item.symbol)}`)}
    />
  );
}

function AppInner() {
  const [apiStatus, setApiStatus] = useState(null);
  const [toasts, setToasts] = useState([]);
  const knownTriggeredRef = useRef(new Set());

  useEffect(() => {
    let cancelled = false;
    const check = async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/market/overview`);
        if (!cancelled) setApiStatus(res.ok ? "live" : "offline");
      } catch {
        if (!cancelled) setApiStatus("offline");
      }
    };
    check();
    const timer = setInterval(check, STATUS_INTERVAL);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    const check = async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/orders/alerts/check`);
        if (!res.ok) return;
        const data = await res.json();
        const fresh = (data.triggered || []).filter((id) => !knownTriggeredRef.current.has(id));
        if (fresh.length === 0) return;
        const cards = await Promise.all(
          fresh.map(async (id) => {
            try {
              const cardRes = await fetch(`${API_BASE_URL}/orders/alerts/${id}/card`);
              return cardRes.ok ? await cardRes.json() : { id, symbol: "", side: "", price: "", text: "" };
            } catch {
              return { id, symbol: "", side: "", price: "", text: "" };
            }
          })
        );
        if (cancelled) return;
        for (const c of cards) knownTriggeredRef.current.add(c.id);
        setToasts((prev) => [
          ...prev.slice(-2),
          ...cards
            .filter((c) => c.id)
            .map((c) => ({
              id: c.id,
              symbol: c.symbol,
              side: c.side,
              price: c.price != null ? `Rs ${c.price.toLocaleString("en-US")}` : "",
              text: c.text,
              copied: false,
            })),
        ]);
      } catch {
        /* API offline — skip this pass */
      }
    };
    check();
    const timer = setInterval(check, ALERT_CHECK_INTERVAL);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  const copyOrderCard = async (id) => {
    const toast = toasts.find((t) => t.id === id);
    if (!toast) return;
    try {
      await navigator.clipboard.writeText(toast.text);
      setToasts((prev) => prev.map((t) => (t.id === id ? { ...t, copied: true } : t)));
    } catch {
      /* clipboard unavailable */
    }
  };

  const statusLabel = apiStatus === "live" ? "API OK" : apiStatus === "offline" ? "OFFLINE" : "…";
  const statusClass =
    apiStatus === "live" ? "app-status--ok" : apiStatus === "offline" ? "app-status--offline" : "";

  return (
    <BrowserRouter>
      <div className="app-shell">
        <a className="skip-link" href="#main">Skip to content</a>
        <nav className="app-nav">
          <NavLink to="/" className="app-nav__brand" aria-label="SmartChart home">
            <BrandMark size={26} />
            <span className="app-nav__wordmark">
              Smart<span>Charts</span>
            </span>
          </NavLink>
          <div className="app-nav__links">
            <AppLink to="/" end>Dashboard</AppLink>
            <AppLink to="/chart">Charts</AppLink>
            <AppLink to="/portfolio">Portfolio</AppLink>
            <AppLink to="/screener">Screener</AppLink>
          </div>
          <span className="app-nav__spacer" />
          <ThemeToggle />
          <span className={`app-status ${statusClass}`} title="Data API">
            <span className="app-status__dot" />
            {statusLabel}
          </span>
        </nav>
        <TickerTape />
        <main className="app-main" id="main">
          <Suspense fallback={<div className="pro-chart-page__status">Loading…</div>}>
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/chart" element={<Charts />} />
              <Route path="/portfolio" element={<Portfolio />} />
              <Route path="/screener" element={<Screener />} />
              <Route path="*" element={<NotFound />} />
            </Routes>
          </Suspense>
        </main>
        <AlertToasts
          toasts={toasts}
          onClose={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))}
          onCopy={copyOrderCard}
        />
      </div>
    </BrowserRouter>
  );
}

function App() {
  return (
    <ThemeProvider>
      <AppInner />
    </ThemeProvider>
  );
}

export default App;