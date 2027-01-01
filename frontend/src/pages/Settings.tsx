import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, KeyRound, PlayCircle, UserRound } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";

import { useAccount, useSignIn, useSignOut } from "../account";
import { api, getToken, setToken } from "../api";
import { Badge, ErrorBox, Loading, Panel, Table } from "../components/ui";
import { money } from "../format";
import { browserTimezone, prefs, type StartPeriod, type Theme } from "../prefs";
import type { Account, AppSettings } from "../types";
import { ExecutionSelect } from "./NewPortfolio";

const TABS = [
  { to: "/settings", label: "System", icon: Activity, end: true },
  { to: "/settings/trading", label: "Trading", icon: PlayCircle, end: false },
  { to: "/settings/user", label: "User", icon: UserRound, end: false },
  { to: "/settings/access", label: "Access", icon: KeyRound, end: false },
];

/** Settings: the service's health and job runs, trading, your profile and display, and signing in. */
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

/** Signing in, accounts (admins), and the API token for scripts. */
export function Access() {
  const { account, loading } = useAccount();
  const health = useQuery({ queryKey: ["health"], queryFn: api.health });
  if (loading) return <Loading />;
  return (
    <div className="stack">
      {account ? <SignedIn account={account} /> : <SignIn noAccounts={health.data?.accounts === 0} />}
      {(account?.role === "admin" || (!account && !!getToken())) && <Accounts self={account?.username} />}
      <ApiToken />
      <p className="small muted">Data provider keys are set as environment variables on the server; their status is
        on <Link to="/data">Data sources</Link>.</p>
    </div>
  );
}

function SignIn({ noAccounts }: { noAccounts: boolean }) {
  const signIn = useSignIn();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const submit = useMutation({ mutationFn: () => signIn(username.trim().toLowerCase(), password) });
  return (
    <Panel title="Sign in" extra="reading is open; changes need an account">
      {noAccounts ? (
        <div className="notice">There are no accounts yet. Create the first one on the server:
          <pre className="code-line">python -m src.service create-user your_name --name "Your Name"</pre>
          or paste the server's API token below and add accounts here.</div>
      ) : (
        <form className="row" onSubmit={(e) => { e.preventDefault(); submit.mutate(); }}>
          <input required autoComplete="username" placeholder="username" value={username}
            onChange={(e) => setUsername(e.target.value)} style={{ maxWidth: 200 }} aria-label="Username" />
          <input required type="password" autoComplete="current-password" placeholder="password" value={password}
            onChange={(e) => setPassword(e.target.value)} style={{ maxWidth: 220 }} aria-label="Password" />
          <button type="submit" className="primary" disabled={submit.isPending}>Sign in</button>
        </form>
      )}
      {submit.error && <ErrorBox error={submit.error} />}
    </Panel>
  );
}

function SignedIn({ account }: { account: Account }) {
  const signOut = useSignOut();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const change = useMutation({
    mutationFn: () => api.changePassword(current, next),
    onSuccess: () => { setCurrent(""); setNext(""); },
  });
  return (
    <Panel title="Signed in" extra={<Badge tone="good">{account.role}</Badge>}>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <span><b>{account.display_name}</b> <span className="muted">({account.username})</span></span>
        <button onClick={() => signOut()}>Sign out</button>
      </div>
      <h3 style={{ marginTop: 16 }}>Change password</h3>
      <form className="row" onSubmit={(e) => { e.preventDefault(); change.mutate(); }}>
        <input required type="password" autoComplete="current-password" placeholder="current password"
          value={current} onChange={(e) => setCurrent(e.target.value)} style={{ maxWidth: 220 }} aria-label="Current password" />
        <input required type="password" autoComplete="new-password" placeholder="new password (10+ characters)"
          minLength={10} value={next} onChange={(e) => setNext(e.target.value)} style={{ maxWidth: 260 }} aria-label="New password" />
        <button type="submit" disabled={change.isPending}>Change</button>
        {change.isSuccess && <span className="small good">Changed.</span>}
      </form>
      {change.error && <ErrorBox error={change.error} />}
    </Panel>
  );
}

/** Admins (or the API token) add and remove accounts. */
function Accounts({ self }: { self?: string }) {
  const client = useQueryClient();
  const users = useQuery({ queryKey: ["users"], queryFn: api.users, retry: false });
  const [form, setForm] = useState({ username: "", display_name: "", password: "", role: "trader" as Account["role"] });
  const add = useMutation({
    mutationFn: () => api.addUser({ ...form, username: form.username.trim().toLowerCase(), timezone: browserTimezone() }),
    onSuccess: () => {
      setForm({ username: "", display_name: "", password: "", role: "trader" });
      client.invalidateQueries({ queryKey: ["users"] });
      client.invalidateQueries({ queryKey: ["health"] });
    },
  });
  const remove = useMutation({
    mutationFn: (username: string) => api.removeUser(username),
    onSuccess: () => client.invalidateQueries({ queryKey: ["users"] }),
  });
  return (
    <Panel title="Accounts" extra="a trader makes changes; an admin also manages accounts">
      {users.isError ? <ErrorBox error={users.error} /> : (
        <Table rows={users.data} empty="No accounts yet." columns={[
          { key: "display_name", label: "Name" },
          { key: "username", label: "Username" },
          { key: "role", label: "Role" },
          { key: "timezone", label: "Time zone" },
          { key: "created_at", label: "Added", render: (u) => u.created_at.slice(0, 10) },
          { key: "actions", label: "", right: true, render: (u) => u.username === self ? <span className="muted small">you</span> : (
            <button onClick={() => { if (confirm(`Remove ${u.username}? Their sessions end at once.`)) remove.mutate(u.username); }}>
              Remove</button>) },
        ]} />
      )}
      {remove.error && <ErrorBox error={remove.error} />}
      <h3 style={{ marginTop: 16 }}>Add an account</h3>
      <form className="fields cols-3" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
        <label className="field">Username
          <input required value={form.username} pattern="[a-z0-9][a-z0-9_.\-]{1,62}"
            onChange={(e) => setForm({ ...form, username: e.target.value.toLowerCase() })} /></label>
        <label className="field">Name
          <input required maxLength={80} value={form.display_name}
            onChange={(e) => setForm({ ...form, display_name: e.target.value })} /></label>
        <label className="field">Password
          <input required type="password" autoComplete="new-password" minLength={10} value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })} />
          <span className="hint">at least 10 characters; they can change it after signing in</span></label>
        <label className="field">Role
          <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Account["role"] })}>
            <option value="trader">trader</option><option value="admin">admin</option></select></label>
        <div className="field" style={{ alignSelf: "end" }}>
          <button type="submit" className="primary" disabled={add.isPending}>Add account</button></div>
      </form>
      {add.error && <ErrorBox error={add.error} />}
    </Panel>
  );
}

