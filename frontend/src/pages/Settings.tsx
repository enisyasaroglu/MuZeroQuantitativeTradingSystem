import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, KeyRound, PlayCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";

import { api, getToken, setToken } from "../api";
import { Badge, ErrorBox, Loading, Panel, Table } from "../components/ui";
import { money } from "../format";
import type { AppSettings } from "../types";
import { ExecutionSelect } from "./NewPortfolio";

const TABS = [
  { to: "/settings", label: "System", icon: Activity, end: true },
  { to: "/settings/trading", label: "Trading", icon: PlayCircle, end: false },
  { to: "/settings/access", label: "Access", icon: KeyRound, end: false },
];

/** Settings: the service's health and job runs, trading, and access to make changes. */
export default function Settings() {
  return (
    <div className="stack">
      <div className="page-head"><div><h1>Settings</h1></div></div>
      <nav className="section-tabs" aria-label="Settings">
        {TABS.map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end}><Icon size={15} />{label}</NavLink>
        ))}
      </nav>
      <Outlet />
    </div>
  );
}

export function Access() {
  const [token, setLocal] = useState(getToken());
  const [saved, setSaved] = useState(false);
  const health = useQuery({ queryKey: ["health"], queryFn: api.health });

  return (
    <div className="stack">
      <Panel title="API token" extra={health.data && (health.data.writes_enabled
        ? <Badge tone="good">server accepts changes</Badge>
        : <Badge tone="warn">changes disabled on the server</Badge>)}>
        <p className="muted">Creating portfolios, editing risk limits, the kill switch and backtests need the token set
          as <code>TRADING_API_TOKEN</code> on the server. It is stored in this browser only.</p>
        <div className="row">
          <input type="password" style={{ maxWidth: 380 }} value={token} placeholder="paste the API token"
            onChange={(e) => { setLocal(e.target.value); setSaved(false); }} />
          <button className="primary" onClick={() => { setToken(token.trim()); setSaved(true); }}>Save</button>
          <button className="ghost" onClick={() => { setToken(""); setLocal(""); setSaved(true); }}>Clear</button>
          {saved && <span className="small good">Saved.</span>}
        </div>
      </Panel>
      <p className="small muted">Data provider keys are set as environment variables on the server; their status is
        on <Link to="/data">Data sources</Link>.</p>
    </div>
  );
}

/** Automatic daily trading, the Alpaca paper account, and what new portfolios start with. */
export function Trading() {
  const client = useQueryClient();
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.settings, refetchInterval: 15_000 });
  const broker = useQuery({ queryKey: ["broker"], queryFn: api.broker });
  const [draft, setDraft] = useState<AppSettings | null>(null);
  useEffect(() => { if (settings.data && !draft) setDraft(settings.data.settings); }, [settings.data, draft]);
  const save = useMutation({
    mutationFn: (values: AppSettings) => api.saveSettings(values),
    onSuccess: (r) => { client.setQueryData(["settings"], r); setDraft(r.settings); },
  });
  const runNow = useMutation({
    mutationFn: api.runDaily,
    onSuccess: () => client.invalidateQueries(),
  });
  if (settings.isError) return <ErrorBox error={settings.error} />;
  if (!settings.data || !draft) return <Loading />;
  const status = settings.data.auto_trader;
  const set = (patch: Partial<AppSettings>) => setDraft({ ...draft, ...patch });
  const changed = JSON.stringify(draft) !== JSON.stringify(settings.data.settings);

  return (
    <div className="stack">
      <Panel title="Automatic trading" extra={!settings.data.auto_trader_available
        ? <Badge tone="warn">not available on this server</Badge>
        : draft.auto_trading ? <Badge tone="good">on</Badge> : <Badge>off</Badge>}>
        <p className="muted">When on, the server trades every active portfolio once per finished session, checking at
          the interval below. In Docker the separate scheduler container does this; leave it off there.</p>
        <div className="fields">
          <label className="field">Trade automatically
            <span className="switch">
              <input type="checkbox" checked={draft.auto_trading} disabled={!settings.data.auto_trader_available}
                onChange={(e) => set({ auto_trading: e.target.checked })} />
              <span className="small">{draft.auto_trading ? "on" : "off"}</span>
            </span>
          </label>
          <label className="field">Check every (minutes)
            <input type="number" min={5} max={1440} value={draft.check_minutes}
              onChange={(e) => set({ check_minutes: Number(e.target.value) })} />
            <span className="hint">5 to 1440; a session is only traded once</span>
          </label>
        </div>
        {status && <div className="small muted" style={{ marginTop: 8 }}>
          {status.running ? "Running now…" : status.last_check ? `Last check ${status.last_check}` : "No check yet."}
          {status.last_error && <div className="bad">Last run failed: {status.last_error}</div>}
          {status.last_results.filter((r) => r.status !== "skipped" || r.message.includes("window")).map((r) => (
            <div key={r.portfolio_id}>{r.portfolio_id}: {r.status}, {r.message}</div>))}
        </div>}
        <div className="row" style={{ marginTop: 12 }}>
          <button className="ghost" disabled={!settings.data.auto_trader_available || runNow.isPending}
            onClick={() => runNow.mutate()}>{runNow.isPending ? "Running…" : "Run now"}</button>
          {runNow.isSuccess && <span className="small">{runNow.data.filter((r) => r.status === "completed").length} portfolios
            traded, {runNow.data.filter((r) => r.status === "failed").length} failed.</span>}
        </div>
        {runNow.isError && <ErrorBox error={runNow.error} />}
      </Panel>

      <Panel title="Alpaca paper account" extra={broker.data && (broker.data.configured
        ? broker.data.error ? <Badge tone="bad">unreachable</Badge> : <Badge tone="good">connected</Badge>
        : <Badge>not configured</Badge>)}>
        <p className="muted">One portfolio can send its orders to Alpaca's free paper-trading simulator instead of the
          built-in one. Keys are read from the server's environment only:{" "}
          {(broker.data?.keys ?? []).map((k) => <code key={k} style={{ marginRight: 6 }}>{k}</code>)}. Restart the
          server after setting them. Only the paper endpoint is used; there is no live trading.</p>
        {broker.data?.account && <div className="small">Equity {money(broker.data.account.equity)}, cash{" "}
          {money(broker.data.account.cash)}, status {broker.data.account.status}
          {broker.data.account.trading_blocked && <span className="bad">, trading blocked</span>}.{" "}
          {broker.data.portfolio ? <>Linked to <Link to={`/portfolios/${broker.data.portfolio}`}>{broker.data.portfolio}
          </Link>.</> : <>No portfolio linked yet: create one with broker "Alpaca paper account".</>}{" "}
          Order window (7pm to 9:28am ET) is {broker.data.order_window_open ? "open" : "closed"} now.</div>}
        {broker.data?.error && <div className="small bad">{broker.data.error}</div>}
      </Panel>

      <AlertsPanel />

      <Panel title="New portfolio defaults">
        <p className="muted">What the New portfolio form starts with. Existing portfolios keep their own settings.</p>
        <div className="fields">
          <label className="field">Starting cash ($)
            <input type="number" min={1000} step={1000} value={draft.initial_cash}
              onChange={(e) => set({ initial_cash: Number(e.target.value) })} /></label>
          <label className="field">Fee (% of traded value)
            <input type="number" min={0} step={0.01} value={+(draft.fee_rate * 100).toFixed(4)}
              onChange={(e) => set({ fee_rate: Number(e.target.value) / 100 })} /></label>
          <label className="field">Slippage (%)
            <input type="number" min={0} step={0.01} value={+(draft.slippage * 100).toFixed(4)}
              onChange={(e) => set({ slippage: Number(e.target.value) / 100 })} /></label>
          <ExecutionSelect value={draft.execution} onChange={(execution) => set({ execution })} />
        </div>
        <p className="small muted" style={{ marginTop: 12 }}>Default risk limits are on the <Link to="/risk">Risk</Link> page.</p>
      </Panel>

      {save.isError && <ErrorBox error={save.error} />}
      <div className="row">
        <button className="primary" disabled={!changed || save.isPending} onClick={() => save.mutate(draft)}>
          {save.isPending ? "Saving…" : "Save settings"}</button>
        <button className="ghost" disabled={!changed} onClick={() => setDraft(settings.data.settings)}>Discard</button>
        {save.isSuccess && !changed && <span className="small good">Saved.</span>}
      </div>
    </div>
  );
}

