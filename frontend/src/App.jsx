import { lazy, Suspense, useEffect, useState } from "react";
import { BrowserRouter, NavLink, Route, Routes } from "react-router-dom";
import { motion } from "framer-motion";
import { Moon, Sun } from "@phosphor-icons/react";

import Dashboard from "./pages/Dashboard";
import BrandMark from "./components/BrandMark";
import { API_BASE_URL } from "./api/config";
import { ThemeProvider, useTheme } from "./theme";

const Charts = lazy(() => import("./pages/Charts"));

const STATUS_INTERVAL = 60_000;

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

function AppInner() {
  const [apiStatus, setApiStatus] = useState(null);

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
          </div>
          <span className="app-nav__spacer" />
          <ThemeToggle />
          <span className={`app-status ${statusClass}`} title="Data API">
            <span className="app-status__dot" />
            {statusLabel}
          </span>
        </nav>
        <main className="app-main" id="main">
          <Suspense fallback={<div className="pro-chart-page__status">Loading…</div>}>
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/chart" element={<Charts />} />
              <Route path="*" element={<NotFound />} />
            </Routes>
          </Suspense>
        </main>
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
