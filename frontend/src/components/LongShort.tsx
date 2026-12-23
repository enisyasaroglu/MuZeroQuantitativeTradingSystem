import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api, ApiError } from "../api";
import { Bars, MultiLine } from "./charts";
import { Badge, ErrorBox, Loading, Panel, Table } from "./ui";
import { num, pct, signedPct, tone } from "../format";
import type { BasketDetail, SeriesStats } from "../types";

const growthFormat = (v: number) => `${((v - 1) * 100).toFixed(0)}%`;

function StatsRow(label: string, s?: SeriesStats) {
  return { label, ...s };
}

/** The valuation score put to the test: the 2012-2026 long-short history, and forward baskets tracked live. */
export function LongShort() {
  return (
    <div className="stack">
      <History />
      <Baskets />
    </div>
  );
}

function History() {
  const q = useQuery({ queryKey: ["valuation-backtest"], queryFn: api.valuationBacktest, retry: false });
  if (q.isLoading) return <Panel><Loading /></Panel>;
  if (q.error instanceof ApiError && q.error.status === 404) {
    return (
      <Panel title="Historical test, 2012 onwards">
        <p>Not run yet. It rebuilds the long-short portfolio every month from SEC filings as first reported:</p>
        <pre>.venv/bin/python -m src.service valuation-backtest</pre>
      </Panel>
    );
  }
  if (q.error || !q.data) return <Panel><ErrorBox error={q.error} /></Panel>;
  const r = q.data;
  const rows = [StatsRow("Long-short, after costs", r.long_short), StatsRow("Long: 30 cheapest", r.long),
    StatsRow("Short: 30 most expensive", r.short), StatsRow("SPY", r.spy),
    StatsRow("Long-short before 2021", r.before_2021), StatsRow("Long-short from 2021", r.from_2021)];
  const quintiles = Object.entries(r.quintiles).map(([k, s]) => ({
    name: k === "q1" ? "Q1 dearest" : k === "q5" ? "Q5 cheapest" : k.toUpperCase(), annual: s.annual_return }));
  return (
    <Panel title={`Historical test, ${r.period[0]} to ${r.period[1]}`} extra={
      <Badge tone={r.verdict === "passes" ? "good" : "bad"}>{r.verdict === "passes" ? "Passes" : "Fails"} the
        pre-registered test</Badge>}>
      <div className="stack" style={{ gap: 16 }}>
        <p className="small muted">Each month: buy the 30 highest cheapness scores, short the 30 lowest, equal weight and
          dollar-neutral, at the next session's close; costs and a 0.5% borrow fee included. Passing needs a positive
          return with a t-statistic of at least 2. Today's index members only, so it flatters the long side.</p>
        {r.growth && <MultiLine data={r.growth} format={growthFormat} height={260} series={[
          { key: "long_short", label: "Long-short", width: 2.4 }, { key: "long", label: "Long only" },
          { key: "spy", label: "SPY", dashed: true }]} />}
        <Table rows={rows} columns={[
          { key: "label", label: "" },
          { key: "annual_return", label: "Annual return", right: true,
            render: (x) => <span className={tone(x.annual_return)}>{signedPct(x.annual_return)}</span> },
          { key: "annual_volatility", label: "Volatility", right: true, render: (x) => pct(x.annual_volatility) },
          { key: "sharpe", label: "Sharpe", right: true, render: (x) => num(x.sharpe) },
          { key: "t_stat", label: "t-stat", right: true, render: (x) => num(x.t_stat) },
          { key: "max_drawdown", label: "Worst fall", right: true, render: (x) => pct(x.max_drawdown) },
        ]} />
        <div className="grid cols-2">
          <div>
            <h3 className="small muted">Five buckets, most expensive to cheapest (annual return, no costs)</h3>
            <Bars data={quintiles} bars={[{ key: "annual", label: "Annual return" }]} height={200} />
          </div>
          <div>
            <h3 className="small muted">By year</h3>
            <Table rows={Object.entries(r.by_year).map(([y, v]) => ({ y, ...v }))} columns={[
              { key: "y", label: "Year" },
              { key: "long_short", label: "Long-short", right: true,
                render: (x) => <span className={tone(x.long_short)}>{signedPct(x.long_short)}</span> },
              { key: "long", label: "Long", right: true, render: (x) => signedPct(x.long) },
              { key: "spy", label: "SPY", right: true, render: (x) => signedPct(x.spy) },
            ]} />
          </div>
        </div>
      </div>
    </Panel>
  );
}

