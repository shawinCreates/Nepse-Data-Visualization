import { useEffect, useRef } from "react";
import { KLineChartPro } from "@klinecharts/pro";
import "@klinecharts/pro/dist/klinecharts-pro.css";

import "./smartIndicators";
import { createDatafeed } from "./proDatafeed";
import { disposeProChart, getProChartInstance } from "./proChartBridge";
import { getProStyles } from "./proChartOptions";

const DAILY_PERIODS = [
  { multiplier: 1, timespan: "day", text: "1D" },
  { multiplier: 1, timespan: "week", text: "1W" },
  { multiplier: 1, timespan: "month", text: "1M" },
];

const INTRADAY_PERIODS = [
  { multiplier: 1, timespan: "minute", text: "1m" },
  { multiplier: 5, timespan: "minute", text: "5m" },
  { multiplier: 15, timespan: "minute", text: "15m" },
];

function KlineProChart({ symbol, watermark = "SmartChart", onChartReady, onPeriodChange, isIndex = false, indexNames = [], theme = "dark" }) {
  const containerRef = useRef(null);
  const chartRef = useRef(null);
  const lastEmittedRef = useRef(null);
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
      period: DAILY_PERIODS[0],
      periods: isIndex ? DAILY_PERIODS : [...INTRADAY_PERIODS, ...DAILY_PERIODS],
      drawingBarVisible: true,
      mainIndicators: [],
      subIndicators: ["VOL"],
      datafeed: createDatafeed({
        isIndex,
        indexNames,
        onPeriodChange: (timespan) => onPeriodChangeRef.current?.(timespan),
      }),
    });
    chartRef.current = chart;
    let timer = null;
    const emit = (instance) => {
      if (lastEmittedRef.current !== instance) {
        lastEmittedRef.current = instance;
        onChartReadyRef.current?.(instance);
      }
    };
    const delivered = getProChartInstance();
    if (delivered) {
      emit(delivered);
    } else {
      // The bridge captures the first chart that performs a data action
      // (applyNewData / createIndicator ...); that happens once the widget
      // finishes mounting and the datafeed resolves. Poll generously so a
      // slower load doesn't leave the app with a dead `null` chart forever.
      const started = performance.now();
      timer = setInterval(() => {
        if (!container.isConnected) {
          clearInterval(timer);
          timer = null;
          return;
        }
        const captured = getProChartInstance();
        if (captured) {
          clearInterval(timer);
          timer = null;
          emit(captured);
        } else if (performance.now() - started > 15000) {
          clearInterval(timer);
          timer = null;
          onChartReadyRef.current?.(null);
        }
      }, 100);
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
