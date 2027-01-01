import { useQueries, useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowUp } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { api } from "../api";
import { MultiLine, SERIES_COLORS, Legend, joinByDate } from "../components/charts";
import { Sparkline } from "../components/PriceChart";
import { useStrategyTitle } from "../components/StrategySettings";
import { ErrorBox, Loading, Panel, Slide, Stat, StatusBadge } from "../components/ui";
import { money, num, pct, signedPct, tone } from "../format";
import type { PortfolioSummary, Position } from "../types";

/** Every holding, largest first, on one line that slides on hover to show the rest. */
function TopHoldings({ positions, equity }: { positions?: Position[]; equity: number }) {
  if (!positions) return <span className="muted">…</span>;
  const held = positions.filter((r) => r.value > 0).sort((a, b) => b.value - a.value);
  if (!held.length) return <span className="muted">Cash</span>;
  return <Slide className="pf-holdings-line" text={held.map((r) => `${r.symbol} ${pct(r.value / equity, 0)}`).join("  ·  ")} />;
}

/** Tells the reader how much to trust the top of the table, given how many portfolios were tried. */
function LuckNote({ names }: { names: Map<string, string> }) {
  const { data } = useQuery({ queryKey: ["luck-check"], queryFn: api.luckCheck });
  if (!data) return null;
  const beats = data.best_sharpe > data.benchmark_sharpe;
  const convincing = beats && data.p_value < 0.05;
  return (
    <Panel title="Skill or luck?" extra={`${data.start} to ${data.end}`}>
      <p style={{ margin: 0 }}>
        {beats ? <>
          The best of {data.tested} portfolios tried, paused ones included, is <b>{names.get(data.best) ?? data.best}</b>:
          Sharpe {num(data.best_sharpe)} against {num(data.benchmark_sharpe)} for SPY. If none of them had any real edge,
          the best would still look this good about <b>{pct(data.p_value, 0)}</b> of the time.{" "}
          <b>{convincing ? "Luck alone is an unlikely explanation." : "Luck alone could explain it."}</b>
        </> : <>None of the {data.tested} portfolios tried has beaten SPY for the risk it took.</>}
      </p>
      <p className="small muted" style={{ margin: "6px 0 0" }}>
        Below 5% would be convincing. The test compares return per unit of risk and allows for the number of tries, but not
        for stocks picked because they had already risen, as in Tech Momentum.
      </p>
    </Panel>
  );
}

// Yearly figures from a few days are noise (a good week reads as +200% a year), so they wait for a year of trading days.
const YEAR_DAYS = 252;
const ANNUAL = ["cagr", "sharpe", "volatility"];
const plain = (text: string) => text.toLowerCase().replace(/[^a-z0-9]/g, "");

type SortKey = "equity" | "total_return" | "cagr" | "sharpe" | "volatility" | "max_drawdown" | "name";

interface Col {
  key: SortKey | "trend" | "holdings" | "pick";
  label: string;
  help?: string;
  right?: boolean;
  wide?: boolean;  // left out on narrow screens
  render: (p: PortfolioSummary, i: number) => ReactNode;
}

