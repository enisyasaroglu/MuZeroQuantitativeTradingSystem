import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../api";
import { Legend, MultiLine, joinByDate } from "../components/charts";
import { Badge, ErrorBox, Loading, Panel, Table } from "../components/ui";
import { label, num, signedPct, tone } from "../format";
import type { ResearchSet, TrainingRun } from "../types";

const AGENT_COLORS: Record<string, string> = { muzero: "var(--c1)", ppo: "var(--c5)", sac: "var(--c3)" };
const SEED_DASH = ["2 3", undefined, "7 4"]; // seed 3, seed 1, seed 2 (by seed % 3)

const key = (s: ResearchSet) => `${s.dataset}/${s.cost_profile}/${s.split}`;

export default function Research() {
  const sets = useQuery({ queryKey: ["research"], queryFn: api.researchSets });
  const [chosen, setChosen] = useState<string>("");
  const active = sets.data?.find((s) => key(s) === chosen) ?? sets.data?.[0];

  return (
    <div className="stack">
      <div className="row" style={{ justifyContent: "space-between" }}>
        <p className="muted" style={{ margin: 0 }}>MuZero, PPO and SAC against rule-based baselines, under the
          pre-registered protocol in docs/preregistration.md: three seeds each, 95% block-bootstrap intervals.</p>
        {sets.data && sets.data.length > 0 && (
          <select style={{ maxWidth: 320 }} value={active ? key(active) : ""} onChange={(e) => setChosen(e.target.value)}>
            {sets.data.map((s) => <option key={key(s)} value={key(s)}>
              {label(s.dataset)} · {s.cost_profile} costs · {s.split === "test" ? "test" : "validation"}</option>)}
          </select>
        )}
      </div>
      {sets.isError && <ErrorBox error={sets.error} />}
      {sets.data && !sets.data.length && <div className="notice">No evaluated results yet. They appear here once
        <code> scripts/run_final_evaluation.py</code> has run (after training finishes).</div>}
      {active && <ResultSet set={active} />}
      <Training />
    </div>
  );
}

function ResultSet({ set }: { set: ResearchSet }) {
  const detail = useQuery({ queryKey: ["research", key(set)], queryFn: () => api.research(set) });
  if (detail.isError) return <ErrorBox error={detail.error} />;
  if (!detail.data) return <Loading />;
  const { summary, curves } = detail.data;
  const names = Object.keys(curves);
  const series = names.map((n) => ({ key: n, label: n, width: n in summary.agents ? 2.2 : 1.4,
    dashed: !(n in summary.agents) }));

  const benchSharpe = summary.baselines[summary.benchmark]?.sharpe as number | undefined;
  const agentRows = Object.entries(summary.agents).map(([name, a]) => ({
    name, sharpe: a.seed_averaged.sharpe, ci: a.seed_averaged.sharpe_ci95,
    diff: benchSharpe == null ? undefined : a.seed_averaged.sharpe - benchSharpe,
    diffCi: a.seed_averaged.sharpe_minus_benchmark_ci95 as number[] | undefined,
    ret: a.mean.total_return, retMin: a.min.total_return, retMax: a.max.total_return, dd: a.mean.max_drawdown,
  }));
  const baselineRows = Object.entries(summary.baselines).map(([name, b]) => ({
    name, ret: b.total_return as number, sharpe: b.sharpe as number, dd: b.max_drawdown as number,
    pre: b.pre_registered as boolean,
  }));
  const ci = (v?: number[]) => (v ? `[${num(v[0])}, ${num(v[1])}]` : "–");

  return (
    <div className="stack">
      <Panel title={`${label(summary.dataset)} · ${summary.split === "test" ? "test split" : "validation split"}`}
        extra={`${summary.traded_start} → ${summary.traded_end} · ${summary.traded_days} days · ${summary.cost_profile} costs`}>
        <MultiLine data={joinByDate(curves)} series={series} format={(v) => v.toFixed(2)} />
        <Legend series={series} />
      </Panel>
      <Panel title="Learning agents" extra={`benchmark: ${summary.benchmark}`}>
        <Table rows={agentRows} empty="No agent results in this set." columns={[
          { key: "name", label: "Agent" },
          { key: "sharpe", label: "Sharpe (seed avg)", right: true, render: (r) => num(r.sharpe) },
          { key: "ci", label: "95% interval", right: true, render: (r) => ci(r.ci) },
          { key: "diff", label: "Δ Sharpe vs benchmark", right: true, render: (r) => num(r.diff) },
          { key: "diffCi", label: "95% interval", right: true, render: (r) => {
            const zero = r.diffCi && r.diffCi[0] <= 0 && r.diffCi[1] >= 0;
            return <span>{ci(r.diffCi)} {r.diffCi && <Badge tone={zero ? "" : "accent"}>{zero ? "no edge" : "differs"}</Badge>}</span>;
          } },
          { key: "ret", label: "Return (mean, range)", right: true,
            render: (r) => <span className={tone(r.ret)}>{signedPct(r.ret)} ({signedPct(r.retMin)} … {signedPct(r.retMax)})</span> },
          { key: "dd", label: "Max DD", right: true, render: (r) => signedPct(r.dd) },
        ]} />
      </Panel>
      <Panel title="Baselines">
        <Table rows={baselineRows} columns={[
          { key: "name", label: "Strategy", render: (r) => <span>{r.name} {!r.pre && <Badge>extra</Badge>}</span> },
          { key: "ret", label: "Return", right: true, render: (r) => <span className={tone(r.ret)}>{signedPct(r.ret)}</span> },
          { key: "sharpe", label: "Sharpe", right: true, render: (r) => num(r.sharpe) },
          { key: "dd", label: "Max DD", right: true, render: (r) => signedPct(r.dd) },
        ]} />
      </Panel>
    </div>
  );
}

