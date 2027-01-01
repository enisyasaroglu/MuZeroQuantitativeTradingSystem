import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";

import { api } from "../api";
import { AssetPicker } from "../components/AssetPicker";
import { Legend, MultiLine, SERIES_COLORS } from "../components/charts";
import { MonteCarlo } from "../components/MonteCarlo";
import { DEFAULT_LIMITS, RebalanceSelect, RiskLimitsForm } from "../components/RiskLimitsForm";
import { formatParams, ParamFields, paramsFromUrl, PresetSelect, useParamSpec } from "../components/StrategySettings";
import { Badge, ErrorBox, Panel, Table } from "../components/ui";
import { money, num, pct, signedPct, tone } from "../format";
import type {
  EvaluationItem, EvaluationReport, EvaluationStrategy, Execution, RebalanceFrequency, RiskLimits, WindowStats,
} from "../types";
import { ExecutionSelect, StrategySelect } from "./NewPortfolio";

const isoDaysAgo = (days: number) => new Date(Date.now() - days * 86_400_000).toISOString().slice(0, 10);
const ci = (v?: [number, number]) => (v ? `${num(v[0])} to ${num(v[1])}` : "–");
const MAX_STRATEGIES = 8;

/** Compare strategies under identical conditions, and read the reports. */
export default function Evaluations() {
  const { id } = useParams();
  const navigate = useNavigate();
  const list = useQuery({
    queryKey: ["evaluations"], queryFn: api.evaluations,
    refetchInterval: (q) => (q.state.data?.some((e) => e.status === "running") ? 2000 : false),
  });
  const selected = useQuery({
    queryKey: ["evaluation", id], queryFn: () => api.evaluation(Number(id)), enabled: !!id,
    refetchInterval: (q) => (q.state.data?.status === "running" ? 2000 : false),
  });

  return (
    <div className="stack">
      <p className="muted">One or more strategies on identical prices, costs and rules, so differences come from the
        strategies. Past results only, not a promise of future returns.</p>
      {id && selected.data ? <EvaluationView item={selected.data} /> : <EvaluationForm />}
      <Panel title="Evaluations">
        <Table rows={list.data} error={list.error} empty="None yet." onRowClick={(e) => navigate(`/strategies/compare/${e.id}`)}
          columns={[
            { key: "id", label: "#" },
            { key: "name", label: "Name" },
            { key: "strategies", label: "Strategies", wrap: true,
              render: (e) => e.spec.strategies.map((s) => s.label || s.strategy).join(", ") },
            { key: "period", label: "Period", render: (e) => `${e.spec.start} → ${e.spec.end}` },
            { key: "status", label: "Status", render: (e) => <Status item={e} /> },
            { key: "created_at", label: "Created", render: (e) => e.created_at.slice(0, 16).replace("T", " ") },
          ]} />
        {id && <p className="small" style={{ marginTop: 8 }}><Link to="/strategies/compare">New evaluation</Link></p>}
      </Panel>
    </div>
  );
}

function Status({ item }: { item: EvaluationItem }) {
  if (item.status === "completed") return <Badge tone="good">completed</Badge>;
  if (item.status === "failed") return <span title={item.message}><Badge tone="bad">failed</Badge></span>;
  return <span className="row"><Badge tone="warn">{pct(item.progress, 0)}</Badge>
    <span className="small muted">{item.message}</span></span>;
}

// ---------- Kelly ----------