export default function Overview() {
  const navigate = useNavigate();
  const portfolios = useQuery({ queryKey: ["portfolios"], queryFn: api.portfolios });
  const titleOf = useStrategyTitle();
  const [showPaused, setShowPaused] = useState(false);
  const all = portfolios.data ?? [];
  const paused = all.filter((p) => !p.active).length;
  const list = showPaused ? all : all.filter((p) => p.active);
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: "equity", desc: true });
  const [picked, setPicked] = useState<(string | null)[] | null>(null);
  const curves = useQueries({
    queries: list.map((p) => ({
      queryKey: ["equity", p.portfolio_id], queryFn: () => api.equity(p.portfolio_id),
    })),
  });
  const holdings = useQueries({
    queries: list.map((p) => ({
      queryKey: ["positions", p.portfolio_id], queryFn: () => api.positions(p.portfolio_id),
    })),
  });

  if (portfolios.isError) return <ErrorBox error={portfolios.error} />;
  if (!portfolios.data) return <Loading />;
  const index = new Map(list.map((p, i) => [p.portfolio_id, i]));

  // The chart shows the ticked portfolios; at first the five largest.
  const byEquity = [...list].sort((a, b) => b.equity - a.equity);
  // Each keeps its place, and so its colour, while others come and go.
  const slots = picked ?? byEquity.slice(0, 5).map((p) => p.portfolio_id);
  const shown = slots.filter((id): id is string => id != null);
  const color = (p: PortfolioSummary) => SERIES_COLORS[Math.max(0, slots.indexOf(p.portfolio_id)) % SERIES_COLORS.length];
  const toggle = (id: string) => {
    const at = slots.indexOf(id);
    const free = slots.indexOf(null);
    if (at >= 0) setPicked(slots.map((x) => (x === id ? null : x)));
    else setPicked(free >= 0 ? slots.map((x, i) => (i === free ? id : x)) : [...slots, id]);
  };

  const young = (p: PortfolioSummary) => p.days < YEAR_DAYS;
  const value = (p: PortfolioSummary, key: SortKey): number | string =>
    key === "name" ? p.name.toLowerCase() : young(p) && ANNUAL.includes(key) ? -Infinity : (p[key] ?? -Infinity);
  const rows = [...list].sort((a, b) => {
    const x = value(a, sort.key);
    const y = value(b, sort.key);
    const order = x < y ? -1 : x > y ? 1 : 0;
    return sort.desc ? -order : order;
  });

  const totalEquity = list.reduce((s, p) => s + p.equity, 0);
  const totalCash = list.reduce((s, p) => s + p.initial_cash, 0);
  const active = list.filter((p) => p.active && !p.kill_switch).length;
  const best = list.filter((p) => !young(p)).sort((a, b) => (b.sharpe ?? -9) - (a.sharpe ?? -9))[0];
  const yearly = (p: PortfolioSummary, shownValue: ReactNode) => (young(p)
    ? <span className="muted" title={`Shown after a year of trading days (${p.days} so far)`}>–</span> : shownValue);

  const columns: Col[] = [
    { key: "pick", label: "", help: "Show in the chart below", render: (p) => (
      <input type="checkbox" checked={shown.includes(p.portfolio_id)} aria-label={`Show ${p.name} in the chart`}
        style={{ accentColor: color(p) }} onClick={(e) => e.stopPropagation()} onChange={() => toggle(p.portfolio_id)} />) },
    { key: "name", label: "Portfolio", render: (p) => {
      const strategy = titleOf(p.strategy);
      const said = plain(p.name).startsWith(plain(strategy));  // the name already gives the strategy
      return (
        <span className="pf-name">
          <span className="pf-title"><b title={p.name}>{p.name}</b>{(!p.active || p.kill_switch) && <StatusBadge p={p} />}</span>
          <Slide className="small muted" text={said ? p.scope : `${strategy} · ${p.scope}`} />
        </span>);
    } },
    { key: "equity", label: "Equity", right: true, render: (p) => <b>{money(p.equity)}</b> },
    { key: "total_return", label: "Return", right: true, help: "Total return since the portfolio started",
      render: (p) => <span className={tone(p.total_return)}>{signedPct(p.total_return)}</span> },
    { key: "cagr", label: "Per year", right: true, help: "Compound annual growth rate",
      render: (p) => yearly(p, signedPct(p.cagr)) },
    { key: "sharpe", label: "Sharpe", right: true,
      help: "Return per unit of risk (annualised). Above 1 is strong; SPY has been near 0.8 over long periods",
      render: (p) => yearly(p, num(p.sharpe)) },
    { key: "volatility", label: "Volatility", right: true, wide: true, help: "How much it swings, annualised",
      render: (p) => yearly(p, pct(p.volatility)) },
    { key: "max_drawdown", label: "Worst fall", right: true,
      help: "Largest fall from a peak (maximum drawdown), and how far below its peak it is now", render: (p) => (
        <span className="pf-fall">{pct(p.max_drawdown)}
          <span className="small muted">{p.drawdown < 0.0005 ? "at peak" : `now ${pct(-p.drawdown)}`}</span></span>) },
    { key: "trend", label: "Trend", wide: true, help: "Equity since the start", render: (p) => (
      <span style={{ display: "inline-block", width: 96, verticalAlign: "middle" }}>
        <Sparkline values={(curves[index.get(p.portfolio_id)!]?.data ?? []).map((r) => r.equity)} />
      </span>) },
    { key: "holdings", label: "Top holdings", wide: true, render: (p) =>
      <TopHoldings positions={holdings[index.get(p.portfolio_id)!]?.data} equity={p.equity} /> },
  ];
  const sortable = (k: Col["key"]): k is SortKey => !["trend", "holdings", "pick"].includes(k);

  const cellClass = (c: Col) => `pf-${c.key}${c.right ? " r num" : ""}${c.wide ? " wide" : ""}`;

  const indexed: Record<string, { date: string; value: number }[]> = {};
  list.filter((p) => shown.includes(p.portfolio_id)).forEach((p) => {
    indexed[p.portfolio_id] = (curves[index.get(p.portfolio_id)!]?.data ?? [])
      .map((r) => ({ date: r.date, value: (100 * r.equity) / p.initial_cash }));
  });
  const firstLive = list.map((p) => p.live_since).filter(Boolean).sort()[0] as string | undefined;
  const series = list.filter((p) => shown.includes(p.portfolio_id))
    .map((p) => ({ key: p.portfolio_id, label: p.name, color: color(p) }));

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Portfolios</h1>
          <div className="sub">Paper portfolios on end-of-day prices. Click a row to open it; tick rows to compare them in the chart.</div>
        </div>
        <Link to="/portfolios/new"><button className="primary">New portfolio</button></Link>
      </div>

      <div className="panel">
        <div className="stats pf-stats">
          <Stat k="Combined equity" v={money(totalEquity)} />
          <Stat k="Profit and loss" v={money(totalEquity - totalCash)} cls={tone(totalEquity - totalCash)} />
          <Stat k="Return on capital" v={totalCash ? signedPct(totalEquity / totalCash - 1) : "–"} cls={tone(totalEquity - totalCash)} />
          <Stat k="Active" v={`${active} of ${list.length}`} />
          <Stat k="Best risk-adjusted, over a year" v={best ? <span title={`Sharpe ${num(best.sharpe)}`}>{best.name}</span> : "–"} small />
        </div>
      </div>

      <section className="panel">
        {!!paused && (
          <div className="checks small muted" style={{ justifyContent: "flex-end", marginBottom: 6 }}>
            <label><input type="checkbox" checked={showPaused}
              onChange={(e) => setShowPaused(e.target.checked)} />Show {paused} paused</label>
          </div>
        )}
        <div className="table-wrap">
          <table className="pf-table">
            <thead>
              <tr>{columns.map((c) => {
                const on = sort.key === c.key;
                return (
                  <th key={c.key} className={cellClass(c)} title={c.help}>
                    {sortable(c.key) ? (
                      <button className="th-sort" onClick={() => setSort({ key: c.key as SortKey, desc: on ? !sort.desc : c.key !== "name" })}>
                        {c.label}{on && (sort.desc ? <ArrowDown size={12} /> : <ArrowUp size={12} />)}</button>
                    ) : c.label}
                  </th>
                );
              })}</tr>
            </thead>
            <tbody>
              {rows.map((p, i) => (
                <tr key={p.portfolio_id} className="clickable" onClick={() => navigate(`/portfolios/${p.portfolio_id}`)}>
                  {columns.map((c) => <td key={c.key} className={cellClass(c)}>{c.render(p, i)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <LuckNote names={new Map(all.map((p) => [p.portfolio_id, p.name]))} />

      <Panel title="Equity, indexed to 100"
        extra={<>{shown.length} of {list.length} shown · tick rows above to change
          {firstLive && <> · dashed line: live trading starts; earlier days are a backfilled simulation</>}</>}>
        {series.length ? <>
          <MultiLine data={joinByDate(indexed)} series={series} format={(v) => v.toFixed(1)}
            marker={firstLive ? { x: firstLive, label: "live" } : undefined} />
          <Legend series={series} />
        </> : <div className="empty">Tick a portfolio above to chart it.</div>}
      </Panel>
    </div>
  );
}