const CHANNEL_KEYS = {
  telegram: "TRADING_TELEGRAM_BOT_TOKEN, TRADING_TELEGRAM_CHAT_ID",
  email: "TRADING_SMTP_HOST, TRADING_SMTP_USER, TRADING_SMTP_PASSWORD, TRADING_ALERT_EMAIL",
};

/** Where alerts go, a test message, and what was sent lately. */
function AlertsPanel() {
  const alerts = useQuery({ queryKey: ["alerts"], queryFn: api.alerts, refetchInterval: 60_000 });
  const client = useQueryClient();
  const test = useMutation({ mutationFn: api.testAlert, onSuccess: () => client.invalidateQueries({ queryKey: ["alerts"] }) });
  if (alerts.isError) return <ErrorBox error={alerts.error} />;
  if (!alerts.data) return <Loading />;
  const { channels, recent } = alerts.data;
  const any = channels.telegram || channels.email;
  return (
    <Panel title="Alerts" extra={any ? <Badge tone="good">on</Badge> : <Badge tone="warn">no channel set up</Badge>}>
      <p className="muted">Urgent alerts (a failed run, the kill switch, the daily loss limit, Alpaca refusing orders or
        disagreeing with the ledger) go to Telegram; the summary after each run goes by email. With one channel set
        up, everything goes there. Each urgent alert is sent once. Set the variables on the server and restart.</p>
      <div className="small stack" style={{ gap: 4 }}>
        {(["telegram", "email"] as const).map((name) => (
          <div key={name} className="row">
            {channels[name] ? <Badge tone="good">{name}</Badge> : <Badge>{name} off</Badge>}
            <span className="muted"><code>{CHANNEL_KEYS[name]}</code></span>
          </div>))}
      </div>
      <div className="row" style={{ marginTop: 12 }}>
        <button className="ghost" disabled={!any || test.isPending} onClick={() => test.mutate()}>Send a test alert</button>
        {test.data && <span className="small">{Object.entries(test.data).map(([k, v]) => `${k}: ${v}`).join(", ")}</span>}
      </div>
      {test.isError && <ErrorBox error={test.error} />}
      <h3 style={{ marginTop: 16 }}>Recent alerts</h3>
      <Table rows={recent} empty="No alert sent yet." columns={[
        { key: "sent_at", label: "When (UTC)", render: (a) => a.sent_at.slice(0, 16).replace("T", " ") },
        { key: "level", label: "Kind", render: (a) => <Badge tone={a.level === "urgent" ? "bad" : undefined}>{a.level}</Badge> },
        { key: "subject", label: "Subject", wrap: true, render: (a) => <span title={a.message}>{a.subject}</span> },
        { key: "delivered", label: "Delivered", wrap: true, render: (a) => Object.keys(a.delivered).length
          ? Object.entries(a.delivered).map(([k, v]) => <div key={k} className={v === "sent" ? "" : "bad"}>{k}: {v}</div>)
          : <span className="muted">no channel</span> },
      ]} />
    </Panel>
  );
}
