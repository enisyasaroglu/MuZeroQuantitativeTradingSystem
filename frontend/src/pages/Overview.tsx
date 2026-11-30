import { useQueries, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { api } from "../api";
import { MultiLine, SERIES_COLORS, Legend, joinByDate } from "../components/charts";
import { useStrategyTitle } from "../components/StrategySettings";
import { ErrorBox, Loading, Panel, StatusBadge } from "../components/ui";
import { money, num, pct, signedPct, tone } from "../format";
import type { Position } from "../types";

const SHOWN = 12;

/** What the portfolio holds now, largest first, with each holding's share of equity. */
function Holdings({ positions, equity }: { positions?: Position[]; equity: number }) {
  if (!positions) return null;
  const held = positions.filter((r) => r.value > 0).sort((a, b) => b.value - a.value);
  return (
    <div className="holdings">
      <div className="small muted">Holdings{held.length ? ` (${held.length})` : ""}</div>
      {held.length ? (
        <div className="tags">
          {held.slice(0, SHOWN).map((r) => (
            <span key={r.symbol} className="tag holding">{r.symbol} <span className="muted">{pct(r.value / equity, 0)}</span></span>
          ))}
          {held.length > SHOWN && <span className="small muted">+{held.length - SHOWN} more</span>}
        </div>
      ) : <div className="small muted">All cash</div>}
    </div>
  );
}

export default function Overview() {
  const titleOf = useStrategyTitle();
  const portfolios = useQuery({ queryKey: ["portfolios"], queryFn: api.portfolios });
  const curves = useQueries({
    queries: (portfolios.data ?? []).map((p) => ({
      queryKey: ["equity", p.portfolio_id], queryFn: () => api.equity(p.portfolio_id),
    })),
  });
  const holdings = useQueries({
    queries: (portfolios.data ?? []).map((p) => ({
      queryKey: ["positions", p.portfolio_id], queryFn: () => api.positions(p.portfolio_id),
    })),
  });

  if (portfolios.isError) return <ErrorBox error={portfolios.error} />;
  if (!portfolios.data) return <Loading />;
  const list = portfolios.data;

  const indexed: Record<string, { date: string; value: number }[]> = {};
  list.forEach((p, i) => {
    indexed[p.portfolio_id] = (curves[i]?.data ?? []).map((r) => ({ date: r.date, value: (100 * r.equity) / p.initial_cash }));
  });
  const firstLive = list.map((p) => p.live_since).filter(Boolean).sort()[0] as string | undefined;
  const series = list.map((p, i) => ({ key: p.portfolio_id, label: p.portfolio_id, color: SERIES_COLORS[i % 7] }));
  const totalEquity = list.reduce((s, p) => s + p.equity, 0);

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Portfolios</h1>
          <div className="sub">{list.length} portfolios · {money(totalEquity)} combined paper equity</div>
        </div>
        <Link to="/portfolios/new"><button className="primary">New portfolio</button></Link>
      </div>

      <div className="grid cols-auto">
        {list.map((p, i) => (
          <Link key={p.portfolio_id} to={`/portfolios/${p.portfolio_id}`} className="panel pcard">
            <div className="title">
              <span><span className="swatch" style={{ background: SERIES_COLORS[i % 7] }} />{p.portfolio_id}</span>
              <StatusBadge p={p} />
            </div>
            <div className="muted small">{titleOf(p.strategy)}</div>
            <div className="equity">{money(p.equity)}</div>
            <div className="mini" style={{ marginTop: 8 }}>
              <span>Return <b className={tone(p.total_return)}>{signedPct(p.total_return)}</b></span>
              <span>Sharpe <b>{num(p.sharpe)}</b></span>
              <span>Volatility <b>{pct(p.volatility)}</b></span>
              <span>Max DD <b>{pct(p.max_drawdown)}</b></span>
              <span>Drawdown now <b>{pct(-p.drawdown)}</b></span>
              <span>Days <b>{p.days}</b></span>
            </div>
            <Holdings positions={holdings[i]?.data} equity={p.equity} />
          </Link>
        ))}
      </div>

      <Panel title="Equity, indexed to 100"
        extra={firstLive ? <>dashed line: live trading starts; earlier days are a backfilled simulation</> : null}>
        <MultiLine data={joinByDate(indexed)} series={series} format={(v) => v.toFixed(1)}
          marker={firstLive ? { x: firstLive, label: "live" } : undefined} />
        <Legend series={series} />
      </Panel>
    </div>
  );
}
