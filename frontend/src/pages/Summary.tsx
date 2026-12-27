import { useQueries, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { api } from "../api";
import { joinByDate, Legend, MultiLine, SERIES_COLORS } from "../components/charts";
import { TradingRecord, TradingWarning } from "../components/TradingRecord";
import { Badge, ErrorBox, Loading, Panel, Table } from "../components/ui";
import { dayReturn, explainDay } from "../explain";
import { num, pct, signedPct, tone } from "../format";
import type { PortfolioSummary } from "../types";

/** Why each portfolio is kept, by strategy. */
const ROLE: Record<string, string> = {
  steady_core: "The best-tested strategy: stocks, cut back when markets are wild, and 20% gold.",
  "user:balanced_60_40": "The classic mix of 60% stocks and 40% bonds, as a yardstick.",
  risk_parity: "Every asset carries the same share of the risk, as some large funds do.",
  "user:tech_momentum": "The highest return, but its stocks were picked knowing they had risen.",
  muzero: "The first AI agent from the original study.",
  muzero_v2: "The AI agent. It found nothing it trusted, so it holds its six funds equally.",
};
const strategyOf = (p: PortfolioSummary) => p.strategy.split("@")[0];
const isSpy = (p: PortfolioSummary) => p.strategy === "equal_weight" && p.config.tickers.join() === "SPY";
const role = (p: PortfolioSummary) => (isSpy(p) ? "The US market. The one to beat." : ROLE[strategyOf(p)] ?? p.scope);
const PICKED_LATE = "user:tech_momentum";  // left out of the chart: its scale and its hindsight would mislead

/** Results of the tests whose rules were written down before they were run (docs/evaluations). */
const TESTS: { idea: string; how: string; passed: boolean; result: string }[] = [
  { idea: "Steady Core", how: "Stocks and gold, less stock when markets are wild", passed: true,
    result: "Worst fall 19% against 34% for SPY, but it earned less: 11.4% a year against 14.3%" },
  { idea: "Quality Compounders", how: "Good companies at fair prices, after Buffett and Munger", passed: false,
    result: "13.0% a year, SPY 13.3%, and a deeper worst fall" },
  { idea: "Four Factor", how: "Value, quality, momentum and low risk, like large funds", passed: false,
    result: "15.2% a year, but holding all the same stocks equally made 18.7%" },
  { idea: "Industry Swing", how: "Buy strong industries, short weak ones", passed: false,
    result: "Worked until 1998. Since 2000: 4.5% a year, SPY 8.1%" },
  { idea: "MuZero, version five", how: "An AI that holds more in calm markets, less in wild ones", passed: false,
    result: "7.0% a year since 2000, SPY 8.3%. Worst fall 31% against 54%. The wildest weeks paid the most" },
  { idea: "MuZero, versions two to four", how: "An AI that forecasts and plans ahead", passed: false,
    result: "It learned planted patterns, but found none it could use in real prices" },
  { idea: "Market-Conditions Switcher", how: "A different strategy for each kind of market", passed: false,
    result: "Sharpe ratio 0.43, SPY 0.79" },
  { idea: "Shorting overextended stocks", how: "Bet against stocks that rose too far", passed: false,
    result: "Lost 6.3% a year" },
];

/** The project on one page, to show to someone. */
export default function Summary() {
  const portfolios = useQuery({ queryKey: ["portfolios"], queryFn: api.portfolios });
  const active = (portfolios.data ?? []).filter((p) => p.active)
    .sort((a, b) => Number(isSpy(b)) - Number(isSpy(a)) || (b.sharpe ?? -9) - (a.sharpe ?? -9));
  const each = <T,>(name: string, get: (id: string) => Promise<T>) => active.map((p) => ({
    queryKey: [name, p.portfolio_id], queryFn: () => get(p.portfolio_id) }));
  const curves = useQueries({ queries: each("equity", api.equity) });
  const targets = useQueries({ queries: each("targets", api.targets) });
  const orders = useQueries({ queries: each("orders", api.orders) });
  if (portfolios.isError) return <ErrorBox error={portfolios.error} />;
  if (!portfolios.data) return <Loading />;

  const charted = active.filter((p) => strategyOf(p) !== PICKED_LATE);
  const series = charted.map((p, i) => ({ key: p.portfolio_id, label: p.name, width: isSpy(p) ? 2.6 : 1.6,
    color: SERIES_COLORS[i % SERIES_COLORS.length] }));
  const indexed = Object.fromEntries(charted.map((p) => [p.portfolio_id,
    (curves[active.indexOf(p)]?.data ?? []).map((r) => ({ date: r.date, value: (100 * r.equity) / p.initial_cash }))]));
  const live = active.map((p) => p.live_since).filter((d): d is string => !!d).sort()[0];
  const latest = active.map((p) => p.last_date).filter((d): d is string => !!d).sort().slice(-1)[0];

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Summary</h1>
          <div className="sub">QMind runs trading strategies by their rules with pretend money, and tests each idea
            honestly before trusting it.</div>
        </div>
      </div>
      <TradingWarning />

      <Panel title="The portfolios" extra={<Link to="/portfolios">all portfolios</Link>}>
        <Table rows={active} empty="No active portfolios." columns={[
          { key: "name", label: "Portfolio", wrap: true, render: (p) => (
            <span className="strategy-name"><Link to={`/portfolios/${p.portfolio_id}`}><b>{p.name}</b></Link>
              <span className="small muted">{role(p)}</span></span>) },
          { key: "cagr", label: "Return a year", right: true,
            render: (p) => <span className={tone(p.cagr)}>{signedPct(p.cagr)}</span> },
          { key: "sharpe", label: "Sharpe", right: true, render: (p) => num(p.sharpe) },
          { key: "max_drawdown", label: "Worst fall", right: true, render: (p) => pct(p.max_drawdown) },
        ]} />
        <p className="small muted" style={{ margin: "8px 0 0" }}>Since each portfolio's first day, mostly simulated.
          Sharpe is the return for the risk taken; higher is better.</p>
      </Panel>

      <Panel title="Growth of $100" extra={live && `dashed line: live trading starts ${live}; earlier days are simulated`}>
        <MultiLine data={joinByDate(indexed)} series={series} format={(v) => v.toFixed(0)}
          marker={live ? { x: live, label: "live" } : undefined} />
        <Legend series={series} />
        {charted.length < active.length && <p className="small muted" style={{ margin: "8px 0 0" }}>Tech Momentum is left
          out: its stocks were chosen knowing they had risen, so its line would mislead.</p>}
      </Panel>

      <Panel title="What happened on the latest day, and why" extra={latest}>
        <Table rows={active} empty="No active portfolios." columns={[
          { key: "name", label: "Portfolio", render: (p) => <b>{p.name}</b> },
          { key: "day", label: "That day", right: true, render: (p) => dayReturn(curves[active.indexOf(p)]?.data ?? []) },
          { key: "why", label: "What it did", wrap: true, render: (p) => {
            const i = active.indexOf(p);
            return targets[i]?.data && orders[i]?.data ? explainDay(p, targets[i].data!, orders[i].data!) : "…";
          } },
        ]} />
      </Panel>

      <TradingRecord />

      <Panel title="Ideas tested" extra="the rules and pass marks were written down before each test">
        <Table rows={TESTS} columns={[
          { key: "idea", label: "Idea", render: (t) => <b>{t.idea}</b> },
          { key: "how", label: "How it works", wrap: true },
          { key: "passed", label: "Verdict", render: (t) => <Badge tone={t.passed ? "good" : "bad"}>{t.passed ? "Passed" : "Failed"}</Badge> },
          { key: "result", label: "What happened", wrap: true },
        ]} />
        <p className="small muted" style={{ margin: "8px 0 0" }}>Most ideas fail an honest test. Finding that out with
          pretend money is what this platform is for. Past results do not show what will happen next.</p>
      </Panel>
    </div>
  );
}
