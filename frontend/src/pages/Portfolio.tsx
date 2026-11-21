import { type UseQueryResult, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { api } from "../api";
import { Bars, DrawdownArea, Heatmap, MultiLine } from "../components/charts";
import { describeLimits, RiskLimitsForm } from "../components/RiskLimitsForm";
import { formatParams } from "../components/StrategySettings";
import { Badge, ErrorBox, Loading, Panel, Stat, StatusBadge, Table, Tabs, WeightBar } from "../components/ui";
import { label, money, num, pct, signedPct, tone } from "../format";
import type { PortfolioSummary, RiskLimits } from "../types";

type Tab = "overview" | "risk" | "trades" | "events" | "settings";

export default function PortfolioPage() {
  const { id = "" } = useParams();
  const [tab, setTab] = useState<Tab>("overview");
  const portfolio = useQuery({ queryKey: ["portfolio", id], queryFn: () => api.portfolio(id) });

  if (portfolio.isError) return <ErrorBox error={portfolio.error} />;
  if (!portfolio.data) return <Loading />;
  const p = portfolio.data;

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <div className="small"><Link to="/portfolios">Portfolios</Link> /</div>
          <h1 className="row">{p.portfolio_id} <StatusBadge p={p} /></h1>
          <div className="sub">
            Strategy <Link to="/strategies">{p.strategy}</Link> · started with {money(p.initial_cash)} ·{" "}
            {p.live_since ? `live since ${p.live_since}` : "not traded live yet"}
          </div>
        </div>
      </div>
      {p.kill_switch && <div className="notice bad">Kill switch engaged: {p.kill_reason}. The portfolio holds cash
        until the switch is released on the Settings tab.</div>}

      <div className="panel">
        <div className="stats">
          <Stat k="Equity" v={money(p.equity)} />
          <Stat k="Total return" v={signedPct(p.total_return)} cls={tone(p.total_return)} />
          <Stat k="CAGR" v={signedPct(p.cagr)} cls={tone(p.cagr)} />
          <Stat k="Sharpe" v={num(p.sharpe)} />
          <Stat k="Volatility" v={pct(p.volatility)} />
          <Stat k="Max drawdown" v={pct(p.max_drawdown)} cls="bad" />
          <Stat k="Cash" v={money(p.cash)} />
          <Stat k="Days traded" v={`${p.days} (${p.live_days} live)`} small />
        </div>
      </div>

      <Tabs value={tab} onChange={setTab} tabs={[
        { id: "overview", label: "Performance & holdings" }, { id: "risk", label: "Risk" },
        { id: "trades", label: "Trades" }, { id: "events", label: "Risk events" }, { id: "settings", label: "Settings" },
      ]} />
      {tab === "overview" && <OverviewTab p={p} />}
      {tab === "risk" && <RiskTab id={id} />}
      {tab === "trades" && <TradesTab id={id} />}
      {tab === "events" && <EventsTab id={id} />}
      {tab === "settings" && <SettingsTab p={p} />}
    </div>
  );
}

function OverviewTab({ p }: { p: PortfolioSummary }) {
  const id = p.portfolio_id;
  const equity = useQuery({ queryKey: ["equity", id], queryFn: () => api.equity(id) });
  const positions = useQuery({ queryKey: ["positions", id], queryFn: () => api.positions(id) });
  const targets = useQuery({ queryKey: ["targets", id], queryFn: () => api.targets(id) });
  const rows = (equity.data ?? []).map((r) => ({ date: r.date, equity: r.equity, peak: r.peak_equity }));
  return (
    <div className="stack">
      <Panel title="Equity" extra={p.live_since ? `dashed line: live from ${p.live_since}` : "all days backfilled"}>
        <MultiLine data={rows} format={(v) => money(v)}
          series={[{ key: "equity", label: "Equity" }, { key: "peak", label: "Peak", dashed: true, color: "var(--c6)", width: 1 }]}
          marker={p.live_since ? { x: p.live_since, label: "live" } : undefined} />
      </Panel>
      <Panel title="Drawdown">
        <DrawdownArea data={(equity.data ?? []).map((r) => ({ date: r.date, drawdown: -r.drawdown }))} />
      </Panel>
      <div className="grid cols-2">
        <Panel title="Positions" extra={`cash ${money(p.cash)}`}>
          <Table rows={positions.data} empty="All cash." columns={[
            { key: "symbol", label: "Symbol" },
            { key: "quantity", label: "Shares", right: true, render: (r) => num(r.quantity, 3) },
            { key: "price", label: "Close", right: true, render: (r) => num(r.price) },
            { key: "value", label: "Value", right: true, render: (r) => money(r.value) },
            { key: "w", label: "Weight", right: true, render: (r) => pct(r.value / p.equity) },
            { key: "bar", label: "", render: (r) => <WeightBar value={r.value / p.equity} max={0.5} /> },
          ]} />
        </Panel>
        <Panel title="Target weights" extra="what the strategy asked for vs what risk approved">
          <Table rows={targets.data} columns={[
            { key: "symbol", label: "Symbol" },
            { key: "strategy_weight", label: "Strategy", right: true, render: (r) => pct(r.strategy_weight) },
            { key: "approved_weight", label: "Approved", right: true,
              render: (r) => r.approved_weight == null ? <span className="muted">frozen</span> : pct(r.approved_weight) },
            { key: "bar", label: "", render: (r) => <WeightBar value={r.approved_weight ?? 0} max={0.5} alt /> },
          ]} />
        </Panel>
      </div>
    </div>
  );
}

