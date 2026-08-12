import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { ArrowUpRight, DownloadSimple, PencilSimple, Plus, TrashSimple, X } from "@phosphor-icons/react";

import { API_BASE_URL } from "../api/config";
import { useLiveMarket } from "../hooks/useLiveMarket";
import { fmtMoney, fmtNumber, fmtPct } from "../lib/format";

const EMPTY = {
  invested: 0,
  value: 0,
  change: 0,
  change_pct: null,
  day_change: 0,
  date: null,
  holdings: [],
};

function Tone({ value, children }) {
  if (value == null || value === 0) return children;
  return <span className={`mkt-text--${value > 0 ? "up" : "down"}`}>{children}</span>;
}

function StripCell({ label, value, tone, sub }) {
  return (
    <div className="pf-strip__cell">
      <span className="pf-strip__label">{label}</span>
      <span className={`pf-strip__value${tone ? ` pf-strip__value--${tone}` : ""}`}>{value}</span>
      {sub != null && <span className="pf-strip__sub">{sub}</span>}
    </div>
  );
}

function HoldingModal({ open, initial, symbols, onClose, onSave }) {
  const [form, setForm] = useState({
    symbol: "",
    quantity: "",
    avg_price: "",
    buy_date: "",
    note: "",
  });
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setForm({
      symbol: initial?.symbol ?? "",
      quantity: initial ? String(initial.quantity) : "",
      avg_price: initial ? String(initial.avg_price) : "",
      buy_date: initial?.buy_date ?? "",
      note: initial?.note ?? "",
    });
  }, [open, initial]);

  if (!open) return null;

  const canSave =
    form.symbol.trim() && Number(form.quantity) > 0 && Number(form.avg_price) > 0;

  const submit = async () => {
    if (!canSave) return;
    setSaving(true);
    try {
      const payload = {
        symbol: form.symbol.trim().toUpperCase(),
        quantity: Number(form.quantity),
        avg_price: Number(form.avg_price),
        buy_date: form.buy_date || null,
        note: form.note.trim() || null,
      };
      await onSave(payload, initial?.id);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="pf-modal" role="dialog" aria-modal="true" aria-label="Holding">
      <div className="pf-modal__backdrop" onClick={onClose} />
      <motion.div
        className="pf-modal__card"
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: 8 }}
        transition={{ duration: 0.2, ease: [0.23, 1, 0.32, 1] }}
      >
        <div className="pf-modal__head">
          <span className="pf-modal__title">{initial ? "Edit holding" : "Add holding"}</span>
          <button type="button" className="pf-modal__close" onClick={onClose} aria-label="Close">
            <X size={14} />
          </button>
        </div>
        <div className="pf-modal__body">
          <label className="pf-field">
            <span className="pf-field__label">Symbol</span>
            <input
              className="pf-field__input"
              list="pf-symbols"
              value={form.symbol}
              onChange={(e) => setForm({ ...form, symbol: e.target.value.toUpperCase() })}
              placeholder="NABIL"
              autoFocus
            />
            <datalist id="pf-symbols">
              {symbols.map((s) => (
                <option key={s} value={s} />
              ))}
            </datalist>
          </label>
          <div className="pf-modal__row">
            <label className="pf-field">
              <span className="pf-field__label">Quantity</span>
              <input
                className="pf-field__input"
                type="number"
                min="0"
                step="1"
                value={form.quantity}
                onChange={(e) => setForm({ ...form, quantity: e.target.value })}
                placeholder="100"
              />
            </label>
            <label className="pf-field">
              <span className="pf-field__label">Avg. price (Rs.)</span>
              <input
                className="pf-field__input"
                type="number"
                min="0"
                step="0.01"
                value={form.avg_price}
                onChange={(e) => setForm({ ...form, avg_price: e.target.value })}
                placeholder="450.00"
              />
            </label>
          </div>
          <div className="pf-modal__row">
            <label className="pf-field">
              <span className="pf-field__label">Buy date</span>
              <input
                className="pf-field__input"
                type="date"
                value={form.buy_date}
                onChange={(e) => setForm({ ...form, buy_date: e.target.value })}
              />
            </label>
            <label className="pf-field">
              <span className="pf-field__label">Note</span>
              <input
                className="pf-field__input"
                value={form.note}
                onChange={(e) => setForm({ ...form, note: e.target.value })}
                placeholder="optional"
              />
            </label>
          </div>
        </div>
        <div className="pf-modal__foot">
          <button type="button" className="pf-btn pf-btn--ghost" onClick={onClose}>
            Cancel
          </button>
          <button type="button" className="pf-btn pf-btn--primary" onClick={submit} disabled={!canSave || saving}>
            {saving ? "Saving…" : initial ? "Save changes" : "Add holding"}
          </button>
        </div>
      </motion.div>
    </div>
  );
}