function Kelly({ kelly, rows }: { kelly: NonNullable<EvaluationReport["kelly"]>; rows: string[] }) {
  const times = (v: number) => `${num(v, 1)}x`;
  return (
    <Panel title="Kelly: how much to bet" extra="average return over cash ÷ variance">
      <p className="small muted">Full Kelly is the share of your money that would have grown it fastest, if you had known the
        edge exactly. Above 1x means borrowing. Nobody knows the edge exactly, so the cautious size is half of the low end of the
        range, from 0% to 100%. It rests on this period's returns, and picking the best of many strategies still flatters it.</p>
      <Table rows={rows} columns={[
        { key: "label", label: "Strategy", wrap: true, render: (l) => l },
        { key: "full", label: "Full Kelly", right: true, render: (l) => times(kelly[l].full) },
        { key: "cautious", label: "Cautious size", right: true, render: (l) => pct(kelly[l].cautious, 0) },
        { key: "ci", label: "95% range", right: true, render: (l) => `${times(kelly[l].ci[0])} to ${times(kelly[l].ci[1])}` },
        { key: "return", label: "Return / year at full", right: true,
          render: (l) => signedPct(kelly[l].at_full?.annual_return) },
        { key: "fall", label: "Worst fall at full", right: true, render: (l) => pct(kelly[l].at_full?.max_drawdown, 0) },
      ]} />
    </Panel>
  );
}

// ---------- the request ----------

function StrategyRow({ value, onChange, onRemove }: {
  value: EvaluationStrategy; onChange: (v: EvaluationStrategy) => void; onRemove?: () => void;
}) {
  const spec = useParamSpec(value.strategy);
  return (
    <div className="fields eval-strategy">
      <label className="field">Strategy
        <StrategySelect value={value.strategy} onChange={(strategy) => onChange({ ...value, strategy, params: {} })} />
      </label>
      <PresetSelect onLoad={(p) => onChange({ ...value, strategy: p.strategy, params: p.params, label: p.name })} />
      <ParamFields spec={spec} value={value.params} onChange={(params) => onChange({ ...value, params })} />
      <label className="field">Label
        <input value={value.label} maxLength={64} placeholder="automatic"
          onChange={(e) => onChange({ ...value, label: e.target.value })} /></label>
      {onRemove && <div className="field"><span>&nbsp;</span><button type="button" onClick={onRemove}>Remove</button></div>}
    </div>
  );
}