function Baskets() {
  const list = useQuery({ queryKey: ["baskets"], queryFn: api.baskets });
  const [chosen, setChosen] = useState<number | null>(null);
  if (list.isLoading) return <Panel><Loading /></Panel>;
  if (list.error) return <Panel><ErrorBox error={list.error} /></Panel>;
  const id = chosen ?? list.data?.[0]?.id ?? null;
  return (
    <Panel title="Forward baskets" extra={list.data && list.data.length > 1 && (
      <select value={id ?? ""} onChange={(e) => setChosen(Number(e.target.value))} aria-label="Basket">
        {list.data.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
      </select>)}>
      {id == null ? (
        <>
          <p>No basket yet. Form one from the latest verdicts; it's then tracked every day, with checkpoints at 1, 3 and
            6 months:</p>
          <pre>.venv/bin/python -m src.service basket</pre>
        </>
      ) : <Basket id={id} />}
    </Panel>
  );
}

function Basket({ id }: { id: number }) {
  const q = useQuery({ queryKey: ["basket", id], queryFn: () => api.basket(id) });
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorBox error={q.error} />;
  const b: BasketDetail = q.data;
  const side = (s: "long" | "short") => b.members.filter((m) => m.side === s)
    .sort((x, y) => (y.return ?? -9) - (x.return ?? -9));
  return (
    <div className="stack" style={{ gap: 16 }}>
      <p className="small muted">Formed from the {b.formed_on} verdicts ({b.model_version}): {b.size} long, {b.size} short,
        held unchanged. {b.status === "waiting" ? b.detail : `Entered ${b.entry}; prices to ${b.last}.`} A few months
        can't prove anything: one bad quarter for value stocks swamps any signal. Compare it with the historical test.</p>
      {b.status === "tracking" && (
        <>
          <MultiLine data={b.curve} format={growthFormat} height={220} series={[
            { key: "long_short", label: "Long-short", width: 2.4 }, { key: "long", label: "Long" },
            { key: "short", label: "Short (what was shorted)" }, { key: "spy", label: "SPY", dashed: true }]} />
          <Table rows={b.checkpoints} columns={[
            { key: "months", label: "Checkpoint", render: (c) => `${c.months} month${c.months > 1 ? "s" : ""}` },
            { key: "date", label: "Date" },
            { key: "long_short", label: "Long-short", right: true, render: (c) => c.reached
              ? <span className={tone(c.long_short)}>{signedPct(c.long_short)}</span> : <span className="muted">pending</span> },
            { key: "long", label: "Long", right: true, render: (c) => (c.reached ? signedPct(c.long) : "–") },
            { key: "short", label: "Short side moved", right: true, render: (c) => (c.reached ? signedPct(c.short) : "–") },
            { key: "spy", label: "SPY", right: true, render: (c) => (c.reached ? signedPct(c.spy) : "–") },
          ]} />
        </>
      )}
      <div className="grid cols-2">
        {(["long", "short"] as const).map((s) => (
          <div key={s}>
            <h3 className="small muted">{s === "long" ? "Long: cheapest" : "Short: most expensive"}</h3>
            <Table rows={side(s)} columns={[
              { key: "ticker", label: "Stock", render: (m) => <b>{m.ticker}</b> },
              { key: "score", label: "Score", right: true, render: (m) => m.score.toFixed(0) },
              { key: "return", label: "Since entry", right: true,
                render: (m) => <span className={tone(m.return)}>{signedPct(m.return)}</span> },
            ]} />
          </div>
        ))}
      </div>
    </div>
  );
}
