import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { OctagonX, Pause, Play, ShieldAlert, ShieldCheck } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api";
import { RiskLimitsForm } from "../components/RiskLimitsForm";
import { useStrategyTitle } from "../components/StrategySettings";
import { Badge, ErrorBox, Loading, Panel, Stat, Table } from "../components/ui";
import { stopProblem } from "../explain";
import { label, money, num, pct, signedPct, tone } from "../format";
import type { LimitUsage, PortfolioRisk, RiskLimits, RiskStatus } from "../types";

const STATUS_TONE: Record<RiskStatus, string> = { ok: "good", warn: "warn", breach: "bad" };
const STATUS_TEXT: Record<RiskStatus, string> = { ok: "Within limits", warn: "Near a limit", breach: "Limit reached" };

/** Every portfolio's risk in one place: limits, measures, scenarios, events and controls. */
export default function Risk() {
  const overview = useQuery({ queryKey: ["risk-overview"], queryFn: api.riskOverview, refetchInterval: 60_000 });
  const configs = useQuery({ queryKey: ["portfolios"], queryFn: api.portfolios });
  if (overview.isLoading) return <Loading />;
  if (overview.error || !overview.data) return <ErrorBox error={overview.error} />;
  const { portfolios, totals, events, warn_at } = overview.data;
  const limitsOf = (id: string) => configs.data?.find((c) => c.portfolio_id === id)?.config.risk;

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Risk</h1>
          <div className="sub">How close each portfolio is to its limits, what today's holdings could lose, and the
            controls to stop trading. The risk engine checks these rules before every trade.</div>
        </div>
        <EmergencyStop portfolios={portfolios} />
      </div>

      <div className="panel">
        <div className="stats">
          <Stat k="Equity under management" v={money(totals.equity)} />
          <Stat k="1-day VaR 95% (sum)" v={totals.var_95_cash_sum == null ? "–" : money(totals.var_95_cash_sum)} />
          <Stat k="Within limits" v={`${totals.portfolios - totals.breaches - totals.warnings} / ${totals.portfolios}`} />
          <Stat k="Near a limit" v={totals.warnings} cls={totals.warnings ? "warn" : ""} />
          <Stat k="Limit reached" v={totals.breaches} cls={totals.breaches ? "bad" : ""} />
          <Stat k="Kill switches on" v={totals.kill_switches} cls={totals.kill_switches ? "bad" : ""} />
          <Stat k="Paused" v={totals.paused} />
        </div>
        <p className="small muted" style={{ marginTop: 10 }}>Loss limits are flagged from {pct(warn_at, 0)};
          caps are enforced before each trade. The VaR sum is an upper bound.</p>
      </div>

      <div className="risk-cards">
        {portfolios.map((p) => <PortfolioCard key={p.portfolio_id} p={p} limits={limitsOf(p.portfolio_id)} />)}
        {!portfolios.length && <div className="empty">No portfolios yet. <Link to="/portfolios/new">Create one</Link>.</div>}
      </div>

      <Scenarios portfolios={portfolios} />

      <div className="grid cols-2">
        <Panel title="Risk measures" extra="expected: today's holdings and 60 days of returns">
          <Table rows={portfolios} columns={[
            { key: "portfolio_id", label: "Portfolio" },
            { key: "vol", label: "Exp. volatility", right: true, render: (p) => pct(p.measures.expected_volatility) },
            { key: "var", label: "VaR 95, 1 day", right: true,
              render: (p) => <span title={money(p.measures.var_95_cash)}>{pct(p.measures.var_95, 2)}</span> },
            { key: "rvar", label: "Realised VaR", right: true, render: (p) => pct(p.measures.realised_var_95, 2) },
            { key: "cvar", label: "Realised CVaR", right: true, render: (p) => pct(p.measures.realised_cvar_95, 2) },
            { key: "beta", label: "Beta", right: true, render: (p) => num(p.measures.beta) },
          ]} />
        </Panel>
        <Panel title="Exposure by asset class">
          <Table rows={portfolios} columns={[
            { key: "portfolio_id", label: "Portfolio" },
            ...["equity", "bond", "commodity"].map((c) => ({ key: c, label: label(c), right: true,
              render: (p: PortfolioRisk) => pct(p.exposure_by_class[c] ?? 0, 0) })),
            { key: "cash", label: "Cash", right: true, render: (p) => pct(p.cash_weight, 0) },
          ]} />
        </Panel>
      </div>

      <Panel title="Risk events" extra="every rule that changed or stopped a trade, newest first">
        <Table rows={events} empty="No risk rule has fired yet." columns={[
          { key: "date", label: "Date" },
          { key: "portfolio_id", label: "Portfolio",
            render: (e) => <Link to={`/portfolios/${e.portfolio_id}`}>{e.portfolio_id}</Link> },
          { key: "rule", label: "Rule", render: (e) => <Badge tone={e.rule === "max_drawdown" || e.rule === "kill_switch"
            ? "bad" : "warn"}>{label(e.rule)}</Badge> },
          { key: "symbol", label: "Asset", render: (e) => e.symbol ?? "–" },
          { key: "detail", label: "Detail", wrap: true },
        ]} />
      </Panel>

      <DefaultLimits />
    </div>
  );
}