function RiskTab({ id }: { id: string }) {
  const risk = useQuery({ queryKey: ["risk", id], queryFn: () => api.risk(id) });
  if (risk.isError) return <ErrorBox error={risk.error} />;
  if (!risk.data) return <Loading />;
  const { realised, expected, limits } = risk.data;
  const contributions = Object.entries(expected.risk_contribution ?? {}).map(([name, v]) => ({
    name, risk: v, weight: expected.weights[name] ?? 0,
  }));
  const exposure = Object.entries(expected.exposure_by_class).map(([name, v]) => ({
    name, exposure: v, limit: limits.class_limits[name] ?? null,
  }));
  return (
    <div className="stack">
      <div className="grid cols-2">
        <Panel title="Realised risk" extra={`${realised.days} days of this portfolio's own returns`}>
          {realised.var_95 == null ? <div className="notice">Needs at least 20 days of history.</div> : (
            <div className="stats">
              <Stat k="1-day VaR 95%" v={pct(realised.var_95, 2)} />
              <Stat k="1-day CVaR 95%" v={pct(realised.cvar_95, 2)} />
              <Stat k="Worst day" v={pct(-(realised.worst_day ?? 0), 2)} cls="bad" />
              <Stat k="Best day" v={pct(realised.best_day, 2)} cls="good" />
              <Stat k="Beta to SPY" v={num(realised.beta)} />
              <Stat k="Correlation to SPY" v={num(realised.correlation_to_benchmark)} />
              <Stat k="Tracking error vs SPY" v={pct(realised.tracking_error)} />
              <Stat k="Information ratio" v={num(realised.information_ratio)} />
            </div>
          )}
          <p className="small muted" style={{ marginTop: 10 }}>VaR: the one-day loss exceeded on 5% of days. CVaR: the
            average loss on those days.</p>
        </Panel>
        <Panel title="Expected risk" extra="today's holdings, last 60 days of asset returns">
          <div className="stats">
            <Stat k="Expected volatility" v={pct(expected.expected_volatility)} />
            <Stat k="Parametric VaR 95%" v={pct(expected.parametric_var_95, 2)} />
            <Stat k="VaR in dollars" v={money(expected.parametric_var_95_cash)} />
            <Stat k="Cash" v={pct(expected.cash_weight)} />
          </div>
          <div className="small muted" style={{ marginTop: 10 }}>
            {describeLimits(limits).map((line) => <div key={line}>{line}</div>)}
          </div>
        </Panel>
      </div>
      <div className="grid cols-2">
        <Panel title="Risk contribution vs weight" extra="who drives the portfolio's risk">
          <Bars data={contributions} bars={[{ key: "weight", label: "Weight" }, { key: "risk", label: "Share of risk" }]} />
        </Panel>
        <Panel title="Exposure by asset class">
          <Table rows={exposure} empty="All cash." columns={[
            { key: "name", label: "Class", render: (r) => label(r.name) },
            { key: "exposure", label: "Exposure", right: true, render: (r) => pct(r.exposure) },
            { key: "limit", label: "Limit", right: true, render: (r) => r.limit == null ? "–" : pct(r.limit) },
            { key: "bar", label: "", render: (r) => <WeightBar value={r.exposure} /> },
          ]} />
        </Panel>
      </div>
      <div className="grid cols-2">
        <Panel title="Rolling 20-day volatility">
          <MultiLine data={realised.rolling_volatility ?? []} format={(v) => pct(v)}
            series={[{ key: "volatility", label: "Volatility" }]}
            yDomain={[0, "auto"]} height={220} />
        </Panel>
        <Panel title="Correlation of holdings" extra="last 60 days">
          {expected.correlation ? <Heatmap {...expected.correlation} /> : <div className="empty">No holdings.</div>}
        </Panel>
      </div>
    </div>
  );
}

