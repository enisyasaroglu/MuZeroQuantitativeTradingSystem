import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { api } from "../api";
import { formatParams, ParamFields } from "../components/StrategySettings";
import { Badge, ErrorBox, Loading, Panel, Table } from "../components/ui";
import type { Preset, Strategy, StrategyParams } from "../types";

const KIND_LABEL: Record<Strategy["kind"], string> = {
  learned: "Learned agent", "built-in": "Built-in", code: "Your code",
};

/** Browse every strategy, adjust a built-in one's settings, save them by name, and run them. */
export default function StrategyLibrary() {
  const client = useQueryClient();
  const navigate = useNavigate();
  const [search, setSearch] = useSearchParams();
  const strategies = useQuery({ queryKey: ["strategies"], queryFn: api.strategies });
  const presets = useQuery({ queryKey: ["presets"], queryFn: api.presets });

  const selectedName = search.get("strategy") ?? strategies.data?.[0]?.name;
  const selected = strategies.data?.find((s) => s.name === selectedName);
  const [params, setParams] = useState<StrategyParams>({});
  const [presetName, setPresetName] = useState("");
  const [description, setDescription] = useState("");

  const select = (name: string, values: StrategyParams = {}) => {
    setSearch({ strategy: name });
    setParams(values);
  };
  const load = (preset: Preset) => {
    select(preset.strategy, preset.params);
    setPresetName(preset.name);
    setDescription(preset.description);
  };

  const save = useMutation({
    mutationFn: () => api.savePreset(presetName, { strategy: selected!.name, params, description }),
    onSuccess: (saved) => {
      client.invalidateQueries({ queryKey: ["presets"] });
      setParams(saved.params);
    },
  });
  const remove = useMutation({
    mutationFn: (name: string) => api.deletePreset(name),
    onSuccess: () => client.invalidateQueries({ queryKey: ["presets"] }),
  });

  // Code strategies are referenced by version; the learned agent and built-ins by name.
  const reference = (s: Strategy) => s.kind === "code" ? `user:${s.name}@${s.params.latest_version}` : s.name;
  const open = (path: string) => {
    if (!selected) return;
    const query = new URLSearchParams({ strategy: reference(selected) });
    if (Object.keys(params).length) query.set("params", JSON.stringify(params));
    if (selected.required_tickers?.length) query.set("tickers", selected.required_tickers.join(","));
    navigate(`${path}?${query}`);
  };

  if (strategies.isLoading) return <Loading />;
  const groups = (["learned", "built-in", "code"] as const)
    .map((kind) => [kind, (strategies.data ?? []).filter((s) => s.kind === kind)] as const)
    .filter(([, list]) => list.length);

  return (
    <div className="stack">
      <div className="page-head"><div><h1>Strategy Library</h1>
        <div className="sub">Every strategy the service can trade. Adjust a built-in strategy's settings, save them
          under a name, then backtest them or start a portfolio. Portfolios copy the settings when they are created,
          so changing a saved configuration never changes a running portfolio.</div></div></div>
      {(strategies.error || presets.error) && <ErrorBox error={strategies.error ?? presets.error} />}

      <div className="builder library">
        <aside className="builder-list panel tight">
          {groups.map(([kind, list]) => (
            <div key={kind}>
              <h3>{KIND_LABEL[kind]}</h3>
              {list.map((s) => (
                <button key={s.name} className={`list-item ${s.name === selectedName ? "on" : ""}`}
                  onClick={() => select(s.name)}>
                  <span>{s.name}</span><span className="muted small">{s.portfolios.length} pf</span>
                </button>
              ))}
            </div>
          ))}
          <p className="small muted" style={{ marginTop: 8 }}>Write your own in the <Link to="/strategies">Strategy
            Builder</Link>.</p>
        </aside>

        {selected && (
          <section className="stack" style={{ gap: 14, minWidth: 0 }}>
            <Panel title={<span className="row">{selected.name}<Badge>{KIND_LABEL[selected.kind]}</Badge></span>}
              extra={selected.lookback_days ? `needs ${selected.lookback_days} days of history` : undefined}>
              <p>{selected.summary}</p>
              {selected.details && <p className="muted">{selected.details}</p>}
              {!!selected.required_tickers?.length && (
                <p className="small">Trades exactly: <b>{selected.required_tickers.join(", ")}</b></p>)}
              {selected.kind === "learned" && (
                <p className="small muted">Settings of the trained model: {Object.entries(selected.params)
                  .map(([k, v]) => `${k} ${Array.isArray(v) ? v.join("/") : String(v)}`).join(" · ")}</p>)}
              {!!selected.portfolios.length && (
                <p className="small">Used by: {selected.portfolios.map((id, i) => (
                  <span key={id}>{i > 0 && ", "}<Link to={`/portfolios/${id}`}>{id}</Link></span>))}</p>)}
            </Panel>

            <form className="panel tight" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
              <h3>Settings</h3>
              {selected.param_spec?.length ? (
                <div className="fields">
                  <ParamFields spec={selected.param_spec} value={params} onChange={setParams} />
                </div>
              ) : <p className="small muted">This strategy has no settings to adjust.</p>}
              <div className="row" style={{ marginTop: 12 }}>
                <button type="button" onClick={() => open("/backtests")}>Backtest</button>
                <button type="button" onClick={() => open("/portfolios/new")}>New portfolio</button>
              </div>
              {selected.kind === "built-in" && (
                <>
                  <h3 style={{ marginTop: 16 }}>Save these settings</h3>
                  <div className="fields">
                    <label className="field">Name
                      <input required value={presetName} pattern="[a-z0-9][a-z0-9_\-]{1,62}" placeholder="e.g. slow_trend"
                        onChange={(e) => setPresetName(e.target.value.toLowerCase())} />
                      <span className="hint">saving under an existing name replaces it</span></label>
                    <label className="field" style={{ gridColumn: "span 2" }}>Description
                      <input value={description} maxLength={1000} onChange={(e) => setDescription(e.target.value)} />
                    </label>
                  </div>
                  <div className="row" style={{ marginTop: 12 }}>
                    <button type="submit" className="primary" disabled={save.isPending}>Save configuration</button>
                    {save.isSuccess && <span className="small good">Saved.</span>}
                  </div>
                  {save.error && <ErrorBox error={save.error} />}
                </>
              )}
            </form>
          </section>
        )}
      </div>

      <Panel title="Saved configurations">
        <Table rows={presets.data} empty="None yet. Adjust a built-in strategy's settings and save them."
          columns={[
            { key: "name", label: "Name" },
            { key: "strategy", label: "Strategy" },
            { key: "params", label: "Settings", render: (p) => formatParams(p.params) },
            { key: "description", label: "Description" },
            { key: "updated_at", label: "Saved", render: (p) => p.updated_at.slice(0, 10) },
            { key: "actions", label: "", right: true, render: (p) => (
              <span className="row" style={{ justifyContent: "flex-end" }}>
                <button onClick={() => load(p)}>Load</button>
                <button onClick={() => { if (confirm(`Delete ${p.name}?`)) remove.mutate(p.name); }}>Delete</button>
              </span>) },
          ]} />
        {remove.error && <ErrorBox error={remove.error} />}
      </Panel>
    </div>
  );
}