function Portfolio() {
  const navigate = useNavigate();
  const { live, liveError } = useLiveMarket({ includeQuotes: true });
  const [data, setData] = useState(EMPTY);
  const [symbols, setSymbols] = useState([]);
  const [loading, setLoading] = useState(true);
  const [modal, setModal] = useState(null);
  const [busy, setBusy] = useState(false);
  const [importMsg, setImportMsg] = useState(null);
  const fileRef = useRef(null);

  useEffect(() => {
    (async () => {
      try {
        const [pf, sym] = await Promise.all([
          fetch(`${API_BASE_URL}/portfolio`),
          fetch(`${API_BASE_URL}/stocks`),
        ]);
        if (pf.ok) setData(await pf.json());
        if (sym.ok) setSymbols(await sym.json());
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const saveHolding = async (payload, id) => {
    setBusy(true);
    try {
      const res = id
        ? await fetch(`${API_BASE_URL}/portfolio/holdings/${id}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          })
        : await fetch(`${API_BASE_URL}/portfolio/holdings`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          });
      if (res.ok) {
        setData(await res.json());
        setModal(null);
      }
    } finally {
      setBusy(false);
    }
  };

  const deleteHolding = async (id) => {
    if (!window.confirm("Remove this holding?")) return;
    const res = await fetch(`${API_BASE_URL}/portfolio/holdings/${id}`, { method: "DELETE" });
    if (res.ok) setData(await res.json());
  };

  const importFile = async (file) => {
    if (!file) return;
    const text = await file.text();
    setBusy(true);
    setImportMsg(null);
    try {
      const res = await fetch(`${API_BASE_URL}/portfolio/import`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ csv: text }),
      });
      if (res.ok) {
        const out = await res.json();
        setData(out.portfolio);
        setImportMsg(`Imported ${out.added} row${out.added === 1 ? "" : "s"}${out.skipped ? `, skipped ${out.skipped}` : ""}`);
      }
    } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const { invested, value, change, change_pct, day_change, date, holdings } = data;
  const totals = useMemo(() => {
    const t = holdings.reduce(
      (acc, h) => ({
        qty: acc.qty + (h.quantity || 0),
        value: acc.value + (h.value || 0),
        change: acc.change + (h.change || 0),
        day_change: acc.day_change + (h.day_change || 0),
      }),
      { qty: 0, value: 0, change: 0, day_change: 0 }
    );
    return { ...t, changePct: invested > 0 ? (t.change / invested) * 100 : null };
  }, [holdings, invested]);

  // Live overlay: where a holding has a live quote, use it for value.
  const liveRows = useMemo(() => {
    if (!live?.quotes) return null;
    const bySymbol = new Map(live.quotes.map((q) => [q.symbol, q]));
    let liveValue = 0;
    let matched = 0;
    const rows = holdings.map((h) => {
      const q = bySymbol.get(h.symbol);
      const price = q?.ltp ?? h.close ?? null;
      if (price == null) return { ...h, livePrice: null, liveValue: null, livePct: null };
      const lv = h.quantity * price;
      liveValue += lv;
      matched += 1;
      return {
        ...h,
        livePrice: price,
        liveValue: lv,
        livePct: q?.change_pct != null ? q.change_pct : null,
      };
    });
    if (matched === 0) return null;
    return { rows, liveValue, delta: liveValue - value };
  }, [live, holdings, value]);

  const liveOn = !liveError && live?.is_open && liveRows;

  const sortedHoldings = useMemo(
    () => [...holdings].sort((a, b) => (b.weight ?? 0) - (a.weight ?? 0)),
    [holdings]
  );

  return (
    <div className="market-page">
      <section className="market-section">
        <div className="market-section__head">
          <div>
            <div className="market-section__title">Portfolio</div>
            <div className="market-section__date">
              {date ? `priced at ${date} close` : "no quote data"} · {holdings.length} position{holdings.length === 1 ? "" : "s"}
              {liveOn && <span className="session-status session-status--open pf-live"><span className="session-status__dot" /> LIVE</span>}
            </div>
          </div>
          <div className="market-chips">
            {importMsg && <span className="pf-import-note">{importMsg}</span>}
            <button type="button" className="mkt-chip" onClick={() => fileRef.current?.click()} disabled={busy}>
              <DownloadSimple size={13} /> Import CSV
            </button>
            <input
              ref={fileRef}
              type="file"
              accept=".csv,text/csv"
              style={{ display: "none" }}
              onChange={(e) => importFile(e.target.files?.[0])}
            />
            <button type="button" className="mkt-chip mkt-chip--active" onClick={() => setModal({})} disabled={busy}>
              <Plus size={13} /> Add holding
            </button>
          </div>
        </div>

        <div className="pf-strip">
          <StripCell label="Invested" value={fmtMoney(invested)} />
          <StripCell
            label="Current value"
            value={fmtMoney(liveOn ? liveRows.liveValue : value)}
            sub={
              liveOn
                ? `live · ${liveRows.delta >= 0 ? "+" : "−"}${fmtMoney(Math.abs(liveRows.delta))} vs close`
                : null
            }
          />
          <StripCell
            label="Unrealized P&L"
            value={`${change >= 0 ? "+" : "−"}${fmtMoney(Math.abs(change))}`}
            tone={change > 0 ? "up" : change < 0 ? "down" : undefined}
            sub={change_pct != null ? fmtPct(change_pct) : null}
          />
          <StripCell
            label="Today"
            value={`${day_change >= 0 ? "+" : "−"}${fmtMoney(Math.abs(day_change))}`}
            tone={day_change > 0 ? "up" : day_change < 0 ? "down" : undefined}
          />
        </div>
      </section>

      <section className="market-section">
        <div className="market-section__head">
          <div className="market-section__title">Holdings</div>
        </div>

        {loading ? (
          <div className="pf-empty">Loading…</div>
        ) : holdings.length === 0 ? (
          <div className="pf-empty">
            <div className="pf-empty__title">No holdings yet</div>
            <p>Add a trade manually, or import a TMS tradebook CSV to get started.</p>
            <div className="pf-empty__actions">
              <button type="button" className="pf-btn pf-btn--primary" onClick={() => setModal({})}>
                <Plus size={13} /> Add holding
              </button>
              <button type="button" className="pf-btn pf-btn--ghost" onClick={() => fileRef.current?.click()}>
                <DownloadSimple size={13} /> Import CSV
              </button>
            </div>
          </div>
        ) : (
          <div className="pf-body">
            <div className="pf-table-wrap pf-table-wrap--main">
              <table className="mkt-table pf-table">
                <thead>
                  <tr>
                    <th>Symbol</th>
                    <th className="pf-num">Qty</th>
                    <th className="pf-num">Avg</th>
                    <th className="pf-num">Last</th>
                    <th className="pf-num">Value</th>
                    <th className="pf-num">P&L</th>
                    <th className="pf-num">Day</th>
                    <th className="pf-num">Weight</th>
                    <th aria-label="actions" />
                  </tr>
                </thead>
                <tbody>
                  {holdings.map((h) => (
                    <tr key={h.id}>
                      <td>
                        <button
                          type="button"
                          className="pf-symbol"
                          onClick={() => navigate(`/chart?symbol=${h.symbol}`)}
                          title="Open chart"
                        >
                          {h.symbol}
                          <ArrowUpRight size={11} />
                        </button>
                        {h.note && <span className="pf-note">{h.note}</span>}
                      </td>
                      <td className="pf-num">{fmtNumber(h.quantity, 0)}</td>
                      <td className="pf-num">{fmtNumber(h.avg_price)}</td>
                      <td className="pf-num">
                        {liveOn && h.livePrice != null ? (
                          <Tone value={h.livePrice - h.close}>
                            {fmtNumber(h.livePrice)}
                            <span className="pf-live-tag">L</span>
                          </Tone>
                        ) : h.close != null ? (
                          fmtNumber(h.close)
                        ) : (
                          "–"
                        )}
                      </td>
                      <td className="pf-num pf-num--strong">{h.value != null ? fmtMoney(h.value) : "–"}</td>
                      <td className="pf-num">
                        <Tone value={h.change}>{h.change != null ? `${h.change >= 0 ? "+" : ""}${fmtMoney(h.change)} · ${fmtPct(h.change_pct)}` : "–"}</Tone>
                      </td>
                      <td className="pf-num">
                        <Tone value={h.day_change}>
                          {h.day_change != null ? `${h.day_change >= 0 ? "+" : ""}${fmtMoney(h.day_change)}` : "–"}
                        </Tone>
                      </td>
                      <td className="pf-num pf-weight">
                        <span className="pf-weight__value">
                          {h.value != null ? fmtNumber(h.weight, 1) : "–"}%
                        </span>
                        <span className="pf-weight__track" aria-hidden="true">
                          <span
                            className="pf-weight__fill"
                            style={{ transform: `scaleX(${h.value != null ? Math.min(1, h.weight / 100) : 0})` }}
                          />
                        </span>
                      </td>
                      <td className="pf-actions">
                        <button type="button" className="pf-icon-btn" onClick={() => setModal({ ...h })} aria-label={`Edit ${h.symbol}`}>
                          <PencilSimple size={13} />
                        </button>
                        <button type="button" className="pf-icon-btn" onClick={() => deleteHolding(h.id)} aria-label={`Remove ${h.symbol}`}>
                          <TrashSimple size={13} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
                {totals && (
                  <tfoot>
                    <tr className="pf-total">
                      <td className="pf-total__label">Total</td>
                      <td className="pf-num">{fmtNumber(totals.qty, 0)}</td>
                      <td className="pf-num">–</td>
                      <td className="pf-num">–</td>
                      <td className="pf-num pf-num--strong">{fmtMoney(totals.value)}</td>
                      <td className="pf-num">
                        <Tone value={totals.change}>
                          {`${totals.change >= 0 ? "+" : ""}${fmtMoney(totals.change)} · ${totals.changePct != null ? fmtPct(totals.changePct) : "–"}`}
                        </Tone>
                      </td>
                      <td className="pf-num">
                        <Tone value={totals.day_change}>
                          {`${totals.day_change >= 0 ? "+" : ""}${fmtMoney(totals.day_change)}`}
                        </Tone>
                      </td>
                      <td className="pf-num">100%</td>
                      <td className="pf-actions" />
                    </tr>
                  </tfoot>
                )}
              </table>
            </div>

            <aside className="pf-rail">
              <div className="pf-panel">
                <div className="pf-panel__head">
                  <span className="pf-panel__title">Allocation</span>
                  <span className="pf-panel__count">{holdings.length} positions</span>
                </div>
                <div className="pf-alloc">
                  {sortedHoldings.map((h) => (
                    <button
                      key={h.id}
                      type="button"
                      className="pf-alloc__row"
                      onClick={() => navigate(`/chart?symbol=${h.symbol}`)}
                      title={`Open ${h.symbol} chart`}
                    >
                      <span className="pf-alloc__sym">{h.symbol}</span>
                      <span className="pf-alloc__bar" aria-hidden="true">
                        <span
                          className="pf-alloc__fill"
                          style={{ transform: `scaleX(${h.value != null ? Math.min(1, (h.weight || 0) / 100) : 0})` }}
                        />
                      </span>
                      <span className="pf-alloc__pct">{h.value != null ? fmtNumber(h.weight, 1) : "–"}%</span>
                    </button>
                  ))}
                </div>
                <div className="pf-panel__foot">
                  <span>Total invested</span>
                  <span className="pf-panel__foot-val">{fmtMoney(invested)}</span>
                </div>
              </div>
            </aside>
          </div>
        )}
      </section>

      <HoldingModal open={modal != null} initial={modal} symbols={symbols} onClose={() => setModal(null)} onSave={saveHolding} />
    </div>
  );
}

export default Portfolio;