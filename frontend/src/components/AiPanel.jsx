import { useEffect, useRef, useState } from "react";
import { ArrowClockwise, Sparkle, X } from "@phosphor-icons/react";

import { API_BASE_URL } from "../api/config";

/* Tiny markdown-ish renderer: headings, bold, bullets, paragraphs. */
function MdText({ text }) {
  const lines = text.split("\n").filter((l) => l.trim() !== "");
  return (
    <div className="ai-text">
      {lines.map((line, i) => {
        if (line.startsWith("### ")) return <h4 key={i}>{line.slice(4)}</h4>;
        if (line.startsWith("## ")) return <h4 key={i}>{line.slice(3)}</h4>;
        if (line.startsWith("# ")) return <h4 key={i}>{line.slice(2)}</h4>;
        if (line.startsWith("- ") || line.startsWith("* ")) {
          return (
            <p key={i} className="ai-text__bullet">
              <span className="ai-text__dot" />
              {line.slice(2)}
            </p>
          );
        }
        return <p key={i}>{line}</p>;
      })}
    </div>
  );
}

export default function AiPanel({ mode, symbol, onClose }) {
  const [state, setState] = useState({ status: "loading", text: "", message: "" });
  const runIdRef = useRef(0);

  useEffect(() => {
    let cancelled = false;
    const runId = ++runIdRef.current;
    setState({ status: "loading", text: "", message: "" });
    (async () => {
      try {
        const base = mode === "symbol" ? `${API_BASE_URL}/ai/insights/${encodeURIComponent(symbol)}` : mode === "portfolio" ? `${API_BASE_URL}/ai/portfolio` : `${API_BASE_URL}/ai/market-digest`;
        const res = await fetch(base, { method: mode === "digest" ? "GET" : "POST" });
        const data = await res.json();
        if (cancelled || runId !== runIdRef.current) return;
        if (data.available && data.text) {
          setState({ status: "done", text: data.text, message: "" });
        } else {
          setState({ status: "error", text: "", message: data.message || "AI unavailable." });
        }
      } catch {
        if (!cancelled && runId === runIdRef.current) {
          setState({ status: "error", text: "", message: "Could not reach the AI service." });
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [mode, symbol]);

  const retry = () => {
    const runId = ++runIdRef.current;
    setState({ status: "loading", text: "", message: "" });
    (async () => {
      try {
        const base = mode === "symbol" ? `${API_BASE_URL}/ai/insights/${encodeURIComponent(symbol)}?refresh=1` : mode === "portfolio" ? `${API_BASE_URL}/ai/portfolio?refresh=1` : `${API_BASE_URL}/ai/market-digest?refresh=1`;
        const res = await fetch(base, { method: mode === "digest" ? "GET" : "POST" });
        const data = await res.json();
        if (runId !== runIdRef.current) return;
        if (data.available && data.text) setState({ status: "done", text: data.text });
        else setState({ status: "error", text: "", message: data.message || "AI unavailable." });
      } catch {
        if (runId === runIdRef.current) setState({ status: "error", text: "", message: "Could not reach the AI service." });
      }
    })();
  };

  const title =
    mode === "symbol" ? `AI insight · ${symbol}` : mode === "portfolio" ? "AI portfolio notes" : "AI market digest";

  return (
    <div className="ai-drawer">
      <div className="ord-panel__head">
        <span className="ord-panel__title">{title}</span>
        <button type="button" className="ord-panel__close" onClick={onClose} aria-label="Close">
          <X size={13} />
        </button>
      </div>
      <div className="ord-panel__body">
        {state.status === "loading" && (
          <div className="ai-state">
            <Sparkle className="ai-state__spin" size={16} />
            <p>Building an insight from the latest data…</p>
          </div>
        )}
        {state.status === "error" && (
          <div className="ai-state ai-state--error">
            <p>{state.message}</p>
            <p className="ai-state__hint">
              Add <code>GEMINI_API_KEY</code> to <code>.env</code> to enable AI features.
            </p>
          </div>
        )}
        {state.status === "done" && (
          <>
            <div className="ai-cached">
              <MdText text={state.text} />
            </div>
            <button type="button" className="ai-refresh" onClick={retry}>
              <ArrowClockwise size={11} /> Regenerate fresh
            </button>
            <p className="ord-panel__hint">
              AI text is an observation of the numbers shown, not a recommendation or prediction.
            </p>
          </>
        )}
      </div>
    </div>
  );
}