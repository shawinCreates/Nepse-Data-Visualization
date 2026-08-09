import { dispose, init } from "klinecharts";

let proChartInstance = null;

const CAPTURE_METHODS = [
  "subscribeAction",
  "loadMore",
  "applyNewData",
  "applyMoreData",
  "updateData",
];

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