function UsageBar({ u }: { u: LimitUsage }) {
  const value = u.rule === "max_gross_exposure" || u.rule === "max_weight" || u.rule === "class_limit"
    ? pct(u.value, 0) : pct(u.value, 1);
  return (
    <div className="usage">
      <div className="usage-head"><span>{u.label}</span>
        <span className={STATUS_TONE[u.status]}>{value} <span className="muted">of {pct(u.limit, 0)}</span></span></div>
      <div className="usage-track"><div className={`usage-fill ${u.kind === "allocation" && u.status === "ok" ? "alloc" : u.status}`}
        style={{ width: `${Math.min(u.usage, 1) * 100}%` }} /></div>
    </div>
  );
}

function PortfolioCard({ p, limits }: { p: PortfolioRisk; limits?: RiskLimits }) {
  const titleOf = useStrategyTitle();
  const [editing, setEditing] = useState(false);
  const status: RiskStatus = p.kill_switch ? "breach" : p.status;
  return (
    <section className="panel risk-card">
      <div className="panel-head">
        <div>
          <h2 className="row" style={{ gap: 8 }}><Link to={`/portfolios/${p.portfolio_id}`}>{p.portfolio_id}</Link>
            <Badge tone={STATUS_TONE[status]}>{p.kill_switch ? "Kill switch on" : STATUS_TEXT[status]}</Badge>
            {!p.active && <Badge>Paused</Badge>}</h2>
          <div className="small muted">{titleOf(p.strategy)} · {money(p.equity)} · day{" "}
            <span className={tone(p.day_return)}>{signedPct(p.day_return, 2)}</span> · {p.last_date ?? "not traded yet"}</div>
        </div>
      </div>
      {p.kill_switch && p.kill_reason && <div className="notice bad small">{p.kill_reason}</div>}
      <div className="usage-list">{p.limits.map((u) => <UsageBar key={u.rule + u.label} u={u} />)}</div>
      {!!Object.keys(p.events_30_days).length && (
        <p className="small muted" style={{ marginTop: 8 }}>Last 30 days: {Object.entries(p.events_30_days)
          .map(([rule, n]) => `${label(rule)} ${n}×`).join(" · ")}</p>)}
      {editing && limits ? <LimitsEditor id={p.portfolio_id} limits={limits} onClose={() => setEditing(false)} />
        : <Controls p={p} onEdit={limits ? () => setEditing(true) : undefined} />}
    </section>
  );
}

type Action = "pause" | "kill";

/** Pause/resume and the kill switch, each recorded with a reason in the audit log. */
function Controls({ p, onEdit }: { p: PortfolioRisk; onEdit?: () => void }) {
  const client = useQueryClient();
  const [action, setAction] = useState<Action | null>(null);
  const [reason, setReason] = useState("");
  const run = useMutation({
    mutationFn: () => action === "pause" ? api.setActive(p.portfolio_id, !p.active, reason)
      : api.killSwitch(p.portfolio_id, !p.kill_switch, reason),
    onSuccess: () => {
      setAction(null);
      setReason("");
      client.invalidateQueries();
    },
  });
  const submit = (e: FormEvent) => { e.preventDefault(); run.mutate(); };
  const verb = action === "pause" ? (p.active ? "Pause" : "Resume") : (p.kill_switch ? "Release kill switch" : "Engage kill switch");
  return (
    <div className="risk-controls">
      {action ? (
        <form onSubmit={submit} className="row">
          <input required autoFocus value={reason} onChange={(e) => setReason(e.target.value)}
            placeholder={`Reason to ${verb.toLowerCase()}`} style={{ flex: 1, minWidth: 160 }} />
          <button type="submit" className={action === "kill" && !p.kill_switch ? "danger" : "primary"}
            disabled={run.isPending}>{verb}</button>
          <button type="button" className="ghost" onClick={() => setAction(null)}>Cancel</button>
        </form>
      ) : (
        <div className="row">
          <button onClick={() => setAction("pause")}>{p.active ? <><Pause size={14} /> Pause</> : <><Play size={14} /> Resume</>}</button>
          <button className={p.kill_switch ? "" : "danger"} onClick={() => setAction("kill")}>
            {p.kill_switch ? <><ShieldCheck size={14} /> Release kill switch</> : <><ShieldAlert size={14} /> Kill switch</>}</button>
          {onEdit && <button className="ghost" onClick={onEdit}>Edit limits</button>}
        </div>
      )}
      {run.error && <ErrorBox error={run.error} />}
    </div>
  );
}

