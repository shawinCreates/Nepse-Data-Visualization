import { useEffect, useMemo, useRef, useState } from "react";

import { fmtCompact, fmtNumber } from "../lib/format";

const RECENTS_KEY = "smartchart.search.recents";
const RECENTS_MAX = 8;
const MAX_RESULTS = 50;

function loadRecents() {
  try {
    const raw = localStorage.getItem(RECENTS_KEY);
    const list = raw ? JSON.parse(raw) : [];
    return Array.isArray(list) ? list : [];
  } catch {
    return [];
  }
}

function score(entry, q) {
  const sym = entry.symbol.toUpperCase();
  const qU = q.trim().toUpperCase();
  if (!qU) return 0;
  if (sym === qU) return 1000;
  if (sym.startsWith(qU)) return 900 - sym.length;
  const symIdx = sym.indexOf(qU);
  if (symIdx >= 0) return 600 - symIdx;
  const name = String(entry.name || "").toUpperCase();
  const nameIdx = name.indexOf(qU);
  if (nameIdx >= 0) return 400 - nameIdx;
  const sector = String(entry.sector || "").toUpperCase();
  if (sector.indexOf(qU) >= 0) return 150;
  const tokens = qU.split(/\s+/);
  if (
    tokens.length > 1 &&
    tokens.every((t) => sym.includes(t) || name.includes(t))
  ) {
    return 200;
  }
  return 0;
}

const CATEGORY_LABEL = {
  stock: "STOCK",
  index: "INDEX",
  subindex: "SECTOR",
};

function ResultRow({ entry, preview, active, onHover, onPick }) {
  const { symbol, category } = entry;
  const tone =
    preview == null || preview.pct == null
      ? "flat"
      : preview.pct > 0
        ? "up"
        : preview.pct < 0
          ? "down"
          : "flat";
  return (
    <button
      type="button"
      className={`pro-search-item${active ? " pro-search-item--active" : ""}`}
      onMouseEnter={onHover}
      onClick={onPick}
    >
      <span className={`pro-search-item__badge pro-search-item__badge--${category}`}>
        {CATEGORY_LABEL[category] ?? category}
      </span>
      <span className="pro-search-item__main">
        <span className="pro-search-item__symbol">{symbol}</span>
      </span>
      {preview && preview.value != null && (
        <span className="pro-search-item__quote">
          <span className="pro-search-item__value">{fmtNumber(preview.value)}</span>
          <span className={`pro-search-item__pct pro-search-item__pct--${tone}`}>
            {preview.pct == null
              ? "–"
              : `${preview.pct >= 0 ? "+" : ""}${preview.pct.toFixed(2)}%`}
          </span>
        </span>
      )}
    </button>
  );
}

/**
 * Advanced symbol search: fuzzy match over the full securities catalog
 * (stocks + indices + sectors), keyboard navigation, recents, and live
 * price/change previews. Results render in place of the watchlist.
 */
