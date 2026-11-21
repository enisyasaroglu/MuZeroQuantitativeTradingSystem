import type { RebalanceFrequency, RiskLimits } from "../types";

export const DEFAULT_LIMITS: RiskLimits = {
  max_weight: 0.4,
  max_gross_exposure: 1,
  max_drawdown: 0.15,
  max_daily_loss: 0.04,
  min_trade_value: 25,
  class_limits: {},
  target_volatility: null,
  stop_loss: null,
  stop_cooldown_days: 10,
  rebalance_band: 0,
  rebalance_frequency: "daily",
};

/** How often the portfolio trades back to its targets. */
export function RebalanceSelect({ value, onChange }: {
  value: RebalanceFrequency; onChange: (v: RebalanceFrequency) => void;
}) {
  return (
    <label className="field">Rebalance
      <select value={value} onChange={(e) => onChange(e.target.value as RebalanceFrequency)}>
        <option value="daily">Every session</option>
        <option value="weekly">Weekly (first session)</option>
        <option value="monthly">Monthly (first session)</option>
      </select>
      <span className="hint">less often trades less; stops and the kill switch act any day</span>
    </label>
  );
}

export const ASSET_CLASSES = ["equity", "bond", "commodity"];

// Percentages are typed as percent (15) and stored as fractions (0.15).
function PercentInput({ label, hint, value, onChange, optional }: {
  label: string; hint: string; value: number | null; onChange: (v: number | null) => void; optional?: boolean;
}) {
  return (
    <label className="field">
      {label}
      <input type="number" step="0.5" min="0" max="100" placeholder={optional ? "off" : undefined}
        value={value == null ? "" : +(value * 100).toFixed(4)}
        onChange={(e) => {
          const raw = e.target.value;
          if (raw === "") onChange(optional ? null : 0);
          else onChange(Number(raw) / 100);
        }} />
      <span className="hint">{hint}</span>
    </label>
  );
}

export function RiskLimitsForm({ value, onChange, schedule = true }: {
  value: RiskLimits; onChange: (v: RiskLimits) => void;
  schedule?: boolean;  // false where the form's owner sets the rebalancing frequency itself
}) {
  const set = <K extends keyof RiskLimits>(key: K, v: RiskLimits[K]) => onChange({ ...value, [key]: v });
  const setClass = (cls: string, v: number | null) => {
    const next = { ...value.class_limits };
    if (v == null) delete next[cls];
    else next[cls] = v;
    set("class_limits", next);
  };
  return (
    <div className="stack" style={{ gap: 14 }}>
      <fieldset>
        <legend>Limits</legend>
        <div className="fields">
          <PercentInput label="Max weight per asset (%)" hint="Caps any single holding" value={value.max_weight}
            onChange={(v) => set("max_weight", v ?? 0)} />
          <PercentInput label="Max exposure (%)" hint="100 = fully invested, no leverage"
            value={value.max_gross_exposure} onChange={(v) => set("max_gross_exposure", v ?? 1)} />
          <PercentInput label="Max drawdown (%)" hint="Kill switch: move to cash" value={value.max_drawdown}
            onChange={(v) => set("max_drawdown", v ?? 0)} />
          <PercentInput label="Max daily loss (%)" hint="Freeze trading that day" value={value.max_daily_loss}
            onChange={(v) => set("max_daily_loss", v ?? 0)} />
        </div>
      </fieldset>
      <fieldset>
        <legend>Sizing and stops</legend>
        <div className="fields">
          <PercentInput optional label="Target volatility (%)" hint="Scale exposure down to aim at it"
            value={value.target_volatility} onChange={(v) => set("target_volatility", v)} />
          <PercentInput optional label="Trailing stop (%)" hint="Sell an asset this far below its high"
            value={value.stop_loss} onChange={(v) => set("stop_loss", v)} />
          <label className="field">
            Stop cooldown (days)
            <input type="number" min="0" max="250" value={value.stop_cooldown_days}
              onChange={(e) => set("stop_cooldown_days", Number(e.target.value))} />
            <span className="hint">Trading days an asset stays out</span>
          </label>
        </div>
      </fieldset>
      <fieldset>
        <legend>Rebalancing and asset classes</legend>
        <div className="fields">
          {schedule && <RebalanceSelect value={value.rebalance_frequency ?? "daily"}
            onChange={(v) => set("rebalance_frequency", v)} />}
          <PercentInput label="Rebalance band (%)" hint="Skip trades while drift is smaller"
            value={value.rebalance_band} onChange={(v) => set("rebalance_band", v ?? 0)} />
          <label className="field">
            Min trade ($)
            <input type="number" min="0" value={value.min_trade_value}
              onChange={(e) => set("min_trade_value", Number(e.target.value))} />
            <span className="hint">Smaller trades are skipped</span>
          </label>
          {ASSET_CLASSES.map((cls) => (
            <PercentInput key={cls} optional label={`Max ${cls} (%)`} hint="Cap for the whole class"
              value={value.class_limits[cls] ?? null} onChange={(v) => setClass(cls, v)} />
          ))}
        </div>
      </fieldset>
    </div>
  );
}

export function describeLimits(limits: RiskLimits): string[] {
  const pct = (v: number) => `${+(v * 100).toFixed(2)}%`;
  const lines = [
    `Max ${pct(limits.max_weight)} per asset, ${pct(limits.max_gross_exposure)} exposure`,
    `Kill switch at ${pct(limits.max_drawdown)} drawdown; freeze after a ${pct(limits.max_daily_loss)} day`,
  ];
  if (limits.target_volatility) lines.push(`Volatility target ${pct(limits.target_volatility)}`);
  if (limits.stop_loss) lines.push(`Trailing stop ${pct(limits.stop_loss)}, ${limits.stop_cooldown_days}-day cooldown`);
  if (limits.rebalance_frequency && limits.rebalance_frequency !== "daily") {
    lines.push(`Rebalances ${limits.rebalance_frequency}`);
  }
  if (limits.rebalance_band) lines.push(`Rebalance band ${pct(limits.rebalance_band)}`);
  const classes = Object.entries(limits.class_limits);
  if (classes.length) lines.push(`Class caps: ${classes.map(([c, v]) => `${c} ${pct(v)}`).join(", ")}`);
  return lines;
}
