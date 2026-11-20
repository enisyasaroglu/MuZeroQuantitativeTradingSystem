import { useQuery } from "@tanstack/react-query";
import { Activity, KeyRound } from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";

import { api, getToken, setToken } from "../api";
import { Badge, Panel } from "../components/ui";

const TABS = [
  { to: "/settings", label: "System", icon: Activity, end: true },
  { to: "/settings/access", label: "Access", icon: KeyRound, end: false },
];

/** Settings: the service's health and job runs, and access to make changes. */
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
