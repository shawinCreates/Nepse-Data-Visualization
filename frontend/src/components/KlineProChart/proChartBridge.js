import { dispose, init } from "klinecharts";

let proChartInstance = null;

const CAPTURE_METHODS = [
  "subscribeAction",
  "loadMore",
  "applyNewData",
  "applyMoreData",
  "updateData",
  "createIndicator",
  "removeIndicator",
];

// Listeners notified when the "ACP" overlay-indicator is created/removed
// through the widget's own indicator picker (the pro widget has no
// onChangeIndicators callback, so we observe the underlying chart calls).
const indicatorListeners = new Set();

function notifyIndicator(name, active) {
  if (name !== "ACP") return;
  for (const cb of indicatorListeners) {
    try {
      cb(active);
    } catch {
      // listener errors must not break the capture chain
    }
  }
}

function install() {
  let probe = null;
  try {
    probe = init(document.createElement("div"), {});
    const proto = Object.getPrototypeOf(probe);
    for (const method of CAPTURE_METHODS) {
      const orig = proto[method];
      if (typeof orig !== "function") continue;
      proto[method] = function captured(...args) {
        // Ignore calls from charts that were already disposed (e.g. a stale
        // datafeed response resolving after the widget was torn down).
        if (!this.__proBridgeDisposed) proChartInstance = this;
        if (method === "createIndicator") {
          const value = args[0];
          notifyIndicator(typeof value === "string" ? value : value?.name, true);
        } else if (method === "removeIndicator") {
          notifyIndicator(args[1], false);
        }
        return orig.apply(this, args);
      };
    }
  } catch (err) {
    console.error("proChartBridge: failed to install chart bridge", err);
  } finally {
    if (probe) {
      try {
        dispose(probe);
      } catch {
        // ignore
      }
    }
  }
}

if (typeof document !== "undefined") install();

export function getProChartInstance() {
  return proChartInstance;
}

export function onIndicatorToggle(listener) {
  indicatorListeners.add(listener);
  return () => indicatorListeners.delete(listener);
}

export function isIndicatorOn(chart, name) {
  try {
    const indicator = chart.getIndicatorByPaneId("candle_pane", name);
    return !!indicator;
  } catch {
    return false;
  }
}

export function disposeProChart() {
  const instance = proChartInstance;
  proChartInstance = null;
  if (!instance) return;
  // Flag first so any in-flight async call on this chart is ignored, then
  // destroy it properly (removes it from klinecharts' internal instance map).
  instance.__proBridgeDisposed = true;
  try {
    dispose(instance);
  } catch {
    // ignore
  }
}
