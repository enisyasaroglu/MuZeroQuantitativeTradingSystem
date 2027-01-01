import { useQuery } from "@tanstack/react-query";

import { api } from "../api";
import { clock } from "../prefs";
import { Badge, Panel, Stat, Table } from "../components/ui";

/** Health of the service and every job run. */
export default function System() {
  const health = useQuery({ queryKey: ["health"], queryFn: api.health });
  const runs = useQuery({ queryKey: ["runs"], queryFn: api.runs });
  const failed = (runs.data ?? []).filter((r) => r.status === "failed").length;
  const h = health.data;
  return (
    <div className="stack">
      <p className="muted">The daily job trades each finished session once, after 16:15 New York time.</p>
      <Panel title="Health">
        {h ? (
          <div className="stats">
            <Stat k="Status" v={<Badge tone={h.status === "ok" ? "good" : "warn"}>{h.status}</Badge>} />
            <Stat k="Database" v={<Badge tone={h.database ? "good" : "bad"}>{h.database ? "reachable" : "down"}</Badge>} />
            <Stat k="Last trading day" v={h.last_trading_day ?? "–"} small />
            <Stat k="Expected trading day" v={h.expected_trading_day} small />
            <Stat k="Market data" v={<Badge tone={h.stale ? "warn" : "good"}>{h.stale ? "stale" : "fresh"}</Badge>} />
            <Stat k="Changes via API" v={<Badge tone={h.writes_enabled ? "good" : "warn"}>{h.writes_enabled ? "enabled" : "disabled"}</Badge>} />
          </div>
        ) : <div className="empty">{health.isError ? "API unreachable." : "Loading…"}</div>}
      </Panel>
      <Panel title="Job runs" extra={failed ? <Badge tone="bad">{failed} failed in the last 100</Badge> : "latest 100"}>
        <Table rows={runs.data} error={runs.error} columns={[
          { key: "logged_at", label: "Logged", render: (r) => clock(r.logged_at, true) },
          { key: "portfolio_id", label: "Portfolio" },
          { key: "date", label: "Trading day", render: (r) => r.date ?? "–" },
          { key: "status", label: "Status",
            render: (r) => <Badge tone={r.status === "failed" ? "bad" : r.status === "completed" ? "good" : ""}>{r.status}</Badge> },
          { key: "message", label: "Message", wrap: true },
        ]} />
      </Panel>
    </div>
  );
}
