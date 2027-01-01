import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";

import { api } from "../api";
import { Outlooks } from "../components/Outlooks";
import { Badge, ErrorBox, Loading } from "../components/ui";
import type { Provider } from "../types";

const STATUS_TONE: Record<Provider["status"], string> = { active: "good", configured: "accent", "not connected": "" };
const STATUS_TEXT: Record<Provider["status"], string> = {
  active: "Active",
  configured: "Keys set · integration not built yet",
  "not connected": "Not connected",
};

export default function DataIntegration() {
  const providers = useQuery({ queryKey: ["providers"], queryFn: api.providers });
  if (providers.isError) return <ErrorBox error={providers.error} />;
  if (!providers.data) return <Loading />;
  const active = providers.data.filter((p) => p.status === "active").length;

  return (
    <div className="stack">
      <div className="page-head"><div>
        <h1>Data sources</h1>
        <div className="sub">{active} of {providers.data.length} providers active. Prices come from Yahoo Finance
          today; the others are planned connections.</div>
      </div></div>
      <div className="notice">API keys are read from environment variables on the server (for example in
        <code> .env</code> for Docker), never typed into the browser or stored in the database. Set a provider's
        variables and restart the service: its status changes to "keys set". Wiring each provider in is a separate
        piece of work.</div>
      <div className="grid cols-auto" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(320px, 1fr))" }}>
        {providers.data.map((p) => (
          <section key={p.id} className="panel provider">
            <div className="panel-head">
              <h2>{p.name}</h2>
              <Badge tone={STATUS_TONE[p.status]}>{STATUS_TEXT[p.status]}</Badge>
            </div>
            <div className="row small" style={{ marginBottom: 8 }}>
              <Badge>{p.category}</Badge>
            </div>
            <p>{p.provides}</p>
            <p className="small muted">{p.realtime}</p>
            {p.note && <p className="small">{p.note}</p>}
            <div className="small" style={{ marginTop: 8 }}>
              {p.env_vars.length ? (
                <>
                  <span className="muted">Needs: </span>
                  {p.env_vars.map((v) => (
                    <code key={v} className={`env ${p.missing_env_vars.includes(v) ? "" : "set"}`}>{v}</code>
                  ))}
                </>
              ) : <span className="muted">No key needed.</span>}
            </div>
            <a className="small row" style={{ marginTop: 10, gap: 4 }} href={p.docs} target="_blank" rel="noreferrer">
              Documentation <ExternalLink size={13} /></a>
          </section>
        ))}
      </div>
      <Outlooks />
    </div>
  );
}
