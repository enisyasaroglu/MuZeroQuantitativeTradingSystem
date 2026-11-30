import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";

import { api } from "../api";
import type { Instrument } from "../types";

const ETFS = ["SPY", "EFA", "EEM", "IEF", "TLT", "GLD"];

/** Choose assets from the service universe: presets, search and sector groups. */
export function AssetPicker({ value, onChange, defaultSet = ETFS }: {
  value: string[]; onChange: (v: string[]) => void; defaultSet?: string[];
}) {
  const universe = useQuery({ queryKey: ["universe"], queryFn: api.universe });
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (universe.data && value.length === 0) onChange(defaultSet);
  }, [universe.data]); // fill in the default set once, when the list arrives

  const groups = useMemo(() => {
    const q = query.trim().toLowerCase();
    const matches = (universe.data ?? []).filter((i) =>
      !q || i.ticker.toLowerCase().includes(q) || i.name.toLowerCase().includes(q) || i.sector.toLowerCase().includes(q));
    const bySector = new Map<string, Instrument[]>();
    for (const i of matches) bySector.set(i.sector, [...(bySector.get(i.sector) ?? []), i]);
    return [...bySector.entries()];
  }, [universe.data, query]);

  const all = universe.data ?? [];
  const stocks = all.filter((i) => i.kind === "stock").map((i) => i.ticker);
  const presets: Record<string, string[]> = {
    "6 ETFs": ETFS,
    "Mega-cap tech": ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "AVGO", "TSLA"],
    "All large caps": stocks,
  };
  const toggle = (tickers: string[], on: boolean) =>
    onChange(on ? [...new Set([...value, ...tickers])] : value.filter((t) => !tickers.includes(t)));

  return (
    <div className="stack" style={{ gap: 8 }}>
      <div className="row">
        {Object.entries(presets).map(([name, tickers]) => (
          <button key={name} type="button" className="chip" onClick={() => onChange(tickers)}>{name}</button>
        ))}
        <button type="button" className="chip ghost" onClick={() => setOpen(!open)}>
          {open ? "Hide list" : "Choose…"}</button>
        <span className="small muted">{value.length} selected</span>
      </div>
      <div className="tags">
        {value.slice(0, 40).map((t) => (
          <span key={t} className="tag">{t}
            <button type="button" aria-label={`Remove ${t}`} onClick={() => toggle([t], false)}>×</button></span>
        ))}
        {value.length > 40 && <span className="small muted">+{value.length - 40} more</span>}
      </div>
      {open && (
        <div className="picker">
          <input placeholder="Search ticker, company or sector" value={query} onChange={(e) => setQuery(e.target.value)} />
          <div className="picker-list">
            {groups.map(([sector, items]) => {
              const tickers = items.map((i) => i.ticker);
              const allOn = tickers.every((t) => value.includes(t));
              return (
                <div key={sector} className="picker-group">
                  <label className="picker-head">
                    <input type="checkbox" checked={allOn} onChange={(e) => toggle(tickers, e.target.checked)} />
                    {sector} <span className="muted small">({items.length})</span>
                  </label>
                  <div className="checks">
                    {items.map((i) => (
                      <label key={i.ticker} title={i.name}>
                        <input type="checkbox" checked={value.includes(i.ticker)}
                          onChange={(e) => toggle([i.ticker], e.target.checked)} />
                        {i.ticker}
                      </label>
                    ))}
                  </div>
                </div>
              );
            })}
            {!groups.length && <div className="empty">No match.</div>}
          </div>
        </div>
      )}
    </div>
  );
}