function EvaluationForm() {
  const client = useQueryClient();
  const navigate = useNavigate();
  const [search] = useSearchParams();  // the Library sends ?add=<strategy>&params=... to evaluate one strategy
  const [name, setName] = useState("");
  const [strategies, setStrategies] = useState<EvaluationStrategy[]>(() => {
    const added = search.get("add");
    const reference = { strategy: "equal_weight", params: {}, label: "" };
    if (!added) return [reference, { strategy: "momentum", params: {}, label: "" },
      { strategy: "trend_filter", params: {}, label: "" }];
    const first = { strategy: added, params: paramsFromUrl(search.get("params")), label: "" };
    return added === "equal_weight" ? [first] : [first, reference];
  });
  const [tickersFromUrl] = useState(() => search.get("tickers")?.split(",").filter(Boolean) ?? []);
  const [start, setStart] = useState(isoDaysAgo(365 * 6));
  const [end, setEnd] = useState(isoDaysAgo(1));
  const [cash, setCash] = useState(100000);
  const [fee, setFee] = useState(0.1);
  const [slippage, setSlippage] = useState(0.02);
  const [execution, setExecution] = useState<Execution>("next_close");
  const [rebalance, setRebalance] = useState<RebalanceFrequency>("daily");
  const [tickers, setTickers] = useState<string[]>(tickersFromUrl);
  const [useRisk, setUseRisk] = useState(false);
  const [limits, setLimits] = useState<RiskLimits>(DEFAULT_LIMITS);
  const [windowMonths, setWindowMonths] = useState(12);
  const [trainMonths, setTrainMonths] = useState(24);
  const [multipliers, setMultipliers] = useState("0, 1, 2, 4");
  const [sensitivity, setSensitivity] = useState(true);

  const run = useMutation({
    mutationFn: () => api.runEvaluation({
      name: name || `${strategies.length} strategies ${start}…${end}`, strategies, start, end, tickers,
      initial_cash: cash, fee_rate: fee / 100, slippage: slippage / 100, execution, rebalance_frequency: rebalance,
      risk: useRisk ? limits : null, window_months: windowMonths, train_months: trainMonths,
      cost_multipliers: multipliers.split(",").map((m) => Number(m.trim())).filter((m) => !Number.isNaN(m)),
      sensitivity,
    }),
    onSuccess: (e) => {
      client.invalidateQueries({ queryKey: ["evaluations"] });
      navigate(`/strategies/compare/${e.id}`);
    },
  });
  const submit = (e: FormEvent) => { e.preventDefault(); run.mutate(); };
  const update = (i: number, v: EvaluationStrategy) => setStrategies(strategies.map((s, j) => (j === i ? v : s)));

  return (
    <form onSubmit={submit} className="stack">
      <Panel title="Strategies to compare" extra="the first one is the reference">
        <div className="stack" style={{ gap: 10 }}>
          {strategies.map((s, i) => (
            <StrategyRow key={i} value={s} onChange={(v) => update(i, v)}
              onRemove={strategies.length > 1 ? () => setStrategies(strategies.filter((_, j) => j !== i)) : undefined} />
          ))}
          {strategies.length < MAX_STRATEGIES && (
            <div><button type="button" onClick={() => setStrategies([...strategies,
              { strategy: "equal_weight", params: {}, label: "" }])}>Add strategy</button></div>)}
        </div>
      </Panel>
      <Panel title="Identical conditions for every strategy">
        <div className="fields">
          <label className="field">Name<input value={name} onChange={(e) => setName(e.target.value)} placeholder="optional" /></label>
          <label className="field">Start<input type="date" required value={start} onChange={(e) => setStart(e.target.value)} /></label>
          <label className="field">End<input type="date" required value={end} onChange={(e) => setEnd(e.target.value)} /></label>
          <label className="field">Starting cash ($)
            <input type="number" min="1000" step="1000" value={cash} onChange={(e) => setCash(Number(e.target.value))} /></label>
          <label className="field">Fee (% of traded value)
            <input type="number" min="0" step="0.01" value={fee} onChange={(e) => setFee(Number(e.target.value))} /></label>
          <label className="field">Slippage (%)
            <input type="number" min="0" step="0.01" value={slippage} onChange={(e) => setSlippage(Number(e.target.value))} /></label>
          <ExecutionSelect value={execution} onChange={setExecution} />
          <RebalanceSelect value={rebalance} onChange={setRebalance} />
        </div>
        <h3 style={{ marginTop: 14 }}>Assets</h3>
        <AssetPicker value={tickers} onChange={setTickers} />
        <label className="row" style={{ marginTop: 14 }}>
          <input type="checkbox" checked={useRisk} onChange={(e) => setUseRisk(e.target.checked)} />
          Apply portfolio risk rules (drawdown kill switch, caps…) to every strategy
        </label>
        <p className="small muted">Off by default: with a drawdown kill switch, a strategy that hits the limit holds
          cash for the rest of the period, and the comparison mostly shows which one hit it first.</p>
        {useRisk && <RiskLimitsForm value={limits} onChange={setLimits} schedule={false} />}
      </Panel>
      <Panel title="Analyses">
        <div className="fields">
          <label className="field">Window (months)
            <input type="number" min="3" max="36" value={windowMonths} onChange={(e) => setWindowMonths(Number(e.target.value))} />
            <span className="hint">rolling and walk-forward test windows</span></label>
          <label className="field">Walk-forward training (months)
            <input type="number" min="6" max="60" value={trainMonths} onChange={(e) => setTrainMonths(Number(e.target.value))} />
            <span className="hint">history used to choose settings</span></label>
          <label className="field">Cost multipliers
            <input value={multipliers} onChange={(e) => setMultipliers(e.target.value)} />
            <span className="hint">0 = before costs; 1 is always included</span></label>
          <label className="field">Settings sensitivity
            <select value={sensitivity ? "yes" : "no"} onChange={(e) => setSensitivity(e.target.value === "yes")}>
              <option value="yes">yes (also enables walk-forward)</option><option value="no">no (faster)</option>
            </select></label>
        </div>
        <div className="row" style={{ marginTop: 14 }}>
          <button type="submit" className="primary" disabled={run.isPending}>Run evaluation</button>
          <span className="small muted">Runs in the background; a long period with many strategies takes minutes.</span>
        </div>
        {run.error && <ErrorBox error={run.error} />}
      </Panel>
    </form>
  );
}

// ---------- the report ----------

