import { useQuery } from "@tanstack/react-query";

import { api } from "../api";
import type { ParamSpec, Preset, StrategyParams } from "../types";

/** The settings a built-in strategy declares (empty for the learned agent and code strategies). */
export function useParamSpec(strategy: string): ParamSpec[] {
  const strategies = useQuery({ queryKey: ["strategies"], queryFn: api.strategies });
  return strategies.data?.find((s) => s.name === strategy)?.param_spec ?? [];
}

/** Turns a stored strategy name into what the app shows: a title and a code.
 * "risk_parity" -> Risk Parity / risk_parity_base, "market_hedge_adv" -> Market Hedge (Advanced) /
 * market_hedge_adv, "user:my_mom@3" -> my_mom v3 / user:my_mom@3. Unknown names are shown as they are. */
export function useStrategyName(): (name: string) => { title: string; code: string } {
  const strategies = useQuery({ queryKey: ["strategies"], queryFn: api.strategies });
  const names = new Map<string, { title: string; code: string }>();
  for (const s of strategies.data ?? []) {
    const named = { title: s.title ?? s.name, code: s.strategy_code ?? s.name };
    names.set(s.name, named);
    if (named.code !== s.name) names.set(named.code, named);
    for (const v of s.variants ?? []) names.set(v.name, { title: v.title, code: v.name });
  }
  return (name: string) => {
    const coded = /^user:(.+)@(\d+)$/.exec(name);
    if (coded) return { title: `${coded[1]} v${coded[2]}`, code: name };
    return names.get(name) ?? { title: name, code: name };
  };
}

/** Just the title, for selects and short text. */
export function useStrategyTitle(): (name: string) => string {
  const nameOf = useStrategyName();
  return (name: string) => nameOf(name).title;
}

/** A strategy's title in bold with its code underneath. */
export function StrategyName({ name, title, code, detail }: {
  name?: string; title?: string; code?: string; detail?: string;
}) {
  const nameOf = useStrategyName();
  const named = name !== undefined ? nameOf(name) : { title: title ?? "", code: code ?? "" };
  return (
    <span className="strategy-name">
      <b>{named.title}</b>
      <code>{named.code}</code>
      {detail && <span className="small muted">{detail}</span>}
    </span>
  );
}

/** The order strategy families are listed in. */
export const CATEGORY_ORDER = ["Benchmark", "Risk-based allocation", "Momentum", "Trend following", "Hedging",
  "Mean reversion", "Factor", "Bayesian allocation", "Multi-strategy", "Machine learning"];

/** Strategies grouped by family, in CATEGORY_ORDER, then any other family; your own code last. */
export function byCategory<T extends { category?: string; kind: string }>(list: T[]): [string, T[]][] {
  const name = (s: T) => s.kind === "code" ? "Your code" : s.category ?? "Other";
  const names = [...new Set(list.map(name))];
  const rank = (c: string) => c === "Your code" ? 1e9 : CATEGORY_ORDER.indexOf(c) < 0 ? 1e6 : CATEGORY_ORDER.indexOf(c);
  return names.sort((a, b) => rank(a) - rank(b)).map((c) => [c, list.filter((s) => name(s) === c)]);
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
