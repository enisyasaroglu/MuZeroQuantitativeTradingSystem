import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { api } from "../api";
import { byCategory, formatParams, ParamFields, StrategyName, useStrategyTitle } from "../components/StrategySettings";
import { Badge, ErrorBox, Loading, Panel, Table } from "../components/ui";
import type { Preset, Strategy, StrategyAbout, StrategyParams } from "../types";

const KIND_LABEL: Record<Strategy["kind"], string> = {
  learned: "Learned agent", "built-in": "Built-in", code: "Your code",
};

/** Browse every strategy, adjust a built-in one's settings, save them by name, and run them. */
export default function StrategyLibrary() {
  const titleOf = useStrategyTitle();
  const client = useQueryClient();
  const navigate = useNavigate();
  const [search, setSearch] = useSearchParams();
  const strategies = useQuery({ queryKey: ["strategies"], queryFn: api.strategies });
  const presets = useQuery({ queryKey: ["presets"], queryFn: api.presets });

  // A variant (market_hedge_adv) is shown as its strategy with the variant's settings.
  const selectedName = search.get("strategy") ?? strategies.data?.[0]?.name;
  const selected = strategies.data?.find((s) => s.name === selectedName || s.variants?.some((v) => v.name === selectedName));
  const variant = selected?.variants?.find((v) => v.name === selectedName);
  const [params, setParams] = useState<StrategyParams>({});
  const [presetName, setPresetName] = useState("");
  const [description, setDescription] = useState("");
  // Opened at a variant's address (?strategy=market_hedge_adv): start from its settings.
  useEffect(() => {
    if (variant) setParams((current) => Object.keys(current).length ? current : variant.params);
  }, [variant?.name]);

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
  // Your own code: archived strategies are hidden from the list (portfolios keep trading them).
  const [showArchived, setShowArchived] = useState(false);
  const archive = useMutation({
    mutationFn: ({ name, archived }: { name: string; archived: boolean }) => api.archiveCodeStrategy(name, archived),
    onSuccess: () => client.invalidateQueries({ queryKey: ["strategies"] }),
  });
  const removeCode = useMutation({
    mutationFn: (name: string) => api.deleteCodeStrategy(name),
    onSuccess: () => {
      setSearch({});
      client.invalidateQueries({ queryKey: ["strategies"] });
      client.invalidateQueries({ queryKey: ["code-strategies"] });
    },
  });

  // Code strategies are referenced by version; the learned agent and built-ins by name.
  const reference = (s: Strategy) => s.kind === "code" ? `user:${s.name}@${s.params.latest_version}` : s.name;
  const open = (path: string) => {
    if (!selected) return;
    const query = new URLSearchParams({ strategy: reference(selected) });
    if (Object.keys(params).length) query.set("params", JSON.stringify(params));
    const tickers = selected.required_tickers?.length ? selected.required_tickers : selected.needs_tickers;
    if (tickers?.length) query.set("tickers", tickers.join(","));
    navigate(`${path}?${query}`);
  };
  const evaluate = () => {
    if (!selected) return;
    const query = new URLSearchParams({ add: reference(selected) });
    if (Object.keys(params).length) query.set("params", JSON.stringify(params));
    const tickers = selected.required_tickers?.length ? selected.required_tickers : selected.needs_tickers;
    if (tickers?.length) query.set("tickers", tickers.join(","));
    navigate(`/strategies/compare?${query}`);
  };
  const edit = () => {
    if (!selected) return;
    if (selected.kind === "code") navigate(`/strategies/editor?name=${encodeURIComponent(selected.name)}`);
    else navigate(`/strategies/editor?from=${selected.name}&params=${encodeURIComponent(JSON.stringify(params))}`);
  };

  if (strategies.isLoading) return <Loading />;
  const archivedCount = (strategies.data ?? []).filter((s) => s.archived).length;
  const groups = byCategory((strategies.data ?? []).filter((s) => !s.archived || showArchived || s.name === selectedName));

  return (
    <div className="stack">
      <p className="muted">Every strategy the service can trade, with its logic and settings.</p>
      {(strategies.error || presets.error) && <ErrorBox error={strategies.error ?? presets.error} />}

      <div className="builder library">
        <aside className="builder-list panel tight">
          {groups.map(([category, list]) => (
            <div key={category}>
              <h3>{category}</h3>
              {list.map((s) => (
                <div key={s.name}>
                  <button className={`list-item ${s.name === selectedName ? "on" : ""}`} onClick={() => select(s.name)}>
                    <StrategyName title={s.title ?? s.name} code={s.strategy_code ?? s.name}
                      detail={s.archived ? "archived" : undefined} />
                    <span className="muted small">{s.portfolios.length} pf</span>
                  </button>
                  {s.variants?.map((v) => (
                    <button key={v.name} className={`list-item variant ${v.name === selectedName ? "on" : ""}`}
                      onClick={() => select(v.name, v.params)}>
                      <StrategyName title={v.title} code={v.name} />
                    </button>
                  ))}
                </div>
              ))}
            </div>
          ))}
          <p className="small muted" style={{ marginTop: 8 }}>Write your own in the{" "}
            <Link to="/strategies/editor">Editor</Link>.</p>
          {!!archivedCount && (
            <label className="small muted row" style={{ gap: 6, marginTop: 6 }}><input type="checkbox" checked={showArchived}
              onChange={(e) => setShowArchived(e.target.checked)} /> Show archived ({archivedCount})</label>)}
        </aside>

        {selected && (
          <section className="stack" style={{ gap: 14, minWidth: 0 }}>
            <Panel title={<span className="row"><StrategyName title={variant?.title ?? selected.title ?? selected.name}
              code={variant?.name ?? selected.strategy_code ?? selected.name} />
              {selected.category && <Badge>{selected.category}</Badge>}<Badge>{KIND_LABEL[selected.kind]}</Badge></span>}
              extra={selected.lookback_days ? `needs ${selected.lookback_days} days of history` : undefined}>
              <p>{selected.summary}</p>
              {selected.details && <p className="muted">{selected.details}</p>}
              {!!selected.required_tickers?.length && (
                <p className="small">Trades exactly: <b>{selected.required_tickers.join(", ")}</b></p>)}
              {selected.model && (
                <p className="small muted">Trained model: {Object.entries(selected.model)
                  .map(([k, v]) => `${k.replace(/_/g, " ")} ${Array.isArray(v) ? v.join("/") : String(v)}`)
                  .join(" · ")}</p>)}
              {selected.kind === "code" && (
                <div className="row" style={{ marginTop: 8 }}>
                  <button type="button" disabled={archive.isPending}
                    onClick={() => archive.mutate({ name: selected.name, archived: !selected.archived })}>
                    {selected.archived ? "Restore" : "Archive"}</button>
                  <button type="button" className="danger" disabled={removeCode.isPending || !!selected.portfolios.length}
                    title={selected.portfolios.length ? "A portfolio trades it: archive it instead" : undefined}
                    onClick={() => {
                      if (confirm(`Delete ${selected.name} and all ${selected.params.latest_version} version(s) of its code? `
                        + "This cannot be undone. Saved backtests keep their results.")) removeCode.mutate(selected.name);
                    }}>Delete</button>
                  <span className="small muted">{selected.archived
                    ? "Archived: hidden from the list; portfolios trading it carry on."
                    : selected.portfolios.length ? "Traded by a portfolio, so it can be archived but not deleted." : ""}</span>
                </div>)}
              {(archive.error || removeCode.error) && <ErrorBox error={archive.error ?? removeCode.error} />}
              {!!selected.portfolios.length && (
                <p className="small">Used by: {selected.portfolios.map((id, i) => (
                  <span key={id}>{i > 0 && ", "}<Link to={`/portfolios/${id}`}>{id}</Link></span>))}</p>)}
            </Panel>

            {selected.about && <About about={selected.about} />}

            <Logic strategy={selected} params={params} />

            <form className="panel tight" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
              <h3>Settings</h3>
              {selected.param_spec?.length ? (
                <div className="fields">
                  <ParamFields spec={selected.param_spec} value={params} onChange={setParams} explain />
                </div>
              ) : <p className="small muted">This strategy has no settings to adjust.</p>}
              {!!selected.param_spec?.length && <p className="small muted" style={{ marginTop: 10 }}>Defaults are starting points with the
                source shown, not recommendations: none has been shown here to work better out of sample.</p>}
              <div className="row" style={{ marginTop: 12 }}>
                <button type="button" onClick={() => open("/strategies/backtest")}>Backtest</button>
                <button type="button" onClick={evaluate}>Evaluate</button>
                {(selected.kind === "code" || !!selected.code) && <button type="button" onClick={edit}>
                  {selected.kind === "code" ? "Edit code" : "Customise in editor"}</button>}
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
            { key: "strategy", label: "Strategy", render: (p) => titleOf(p.strategy) },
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

/** The idea behind a strategy, its trade-offs, when it suits, and where it comes from. */
function About({ about }: { about: StrategyAbout }) {
  return (
    <Panel title="About this strategy">
      <p>{about.principle}</p>
      <div className="grid cols-2 about-lists">
        <div><h3>Strengths</h3><ul>{about.strengths.map((s) => <li key={s}>{s}</li>)}</ul></div>
        <div><h3>Weaknesses</h3><ul>{about.weaknesses.map((s) => <li key={s}>{s}</li>)}</ul></div>
      </div>
      <h3>Market conditions</h3><p>{about.suits}</p>
      <h3>In practice</h3><p>{about.in_practice}</p>
      <h3>References</h3>
      <ul className="small">{about.references.map((r) => <li key={r}>{r}</li>)}</ul>
    </Panel>
  );
}

/** How the strategy decides: its code (the built-in rule as editor code, or the user's own). */
function Logic({ strategy, params }: { strategy: Strategy; params: StrategyParams }) {
  const builtIn = useQuery({
    queryKey: ["strategy-code", strategy.name, params], queryFn: () => api.strategyCode(strategy.name, params),
    enabled: strategy.kind === "built-in", placeholderData: (previous) => previous,
  });
  const coded = useQuery({
    queryKey: ["code-strategy", strategy.name], queryFn: () => api.codeStrategy(strategy.name),
    enabled: strategy.kind === "code",
  });
  if (strategy.name !== "muzero" && (strategy.kind === "learned" || !strategy.code) && strategy.kind !== "code") {
    return (
      <Panel title="How it decides">
        <p>{strategy.details || strategy.summary}</p>
        <p className="small muted">{strategy.name === "quality_value" ? "It reads the Valuation page's verdicts, which editor code can't."
          : "It learns from data, so it has no fixed rule to show as code."} Source:{" "}
          <code>{strategy.kind === "learned" ? `src/service/${strategy.name.split("_")[0]}_strategy.py` : "src/service/strategies.py"}</code>.</p>
      </Panel>
    );
  }
  if (strategy.kind === "learned") {
    return (
      <Panel title="How it decides">
        <ol className="steps">
          <li>Rebuild the inputs it was trained on: 60 days of eight technical indicators per ETF, each scaled with
            its training-period mean and spread, plus the current holdings.</li>
          <li>Encode them into a hidden state, then search imagined futures with its learned model of how
            prices and rewards evolve (Monte Carlo tree search; 150 searches by default).</li>
          <li>Pick the most visited of nine portfolios: cash, equal weight, all in one ETF, or risk parity. With
            0 searches it takes the network's own first choice instead, which shows what planning adds.</li>
          <li>The risk rules then size the trade like any other strategy's. Same inputs always give the same choice.</li>
        </ol>
        <p className="small muted">Source: <code>src/service/muzero_strategy.py</code>. A trained network has no
          readable rule; its pre-registered evaluation is under Agent research.</p>
      </Panel>
    );
  }
  const code = strategy.kind === "built-in" ? builtIn.data?.code : coded.data?.code;
  return (
    <Panel title="Logic" extra={strategy.kind === "built-in" ? "the built-in rule, written as editor code" : "your code, latest version"}>
      {code ? <pre className="code-block">{code}</pre> : <Loading />}
    </Panel>
  );
}
