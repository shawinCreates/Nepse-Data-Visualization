import { useEffect, useRef, useState } from "react";
import { API_BASE_URL } from "../api/config";
import { fmtNumber } from "../lib/format";

const FACTOR_META = [
  { key: "trend", label: "Trend" },
  { key: "momentum", label: "Momentum" },
  { key: "volume", label: "Volume" },
  { key: "structure", label: "Structure" },
];

function factorColor(v) {
  if (v == null) return "var(--panel-2)";
  return v >= 65 ? "var(--up)" : v >= 45 ? "#c9a227" : "var(--down)";
}

function SignalRow({ s }) {
  const tone = s.direction === "bullish" ? "up" : s.direction === "bearish" ? "down" : "";
  return (
    <li className="an-signal">
      <span className={`an-signal__dot${tone ? ` an-signal__dot--${tone}` : ""}`} aria-hidden="true" />
      <div className="an-signal__main">
        <div className="an-signal__head">
          <span className="an-signal__name">{s.name}</span>
          <span className="an-signal__conf">{Math.round(s.confidence * 100)}%</span>
        </div>
        <p className="an-signal__rules">{s.rules.join(" · ")}</p>
      </div>
    </li>
  );
}

export default function AnalysisPanel({ symbol, onClose }) {
  const [state, setState] = useState({ status: "loading", data: null, error: "" });
  const runRef = useRef(0);

  useEffect(() => {
    if (!symbol) return;
    const run = ++runRef.current;
    setState({ status: "loading", data: null, error: "" });
    fetch(`${API_BASE_URL}/analysis/${encodeURIComponent(symbol)}`)
      .then((res) => {
        if (!res.ok) throw new Error(`API ${res.status}`);
        return res.json();
      })
      .then((data) => {
        if (run === runRef.current) {
          setState(data.error ? { status: "error", data: null, error: data.error } : { status: "done", data, error: "" });
        }
      })
      .catch((err) => {
        if (run === runRef.current) setState({ status: "error", data: null, error: err.message });
      });
  }, [symbol]);

  const { status, data, error } = state;

  return (
    <aside className="an-panel" role="dialog" aria-label="Technical analysis">
      <header className="an-head">
        <span className="an-head__title">
          {symbol} <span className="an-head__sub">analysis</span>
        </span>
        <button type="button" className="an-close" onClick={onClose} aria-label="Close analysis" title="Close">
          ×
        </button>
      </header>

      {status === "loading" && <p className="an-state">Loading analysis…</p>}
      {status === "error" && <p className="an-state an-state--err">{error}</p>}

      {status === "done" && data && (
        <div className="an-body">
          <section className="an-section">
            <div className="an-score-head">
              <span
                className="an-score"
                style={{ background: factorColor(data.score.score) }}
              >
                {data.score.score.toFixed(0)}
              </span>
              <span className="an-rating">{data.rating}</span>
            </div>
            <p className="an-note">
              Composite of disclosed factors — weighted
              {Object.entries(data.score.weights)
                .map(([k, w]) => ` ${FACTOR_META.find((f) => f.key === k)?.label.toLowerCase()} ${Math.round(w * 100)}%`)
                .join(",")}
              . Descriptive, not a prediction.
            </p>
            <div className="an-factors">
              {FACTOR_META.map(({ key, label }) => {
                const v = data.score.factors[key];
                return (
                  <div key={key} className="an-factor">
                    <span className="an-factor__label">{label}</span>
                    <div className="an-factor__track">
                      <span
                        className="an-factor__fill"
                        style={{
                          transform: `scaleX(${v != null ? v / 100 : 0})`,
                          transformOrigin: "left",
                          background: factorColor(v),
                        }}
                      />
                    </div>
                    <span className="an-factor__val">{v != null ? Math.round(v) : "–"}</span>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="an-section">
            <h4 className="an-h">Entry risk</h4>
            <dl className="an-grid">
              <div className="an-grid__cell">
                <dt>Volatility</dt>
                <dd>{data.entry_risk.volatility_pct != null ? `${data.entry_risk.volatility_pct}% ATR` : "–"}</dd>
              </div>
              <div className="an-grid__cell">
                <dt>To resistance</dt>
                <dd>{data.entry_risk.distance_to_resistance_pct != null ? `${data.entry_risk.distance_to_resistance_pct}%` : "–"}</dd>
              </div>
              <div className="an-grid__cell">
                <dt>To support</dt>
                <dd>{data.entry_risk.distance_to_support_pct != null ? `${data.entry_risk.distance_to_support_pct}%` : "–"}</dd>
              </div>
              <div className="an-grid__cell">
                <dt>Level</dt>
                <dd>{data.entry_risk.risk_label}</dd>
              </div>
            </dl>
          </section>

          <section className="an-section">
            <h4 className="an-h">Support / resistance</h4>
            <dl className="an-grid">
              <div className="an-grid__cell">
                <dt>Support</dt>
                <dd>{data.sr.support != null ? fmtNumber(data.sr.support) : "–"}</dd>
              </div>
              <div className="an-grid__cell">
                <dt>Resistance</dt>
                <dd>{data.sr.resistance != null ? fmtNumber(data.sr.resistance) : "–"}</dd>
              </div>
            </dl>
          </section>

          {data.signals.length > 0 && (
            <section className="an-section">
              <h4 className="an-h">Signals</h4>
              <ul className="an-signals">
                {data.signals.map((s) => (
                  <SignalRow key={s.id} sig={s} />
                ))}
              </ul>
            </section>
          )}

          <section className="an-section an-section--snapshot">
            <h4 className="an-h">Indicators</h4>
            <dl className="an-grid an-grid--2col">
              {[
                ["RSI(14)", data.indicators.rsi],
                ["Stoch %K", data.indicators.stoch_k],
                ["ADX", data.indicators.adx],
                ["DI+ / DI−", data.indicators.di_plus != null && data.indicators.di_minus != null ? `${data.indicators.di_plus.toFixed(0)} / ${data.indicators.di_minus.toFixed(0)}` : null],
                ["RVOL(20)", data.indicators.rvol20],
                ["MFI(14)", data.indicators.mfi],
                ["MACD hist", data.indicators.macd_hist],
                ["Bollinger width", data.indicators.bb_width],
              ].map(([label, v]) => (
                <div key={label} className="an-grid__cell">
                  <dt>{label}</dt>
                  <dd>{v != null ? (typeof v === "number" ? v.toFixed(2) : v) : "–"}</dd>
                </div>
              ))}
            </dl>
            {data.indicators.circuit_locked && (
              <p className="an-notice">latest bar is circuit-locked (H=L=C)</p>
            )}
          </section>
        </div>
      )}
    </aside>
  );
}
