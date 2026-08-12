import { useEffect, useState } from "react";

import { API_BASE_URL } from "../api/config";

/**
 * Polls the backend live market snapshot.
 * - includeQuotes: false (default) keeps the payload light (indices + top movers)
 * - includeQuotes: true also attaches the full quote list for portfolio/order use
 */
export function useLiveMarket({ includeQuotes = false, pollMs } = {}) {
  const [live, setLive] = useState(null);
  const [liveError, setLiveError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let timer;
    const load = async () => {
      try {
        const res = await fetch(
          `${API_BASE_URL}/live/market?include_quotes=${includeQuotes}`,
        );
        if (!res.ok) throw new Error(`status ${res.status}`);
        if (cancelled) return;
        const payload = await res.json();
        setLive(payload);
        setLiveError(false);
      } catch {
        if (cancelled) return;
        setLiveError(true);
      }
    };
    load();
    // Fast poll while the market is open; slow poll otherwise. The next
    // cycle re-reads `live` via the closure check below.
    timer = setInterval(
      load,
      pollMs ?? (live?.is_open ? 15_000 : 60_000),
    );
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [live?.is_open, includeQuotes, pollMs]);

  return { live, liveError };
}