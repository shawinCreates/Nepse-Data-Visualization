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
  const setRow = (index) => (key) => (value) => {
    const rows = (settings.zigzagRows || []).map((r, i) =>
      i === index ? { ...r, [key]: value } : r
    );
    onChange({ ...settings, zigzagRows: rows });
  };
  const rows = (settings.zigzagRows || []).map((r) => ({
    ...{ enabled: true, length: 8, depth: 55 },
    ...r,
  }));
  const defaults = ACP_SETTINGS_DEFAULTS;

  return (
    <div className="acp-settings">
      <div className="acp-settings__group">
        <h4 className="acp-settings__group-title">Zigzag (length · depth rows)</h4>
        <p className="acp-settings__hint">
          length = min bars between pivots; depth = pivot buffer for recursive levels.
        </p>
        {rows.map((r, i) => (
          <div className="acp-settings__zigzag-row" key={i}>
            <input
              className="acp-settings__toggle"
              type="checkbox"
              checked={Boolean(r.enabled)}
              onChange={(e) => setRow(i)("enabled")(e.target.checked)}
              aria-label={`Enable zigzag row ${i + 1}`}
            />
            <input
              className="acp-settings__number"
              type="number"
              min={1}
              max={100}
              step={1}
              value={r.length}
              onChange={(e) => {
                const next = Number(e.target.value);
                setRow(i)("length")(Number.isFinite(next) ? next : r.length);
              }}
              aria-label={`Row ${i + 1} length`}
            />
            <span className="acp-settings__suffix">×</span>
            <input
              className="acp-settings__number"
              type="number"
              min={5}
              max={500}
              step={1}
              value={r.depth}
              onChange={(e) => {
                const next = Number(e.target.value);
                setRow(i)("depth")(Number.isFinite(next) ? next : r.depth);
              }}
              aria-label={`Row ${i + 1} depth`}
            />
          </div>
        ))}
      </div>

      <div className="acp-settings__group">
        <h4 className="acp-settings__group-title">Scanning</h4>
        <SelectRow
          label="Number of pivots"
          value={String(settings.numPivots ?? defaults.numPivots)}
          onChange={set("numPivots")}
          options={[
            ["5", "5"],
            ["6", "6"],
          ]}
        />
        <NumberRow
          label="Error threshold"
          value={Number(settings.errorThreshold ?? defaults.errorThreshold) * 100}
          min={0.01}
          max={10}
          step={0.05}
          onChange={(v) => set("errorThreshold")(Number((v / 100).toFixed(5)))}
          suffix="%"
        />
        <NumberRow
          label="Flat threshold"
          value={Number(settings.flatThreshold ?? defaults.flatThreshold)}
          min={0.01}
          max={2}
          step={0.01}
          onChange={set("flatThreshold")}
          suffix="k"
        />
        <SelectRow
          label="Last pivot direction"
          value={settings.lastPivotDirection ?? defaults.lastPivotDirection}
          onChange={set("lastPivotDirection")}
          options={[
            ["both", "Both"],
            ["up", "Up (high)"],
            ["down", "Down (low)"],
          ]}
        />
        <ToggleRow
          label="Verify bar ratio"
          value={Boolean(settings.verifyBarRatio ?? defaults.verifyBarRatio)}
          onChange={set("verifyBarRatio")}
        />
        <NumberRow
          label="Max leg ratio"
          value={Number(settings.maxLegRatio ?? defaults.maxLegRatio)}
          min={1}
          max={20}
          step={0.5}
          onChange={set("maxLegRatio")}
          suffix=":1"
        />
        <ToggleRow
          label="Avoid overlap"
          value={Boolean(settings.avoidOverlap ?? defaults.avoidOverlap)}
          onChange={set("avoidOverlap")}
        />
        <NumberRow
          label="Max patterns"
          value={Number(settings.maxPatterns ?? defaults.maxPatterns)}
          min={1}
          max={100}
          step={1}
          onChange={set("maxPatterns")}
        />
      </div>

      <div className="acp-settings__group">
        <h4 className="acp-settings__group-title">Pattern filters</h4>
        <ToggleRow
          label="Wedges"
          value={Boolean(settings.allowWedges ?? defaults.allowWedges)}
          onChange={set("allowWedges")}
        />
        <ToggleRow
          label="Channels"
          value={Boolean(settings.allowChannels ?? defaults.allowChannels)}
          onChange={set("allowChannels")}
        />
        <ToggleRow
          label="Triangles"
          value={Boolean(settings.allowTriangles ?? defaults.allowTriangles)}
          onChange={set("allowTriangles")}
        />
      </div>
    </div>
  );
}

export default AcpSettings;
