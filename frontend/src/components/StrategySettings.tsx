import { useQuery } from "@tanstack/react-query";

import { api } from "../api";
import type { ParamSpec, Preset, StrategyParams } from "../types";

/** The settings a built-in strategy declares (empty for the learned agent and code strategies). */
export function useParamSpec(strategy: string): ParamSpec[] {
  const strategies = useQuery({ queryKey: ["strategies"], queryFn: api.strategies });
  return strategies.data?.find((s) => s.name === strategy)?.param_spec ?? [];
}

/** Turns a stored strategy name into what the app shows: "risk_parity" -> "Risk Parity",
 * "user:my_mom@3" -> "my_mom v3". Unknown names are shown as they are. */
export function useStrategyTitle(): (name: string) => string {
  const strategies = useQuery({ queryKey: ["strategies"], queryFn: api.strategies });
  const titles = new Map<string, string>();
  for (const s of strategies.data ?? []) {
    titles.set(s.name, s.title ?? s.name);
    for (const [alias, title] of Object.entries(s.aliases ?? {})) titles.set(alias, title);
  }
  return (name: string) => {
    const coded = /^user:(.+)@(\d+)$/.exec(name);
    return coded ? `${coded[1]} v${coded[2]}` : titles.get(name) ?? name;
  };
}

/** One number field per setting, limited to the range the server accepts. Empty means the default. */
export function ParamFields({ spec, value, onChange, explain = false }: {
  spec: ParamSpec[]; value: StrategyParams; onChange: (v: StrategyParams) => void;
  explain?: boolean;  // also say what each setting does and where its default comes from
}) {
  return (
    <>
      {spec.map((p) => p.switch ? (
        <label key={p.name} className="field">{p.label}
          <span className="switch">
            <input type="checkbox" checked={(value[p.name] ?? p.default) === 1}
              onChange={(e) => onChange({ ...value, [p.name]: e.target.checked ? 1 : 0 })} />
            <span className="small">{(value[p.name] ?? p.default) === 1 ? "on" : "off"}</span>
          </span>
          <span className="hint" title={explain ? undefined : p.help}>default {p.default === 1 ? "on" : "off"}</span>
          {explain && p.help && <span className="hint">{p.help}</span>}
          {explain && p.source && <span className="hint">Default: {p.source}.</span>}
        </label>
      ) : (
        <label key={p.name} className="field">{p.label}
          <input type="number" min={p.min} max={p.max} step={p.integer ? 1 : 0.01} placeholder={String(p.default)}
            value={value[p.name] ?? ""}
            onChange={(e) => {
              const next = { ...value };
              if (e.target.value === "") delete next[p.name];
              else next[p.name] = Number(e.target.value);
              onChange(next);
            }} />
          <span className="hint" title={explain ? undefined : p.help}>{p.min}–{p.max}, default {p.default}</span>
          {explain && p.help && <span className="hint">{p.help}</span>}
          {explain && p.source && <span className="hint">Default: {p.source}.</span>}
        </label>
      ))}
    </>
  );
}

/** Pick a saved configuration; `onLoad` receives its strategy and settings. */
export function PresetSelect({ onLoad }: { onLoad: (preset: Preset) => void }) {
  const presets = useQuery({ queryKey: ["presets"], queryFn: api.presets });
  const titleOf = useStrategyTitle();
  if (!presets.data?.length) return null;
  return (
    <label className="field">Saved configuration
      <select value="" onChange={(e) => {
        const preset = presets.data?.find((p) => p.name === e.target.value);
        if (preset) onLoad(preset);
      }}>
        <option value="">load one…</option>
        {presets.data.map((p) => <option key={p.name} value={p.name}>{p.name} ({titleOf(p.strategy)})</option>)}
      </select>
    </label>
  );
}

/** "k 3 · window 126", for tables and summaries. */
export function formatParams(params: StrategyParams | undefined): string {
  const entries = Object.entries(params ?? {});
  return entries.length ? entries.map(([k, v]) => `${k} ${v}`).join(" · ") : "defaults";
}

/** Settings carried in a URL (?params={"k":2}), from the Strategy Library. */
export function paramsFromUrl(raw: string | null): StrategyParams {
  try {
    const parsed = raw ? JSON.parse(raw) : {};
    return typeof parsed === "object" && parsed !== null ? parsed : {};
  } catch {
    return {};
  }
}
