/**
 * Scrolling tape of price items. Items: { symbol, nav?, price?, pct, tone }.
 * When `onSelect` is provided items render as buttons that navigate on click.
 * The single bar div can carry a status chip ("LIVE" / "RECORDED") so one
 * ticker serves both the live session and the last recorded session.
 */
export default function Ticker({ items, status, onSelect }) {
  if (!items || items.length === 0) return null;
  const run = items.concat(items);
  const interactive = typeof onSelect === "function";
  return (
    <div className={`ticker${status ? ` ticker--${status.toLowerCase()}` : ""}`}>
      {status && (
        <span className="ticker__status">
          <span className="ticker__dot" />
          {status}
        </span>
      )}
      <div className="ticker__track">
        {run.map((item, i) => {
          const node = (
            <>
              <span className="ticker__symbol">{item.symbol}</span>
              {item.price != null && <span className="ticker__price">{item.price}</span>}
              <span className={`ticker__pct ticker__pct--${item.tone}`}>
                {item.pct >= 0 ? "+" : ""}
                {item.pct.toFixed(2)}%
              </span>
              <span className="ticker__sep">·</span>
            </>
          );
          return interactive ? (
            <button
              type="button"
              className="ticker__item"
              key={`${item.symbol}-${i}`}
              title={`${item.symbol} — open chart`}
              onClick={() => onSelect(item)}
            >
              {node}
            </button>
          ) : (
            <span className="ticker__item" key={`${item.symbol}-${i}`}>
              {node}
            </span>
          );
        })}
      </div>
    </div>
  );
}