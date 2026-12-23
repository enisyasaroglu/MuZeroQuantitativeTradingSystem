import { useState } from "react";
import {
  Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";

import { pct, signedPct } from "../format";
import type { MonteCarloReport } from "../types";
import { Panel, Table, Tabs } from "./ui";

const AXIS = { stroke: "var(--muted)", fontSize: 11, tickLine: false, axisLine: false } as const;
const growth = (v: number) => `${((v - 1) * 100).toFixed(0)}%`;

/** Possible futures: a fan of outcomes for one strategy, and the odds for every strategy over 1, 3 and 5 years. */
export function MonteCarlo({ mc, labels, benchmark }: { mc: MonteCarloReport; labels: string[]; benchmark: string }) {
  const horizons = Object.keys(mc.horizons);
  const [horizon, setHorizon] = useState(horizons[horizons.length - 1]);
  const [chosen, setChosen] = useState(labels[0]);
  const fan = mc.fan.series[chosen];
  const spy = mc.fan.series[benchmark];
  const data = mc.fan.months.map((m, i) => ({
    month: m, outer: [fan["5"][i], fan["95"][i]], inner: [fan["25"][i], fan["75"][i]], median: fan["50"][i],
    spy: spy?.["50"][i],
  }));
  const rows = [...labels, benchmark].filter((l) => mc.horizons[horizon][l]);
  return (
    <Panel title="Monte Carlo: possible futures" extra={`${mc.paths.toLocaleString()} futures from ${mc.block_days}-day blocks of this period`}>
      <div className="stack" style={{ gap: 14 }}>
        <p className="small muted">Each future is stitched together from random {mc.block_days}-day stretches of the real days in
          this period, the same stretches for every strategy, so the odds compare like with like. It assumes the future looks like
          pieces of this past: a crisis unlike any in the period can't appear, so treat the worst cases as a floor, not a limit.</p>
        <div className="row">
          <label className="row small">Strategy
            <select value={chosen} onChange={(e) => setChosen(e.target.value)}>
              {labels.map((l) => <option key={l}>{l}</option>)}
            </select></label>
          <span className="small muted">Growth of 1 over five years: middle 50% (dark), middle 90% (light), median; dashed:
            {" "}{benchmark}'s median.</span>
        </div>
        <div style={{ width: "100%", height: 260 }}>
          <ResponsiveContainer>
            <ComposedChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
              <CartesianGrid stroke="var(--line)" vertical={false} />
              <XAxis dataKey="month" {...AXIS} tickFormatter={(m) => (m % 12 === 0 ? `${m / 12}y` : "")} interval={0} />
              <YAxis {...AXIS} width={56} tickFormatter={growth} />
              <Tooltip formatter={(v: number | number[]) => (Array.isArray(v) ? v.map(growth).join(" to ") : growth(v))}
                labelFormatter={(m) => `Month ${m}`} />
              <Area dataKey="outer" name="Middle 90%" stroke="none" fill="var(--accent)" fillOpacity={0.15} isAnimationActive={false} />
              <Area dataKey="inner" name="Middle 50%" stroke="none" fill="var(--accent)" fillOpacity={0.3} isAnimationActive={false} />
              <Line dataKey="median" name="Median" stroke="var(--accent)" dot={false} strokeWidth={2} isAnimationActive={false} />
              <Line dataKey="spy" name={`${benchmark} median`} stroke="var(--muted)" strokeDasharray="5 4" dot={false}
                isAnimationActive={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
        <Tabs tabs={horizons.map((h) => ({ id: h, label: h }))} value={horizon} onChange={setHorizon} />
        <Table rows={rows} columns={[
          { key: "label", label: "Strategy", wrap: true, render: (l) => l },
          { key: "median", label: "Median return / year", right: true,
            render: (l) => signedPct(mc.horizons[horizon][l].annual_return["50"]) },
          { key: "range", label: "Middle 90%", right: true, render: (l) => {
            const r = mc.horizons[horizon][l].annual_return;
            return `${signedPct(r["5"])} to ${signedPct(r["95"])}`;
          } },
          { key: "dd", label: "Worst fall: median / 1 in 20", right: true, render: (l) => {
            const d = mc.horizons[horizon][l].max_drawdown;
            return `${pct(d["50"], 0)} / ${pct(d["5"], 0)}`;
          } },
          { key: "loss", label: "Chance of a loss", right: true, render: (l) => pct(mc.horizons[horizon][l].p_loss, 0) },
          { key: "fall", label: "Chance of a 20% fall", right: true,
            render: (l) => pct(mc.horizons[horizon][l].p_drawdown_20, 0) },
          { key: "behind", label: `Chance of trailing ${benchmark}`, right: true, render: (l) => {
            const b = mc.horizons[horizon][l].p_behind_benchmark;
            return b == null ? "–" : pct(b, 0);
          } },
        ]} />
      </div>
    </Panel>
  );
}
