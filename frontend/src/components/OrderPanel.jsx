import { useCallback, useEffect, useState } from "react";
import { Check, Copy, Plus, TrashSimple, X } from "@phosphor-icons/react";

import { API_BASE_URL } from "../api/config";
import { fmtNumber } from "../lib/format";

export default function OrderPanel({ symbol, onClose }) {
  const [alerts, setAlerts] = useState([]);
  const [form, setForm] = useState({
    side: "buy",
    target_price: "",
    quantity: "",
    near_pct: "1",
  });
  const [busy, setBusy] = useState(false);
  const [card, setCard] = useState(null);
  const [copied, setCopied] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/orders/alerts`);
      if (res.ok) setAlerts(await res.json());
    } catch {
      /* keep last state */
    }
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, 20_000);
    return () => clearInterval(timer);
  }, [load]);

  const create = async () => {
    const price = Number(form.target_price);
    const qty = form.quantity ? Number(form.quantity) : null;
    if (!price || price <= 0) return;
    setBusy(true);
    try {
      const res = await fetch(`${API_BASE_URL}/orders/alerts`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          symbol: (form.symbol || symbol || "").toUpperCase(),
          side: form.side,
          target_price: price,
          quantity: qty,
          near_pct: Number(form.near_pct) || 1,
        }),
      });
      if (res.ok) setAlerts(await res.json());
    } finally {
      setBusy(false);
    }
  };

  const updateStatus = async (id, status) => {
    const res = await fetch(`${API_BASE_URL}/orders/alerts/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    });
    if (res.ok) setAlerts(await res.json());
  };

  const remove = async (id) => {
    if (!window.confirm("Remove this target?")) return;
    const res = await fetch(`${API_BASE_URL}/orders/alerts/${id}`, { method: "DELETE" });
    if (res.ok) setAlerts(await res.json());
  };

  const showCard = async (id) => {
    const res = await fetch(`${API_BASE_URL}/orders/alerts/${id}/card`);
    if (res.ok) {
      setCard(await res.json());
      setCopied(false);
    }
  };

  const copyCard = async () => {
    if (!card) return;
    try {
      await navigator.clipboard.writeText(card.text);
      setCopied(true);
    } catch {
      /* clipboard unavailable */
    }
  };

  return (
    <div className="ord-panel">
      <div className="ord-panel__head">
        <span className="ord-panel__title">Order targets</span>
        <button type="button" className="ord-panel__close" onClick={onClose} aria-label="Close">
          <X size={13} />
        </button>
      </div>

      <div className="ord-panel__body">
        <div className="ord-panel__form">
          <label className="ord-field">
            <span className="ord-field__label">Symbol</span>
            <input
              className="ord-field__input"
              value={(form.symbol ?? symbol ?? "").toUpperCase()}
              onChange={(e) => setForm({ ...form, symbol: e.target.value.toUpperCase() })}
              placeholder={symbol || "NABIL"}
            />
          </label>
          <div className="ord-panel__grid2">
            <label className="ord-field">
              <span className="ord-field__label">Side</span>
              <select
                className="ord-field__input"
                value={form.side}
                onChange={(e) => setForm({ ...form, side: e.target.value })}
              >
                <option value="buy">Buy</option>
                <option value="sell">Sell</option>
              </select>
            </label>
            <label className="ord-field">
              <span className="ord-field__label">Target (Rs.)</span>
              <input
                className="ord-field__input"
                type="number"
                min="0"
                step="0.01"
                value={form.target_price}
                onChange={(e) => setForm({ ...form, target_price: e.target.value })}
                placeholder="450.00"
              />
            </label>
          </div>
          <div className="ord-panel__side2">
            <label className="ord-field">
              <span className="ord-field__label">Qty (optional)</span>
              <input
                className="ord-field__input"
                type="number"
                min="0"
                step="1"
                value={form.quantity}
                onChange={(e) => setForm({ ...form, quantity: e.target.value })}
                placeholder="100"
              />
            </label>
            <label className="ord-field">
              <span className="ord-field__label">Near (%)</span>
              <input
                className="ord-field__input"
                type="number"
                min="0"
                max="10"
                step="0.5"
                value={form.near_pct}
                onChange={(e) => setForm({ ...form, near_pct: e.target.value })}
                title="Trigger when the closing price comes within this % of the target"
              />
            </label>
          </div>
          <button
            type="button"
            className="ord-btn ord-btn--primary"
            onClick={create}
            disabled={busy || !Number(form.target_price)}
          >
            <Plus size={12} /> Set target
          </button>
          <p className="ord-panel__hint">
            Evaluated at the latest daily close. When the price reaches the
            target, the app will alert you with a pre-filled TMS order card.
          </p>
        </div>

        <div className="ord-panel__list">
          <div className="ord-panel__list-head">Targets</div>
          {alerts.length === 0 ? (
            <div className="ord-panel__empty">No targets set.</div>
          ) : (
            alerts.map((a) => (
              <div key={a.id} className={`ord-row ord-row--${a.status}`}>
                <div className="ord-row__main">
                  <span className="ord-row__sym">{a.symbol}</span>
                  <span className={`ord-row__side ord-row__side--${a.side === "buy" ? "up" : "down"}`}>
                    {a.side.toUpperCase()}
                  </span>
                  <span className="ord-row__target">{fmtNumber(a.target_price)}</span>
                  {a.quantity != null && <span className="ord-row__qty">×{fmtNumber(a.quantity, 0)}</span>}
                </div>
                <div className="ord-row__sub">
                  {a.status === "triggered" ? (
                    <>
                      <span className="ord-row__hit">hit at {fmtNumber(a.trigger_price)}</span>
                      <button type="button" className="ord-link" onClick={() => showCard(a.id)}>
                        Order card
                      </button>
                      <button type="button" className="ord-link" onClick={() => updateStatus(a.id, "active")}>
                        Re-arm
                      </button>
                    </>
                  ) : a.status === "active" ? (
                    <>
                      <span className="ord-row__dist">
                        {a.distance_pct != null
                          ? `${a.distance_pct >= 0 ? "+" : ""}${a.distance_pct.toFixed(1)}% from ${a.close != null ? fmtNumber(a.close) : "–"}`
                          : "no quote"}
                      </span>
                      <button type="button" className="ord-link" onClick={() => updateStatus(a.id, "dismissed")}>
                        Dismiss
                      </button>
                    </>
                  ) : (
                    <span className="ord-row__dist">dismissed · </span>
                  )}
                  {a.status === "dismissed" && (
                    <button type="button" className="ord-link" onClick={() => updateStatus(a.id, "active")}>
                      Re-arm
                    </button>
                  )}
                  <button type="button" className="ord-link ord-link--danger" onClick={() => remove(a.id)} aria-label={`Remove ${a.symbol}`}>
                    <TrashSimple size={11} />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      {card && (
        <div className="pf-modal" role="dialog" aria-modal="true" aria-label="Order card">
          <div className="pf-modal__backdrop" onClick={() => setCard(null)} />
          <div className="pf-modal__card ord-card">
            <div className="pf-modal__head">
              <span className="pf-modal__title">TMS order card · {card.symbol}</span>
              <button type="button" className="pf-modal__close" onClick={() => setCard(null)} aria-label="Close">
                <X size={14} />
              </button>
            </div>
            <div className="pf-modal__body">
              <pre className="ord-card__text">{card.text}</pre>
              <div className="ord-card__bar">
                <span className="ord-card__meta">
                  {card.side.toUpperCase()} {fmtNumber(card.price)} · est. total Rs {fmtNumber(card.total, 0)}
                </span>
                <button type="button" className="ord-btn ord-btn--primary" onClick={copyCard}>
                  {copied ? <Check size={13} /> : <Copy size={13} />} {copied ? "Copied" : "Copy order"}
                </button>
              </div>
              <p className="ord-panel__hint">
                Paste into your broker TMS, verify the values, and submit manually.
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}