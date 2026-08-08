import { useState } from "react";

import { ACP_SETTINGS_DEFAULTS } from "./patternOverlays";

function Row({ label, children }) {
  return (
    <label className="acp-settings__row">
      <span className="acp-settings__label">{label}</span>
      {children}
    </label>
  );
}

function NumberRow({ label, value, min, max, step, onChange, suffix = "" }) {
  return (
    <Row label={label}>
      <input
        className="acp-settings__number"
        type="number"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => {
          const next = Number(e.target.value);
          onChange(Number.isFinite(next) ? next : value);
        }}
      />
      {suffix && <span className="acp-settings__suffix">{suffix}</span>}
    </Row>
  );
}

function SelectRow({ label, value, onChange, options }) {
  return (
    <Row label={label}>
      <select
        className="acp-settings__select"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {options.map(([v, t]) => (
          <option key={v} value={v}>
            {t}
          </option>
        ))}
      </select>
    </Row>
  );
}

function ToggleRow({ label, value, onChange }) {
  return (
    <Row label={label}>
      <input
        className="acp-settings__toggle"
        type="checkbox"
        checked={value}
        onChange={(e) => onChange(e.target.checked)}
      />
    </Row>
  );
}

function AcpSettings({ settings, onChange }) {
  const set = (key) => (value) => onChange({ ...settings, [key]: value });
  return (
    <div className="acp-settings">
      <div className="acp-settings__group">
        <h4 className="acp-settings__group-title">Zigzag</h4>
        <NumberRow
          label="Length (zigzag k ×ATR)"
          value={settings.zigzagK}
          min={0.5}
          max={5}
          step={0.1}
          onChange={set("zigzagK")}
        />
        <NumberRow
          label="Depth (min bars between pivots)"
          value={settings.minPivotGap}
          min={1}
          max={10}
          step={1}
          onChange={set("minPivotGap")}
        />
        <SelectRow
          label="Zigzag levels (recursion)"
          value={settings.zigzagLevels}
          onChange={set("zigzagLevels")}
          options={[
            ["1", "1 (single zigzag)"],
            ["2", "2 (coarse + fine)"],
            ["3", "3 (deep)"],
          ]}
        />
        <SelectRow
          label="Number of pivots"
          value={settings.numPivots}
          onChange={set("numPivots")}
          options={[
            ["5", "5"],
            ["6", "6"],
            ["both", "5 & 6"],
          ]}
        />
      </div>

      <div className="acp-settings__group">
        <h4 className="acp-settings__group-title">Fit</h4>
        <NumberRow
          label="Error threshold (×ATR)"
          value={settings.errorAtr}
          min={0.05}
          max={1}
          step={0.05}
          onChange={set("errorAtr")}
        />
        <NumberRow
          label="Flat threshold (°)"
          value={settings.flatDeg}
          min={0}
          max={30}
          step={0.5}
          onChange={set("flatDeg")}
        />
        <NumberRow
          label="Min width (bars)"
          value={settings.minWidth}
          min={3}
          max={120}
          step={1}
          onChange={set("minWidth")}
        />
        <NumberRow
          label="Max width (bars)"
          value={settings.maxWidth}
          min={10}
          max={500}
          step={1}
          onChange={set("maxWidth")}
        />
        <NumberRow
          label="Min pattern size (×ATR)"
          value={settings.minRangeAtr}
          min={0.5}
          max={5}
          step={0.1}
          onChange={set("minRangeAtr")}
        />
        <NumberRow
          label="Min confidence"
          value={settings.minConfidence}
          min={0}
          max={1}
          step={0.05}
          onChange={set("minConfidence")}
        />
        <ToggleRow
          label="Bar-ratio check (uniform legs)"
          value={settings.checkBarRatio}
          onChange={set("checkBarRatio")}
        />
        <NumberRow
          label="Bar ratio limit"
          value={settings.barRatioLimit}
          min={1}
          max={10}
          step={0.5}
          onChange={set("barRatioLimit")}
        />
      </div>

      <div className="acp-settings__group">
        <h4 className="acp-settings__group-title">Pattern types</h4>
        <ToggleRow label="Wedges" value={settings.allowWedges} onChange={set("allowWedges")} />
        <ToggleRow label="Channels" value={settings.allowChannels} onChange={set("allowChannels")} />
        <ToggleRow label="Triangles" value={settings.allowTriangles} onChange={set("allowTriangles")} />
        <ToggleRow label="Indeterminate" value={settings.allowIndeterminate} onChange={set("allowIndeterminate")} />
        <SelectRow
          label="Last pivot direction"
          value={settings.lastPivotDirection}
          onChange={set("lastPivotDirection")}
          options={[
            ["both", "Both (any)"],
            ["up", "Up (higher pivot)"],
            ["down", "Down (lower pivot)"],
          ]}
        />
      </div>

      <div className="acp-settings__group">
        <h4 className="acp-settings__group-title">Overlap</h4>
        <SelectRow
          label="Overlap strategy"
          value={settings.overlap}
          onChange={set("overlap")}
          options={[
            ["score", "Keep highest score"],
            ["first", "Keep earliest"],
            ["latest", "Keep latest"],
            ["none", "Show all"],
          ]}
        />
        <NumberRow
          label="Overlap tolerance"
          value={settings.overlapTolerance}
          min={0}
          max={1}
          step={0.05}
          onChange={set("overlapTolerance")}
        />
      </div>

      <div className="acp-settings__group">
        <h4 className="acp-settings__group-title">Display</h4>
        <ToggleRow label="Zigzag inside patterns" value={settings.showZigzag} onChange={set("showZigzag")} />
        <ToggleRow label="Type & confidence labels" value={settings.showLabels} onChange={set("showLabels")} />
        <button
          type="button"
          className="acp-settings__reset"
          onClick={() => onChange({ ...ACP_SETTINGS_DEFAULTS })}
        >
          Reset to defaults
        </button>
      </div>
    </div>
  );
}

export default AcpSettings;