export default function ChartSearch({
  catalog,
  quotes,
  indexQuotes,
  liveQuotes,
  liveIdx,
  onSelect,
}) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [recents, setRecents] = useState(loadRecents);
  const inputRef = useRef(null);
  const rootRef = useRef(null);

  const q = query.trim();

  const results = useMemo(() => {
    const stocks = [];
    const others = [];
    for (const entry of catalog || []) {
      const s = score(entry, q);
      if (s <= 0) continue;
      (entry.category === "stock" ? stocks : others).push({ ...entry, score: s });
    }
    const byScore = (a, b) =>
      b.score - a.score || a.symbol.localeCompare(b.symbol);
    stocks.sort(byScore);
    others.sort(byScore);
    const flat = [...stocks, ...others].slice(0, MAX_RESULTS);
    return {
      stocks: flat.filter((e) => e.category === "stock"),
      others: flat.filter((e) => e.category !== "stock"),
      all: flat,
    };
  }, [catalog, q]);

  const previewFor = (entry) => {
    const { symbol, category } = entry;
    if (category === "stock") {
      const live = liveQuotes?.[symbol];
      const rec = quotes?.[symbol];
      return {
        value: live?.ltp ?? rec?.close ?? rec?.ltp ?? null,
        pct: live?.change_pct ?? rec?.change_pct ?? null,
      };
    }
    const live = liveIdx?.index?.[symbol];
    const rec = indexQuotes?.[symbol];
    return {
      value: live?.value ?? rec?.close ?? null,
      pct: live?.change_pct ?? rec?.percent_change ?? null,
    };
  };

  const pick = (entry) => {
    onSelect({ symbol: entry.symbol, kind: entry.category === "stock" ? "stock" : "index" });
    setRecents((prev) => {
      const next = [
        { symbol: entry.symbol, kind: entry.category === "stock" ? "stock" : "index", name: entry.name },
        ...prev.filter((r) => r.symbol !== entry.symbol),
      ].slice(0, RECENTS_MAX);
      try {
        localStorage.setItem(RECENTS_KEY, JSON.stringify(next));
      } catch {
        /* ignore persistence errors */
      }
      return next;
    });
    setOpen(false);
    setActive(-1);
    setQuery("");
    inputRef.current?.blur();
  };

  const onKeyDown = (e) => {
    const items = results.all;
    if (!open || items.length === 0) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        setOpen(true);
        setActive(0);
      }
      return;
    }
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((i) => (i + 1) % items.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => (i - 1 + items.length) % items.length);
    } else if (e.key === "Enter") {
      e.preventDefault();
      const target = items[active >= 0 ? active : 0];
      if (target) pick(target);
    } else if (e.key === "Escape") {
      e.preventDefault();
      setOpen(false);
      setActive(-1);
      inputRef.current?.blur();
    }
  };

  useEffect(() => {
    const onDocDown = (e) => {
      if (rootRef.current && !rootRef.current.contains(e.target)) {
        setOpen(false);
        setActive(-1);
      }
    };
    document.addEventListener("mousedown", onDocDown);
    return () => document.removeEventListener("mousedown", onDocDown);
  }, []);

  const showRecents = !q && recents.length > 0 && open;
  const showResults = q !== "" || showRecents;

  return (
    <div className="pro-search-combo" ref={rootRef}>
      <input
        ref={inputRef}
        className="pro-search"
        type="search"
        placeholder="Search symbols, companies, sectors…"
        value={query}
        onChange={(e) => {
          setQuery(e.target.value);
          setOpen(true);
          setActive(-1);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={onKeyDown}
        aria-label="Search symbols"
        aria-expanded={open}
      />
      {showResults && (
        <div className="pro-search-results" role="listbox">
          {showRecents && (
            <div className="pro-search-group">
              <div className="pro-search-group__label">Recent</div>
              {recents.map((r) => {
                const entry = { ...r, category: r.kind === "stock" ? "stock" : "index" };
                return (
                  <ResultRow
                    key={`r-${r.symbol}`}
                    entry={entry}
                    preview={previewFor(entry)}
                    active={false}
                    onHover={() => setActive(-1)}
                    onPick={() => pick(entry)}
                  />
                );
              })}
            </div>
          )}
          {results.others.length > 0 && (
            <div className="pro-search-group">
              <div className="pro-search-group__label">Indices &amp; Sectors</div>
              {results.others.map((entry, i) => (
                <ResultRow
                  key={entry.symbol}
                  entry={entry}
                  preview={previewFor(entry)}
                  active={active === results.stocks.length + i}
                  onHover={() => setActive(results.stocks.length + i)}
                  onPick={() => pick(entry)}
                />
              ))}
            </div>
          )}
          {results.stocks.length > 0 && (
            <div className="pro-search-group">
              <div className="pro-search-group__label">Stocks</div>
              {results.stocks.map((entry, i) => (
                <ResultRow
                  key={entry.symbol}
                  entry={entry}
                  preview={previewFor(entry)}
                  active={active === i}
                  onHover={() => setActive(i)}
                  onPick={() => pick(entry)}
                />
              ))}
            </div>
          )}
          {q && results.all.length === 0 && (
            <div className="pro-search-empty">No matches for “{q}”</div>
          )}
        </div>
      )}
    </div>
  );
}