function EvaluationView({ item }: { item: EvaluationItem }) {
  if (item.status === "running") {
    return <Panel title={item.name}><p>Running: {pct(item.progress, 0)} · {item.message}</p>
      <div className="progress"><div style={{ width: `${item.progress * 100}%` }} /></div></Panel>;
  }
  if (item.status === "failed" || !item.report) {
    return <Panel title={item.name}><ErrorBox error={item.message} /></Panel>;
  }
  return <Report item={item} report={item.report} />;
}

function Report({ item, report }: { item: EvaluationItem; report: EvaluationReport }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const rerun = useMutation({
    mutationFn: () => api.rerunEvaluation(item.id),
    onSuccess: (e) => {
      client.invalidateQueries({ queryKey: ["evaluations"] });
      navigate(`/strategies/compare/${e.id}`);
    },
  });
  const p = report.provenance;
  const luck = report.summary.find((r) => r.deflated_sharpe)?.deflated_sharpe?.expected_max_sharpe;
  const labels = report.summary.filter((r) => r.strategy !== "benchmark").map((r) => r.label);
  const columns = [...labels, p.benchmark];
  const series = columns.map((key, i) => ({
    key, label: key, color: SERIES_COLORS[i % SERIES_COLORS.length], dashed: key === p.benchmark,
  }));
  const ws = (row: Record<string, unknown>, key: string) => row[key] as WindowStats;

  return (
    <div className="stack">
      <Panel title={<span className="row">{item.name}<Badge>{p.first_day} → {p.last_day}</Badge></span>}
        extra={<span className="row">
          {p.snapshot && <button type="button" className="ghost" disabled={rerun.isPending}
            title="The same request on exactly the same prices and rates, with the current code"
            onClick={() => rerun.mutate()}>Rerun on the same data</button>}
          <a href={`/api/evaluations/${item.id}/report.md`}>Markdown report</a>
          <a href={`/api/evaluations/${item.id}`} target="_blank" rel="noreferrer">JSON</a></span>}>
        <p className="small muted">{p.trading_days} trading days · {report.spec.tickers.join(", ")} · fees{" "}
          {pct(report.spec.fee_rate, 2)}, slippage {pct(report.spec.slippage, 3)} · fills{" "}
          {report.spec.execution.replace("_", " ")} · rebalances {report.spec.risk.rebalance_frequency ?? "daily"} ·{" "}
          {money(report.spec.initial_cash)} · {p.runs} simulations ·
          code <code>{p.code_version.slice(0, 12)}</code> · data <code>{p.data_sha256.slice(0, 12)}</code> ·
          risk-free rate {p.risk_free ?? "zero"}{p.risk_free_average ? `, ${pct(p.risk_free_average, 2)} a year` : ""}</p>
        {rerun.error && <ErrorBox error={rerun.error} />}
        <div className="notice warn"><b>Read this first</b><ul>{report.warnings.map((w) => <li key={w}>{w}</li>)}</ul></div>
        <MultiLine data={report.curves} series={series} format={(v) => num(v, 3)} />
        <Legend series={series} />
        <p className="small muted">Growth of 1, after costs.</p>
      </Panel>

      <Panel title="Summary" extra={`reference: ${p.reference}; intervals are 95% block bootstrap`}>
        <Table rows={report.summary} columns={[
          { key: "label", label: "Strategy", wrap: true },
          { key: "total_return", label: "Return", right: true,
            render: (r) => <span className={tone(r.total_return)}>{signedPct(r.total_return)}</span> },
          { key: "cagr", label: "CAGR", right: true, render: (r) => signedPct(r.cagr) },
          { key: "volatility", label: "Vol", right: true, render: (r) => pct(r.volatility) },
          { key: "sharpe", label: "Sharpe", right: true, render: (r) => <span title={ci(r.sharpe_ci)}>{num(r.sharpe)}</span> },
          { key: "sharpe_ci", label: "Sharpe 95% CI", right: true, render: (r) => ci(r.sharpe_ci) },
          { key: "deflated", label: "Deflated Sharpe", right: true, render: (r) => {
            const d = r.deflated_sharpe;
            if (!d || d.probability == null) return "–";
            return <span className={d.probability >= 0.95 ? "good" : d.probability < 0.5 ? "bad" : ""}
              title={`Probability the Sharpe beats the best of ${d.trials} skill-less strategies (${num(
                d.expected_max_sharpe)})`}>{pct(d.probability, 0)}</span>;
          } },
          { key: "sortino", label: "Sortino", right: true, render: (r) => num(r.sortino) },
          { key: "max_drawdown", label: "Max DD", right: true, render: (r) => pct(r.max_drawdown) },
          { key: "var_95", label: "VaR 95", right: true, render: (r) => pct(r.var_95, 2) },
          { key: "vs_spy", label: "Sharpe − SPY, CI", right: true, render: (r) => ci(r.sharpe_vs_benchmark_ci) },
          { key: "vs_ref", label: "Sharpe − ref, CI", right: true, render: (r) => ci(r.sharpe_vs_reference_ci) },
          { key: "beta", label: "Beta", right: true, render: (r) => num(r.beta) },
          { key: "information_ratio", label: "Info ratio", right: true, render: (r) => num(r.information_ratio) },
          { key: "cost_drag_per_year", label: "Costs / yr", right: true, render: (r) => pct(r.cost_drag_per_year, 2) },
          { key: "turnover_per_year", label: "Turnover / yr", right: true, render: (r) => num(r.turnover_per_year, 1) },
          { key: "average_exposure", label: "Invested", right: true, render: (r) => pct(r.average_exposure, 0) },
        ]} />
        <p className="small muted">A difference interval that contains zero means no detectable difference.
          Sharpe, Sortino and alpha are over the T-bill rate.{p.trials ? <> Deflated Sharpe: the probability the
          Sharpe is real, allowing for the {p.trials} strategy configurations tried in this database; the best
          of {p.trials} strategies with no skill would show a Sharpe of about {num(luck)} by luck. 95% or more
          is convincing.</> : null}</p>
      </Panel>

      <Panel title={`Rolling ${report.rolling.window_months}-month windows`} extra="each window on its own">
        <Table rows={Object.entries(report.rolling.consistency)} columns={[
          { key: "label", label: "Strategy", render: ([l]) => l },
          { key: "windows", label: "Windows", right: true, render: ([, c]) => c.windows },
          { key: "positive", label: "Positive", right: true, render: ([, c]) => pct(c.positive, 0) },
          { key: "beat", label: "Beat SPY", right: true, render: ([, c]) => pct(c.beat_benchmark, 0) },
          { key: "ref", label: "Beat reference", right: true,
            render: ([, c]) => (c.beat_reference === null ? "–" : pct(c.beat_reference, 0)) },
          { key: "worst", label: "Worst", right: true, render: ([, c]) => signedPct(c.worst) },
          { key: "best", label: "Best", right: true, render: ([, c]) => signedPct(c.best) },
        ]} />
        <Table rows={report.rolling.windows} columns={[
          { key: "start", label: "Window", render: (w) => `${w.start} → ${w.end}` },
          ...columns.map((c) => ({ key: c, label: c, right: true,
            render: (w: Record<string, unknown>) => {
              const s = ws(w, c);
              return <span className={tone(s.total_return)} title={`Sharpe ${num(s.sharpe)}`}>{signedPct(s.total_return)}</span>;
            } })),
        ]} />
      </Panel>

      {!!report.walk_forward.length && (
        <Panel title="Walk-forward" extra={`settings chosen on the previous ${report.spec.train_months} months only`}>
          <Table rows={report.walk_forward} columns={[
            { key: "label", label: "Strategy", wrap: true },
            { key: "from", label: "Tested from", render: (w) => w.first_test_day },
            { key: "wf", label: "Walk-forward", right: true,
              render: (w) => `${signedPct(w.walk_forward.total_return)} / ${num(w.walk_forward.sharpe)}` },
            { key: "fixed", label: "Fixed settings", right: true,
              render: (w) => `${signedPct(w.fixed_settings.total_return)} / ${num(w.fixed_settings.sharpe)}` },
            { key: "spy", label: "SPY", right: true, render: (w) => `${signedPct(w.SPY.total_return)} / ${num(w.SPY.sharpe)}` },
            { key: "choices", label: "Settings chosen per window", wrap: true,
              render: (w) => w.windows.map((x) => formatParams(x.chosen)).join(" → ") },
          ]} />
          <p className="small muted">Return / Sharpe over the same test days. Switching settings between windows is not
            charged a rebalancing cost.</p>
        </Panel>
      )}

      <div className="grid cols-2">
        {(["trend", "volatility"] as const).map((dimension) => {
          const groups = report.regimes[dimension] ?? {};
          const names = Object.keys(groups);
          return (
            <Panel key={dimension} title={`Regimes: ${dimension}`} extra={report.regimes.definitions[dimension]}>
              <Table rows={columns} columns={[
                { key: "label", label: "Strategy", wrap: true, render: (l) => l },
                ...names.map((n) => ({ key: n, label: `${n} (${groups[n][p.benchmark]?.days ?? 0} d)`, right: true,
                  render: (l: string) => `${signedPct(groups[n][l]?.annual_return)} / ${num(groups[n][l]?.sharpe)}` })),
              ]} />
              <p className="small muted">Annualised return / Sharpe on the days of each regime.</p>
            </Panel>
          );
        })}
      </div>

      {report.monte_carlo && <MonteCarlo mc={report.monte_carlo} labels={labels} benchmark={p.benchmark} />}
      {report.kelly && <Kelly kelly={report.kelly} rows={[...labels, p.benchmark]} />}

      <Panel title="Stress" extra="crises inside the period, and each strategy's worst 20 trading days">
        <Table rows={report.stress.events} empty="No listed crisis falls inside this period." columns={[
          { key: "name", label: "Period", wrap: true, render: (e) => <span title={e.description}>{e.name}</span> },
          { key: "dates", label: "Dates", render: (e) => `${e.start} → ${e.end}` },
          ...columns.map((c) => ({ key: c, label: c, right: true,
            render: (e: Record<string, unknown>) => {
              const s = ws(e, c);
              return <span className={tone(s.total_return)} title={`max drawdown ${pct(s.max_drawdown)}`}>
                {signedPct(s.total_return)}</span>;
            } })),
        ]} />
        <Table rows={Object.entries(report.stress.worst_20_days)} columns={[
          { key: "label", label: "Worst 20 days", render: ([l]) => l },
          { key: "return", label: "Return", right: true, render: ([, w]) => <span className="bad">{signedPct(w.return)}</span> },
          { key: "ending", label: "Ending", right: true, render: ([, w]) => w.ending },
        ]} />
      </Panel>

      <div className="grid cols-2">
        <Panel title="Costs" extra="same runs with fees and slippage multiplied">
          <Table rows={report.costs} columns={[
            { key: "label", label: "Strategy", wrap: true },
            { key: "multiplier", label: "Costs ×", right: true, render: (c) => `${c.multiplier}` },
            { key: "total_return", label: "Return", right: true, render: (c) => signedPct(c.total_return) },
            { key: "sharpe", label: "Sharpe", right: true, render: (c) => num(c.sharpe) },
            { key: "costs_paid", label: "Costs paid", right: true, render: (c) => money(c.costs_paid) },
          ]} />
        </Panel>
        <Panel title="Sensitivity to settings" extra="one setting changed at a time">
          <Table rows={report.sensitivity} empty="No strategy with settings, or sensitivity was off." columns={[
            { key: "label", label: "Strategy", wrap: true },
            { key: "setting", label: "Setting" },
            { key: "points", label: "Value: Sharpe", wrap: true, render: (s) => s.points.map((x) => (
              <span key={x.value} className={x.chosen ? "strong" : ""}>{x.value}: {num(x.sharpe)}{"  "}</span>)) },
            { key: "range", label: "Sharpe range", right: true,
              render: (s) => `${num(s.sharpe_range[0])} to ${num(s.sharpe_range[1])}` },
          ]} />
        </Panel>
      </div>
    </div>
  );
}
