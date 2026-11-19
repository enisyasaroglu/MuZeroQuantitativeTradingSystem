import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api, getToken, setToken } from "../api";
import { Badge, Panel } from "../components/ui";

export default function Settings() {
  const [token, setLocal] = useState(getToken());
  const [saved, setSaved] = useState(false);
  const health = useQuery({ queryKey: ["health"], queryFn: api.health });

  return (
    <div className="stack">
      <div className="page-head"><div><h1>Settings</h1>
        <div className="sub">Settings for this browser only.</div></div></div>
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
    </div>
  );
}
