import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { motion } from "framer-motion";

import KlineProChart from "../components/KlineProChart";
import AcpSettings from "../components/KlineProChart/AcpSettings";
import AiPanel from "../components/AiPanel";
import AnalysisPanel from "../components/AnalysisPanel";
import OrderPanel from "../components/OrderPanel";
import { getFullBars } from "../components/KlineProChart/proDatafeed";
import { isIndicatorOn, onIndicatorToggle } from "../components/KlineProChart/proChartBridge";
import {
  clearPatternOverlays,
  loadAcpSettings,
  PATTERN_INTERVALS,
  renderPatternOverlays,
  saveAcpSettings,
} from "../components/KlineProChart/patternOverlays";
import {
  clearWaveOverlay,
  renderWaveOverlay,
} from "../components/KlineProChart/waveOverlays";
import { API_BASE_URL } from "../api/config";
import { fmtCompact, fmtNumber } from "../lib/format";
import { useTheme } from "../theme";

const INITIAL_LOAD = 60;
const STORAGE_KEY = "smartchart.pro";

function Stat({ label, value, tone }) {
  return (
    <div className="pro-stat">
      <span className="pro-stat__label">{label}</span>
      <span className={`pro-stat__value${tone ? ` pro-stat__value--${tone}` : ""}`}>
        {value}
      </span>
    </div>
  );
}

function loadPersisted() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

