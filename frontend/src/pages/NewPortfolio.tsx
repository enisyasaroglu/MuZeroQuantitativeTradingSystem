import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { api } from "../api";
import { AssetPicker } from "../components/AssetPicker";
import { DEFAULT_LIMITS, RiskLimitsForm } from "../components/RiskLimitsForm";
import { ErrorBox, Panel } from "../components/ui";
import { byCategory, ParamFields, paramsFromUrl, PresetSelect, useParamSpec, useStrategyName } from "../components/StrategySettings";
import type { Broker, Execution, RebalanceFrequency, RiskLimits, StrategyParams } from "../types";

/** When orders are filled. Next close is realistic: an order decided after the close can only trade the next day. */
export function ExecutionSelect({ value, onChange }: { value: Execution; onChange: (v: Execution) => void }) {
  return (
    <label className="field">Fills
      <select value={value} onChange={(e) => onChange(e.target.value as Execution)}>
        <option value="next_close">Next close (realistic)</option>
        <option value="same_close">Same close (optimistic)</option>
      </select>
      <span className="hint">When an order decided after a close is filled</span>
    </label>
  );
}

/** The learned agent, built-in strategies with their variants, and saved code strategies pinned to their
 * latest version. Picking a strategy that trades fixed assets (MuZero, Dual Momentum) passes those assets to
 * `onRequiredTickers`; one that needs some assets among others (Trend with Hedge) passes them to `onNeedsTickers`. */
export function StrategySelect({ value, onChange, onRequiredTickers, onNeedsTickers }: {
  value: string; onChange: (v: string) => void; onRequiredTickers?: (tickers: string[]) => void;
  onNeedsTickers?: (tickers: string[]) => void;
}) {
  const strategies = useQuery({ queryKey: ["strategies"], queryFn: api.strategies });
  const coded = useQuery({ queryKey: ["code-strategies"], queryFn: api.codeStrategies });
  const known = new Set([...(strategies.data ?? []).flatMap((s) => [s.name, ...(s.variants ?? []).map((v) => v.name)]),
    ...(coded.data ?? []).map((c) => c.reference)]);

  const pick = (name: string) => {
    onChange(name);
    const base = strategies.data?.find((s) => s.name === name || s.variants?.some((v) => v.name === name));
    if (base?.required_tickers?.length) onRequiredTickers?.(base.required_tickers);
    if (base?.needs_tickers?.length) onNeedsTickers?.(base.needs_tickers);
  };
  return (
    <select value={value} onChange={(e) => pick(e.target.value)}>
      {!known.has(value) && <option value={value}>{value}</option>}
      {byCategory((strategies.data ?? []).filter((s) => s.kind !== "code")).map(([category, list]) => (
        <optgroup key={category} label={category}>
          {list.flatMap((s) => [<option key={s.name} value={s.name}>{s.title ?? s.name}</option>,
            ...(s.variants ?? []).map((v) => <option key={v.name} value={v.name}>{v.title}</option>)])}
        </optgroup>
      ))}
      {!!coded.data?.length && (
        <optgroup label="Your strategies (latest version)">
          {coded.data.map((c) => <option key={c.reference} value={c.reference}>{c.name} v{c.latest_version}</option>)}
        </optgroup>
      )}
    </select>
  );
}

