import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";

import { api } from "../api";
import { DrawdownArea, Legend, MultiLine } from "../components/charts";
import { DEFAULT_LIMITS, describeLimits, RiskLimitsForm } from "../components/RiskLimitsForm";
import { Badge, ErrorBox, GradeBadge, Loading, Panel, Stat, Table } from "../components/ui";
import { label, money, num, pct, signedPct, tone } from "../format";
import type { Backtest, Execution, RiskLimits, StrategyParams } from "../types";
import { AssetPicker } from "../components/AssetPicker";
import { formatParams, ParamFields, paramsFromUrl, PresetSelect, StrategyName, useParamSpec } from "../components/StrategySettings";
import { ExecutionSelect, StrategySelect } from "./NewPortfolio";

const isoDaysAgo = (days: number) => new Date(Date.now() - days * 86_400_000).toISOString().slice(0, 10);

export default function Backtests() {
  const { id } = useParams();
  const [search] = useSearchParams();  // the Strategy Library can pre-fill strategy, settings and assets
  const navigate = useNavigate();
  const client = useQueryClient();
  const history = useQuery({ queryKey: ["backtests"], queryFn: api.backtests });
  const selected = useQuery({ queryKey: ["backtest", id], queryFn: () => api.backtest(Number(id)), enabled: !!id });

  const [name, setName] = useState("");
  const [strategy, setStrategy] = useState(search.get("strategy") ?? "momentum");
  const [params, setParams] = useState<StrategyParams>(paramsFromUrl(search.get("params")));
  const spec = useParamSpec(strategy);
  const [start, setStart] = useState(isoDaysAgo(365 * 3));
  const [end, setEnd] = useState(isoDaysAgo(1));
  const [cash, setCash] = useState(100000);
  const [tickers, setTickers] = useState<string[]>(search.get("tickers")?.split(",").filter(Boolean) ?? []);
  const [limits, setLimits] = useState<RiskLimits>(DEFAULT_LIMITS);
  const [execution, setExecution] = useState<Execution>("next_close");
  const pickStrategy = (name: string) => { setStrategy(name); setParams({}); };

  const run = useMutation({
    mutationFn: () => api.runBacktest({
      name: name || `${strategy} ${start}…${end}`, start, end, strategy, initial_cash: cash,
      fee_rate: 0.001, slippage: 0.0002, tickers, risk: limits, execution, strategy_params: params,
    }),
    onSuccess: (b) => {
      client.invalidateQueries({ queryKey: ["backtests"] });
      client.setQueryData(["backtest", String(b.id)], b);
      navigate(`/strategies/backtest/${b.id}`);
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    run.mutate();
  };

  return (
    <div className="stack">
      <p className="muted">One strategy over past prices, traded by the live trading code (fees 0.1%, slippage
        0.02%). To compare strategies, use <Link to="/strategies/compare">Compare</Link>.</p>

      <form onSubmit={submit} className="stack">
        <Panel title="New backtest">
          <div className="fields">
            <label className="field">Name<input value={name} onChange={(e) => setName(e.target.value)} placeholder="optional" /></label>
            <label className="field">Strategy<StrategySelect value={strategy} onChange={pickStrategy} onRequiredTickers={setTickers}
              onNeedsTickers={(needed) => setTickers((t) => [...t, ...needed.filter((n) => !t.includes(n))])} /></label>
            <PresetSelect onLoad={(p) => { setStrategy(p.strategy); setParams(p.params); }} />
            <ParamFields spec={spec} value={params} onChange={setParams} />
            <ExecutionSelect value={execution} onChange={setExecution} />
            <label className="field">Start<input type="date" required value={start} onChange={(e) => setStart(e.target.value)} /></label>
            <label className="field">End<input type="date" required value={end} onChange={(e) => setEnd(e.target.value)} /></label>
            <label className="field">Starting cash ($)
              <input type="number" min="1000" step="1000" value={cash} onChange={(e) => setCash(Number(e.target.value))} /></label>
          </div>
          <h3 style={{ marginTop: 16 }}>Assets</h3>
          <AssetPicker value={tickers} onChange={setTickers} />
          <details style={{ marginTop: 14 }}>
            <summary style={{ cursor: "pointer", fontWeight: 600 }}>Risk rules: {describeLimits(limits)[0]}…</summary>
            <div style={{ marginTop: 12 }}><RiskLimitsForm value={limits} onChange={setLimits} /></div>
          </details>
          <div className="row" style={{ marginTop: 14 }}>
            <button className="primary" type="submit" disabled={run.isPending || !tickers.length}>
              {run.isPending ? "Running… (prices may need downloading)" : "Run backtest"}</button>
          </div>
          {run.isError && <div style={{ marginTop: 10 }}><ErrorBox error={run.error} /></div>}
        </Panel>
      </form>

      {id && (selected.isError ? <ErrorBox error={selected.error} /> : selected.data ? <Result b={selected.data} /> : <Loading />)}

      <Panel title="Saved backtests" extra="Grade: Sharpe against SPY's over the same days">
        <GradeLegend />
        <Table rows={history.data} empty="No backtests yet." columns={[
          { key: "grade", label: "Grade", render: (b) => <GradeBadge grade={b.summary.grade} /> },
          { key: "name", label: "Name", render: (b) => <Link to={`/strategies/backtest/${b.id}`}>{b.name}</Link> },
          { key: "strategy", label: "Strategy",
            render: (b) => <><StrategyName name={b.config.strategy} /> <span className="muted small">{formatParams(b.config.strategy_params)}</span></> },
          { key: "period", label: "Period", render: (b) => `${b.start} → ${b.end}` },
          { key: "ret", label: "Return", right: true,
            render: (b) => <span className={tone(b.summary.total_return)}>{signedPct(b.summary.total_return)}</span> },
          { key: "bench", label: "Benchmark", right: true, render: (b) => signedPct(b.summary.benchmark_return) },
          { key: "sharpe", label: "Sharpe", right: true, render: (b) => num(b.summary.sharpe) },
          { key: "spy_sharpe", label: "SPY Sharpe", right: true,
            render: (b) => b.summary.benchmark_sharpe == null ? "–" : num(b.summary.benchmark_sharpe) },
          { key: "dd", label: "Max DD", right: true, render: (b) => pct(b.summary.max_drawdown) },
          { key: "created_at", label: "Run at (UTC)" },
        ]} />
      </Panel>
    </div>
  );
}

function GradeLegend() {
  return (
    <p className="small muted row" style={{ gap: 8, flexWrap: "wrap", margin: "0 0 10px" }}>
      <GradeBadge grade={{ level: "green", label: "Good", reason: "" }} /> Sharpe at least SPY's
      <GradeBadge grade={{ level: "yellow", label: "Fine", reason: "" }} /> at least half
      <GradeBadge grade={{ level: "orange", label: "Danger", reason: "" }} /> at least a quarter
      <GradeBadge grade={{ level: "red", label: "Fail", reason: "" }} /> less, or no better than cash.
      A drawdown deeper than SPY's drops one colour. Under a year is not graded.
    </p>
  );
}

export function Result({ b }: { b: Backtest }) {
  const s = b.result.summary;
  const series = [
    { key: "equity", label: b.config.strategy, width: 2.2 },
    { key: "benchmark", label: `${s.benchmark} buy and hold`, dashed: true },
    { key: "equal_weight", label: "Equal weight, daily", dashed: true },
  ];
  return (
    <div className="stack">
      <Panel title={<span className="row">{b.name}<Badge>{b.start} → {b.end}</Badge><GradeBadge grade={b.summary.grade} /></span>}
        extra={describeLimits(b.config.risk).join(" · ")}>
        <div className="stats">
          <Stat k="Final equity" v={money(s.final_equity)} />
          <Stat k="Return" v={signedPct(s.total_return)} cls={tone(s.total_return)} />
          <Stat k={`${s.benchmark} return`} v={signedPct(s.benchmark_return)} />
          <Stat k="Fills" v={(s.execution ?? "same_close") === "next_close" ? "next close" : "same close"} />
          <Stat k="CAGR" v={signedPct(s.cagr)} />
          <Stat k="Sharpe" v={num(s.sharpe)} />
          <Stat k="Sortino" v={num(s.sortino)} />
          <Stat k="Volatility" v={pct(s.volatility)} />
          <Stat k="Max drawdown" v={pct(s.max_drawdown)} cls="bad" />
          {s.benchmark_sharpe != null && <Stat k={`${s.benchmark} Sharpe`} v={num(s.benchmark_sharpe)} />}
          {s.benchmark_max_drawdown != null && <Stat k={`${s.benchmark} max drawdown`} v={pct(s.benchmark_max_drawdown)} />}
          <Stat k="Orders" v={s.orders} small />
          <Stat k="Fees paid" v={money(s.commission)} small />
          <Stat k="Turnover / year" v={`${num(s.turnover_per_year, 1)}×`} small />
          <Stat k="Trading days" v={s.days} small />
        </div>
        {b.summary.grade && <p className={`notice grade-note ${b.summary.grade.level}`} style={{ marginTop: 12 }}>
          <b>{b.summary.grade.label}:</b> {b.summary.grade.reason}.</p>}
        <p className="small muted" style={{ marginTop: 10 }}>Sharpe and Sortino over the risk-free rate:{" "}
          {s.risk_free ?? "0% (saved before the T-bill rate was used)"}.</p>
      </Panel>
      <Panel title="Equity">
        <MultiLine data={b.result.curve} series={series} format={(v) => money(v)} />
        <Legend series={series} />
      </Panel>
      <div className="grid cols-2">
        <Panel title="Drawdown">
          <DrawdownArea data={b.result.curve.map((r) => ({ date: r.date, drawdown: -r.drawdown }))} />
        </Panel>
        <Panel title="Risk rules that fired">
          <Table rows={Object.entries(s.risk_events).map(([rule, n]) => ({ rule, n }))} empty="None." columns={[
            { key: "rule", label: "Rule", render: (r) => label(r.rule) },
            { key: "n", label: "Days", right: true, render: (r) => String(r.n) },
          ]} />
        </Panel>
      </div>
      <Panel title="Risk events" extra="latest 500">
        <Table rows={b.result.risk_events} empty="No risk rule fired." columns={[
          { key: "date", label: "Date" }, { key: "rule", label: "Rule", render: (r) => label(r.rule) },
          { key: "symbol", label: "Asset", render: (r) => r.symbol ?? "–" }, { key: "detail", label: "Detail", wrap: true },
        ]} />
      </Panel>
    </div>
  );
}