function Training() {
  const runs = useQuery({ queryKey: ["training"], queryFn: api.training });
  const [dataset, setDataset] = useState("multi_asset");
  if (runs.isError) return <ErrorBox error={runs.error} />;
  if (!runs.data) return <Loading />;
  const shown = runs.data.filter((r) => r.dataset === dataset);
  const curves: Record<string, { date: string; value: number }[]> = {};
  for (const r of shown) curves[r.run] = r.curve.map((c) => ({ date: String(c.episode).padStart(4, "0"), value: c.pnl_pct }));
  // Colour by agent, line style by seed, so nine runs stay readable.
  const series = shown.map((r) => ({ key: r.run, label: `${r.agent.toUpperCase()} seed ${r.seed}`,
    color: AGENT_COLORS[r.agent] ?? "var(--c6)", dash: SEED_DASH[r.seed % SEED_DASH.length] }));
  return (
    <Panel title="Training progress" extra={
      <select value={dataset} onChange={(e) => setDataset(e.target.value)}>
        {["base", "extended", "multi_asset"].map((d) => <option key={d} value={d}>{label(d)}</option>)}
      </select>}>
      <p className="small muted">Episode return on the training data (20-episode average). Rising training
        returns do not mean an agent will do well on unseen data.</p>
      <MultiLine data={joinByDate(curves)} series={series} format={(v) => `${v.toFixed(1)}%`} height={260}
        xFormat={(v) => `ep ${Number(v)}`} />
      <Legend series={series} />
      <Table<TrainingRun> rows={shown} columns={[
        { key: "run", label: "Run" },
        { key: "episodes", label: "Progress", render: (r) => (
          <div className="row" style={{ minWidth: 180 }}>
            <div className="progress" style={{ width: 120 }}><div style={{ width: `${(100 * r.episodes) / r.planned}%` }} /></div>
            <span className="small">{r.episodes}/{r.planned}</span>
          </div>) },
        { key: "last_policy_loss", label: "Policy loss", right: true, render: (r) => num(r.last_policy_loss, 3) },
        { key: "last_value_loss", label: "Value loss", right: true, render: (r) => num(r.last_value_loss, 3) },
      ]} />
    </Panel>
  );
}
