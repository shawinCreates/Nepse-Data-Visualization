import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Download, Funnel, MagnifyingGlass } from "@phosphor-icons/react";
import { API_BASE_URL } from "../api/config";
import { fmtNumber } from "../lib/format";

const PRESETS = [
  { id: "all", label: "All symbols" },
  { id: "strong_trend", label: "Strong uptrend" },
  { id: "oversold_bounce", label: "Oversold bounce" },
  { id: "high_volume", label: "High relative volume" },
  { id: "near_52w_high", label: "Near 52-week high" },
  { id: "at_resistance", label: "At resistance" },
  { id: "bearish", label: "Bearish setup" },
];

const LIMIT = 250;

function ScoreBar({ score }) {
  const color = score >= 70 ? "var(--up)" : score >= 45 ? "var(--amber)" : "var(--down)";
  return (
    <div className="scr-score">
      <span className="scr-score__num">{score.toFixed(0)}</span>
      <span className="scr-score__track">
        <span className="scr-score__fill" style={{ width: `${score}%`, background: color }} />
      </span>
    </div>
  );
}

export default function Screener() {
  const navigate = useNavigate();
  const [preset, setPreset] = useState("all");
  const [rows, setRows] = useState(null);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");
    fetch(`${API_BASE_URL}/screener?preset=${preset}&limit=${LIMIT}`)
      .then((res) => {
        if (!res.ok) throw new Error(`API ${res.status}`);
        return res.json();
      })
      .then((data) => {
        if (!cancelled) setRows(data.rows || []);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err.message);
          setRows([]);
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [preset]);

  const filtered = useMemo(() => {
    if (!rows) return [];
    const q = query.trim().toUpperCase();
    return q ? rows.filter((r) => r.symbol.includes(q)) : rows;
  }, [rows, query]);

  const exportCsv = () => {
    const url = `${API_BASE_URL}/screener?preset=${preset}&limit=${LIMIT}&fmt=csv`;
    window.open(url, "_blank");
  };

  return (
    <section className="scr-page">
      <header className="scr-head">
        <div>
          <h1 className="scr-title">Market screener</h1>
          <p className="scr-sub">
            SmartChart Score — transparent trend, momentum, volume &amp; structure factors.
            Scores are descriptive, not predictions.
          </p>
        </div>
        <button type="button" className="scr-csv" onClick={exportCsv}>
          <Download size={16} weight="bold" /> CSV
        </button>
      </header>

      <div className="scr-toolbar">
        <div className="scr-presets" role="tablist" aria-label="Presets">
          <Funnel size={16} className="scr-toolbar__icon" />
          {PRESETS.map((p) => (
            <button
              key={p.id}
              type="button"
              role="tab"
              aria-selected={preset === p.id}
              className={`scr-preset${preset === p.id ? " scr-preset--on" : ""}`}
              onClick={() => setPreset(p.id)}
            >
              {p.label}
            </button>
          ))}
        </div>
        <label className="scr-search">
          <MagnifyingGlass size={15} />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter symbol…"
            aria-label="Filter symbol"
          />
        </label>
      </div>

      <div className="scr-table-wrap">
        {loading ? (
          <p className="scr-empty">Loading screener…</p>
        ) : error ? (
          <p className="scr-empty scr-empty--err">{error}</p>
        ) : filtered.length === 0 ? (
          <p className="scr-empty">No symbols match this preset.</p>
        ) : (
          <table className="scr-table">
            <thead>
              <tr>
                <th>Symbol</th>
                <th>Price (Rs)</th>
                <th>Chg %</th>
                <th>Score</th>
                <th>RSI</th>
                <th>ADX</th>
                <th>RVOL</th>
                <th>52W pos</th>
                <th>Rating</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((r) => (
                <tr key={r.symbol} onClick={() => navigate(`/chart?symbol=${r.symbol}&kind=stock`)}>
                  <td className="scr-sym">{r.symbol}</td>
                  <td>{r.close != null ? fmtNumber(r.close) : "–"}</td>
                  <td className={r.change_pct != null && r.change_pct >= 0 ? "mkt-text--up" : "mkt-text--down"}>
                    {r.change_pct != null ? `${r.change_pct >= 0 ? "+" : ""}${r.change_pct.toFixed(2)}%` : "–"}
                  </td>
                  <td><ScoreBar score={r.score} /></td>
                  <td>{r.rsi != null ? r.rsi.toFixed(1) : "–"}</td>
                  <td>{r.adx != null ? r.adx.toFixed(1) : "–"}</td>
                  <td>{r.rvol20 != null ? `${r.rvol20.toFixed(2)}x` : "–"}</td>
                  <td>{r.dist_52w_pct != null ? `${r.dist_52w_pct.toFixed(0)}%` : "–"}</td>
                  <td>
                    <span className={`scr-rating scr-rating--${(r.rating || "").toLowerCase().replace(" ", "-")}`}>
                      {r.rating}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </section>
  );
}