function Charts() {
  const { theme } = useTheme();
  const persisted = useMemo(loadPersisted, []);
  const [symbols, setSymbols] = useState([]);
  const [indexNames, setIndexNames] = useState([]);
  const [indexQuotes, setIndexQuotes] = useState({});
  const [quotes, setQuotes] = useState({});
  const [visibleCount, setVisibleCount] = useState(INITIAL_LOAD);
  const [query, setQuery] = useState("");
  const [symbol, setSymbol] = useState("");
  const [kind, setKind] = useState("index");
  const [stats, setStats] = useState(null);
  const [rangeStats, setRangeStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [searchParams] = useSearchParams();
  const [chart, setChart] = useState(null);
  const [period, setPeriod] = useState("day");
  const [acpOn, setAcpOn] = useState(false);
  const [ewOn, setEwOn] = useState(localStorage.getItem("smartchart.ew") === "1");
  const [acpSettings, setAcpSettings] = useState(() => loadAcpSettings());
  const [acpPanelOpen, setAcpPanelOpen] = useState(false);
  const [ordersOpen, setOrdersOpen] = useState(false);
  const [aiOpen, setAiOpen] = useState(false);
  const [anaOpen, setAnaOpen] = useState(false);
  const prevCloseIdRef = useRef(null);

  useEffect(() => {
    (async () => {
      try {
        const [symbolsRes, quotesRes, indicesRes] = await Promise.all([
          fetch(`${API_BASE_URL}/stocks`),
          fetch(`${API_BASE_URL}/stocks/latest`),
          fetch(`${API_BASE_URL}/market/indices/summary`),
        ]);
        if (!symbolsRes.ok) throw new Error(`API error: ${symbolsRes.status}`);
        if (!quotesRes.ok) throw new Error(`API error: ${quotesRes.status}`);
        const list = await symbolsRes.json();
        const quotesList = await quotesRes.json();
        let indexList = [];
        let indexQuoteMap = {};
        if (indicesRes.ok) {
          indexList = await indicesRes.json();
          indexQuoteMap = Object.fromEntries(indexList.map((i) => [i.name, i]));
        }

        const paramSymbol = searchParams.get("symbol");
        let initial = "";
        let initialKind = "index";
        if (paramSymbol) {
          if (indexList.some((i) => i.name === paramSymbol)) {
            initial = paramSymbol;
            initialKind = "index";
          } else if (Array.isArray(list) && list.includes(paramSymbol)) {
            initial = paramSymbol;
            initialKind = "stock";
          }
        }
        if (!initial && persisted.symbol) {
          initial = persisted.symbol;
          initialKind = persisted.kind === "stock" ? "stock" : "index";
        }
        if (!initial) {
          initial = "NEPSE Index";
          initialKind = "index";
        }
        setSymbol(initial);
        setKind(initialKind);
        if (Array.isArray(list) && list.length > 0) {
          setSymbols(list);
        }
        setIndexNames(indexList.map((i) => i.name));
        setIndexQuotes(indexQuoteMap);
        const map = {};
        for (const q of quotesList || []) map[q.symbol] = q;
        setQuotes(map);
      } catch (err) {
        console.error("Failed to load symbols:", err);
        setSymbol("NEPSE Index");
        setKind("index");
      } finally {
        setLoading(false);
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!symbol) return;
    let cancelled = false;
    setStats(null);
    setRangeStats(null);
    (async () => {
      try {
        if (kind === "index") {
          const res = await fetch(
            `${API_BASE_URL}/market/indices/${encodeURIComponent(symbol)}/candles?limit=2`
          );
          if (!res.ok) throw new Error(`API error: ${res.status}`);
          const data = await res.json();
          const bars = data.bars || [];
          if (!cancelled && bars.length > 0) {
            const last = bars[bars.length - 1];
            const prev = bars.length > 1 ? bars[bars.length - 2] : null;
            setStats({
              symbol,
              date: last.time,
              open: last.open,
              high: last.high,
              low: last.low,
              close: last.close,
              previous_close: prev?.close ?? null,
              volume: null,
              turnover: last.turnover,
              transactions: null,
              vwap: null,
              avg_120_days: null,
              avg_180_days: null,
              week52_high: null,
              week52_low: null,
            });
          }
        } else {
          const res = await fetch(
            `${API_BASE_URL}/stocks/${encodeURIComponent(symbol)}/latest`
          );
          if (!res.ok) throw new Error(`API error: ${res.status}`);
          const data = await res.json();
          if (!cancelled) setStats(data);
        }
      } catch (err) {
        console.error("Failed to load latest stats:", err);
        if (!cancelled) setStats(null);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [symbol, kind]);

  useEffect(() => {
    if (!symbol || kind !== "stock") return;
    if (stats?.week52_high != null && stats?.avg_120_days != null) return;
    let cancelled = false;
    getFullBars(symbol)
      .then((bars) => {
        if (cancelled || bars.length === 0) return;
        const last = bars.slice(-250);
        const avgWindow = bars.slice(-20);
        setRangeStats({
          high52: Math.max(...last.map((b) => b.high)),
          low52: Math.min(...last.map((b) => b.low)),
          avgVolume20: avgWindow.reduce((s, b) => s + (b.volume || 0), 0) / avgWindow.length,
        });
      })
      .catch((err) => {
        if (!cancelled) console.error("Failed to load range stats:", err);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [symbol, stats]);

  useEffect(() => {
    if (!chart) return;
    if (prevCloseIdRef.current) {
      chart.removeOverlay(prevCloseIdRef.current);
      prevCloseIdRef.current = null;
    }
    if (stats?.previous_close) {
      prevCloseIdRef.current = chart.createOverlay({
        name: "horizontalStraightLine",
        points: [{ value: stats.previous_close }],
        styles: {
          line: {
            color: "#7c8a81",
            size: 1,
            style: "dashed",
            dashedValue: [3, 3],
          },
        },
        lock: true,
        needDefaultXAxisFigure: false,
        needDefaultYAxisFigure: false,
      });
    }
  }, [stats, symbol, chart]);

  useEffect(() => {
    if (!chart) return;
    // Sync with the widget's own indicator picker: the "ACP" indicator is a
    // stand-in for the overlay toggle, so both the header button and the
    // picker control the same state (proChartBridge reports create/remove).
    setAcpOn(isIndicatorOn(chart, "ACP"));
    const report = (name, on) => {
      if (name === "ACP") setAcpOn(on);
      if (name === "EW") {
        setEwOn(on);
        try {
          localStorage.setItem("smartchart.ew", on ? "1" : "0");
        } catch {
          // ignore persistence errors
        }
      }
    };
    const unsubscribe = onIndicatorToggle(report);
    return unsubscribe;
  }, [chart]);

  useEffect(() => {
    if (!chart) return;
    if (!acpOn || kind !== "stock") {
      clearPatternOverlays(chart);
      return;
    }
    renderPatternOverlays(chart, {
      symbol,
      interval: PATTERN_INTERVALS[period] || "1D",
      theme,
      settings: acpSettings,
    });
  }, [chart, acpOn, kind, symbol, period, theme, acpSettings]);

  useEffect(() => {
    if (!chart) return;
    if (!ewOn || kind !== "stock") {
      clearWaveOverlay(chart);
      return;
    }
    renderWaveOverlay(chart, {
      symbol,
      interval: PATTERN_INTERVALS[period] === "1M" ? "1W" : PATTERN_INTERVALS[period] || "1D",
      theme,
    });
  }, [chart, ewOn, kind, symbol, period, theme]);

  const toggleEw = () => {
    if (!chart) return;
    const next = !ewOn;
    setEwOn(next);
    try {
      localStorage.setItem("smartchart.ew", next ? "1" : "0");
    } catch {
      // ignore persistence errors
    }
    if (next) {
      chart.createIndicator({ name: "EW" });
    } else {
      chart.removeIndicator("candle_pane", "EW");
    }
  };

  const toggleAcp = () => {
    if (!chart) return;
    if (acpOn) {
      chart.removeIndicator("candle_pane", "ACP");
    } else {
      chart.createIndicator({ name: "ACP" });
    }
  };

  useEffect(() => {
    try {
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({ symbol, kind })
      );
    } catch {
      // ignore persistence errors
    }
  }, [symbol, kind]);

  const filtered = useMemo(() => {
    const q = query.trim().toUpperCase();
    return q ? symbols.filter((s) => s.includes(q)) : symbols;
  }, [symbols, query]);

  const filteredIndexes = useMemo(() => {
    const q = query.trim().toUpperCase();
    return q ? indexNames.filter((n) => n.toUpperCase().includes(q)) : indexNames;
  }, [indexNames, query]);

  const changePct =
    stats && stats.previous_close
      ? ((stats.close - stats.previous_close) / stats.previous_close) * 100
      : null;
  const changeTone = changePct == null ? "" : changePct >= 0 ? "up" : "down";

  const high52 = stats?.week52_high ?? rangeStats?.high52;
  const low52 = stats?.week52_low ?? rangeStats?.low52;
  const avg120 = stats?.avg_120_days;

  return (
    <motion.div
      className="pro-chart-page"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.3, ease: [0.23, 1, 0.32, 1] }}
    >
      <aside className="pro-sidebar">
        <input
          className="pro-search"
          type="search"
          placeholder="Search symbol…"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setVisibleCount(INITIAL_LOAD);
          }}
        />
        <div className="pro-watchlist">
          {loading ? (
            <div className="pro-watchlist__status">Loading…</div>
          ) : filteredIndexes.length === 0 && filtered.length === 0 ? (
            <div className="pro-watchlist__status">No matches</div>
          ) : (
            <>
              {filteredIndexes.length > 0 && (
                <>
                  <div className="pro-watchlist__group">Indices</div>
                  {filteredIndexes.map((name) => {
                    const q = indexQuotes[name];
                    const qTone = q?.percent_change == null ? "" : q.percent_change > 0 ? "up" : q.percent_change < 0 ? "down" : "flat";
                    return (
                      <button
                        key={name}
                        type="button"
                        className={`pro-watchlist__item${symbol === name ? " pro-watchlist__item--active" : ""}`}
                        onClick={() => {
                          setSymbol(name);
                          setKind("index");
                        }}
                      >
                        <span className="pro-watchlist__ticker">{name}</span>
                        <span className={`pro-watchlist__change pro-watchlist__change--${qTone}`}>
                          {q?.percent_change == null
                            ? ""
                            : `${q.percent_change >= 0 ? "+" : ""}${q.percent_change.toFixed(2)}%`}
                        </span>
                      </button>
                    );
                  })}
                </>
              )}
              {filtered.length > 0 && (
                <>
                  <div className="pro-watchlist__group">Stocks</div>
                  {filtered.slice(0, visibleCount).map((ticker) => {
                    const quote = quotes[ticker];
                    const qTone = quote?.change_pct == null ? "" : quote.change_pct > 0 ? "up" : quote.change_pct < 0 ? "down" : "flat";
                    return (
                      <button
                        key={ticker}
                        type="button"
                        className={`pro-watchlist__item${symbol === ticker ? " pro-watchlist__item--active" : ""}`}
                        onClick={() => {
                          setSymbol(ticker);
                          setKind("stock");
                        }}
                      >
                        <span className="pro-watchlist__ticker">{ticker}</span>
                        <span className={`pro-watchlist__change pro-watchlist__change--${qTone}`}>
                          {quote?.change_pct == null
                            ? ""
                            : `${quote.change_pct >= 0 ? "+" : ""}${quote.change_pct.toFixed(2)}%`}
                        </span>
                      </button>
                    );
                  })}
                </>
              )}
            </>
          )}
        </div>
        {kind === "stock" && query.trim() === "" && filtered.length > visibleCount && (
          <button
            type="button"
            className="pro-watchlist__more"
            onClick={() => setVisibleCount((c) => c + INITIAL_LOAD)}
          >
            Show more ({filtered.length - visibleCount})
          </button>
        )}
      </aside>

      <main className="pro-main">
        <header className="pro-header">
          <div className="pro-header__brand">
            <h1 className="pro-header__symbol">{symbol || "—"}</h1>
            <span className="pro-header__name">
              {stats?.date || "Loading…"}
            </span>
          </div>

          {stats && (
            <div className="pro-stats">
              <Stat
                label="Close"
                value={fmtNumber(stats.close)}
                tone={changeTone}
              />
              <Stat
                label="Change"
                value={`${changePct == null ? "–" : `${changePct >= 0 ? "+" : ""}${changePct.toFixed(2)}%`}`}
                tone={changeTone}
              />
              <Stat label="Open" value={fmtNumber(stats.open)} />
              <Stat label="High" value={fmtNumber(stats.high)} tone="up" />
              <Stat label="Low" value={fmtNumber(stats.low)} tone="down" />
              <Stat label="Volume" value={fmtCompact(stats.volume)} />
              <Stat label="Turnover" value={fmtCompact(stats.turnover)} />
              <Stat
                label="Transactions"
                value={stats.transactions != null ? fmtNumber(stats.transactions, 0) : "–"}
              />
              <Stat
                label="52W High"
                value={high52 != null ? fmtNumber(high52) : "–"}
                tone="up"
              />
              <Stat
                label="52W Low"
                value={low52 != null ? fmtNumber(low52) : "–"}
                tone="down"
              />
              <Stat
                label={avg120 != null ? "Avg 120D" : "Avg Vol 20D"}
                value={avg120 != null ? fmtNumber(avg120) : rangeStats ? fmtCompact(rangeStats.avgVolume20) : "–"}
              />
            </div>
          )}

          <div className="pro-header__acp">
            {kind === "stock" && (
              <button
                type="button"
                className={`acp-toggle ai-toggle${aiOpen ? " ai-toggle--on" : ""}`}
                onClick={() => setAiOpen((o) => !o)}
                title="AI insight"
              >
                AI
              </button>
            )}
            <button
              type="button"
              className={`ord-toggle${ordersOpen ? " ord-toggle--on" : ""}`}
              onClick={() => setOrdersOpen((o) => !o)}
              title="Order targets"
            >
              TARGETS
            </button>
            <button
              type="button"
              className={`acp-toggle${acpOn ? " acp-toggle--on" : ""}`}
              onClick={toggleAcp}
              title="Toggle ACP pattern overlay"
            >
              ACP
            </button>
            <button
              type="button"
              className={`acp-toggle${anaOpen ? " acp-toggle--on" : ""}`}
              onClick={() => setAnaOpen((o) => !o)}
              title="Technical analysis: score, signals, S/R"
            >
              ANA
            </button>
            <button
              type="button"
              className={`acp-toggle${ewOn ? " acp-toggle--on" : ""}`}
              onClick={toggleEw}
              title="Toggle Elliott Wave count overlay"
            >
              EW
            </button>
            <button
              type="button"
              className="acp-gear"
              onClick={() => setAcpPanelOpen(true)}
              title="ACP settings"
              aria-label="ACP settings"
            >
              ⚙
            </button>
          </div>
        </header>

        <div className="pro-chart-wrap">
          {symbol ? (
            <KlineProChart
              symbol={symbol}
              isIndex={kind === "index"}
              indexNames={indexNames}
              theme={theme}
              onChartReady={setChart}
              onPeriodChange={setPeriod}
            />
          ) : (
            <div className="pro-chart-page__status">
              {loading ? "Loading symbols…" : "No symbols found."}
            </div>
          )}
        </div>
      </main>

      {ordersOpen && (
        <div className="ord-backdrop" onClick={() => setOrdersOpen(false)}>
          <div className="ord-panel-wrap" onClick={(e) => e.stopPropagation()}>
            <OrderPanel symbol={kind === "stock" ? symbol : null} onClose={() => setOrdersOpen(false)} />
          </div>
        </div>
      )}

      {aiOpen && kind === "stock" && (
        <div className="ord-backdrop" onClick={() => setAiOpen(false)}>
          <div className="ai-panel-wrap" onClick={(e) => e.stopPropagation()}>
            <AiPanel mode="symbol" symbol={symbol} onClose={() => setAiOpen(false)} />
          </div>
        </div>
      )}

      {anaOpen && kind === "stock" && (
        <div className="ord-backdrop" onClick={() => setAnaOpen(false)}>
          <div className="an-panel-wrap" onClick={(e) => e.stopPropagation()}>
            <AnalysisPanel symbol={symbol} onClose={() => setAnaOpen(false)} />
          </div>
        </div>
      )}

      {acpPanelOpen && (
        <div className="acp-settings-backdrop" onClick={() => setAcpPanelOpen(false)}>
          <div className="acp-settings-panel" onClick={(e) => e.stopPropagation()}>
            <div className="acp-settings-panel__head">
              <h3 className="acp-settings-panel__title">ACP Detection Settings</h3>
              <button
                type="button"
                className="acp-settings-panel__close"
                onClick={() => setAcpPanelOpen(false)}
                aria-label="Close"
              >
                ×
              </button>
            </div>
            <AcpSettings
              settings={acpSettings}
              onChange={(next) => {
                setAcpSettings(next);
                saveAcpSettings(next);
              }}
            />
          </div>
        </div>
      )}
    </motion.div>
  );
}

export default Charts;