/** The server's API token: for scripts, or to add the first account. */
function ApiToken() {
  const [token, setLocal] = useState(getToken());
  const [saved, setSaved] = useState(false);
  return (
    <details className="panel">
      <summary><b>API token</b> <span className="muted small">for scripts, or to add the first account</span></summary>
      <p className="muted">The token set as <code>TRADING_API_TOKEN</code> when the server starts. It acts as an admin.
        Stored in this browser only; signing in is the usual way to make changes.</p>
      <div className="row">
        <input type="password" style={{ maxWidth: 380 }} value={token} placeholder="paste the API token"
          onChange={(e) => { setLocal(e.target.value); setSaved(false); }} />
        <button onClick={() => { setToken(token.trim()); setSaved(true); }}>Save</button>
        <button className="ghost" onClick={() => { setToken(""); setLocal(""); setSaved(true); }}>Clear</button>
        {saved && <span className="small good">Saved.</span>}
      </div>
    </details>
  );
}

const ZONES: string[] = (Intl as unknown as { supportedValuesOf?: (k: string) => string[] }).supportedValuesOf?.("timeZone")
  ?? ["UTC", "America/New_York", "Europe/London", "Europe/Istanbul", "Asia/Tokyo"];

/** Your profile (signed in) and how the app looks in this browser. */
export function User() {
  const { account, loading } = useAccount();
  return (
    <div className="stack">
      {loading ? <Loading /> : account ? <Profile account={account} /> : (
        <Panel title="Profile"><p className="muted">
          <Link to="/settings/access">Sign in</Link> to set your name and time zone.</p></Panel>
      )}
      <Display />
    </div>
  );
}

function Profile({ account }: { account: Account }) {
  const client = useQueryClient();
  const [name, setName] = useState(account.display_name);
  const [tz, setTz] = useState(account.timezone);
  const save = useMutation({
    mutationFn: () => api.updateMe({ display_name: name, timezone: tz }),
    onSuccess: (a) => { prefs.setTimezone(a.timezone); client.invalidateQueries(); },
  });
  return (
    <Panel title="Profile" extra={`${account.username} · ${account.role}`}>
      <form className="fields cols-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <label className="field">Name
          <input required maxLength={80} value={name} onChange={(e) => setName(e.target.value)} />
          <span className="hint">shown in the sidebar</span></label>
        <label className="field">Time zone
          <select value={tz} onChange={(e) => setTz(e.target.value)}>
            {(ZONES.includes(tz) ? ZONES : [tz, ...ZONES]).map((z) => <option key={z} value={z}>{z}</option>)}
          </select>
          <span className="hint">clock times in the app (job runs, news, market updates)</span></label>
        <div className="field" style={{ alignSelf: "end" }}>
          <button type="submit" className="primary" disabled={save.isPending}>Save profile</button>
          {save.isSuccess && <span className="small good"> Saved.</span>}</div>
      </form>
      {save.error && <ErrorBox error={save.error} />}
    </Panel>
  );
}

const START_PERIODS: [StartPeriod, string][] = [["last", "The last one used"], ["1d", "1 day"], ["5d", "5 days"],
  ["1m", "1 month"], ["3m", "3 months"], ["6m", "6 months"], ["1y", "1 year"], ["5y", "5 years"], ["ytd", "Year to date"]];

function Display() {
  const [theme, setTheme] = useState<Theme>(prefs.theme());
  const [start, setStart] = useState<StartPeriod>(prefs.startPeriod());
  return (
    <Panel title="Display" extra="saved in this browser">
      <div className="fields cols-3">
        <label className="field">Theme
          <select value={theme} onChange={(e) => { const t = e.target.value as Theme; setTheme(t); prefs.setTheme(t); }}>
            <option value="system">Same as the system</option><option value="light">Light</option>
            <option value="dark">Dark</option></select></label>
        <label className="field">Dashboard opens with
          <select value={start} onChange={(e) => { const p = e.target.value as StartPeriod; setStart(p); prefs.setStartPeriod(p); }}>
            {START_PERIODS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          <span className="hint">the period for returns, cards and charts</span></label>
        <div className="field">Times shown in
          <b>{prefs.timezone()}</b>
          <span className="hint">{prefs.timezone() === browserTimezone() ? "this browser's time zone" : "your profile's time zone"}</span></div>
      </div>
    </Panel>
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
