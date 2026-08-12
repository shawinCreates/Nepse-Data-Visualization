import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { motion } from "framer-motion";

import KlineProChart from "../components/KlineProChart";
import AnalysisPanel from "../components/AnalysisPanel";
import OrderPanel from "../components/OrderPanel";
import AcpSettings from "../components/KlineProChart/AcpSettings";
import {
  PATTERN_INTERVALS,
  clearPatternOverlays,
  loadAcpSettings,
  renderPatternOverlays,
  saveAcpSettings,
} from "../components/KlineProChart/patternOverlays";
import {
  isIndicatorOn,
  onIndicatorToggle,
} from "../components/KlineProChart/proChartBridge";
import { getFullBars } from "../components/KlineProChart/proDatafeed";
import ChartSearch from "../components/ChartSearch";
import { useLiveMarket } from "../hooks/useLiveMarket";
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
  const { live } = useLiveMarket({ includeQuotes: true });
  const persisted = useMemo(loadPersisted, []);
  const [symbols, setSymbols] = useState([]);
  const [indexNames, setIndexNames] = useState([]);
  const [catalog, setCatalog] = useState([]);
  const [indexQuotes, setIndexQuotes] = useState({});
  const [quotes, setQuotes] = useState({});
  const [visibleCount, setVisibleCount] = useState(INITIAL_LOAD);
  const [symbol, setSymbol] = useState("");
  const [kind, setKind] = useState("index");
  const [stats, setStats] = useState(null);
  const [rangeStats, setRangeStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [searchParams] = useSearchParams();
  const [chart, setChart] = useState(null);
  const [period, setPeriod] = useState("day");
  const [ordersOpen, setOrdersOpen] = useState(false);
  const [anaOpen, setAnaOpen] = useState(false);
  const [acpOn, setAcpOn] = useState(false);
  const [acpSettings, setAcpSettings] = useState(() => loadAcpSettings());
  const [acpPanelOpen, setAcpPanelOpen] = useState(false);
  const prevCloseIdRef = useRef(null);

  useEffect(() => {
    (async () => {
      try {
        const [symbolsRes, quotesRes, indicesRes, catalogRes] = await Promise.all([
          fetch(`${API_BASE_URL}/stocks`),
          fetch(`${API_BASE_URL}/stocks/latest`),
          fetch(`${API_BASE_URL}/market/indices/summary`),
          fetch(`${API_BASE_URL}/securities`),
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
        let catalogList = [];
        if (catalogRes.ok) catalogList = await catalogRes.json();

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
        if (Array.isArray(catalogList) && catalogList.length > 0) {
          setCatalog(catalogList);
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
              volume: last.volume,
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
    // stand-in whose toggle drives the pattern overlay renderer.
    setAcpOn(isIndicatorOn(chart, "ACP"));
    const unsubscribe = onIndicatorToggle((on) => setAcpOn(on));
    return unsubscribe;
  }, [chart]);

  useEffect(() => {
    if (!chart) return;
    if (!acpOn) {
      clearPatternOverlays(chart);
      return;
    }
    renderPatternOverlays(chart, {
      symbol,
      interval: PATTERN_INTERVALS[period] || "1D",
      theme,
      settings: acpSettings,
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chart, acpOn, symbol, period, theme, acpSettings]);

  const toggleAcp = () => {
    if (!chart) return;
    if (acpOn) {
      chart.removeIndicator("candle_pane", "ACP");
      setAcpOn(false);
    } else {
      chart.createIndicator({ name: "ACP" });
      setAcpOn(true);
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

  const filtered = useMemo(() => symbols, [symbols]);

  const filteredIndexes = useMemo(() => indexNames, [indexNames]);

  // Live index/movers preview while the market is open (recorded summary
  // still drives turnover/volume, which the live feed does not carry).
  const liveQuotesMap = useMemo(() => {
    const map = {};
    for (const q of live?.quotes || []) map[q.symbol] = q;
    return map;
  }, [live]);

  const liveIdx = useMemo(() => {
    const map = {};
    for (const idx of live?.index || []) map[idx.name] = idx;
    const stocks = { ...liveQuotesMap };
    for (const q of live?.top?.gainers || []) stocks[q.symbol] = q;
    for (const q of live?.top?.losers || []) stocks[q.symbol] = q;
    for (const q of live?.top?.turnover || []) stocks[q.symbol] = q;
    for (const q of live?.top?.volume || []) stocks[q.symbol] = q;
    return { index: map, stocks };
  }, [live, liveQuotesMap]);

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
        <ChartSearch
          catalog={catalog}
          quotes={quotes}
          indexQuotes={indexQuotes}
          liveQuotes={liveQuotesMap}
          liveIdx={liveIdx}
          onSelect={({ symbol: sym, kind: k }) => {
            setSymbol(sym);
            setKind(k);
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
                    const lq = liveIdx.index[name];
                    const pct = lq?.change_pct ?? q?.percent_change;
                    const liveNow = lq?.change_pct != null;
                    const qTone = pct == null ? "" : pct > 0 ? "up" : pct < 0 ? "down" : "flat";
                    return (
                      <button
                        key={name}
                        type="button"
                        className={`pro-watchlist__item pro-watchlist__item--index${symbol === name ? " pro-watchlist__item--active" : ""}`}
                        onClick={() => {
                          setSymbol(name);
                          setKind("index");
                        }}
                      >
                        <span className="pro-watchlist__ticker">{name}</span>
                        <span className={`pro-watchlist__change pro-watchlist__change--${qTone}`}>
                          {liveNow && (
                            <span className="pro-watchlist__live" title="Live value">
                              {fmtNumber(lq.value)}
                            </span>
                          )}
                          {pct == null
                            ? ""
                            : `${pct >= 0 ? "+" : ""}${pct.toFixed(2)}%`}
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
        {kind === "stock" && filtered.length > visibleCount && (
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
              <Stat label="Close" value={fmtNumber(stats.close)} tone={changeTone} />
              <Stat
                label="Change"
                value={`${changePct == null ? "–" : `${changePct >= 0 ? "+" : ""}${changePct.toFixed(2)}%`}`}
                tone={changeTone}
              />
              {stats.open != null && <Stat label="Open" value={fmtNumber(stats.open)} />}
              {stats.high != null && <Stat label="High" value={fmtNumber(stats.high)} tone="up" />}
              {stats.low != null && <Stat label="Low" value={fmtNumber(stats.low)} tone="down" />}
              {stats.volume != null && <Stat label="Volume" value={fmtCompact(stats.volume)} />}
              {stats.turnover != null && <Stat label="Turnover" value={fmtCompact(stats.turnover)} />}
              {stats.transactions != null && (
                <Stat label="Transactions" value={fmtNumber(stats.transactions, 0)} />
              )}
              {high52 != null && <Stat label="52W High" value={fmtNumber(high52)} tone="up" />}
              {low52 != null && <Stat label="52W Low" value={fmtNumber(low52)} tone="down" />}
              {(avg120 != null || rangeStats?.avgVolume20 != null) && (
                <Stat
                  label={avg120 != null ? "Avg 120D" : "Avg Vol 20D"}
                  value={avg120 != null ? fmtNumber(avg120) : fmtCompact(rangeStats.avgVolume20)}
                />
              )}
            </div>
          )}

<div className="pro-header__tools">
              {kind === "stock" && (
                <button
                  type="button"
                  className={`pro-tool-btn${ordersOpen ? " pro-tool-btn--on" : ""}`}
                  onClick={() => setOrdersOpen((o) => !o)}
                  aria-expanded={ordersOpen}
                  aria-pressed={ordersOpen}
                  title="Open order target panel"
                >
                  TARGETS
                </button>
              )}
              <button
                type="button"
                className={`pro-tool-btn${anaOpen ? " pro-tool-btn--on" : ""}`}
                onClick={() => setAnaOpen((o) => !o)}
                aria-expanded={anaOpen}
                aria-pressed={anaOpen}
                title="Open analysis panel: score, signals, S/R"
              >
                Analysis Panel
              </button>

              <button
                type="button"
                className={`pro-tool-btn${acpOn ? " pro-tool-btn--on" : ""}`}
                onClick={toggleAcp}
                aria-pressed={acpOn}
                title="Toggle Auto Chart Pattern overlay"
              >
                ACP
              </button>
              <button
                type="button"
                className="pro-tool-btn pro-tool-btn--gear"
                onClick={() => setAcpPanelOpen(true)}
                title="ACP settings"
                aria-label="ACP settings"
              >
                ⚙
              </button>

              <span className="pro-tools__divider" aria-hidden="true" />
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

      {anaOpen && (
        <div className="ord-backdrop" onClick={() => setAnaOpen(false)}>
          <div className="an-panel-wrap" onClick={(e) => e.stopPropagation()}>
            <AnalysisPanel symbol={symbol} onClose={() => setAnaOpen(false)} />
          </div>
        </div>
      )}

      {acpPanelOpen && (
        <div className="ord-backdrop" onClick={() => setAcpPanelOpen(false)}>
          <div className="acp-settings-panel" onClick={(e) => e.stopPropagation()}>
            <div className="acp-settings-panel__head">
              <h3 className="acp-settings-panel__title">ACP Detection Settings</h3>
              <button
                type="button"
                className="acp-settings-panel__close"
                onClick={() => setAcpPanelOpen(false)}
                aria-label="Close ACP settings"
              >
                ×
              </button>
            </div>
            <div className="acp-settings-panel__body">
              <AcpSettings
                settings={acpSettings}
                onChange={(next) => {
                  setAcpSettings(next);
                  saveAcpSettings(next);
                }}
              />
            </div>
          </div>
        </div>
      )}
    </motion.div>
  );
}

export default Charts;
