import { useEffect, useRef } from "react";
import { KLineChartPro } from "@klinecharts/pro";
import "@klinecharts/pro/dist/klinecharts-pro.css";

import "./smartIndicators";
import { createDatafeed } from "./proDatafeed";
import { disposeProChart, getProChartInstance } from "./proChartBridge";
import { getProStyles } from "./proChartOptions";

const PERIODS = [
  { multiplier: 1, timespan: "day", text: "1D" },
  { multiplier: 1, timespan: "week", text: "1W" },
  { multiplier: 1, timespan: "month", text: "1M" },
];

function KlineProChart({ symbol, watermark = "SmartChart", onChartReady, onPeriodChange, isIndex = false, indexNames = [], theme = "dark" }) {
  const containerRef = useRef(null);
  const chartRef = useRef(null);
  const onChartReadyRef = useRef(onChartReady);
  onChartReadyRef.current = onChartReady;
  const onPeriodChangeRef = useRef(onPeriodChange);
  onPeriodChangeRef.current = onPeriodChange;

  useEffect(() => {
    const container = containerRef.current;
    if (!container || !symbol) return;

    const chart = new KLineChartPro({
      container,
      theme,
      styles: getProStyles(theme),
      watermark,
      locale: "en-US",
      timezone: "Asia/Kathmandu",
      symbol: { ticker: symbol, shortName: symbol, name: symbol },
      period: PERIODS[0],
      periods: PERIODS,
      drawingBarVisible: true,
      mainIndicators: [],
      subIndicators: isIndex ? [] : ["VOL"],
      datafeed: createDatafeed({
        isIndex,
        indexNames,
        onPeriodChange: (timespan) => onPeriodChangeRef.current?.(timespan),
      }),
    });
    chartRef.current = chart;
    let timer = null;
    const delivered = getProChartInstance();
    if (delivered) {
      onChartReadyRef.current?.(delivered);
    } else {
      const started = performance.now();
      timer = setInterval(() => {
        const captured = getProChartInstance();
        if (captured) {
          clearInterval(timer);
          timer = null;
          onChartReadyRef.current?.(captured);
        } else if (performance.now() - started > 3000) {
          clearInterval(timer);
          timer = null;
          onChartReadyRef.current?.(null);
        }
      }, 50);
    }

    return () => {
      if (timer) clearInterval(timer);
      onChartReadyRef.current?.(null);
      disposeProChart();
      chartRef.current = null;
      container.innerHTML = "";
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [symbol, watermark, isIndex, indexNames]);

  useEffect(() => {
    // Switch theme through the widget's official API so both the pro
    // chrome (data-theme attr) and the canvas restyle together.
    const widget = chartRef.current;
    if (widget && typeof widget.setTheme === "function") {
      widget.setTheme(theme);
    } else {
      const container = containerRef.current;
      container?.querySelector(".klinecharts-pro")?.setAttribute("data-theme", theme);
    }
    const instance = getProChartInstance();
    if (instance && typeof instance.setStyles === "function") {
      instance.setStyles(getProStyles(theme));
    }
  }, [theme]);

  return (
    <div className="kline-pro-wrap">
      <div ref={containerRef} className="kline-pro-chart" />
    </div>
  );
}

export default KlineProChart;