export default function NewPortfolio() {
  const navigate = useNavigate();
  const client = useQueryClient();
  const [params] = useSearchParams();  // the Strategy Builder can pre-fill strategy and assets
  const [id, setId] = useState("");
  const [name, setName] = useState("");
  const [strategy, setStrategy] = useState(params.get("strategy") ?? "equal_weight");
  const [strategyParams, setStrategyParams] = useState<StrategyParams>(paramsFromUrl(params.get("params")));
  const spec = useParamSpec(strategy);
  const [cash, setCash] = useState(100000);
  const [fee, setFee] = useState(0.1);
  const [slippage, setSlippage] = useState(0.02);
  const [tickers, setTickers] = useState<string[]>(params.get("tickers")?.split(",").filter(Boolean) ?? []);
  const [limits, setLimits] = useState<RiskLimits>(DEFAULT_LIMITS);
  const [execution, setExecution] = useState<Execution>("next_close");
  const [broker, setBroker] = useState<Broker>("simulated");
  const appSettings = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  const brokerStatus = useQuery({ queryKey: ["broker"], queryFn: api.broker });
  const strategies = useQuery({ queryKey: ["strategies"], queryFn: api.strategies });
  const nameOf = useStrategyName();

  // A strategy that should not trade daily (the stock ranker, trend following) starts on its own schedule.
  const scheduleFor = (name: string, fallback: RebalanceFrequency): RebalanceFrequency => {
    const recommended = strategies.data?.find((s) => s.name === name || s.variants?.some((v) => v.name === name))
      ?.recommended_rebalance;
    return recommended && recommended !== "daily" ? recommended : fallback;
  };
  const pickStrategy = (name: string) => {
    setStrategy(name);
    setStrategyParams({});
    setLimits((l) => ({ ...l, rebalance_frequency: scheduleFor(name, appSettings.data?.settings.risk.rebalance_frequency ?? "daily") }));
  };
  // Start from the defaults on the Settings page, once they and the strategy list have loaded.
  const [defaulted, setDefaulted] = useState(false);
  useEffect(() => {
    if (defaulted || !appSettings.data || !strategies.data) return;
    const d = appSettings.data.settings;
    setCash(d.initial_cash);
    setFee(d.fee_rate * 100);
    setSlippage(d.slippage * 100);
    setExecution(d.execution);
    setLimits({ ...d.risk, rebalance_frequency: scheduleFor(strategy, d.risk.rebalance_frequency ?? "daily") });
    setDefaulted(true);
  }, [appSettings.data, strategies.data]);  // once: later edits are the user's
  const alpacaAvailable = !!brokerStatus.data?.configured && !brokerStatus.data?.portfolio;
  const onAlpaca = broker === "alpaca_paper";

  const create = useMutation({
    mutationFn: () => api.createPortfolio({
      portfolio_id: id, strategy, initial_cash: cash, fee_rate: fee / 100, slippage: slippage / 100, tickers, risk: limits,
      execution: onAlpaca ? "next_close" : execution, strategy_params: strategyParams, broker, name,
    }),
    onSuccess: (p) => {
      client.invalidateQueries();
      navigate(`/portfolios/${p.portfolio_id}`);
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    create.mutate();
  };

  return (
    <form className="stack" onSubmit={submit}>
      <div className="page-head">
        <div>
          <div className="small"><Link to="/portfolios">Portfolios</Link> /</div>
          <h1>New portfolio</h1>
          <div className="sub">It starts trading at the next finished session. Strategy, money, costs and fills cannot be
            changed later; risk limits can.</div>
        </div>
      </div>
      <Panel title="Portfolio">
        <div className="stack" style={{ gap: 14 }}>
          <fieldset>
            <legend>Basics</legend>
            <div className="fields cols-3">
              <label className="field">Portfolio ID
                <input required value={id} onChange={(e) => setId(e.target.value.toLowerCase())}
                  placeholder="e.g. careful_momentum" pattern="[a-z0-9][a-z0-9_\-]{1,62}" />
                <span className="hint">Lower case letters, digits, _ or -</span>
              </label>
              <label className="field">Name
                <input value={name} onChange={(e) => setName(e.target.value)} maxLength={80}
                  placeholder="e.g. Careful Momentum, US stocks" />
                <span className="hint">What the app shows; the ID if left empty</span>
              </label>
              <label className="field">Strategy
                <StrategySelect value={strategy} onChange={pickStrategy} onRequiredTickers={setTickers}
                  onNeedsTickers={(needed) => setTickers((t) => [...t, ...needed.filter((n) => !t.includes(n))])} />
                <span className="hint"><code>{nameOf(strategy).code}</code> · <Link to="/library">What each strategy does</Link></span>
              </label>
              <PresetSelect onLoad={(p) => { setStrategy(p.strategy); setStrategyParams(p.params); }} />
            </div>
          </fieldset>
          {spec.length > 0 && (
            <fieldset>
              <legend>Strategy settings</legend>
              <div className="fields cols-3"><ParamFields spec={spec} value={strategyParams} onChange={setStrategyParams} /></div>
            </fieldset>
          )}
          <fieldset>
            <legend>Trading and costs</legend>
            <div className="fields cols-3">
              <label className="field">Broker
                <select value={broker} onChange={(e) => setBroker(e.target.value as Broker)}>
                  <option value="simulated">Built-in simulator</option>
                  <option value="alpaca_paper" disabled={!alpacaAvailable}>Alpaca paper account</option>
                </select>
                <span className="hint">{brokerStatus.data?.portfolio
                  ? `The paper account is used by ${brokerStatus.data.portfolio}`
                  : brokerStatus.data?.configured ? "Orders go to Alpaca's paper simulator"
                    : <>Alpaca keys not set; see <Link to="/settings/trading">Settings</Link></>}</span>
              </label>
              {!onAlpaca && <ExecutionSelect value={execution} onChange={setExecution} />}
              <label className="field">Starting cash ($)
                <input type="number" min="1000" step="1000" value={cash} disabled={onAlpaca}
                  onChange={(e) => setCash(Number(e.target.value))} />
                <span className="hint">{onAlpaca ? "The paper account's equity" : "Paper money, not real"}</span>
              </label>
              {!onAlpaca && <>
                <label className="field">Fee (%)
                  <input type="number" min="0" step="0.01" value={fee} onChange={(e) => setFee(Number(e.target.value))} />
                  <span className="hint">Of each trade's value</span>
                </label>
                <label className="field">Slippage (%)
                  <input type="number" min="0" step="0.01" value={slippage}
                    onChange={(e) => setSlippage(Number(e.target.value))} />
                  <span className="hint">Price moving against each order</span>
                </label>
              </>}
            </div>
            {onAlpaca && <p className="small muted" style={{ marginBottom: 0 }}>Orders are sent after 7pm ET as whole
              shares for the next opening auction, and the ledger records Alpaca's actual fills. Start from a flat paper
              account.</p>}
          </fieldset>
          <fieldset>
            <legend>Assets</legend>
            <AssetPicker value={tickers} onChange={setTickers} />
          </fieldset>
        </div>
      </Panel>
      <Panel title="Risk management"><RiskLimitsForm value={limits} onChange={setLimits} /></Panel>
      {create.isError && <ErrorBox error={create.error} />}
      <div className="row">
        <button className="primary" type="submit" disabled={create.isPending || !tickers.length}>
          {create.isPending ? "Creating…" : "Create portfolio"}</button>
        <Link to="/portfolios"><button type="button" className="ghost">Cancel</button></Link>
      </div>
    </form>
  );
}