/** One portfolio's limits, edited in place; the change and its reason go to the portfolio's audit log. */
function LimitsEditor({ id, limits, onClose }: { id: string; limits: RiskLimits; onClose: () => void }) {
  const client = useQueryClient();
  const [draft, setDraft] = useState<RiskLimits>(limits);
  const [reason, setReason] = useState("");
  const save = useMutation({
    mutationFn: () => api.updateRisk(id, draft, reason),
    onSuccess: () => { client.invalidateQueries(); onClose(); },
  });
  const needReason = reason.trim().length < 3;
  return (
    <div className="risk-controls stack" style={{ gap: 12 }}>
      <RiskLimitsForm value={draft} onChange={setDraft} />
      <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason for the change" />
      <div className="row">
        <button className="primary" disabled={needReason || save.isPending} onClick={() => save.mutate()}>Save limits</button>
        <button className="ghost" onClick={onClose}>Cancel</button>
        {needReason && <span className="small muted">Enter a reason to save.</span>}
      </div>
      {save.error && <ErrorBox error={save.error} />}
    </div>
  );
}

/** The limits the New portfolio form starts with, stored with the app settings. */
function DefaultLimits() {
  const client = useQueryClient();
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  const [draft, setDraft] = useState<RiskLimits | null>(null);
  const saved = settings.data?.settings.risk;
  const value = draft ?? saved;
  const save = useMutation({
    mutationFn: (risk: RiskLimits) => api.saveSettings({ ...settings.data!.settings, risk }),
    onSuccess: (r) => { client.setQueryData(["settings"], r); setDraft(null); },
  });
  if (settings.isError) return <ErrorBox error={settings.error} />;
  if (!value) return <Loading />;
  const changed = draft !== null && JSON.stringify(draft) !== JSON.stringify(saved);
  return (
    <Panel title="Default limits for new portfolios" extra="existing portfolios keep their own limits">
      <RiskLimitsForm value={value} onChange={setDraft} />
      <div className="row" style={{ marginTop: 14 }}>
        <button className="primary" disabled={!changed || save.isPending} onClick={() => save.mutate(value)}>
          {save.isPending ? "Saving…" : "Save defaults"}</button>
        <button className="ghost" disabled={!changed} onClick={() => setDraft(null)}>Discard</button>
        {save.isSuccess && !changed && <span className="small good">Saved.</span>}
      </div>
      {save.isError && <ErrorBox error={save.error} />}
    </Panel>
  );
}

/** Engage the kill switch of every portfolio at once: all of them move to cash at the next decision. */
function EmergencyStop({ portfolios }: { portfolios: PortfolioRisk[] }) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const targets = portfolios.filter((p) => !p.kill_switch);
  const stop = useMutation({
    mutationFn: () => api.stopAll(reason),
    onSuccess: (result) => { if (!result.failed.length) { setOpen(false); setReason(""); } },
    onSettled: () => { client.invalidateQueries(); },
  });
  const problem = stop.data && stopProblem(stop.data);
  if (!targets.length) return null;
  return open ? (
    <form className="row" onSubmit={(e) => { e.preventDefault(); stop.mutate(); }}>
      <input required autoFocus value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason"
        style={{ width: 220 }} />
      <button type="submit" className="danger" disabled={stop.isPending}>
        <OctagonX size={15} /> Stop all {targets.length}</button>
      <button type="button" className="ghost" onClick={() => { setOpen(false); stop.reset(); }}>Cancel</button>
      {stop.error && <ErrorBox error={stop.error} />}
      {problem && <div className="notice bad" role="alert">{problem}</div>}
    </form>
  ) : <button className="danger" onClick={() => setOpen(true)}><OctagonX size={15} /> Emergency stop</button>;
}

function Scenarios({ portfolios }: { portfolios: PortfolioRisk[] }) {
  const [money_, setMoney] = useState(false);
  const names = portfolios[0]?.scenarios.map((s) => s.name) ?? [];
  const rows = names.map((name) => ({ name, ...Object.fromEntries(portfolios.map((p) => [p.portfolio_id,
    p.scenarios.find((s) => s.name === name)])) }));
  const first = portfolios[0]?.scenarios ?? [];
  return (
    <Panel title="Scenarios on today's holdings" extra={
      <label className="row small"><input type="checkbox" checked={money_} onChange={(e) => setMoney(e.target.checked)} />
        show in dollars</label>}>
      <Table rows={rows} empty="No portfolios." columns={[
        { key: "name", label: "Scenario", wrap: true, render: (r) => {
          const s = first.find((x) => x.name === r.name);
          return <span title={s?.description}>{r.name}{s?.kind === "history" &&
            <span className="muted small"> {s.start?.slice(0, 7)}</span>}</span>;
        } },
        ...portfolios.map((p) => ({ key: p.portfolio_id, label: p.portfolio_id, right: true,
          render: (r: Record<string, unknown>) => {
            const s = r[p.portfolio_id] as PortfolioRisk["scenarios"][number] | undefined;
            if (!s || s.return == null) return <span className="muted" title={s?.note}>–</span>;
            return <span className={tone(s.return)}
              title={s.worst_holding ? `worst holding ${s.worst_holding.symbol} ${signedPct(s.worst_holding.return)}` : undefined}>
              {money_ ? money(s.return * p.equity) : signedPct(s.return)}</span>;
          } })),
      ]} />
      <p className="small muted">Shocks move every holding of a class at once. Crises replay each holding's move over
        that period with today's weights, no rebalancing; "–" means prices for that period are not in the cache.
        Rough first-order estimates, not forecasts.</p>
    </Panel>
  );
}