function TradesTab({ id }: { id: string }) {
  const orders = useQuery({ queryKey: ["orders", id], queryFn: () => api.orders(id) });
  const risk = useQuery({ queryKey: ["risk", id], queryFn: () => api.risk(id) });
  const t = risk.data?.trading;
  return (
    <div className="stack">
      {t && t.days > 0 && (
        <div className="grid cols-2">
          <Panel title="Trading and costs" extra={`${t.days} days, from the ledger`}>
            <div className="stats">
              <Stat k="Turnover / year" v={t.turnover_per_year == null ? "–" : `${num(t.turnover_per_year, 1)}×`} />
              <Stat k="Traded" v={money(t.traded)} />
              <Stat k="Commission" v={money(t.commission)} />
              <Stat k="Slippage" v={money(t.slippage)} />
              <Stat k="Cost drag / year" v={pct(t.cost_drag_per_year, 2)} />
              <Stat k="Dividends received" v={money(t.dividends)} />
              <Stat k="Interest on cash" v={money(t.interest)} />
            </div>
            <p className="small muted" style={{ marginTop: 10 }}>Turnover: value traded per year as a multiple of
              average equity. Cost drag: commission and slippage per year as a share of average equity.</p>
          </Panel>
          <Panel title="Profit by asset" extra="since the start">
            <Table rows={t.by_asset} empty="No trades yet." columns={[
              { key: "symbol", label: "Asset" },
              { key: "profit", label: "Profit", right: true,
                render: (r) => <span className={tone(r.profit)}>{money(r.profit)}</span> },
              { key: "dividends", label: "Of which dividends", right: true, render: (r) => money(r.dividends) },
              { key: "return_contribution", label: "Of starting cash", right: true,
                render: (r) => <span className={tone(r.return_contribution)}>{signedPct(r.return_contribution, 2)}</span> },
              { key: "value_now", label: "Held now", right: true, render: (r) => money(r.value_now) },
            ]} />
            <p className="small muted">Value now minus net cash paid, after slippage, plus dividends. These plus
              interest on cash ({money(t.interest)}) minus commission ({money(t.commission)}) add up to the profit
              ({money(t.profit)}). Days recorded before this version of the service credited no income.</p>
          </Panel>
        </div>
      )}
      <TradesTable orders={orders} />
    </div>
  );
}

function TradesTable({ orders }: { orders: UseQueryResult<Awaited<ReturnType<typeof api.orders>>> }) {
  return (
    <Panel title="Orders and fills" extra="market-on-close, simulated broker">
      <Table rows={orders.data} empty="No trades yet." columns={[
        { key: "date", label: "Decided" },
        { key: "status", label: "Status", render: (r) => <span className={r.status === "cancelled" ? "muted" : ""}>{r.status}</span> },
        { key: "symbol", label: "Symbol" },
        { key: "side", label: "Side", render: (r) => <span className={r.side === "buy" ? "good" : "bad"}>{r.side}</span> },
        { key: "quantity", label: "Shares", right: true, render: (r) => num(r.quantity, 3) },
        { key: "price", label: "Fill price", right: true, render: (r) => num(r.price) },
        { key: "value", label: "Value", right: true, render: (r) => money((r.price ?? 0) * r.quantity) },
        { key: "commission", label: "Fee", right: true, render: (r) => money(r.commission, 2) },
        { key: "slippage_cost", label: "Slippage", right: true, render: (r) => money(r.slippage_cost, 2) },
      ]} />
    </Panel>
  );
}

const RULE_TONES: Record<string, string> = {
  kill_switch: "bad", max_drawdown: "bad", stop_loss: "bad", max_daily_loss: "warn", invalid_targets: "warn",
  stop_cooldown: "warn", rebalance_band: "", max_weight: "accent", class_limit: "accent",
  volatility_target: "accent", max_gross_exposure: "accent",
};

function EventsTab({ id }: { id: string }) {
  const events = useQuery({ queryKey: ["events", id], queryFn: () => api.riskEvents(id) });
  const counts = Object.entries((events.data ?? []).reduce<Record<string, number>>((acc, e) => {
    acc[e.rule] = (acc[e.rule] ?? 0) + 1;
    return acc;
  }, {}));
  return (
    <div className="stack">
      <div className="row">{counts.map(([rule, n]) => <Badge key={rule} tone={RULE_TONES[rule]}>{label(rule)} · {n}</Badge>)}</div>
      <Panel title="Risk events" extra="every rule that changed what the strategy asked for">
        <Table rows={events.data} empty="No risk rule has fired." columns={[
          { key: "date", label: "Date" },
          { key: "rule", label: "Rule", render: (r) => <Badge tone={RULE_TONES[r.rule]}>{label(r.rule)}</Badge> },
          { key: "symbol", label: "Asset", render: (r) => r.symbol ?? "–" },
          { key: "detail", label: "Detail", wrap: true },
        ]} />
      </Panel>
    </div>
  );
}

function SettingsTab({ p }: { p: PortfolioSummary }) {
  const id = p.portfolio_id;
  const client = useQueryClient();
  const [limits, setLimits] = useState<RiskLimits>(p.config.risk);
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const changes = useQuery({ queryKey: ["changes", id], queryFn: () => api.changes(id) });
  useEffect(() => setLimits(p.config.risk), [p.config.risk]);

  const done = (text: string) => {
    setMessage({ ok: true, text });
    setReason("");
    client.invalidateQueries();
  };
  const failed = (error: Error) => setMessage({ ok: false, text: error.message });
  const save = useMutation({ mutationFn: () => api.updateRisk(id, limits, reason), onSuccess: () => done("Risk limits saved."), onError: failed });
  const pause = useMutation({ mutationFn: () => api.setActive(id, !p.active, reason),
    onSuccess: () => done(p.active ? "Portfolio paused." : "Portfolio resumed."), onError: failed });
  const kill = useMutation({ mutationFn: () => api.killSwitch(id, !p.kill_switch, reason),
    onSuccess: () => done(p.kill_switch ? "Kill switch released." : "Kill switch engaged."), onError: failed });
  const needReason = reason.trim().length < 3;

  return (
    <div className="stack">
      <Panel title="Controls" extra="every change needs a reason and is recorded below">
        <div className="stack" style={{ gap: 12 }}>
          <label className="field">Reason for the change
            <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. tightened after review" />
          </label>
          <div className="row">
            <button className="danger" disabled={needReason || kill.isPending} onClick={() => kill.mutate()}>
              {p.kill_switch ? "Release kill switch" : "Engage kill switch"}</button>
            <button disabled={needReason || pause.isPending} onClick={() => pause.mutate()}>
              {p.active ? "Pause portfolio" : "Resume portfolio"}</button>
          </div>
          {message && <div className={`notice ${message.ok ? "good" : "bad"}`}>{message.text}</div>}
        </div>
      </Panel>
      <Panel title="Risk limits" extra={<>Strategy, money and costs are fixed: <Link to="/portfolios/new">create a new portfolio</Link> to change them</>}>
        <RiskLimitsForm value={limits} onChange={setLimits} />
        <div className="row" style={{ marginTop: 14 }}>
          <button className="primary" disabled={needReason || save.isPending} onClick={() => save.mutate()}>Save limits</button>
          <button className="ghost" onClick={() => setLimits(p.config.risk)}>Reset</button>
          {needReason && <span className="small muted">Enter a reason above to save.</span>}
        </div>
      </Panel>
      <Panel title="Configuration">
        <div className="mini">
          <span>Strategy <b>{p.config.strategy}</b></span>
          <span>Settings <b>{formatParams(p.config.strategy_params)}</b></span>
          <span>Starting cash <b>{money(p.config.initial_cash)}</b></span>
          <span>Fee <b>{pct(p.config.fee_rate, 2)}</b></span>
          <span>Slippage <b>{pct(p.config.slippage, 3)}</b></span>
          <span>Fills <b>{p.config.execution === "next_close" ? "next session's close" : "same close"}</b></span>
          <span>Assets <b>{p.config.tickers.join(", ")}</b></span>
        </div>
      </Panel>
      <Panel title="Audit log">
        <Table rows={changes.data} columns={[
          { key: "changed_at", label: "When (UTC)" },
          { key: "field", label: "Field" },
          { key: "old_value", label: "Old", render: (r) => r.old_value ?? "–" },
          { key: "new_value", label: "New", wrap: true, render: (r) => <code>{r.new_value}</code> },
          { key: "reason", label: "Reason", wrap: true },
        ]} />
      </Panel>
    </div>
  );
}
