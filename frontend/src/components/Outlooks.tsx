import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";

import { api } from "../api";
import type { Outlook } from "../types";
import { Badge, ErrorBox, Loading, Panel, Stat, Table } from "./ui";

const BASIS: Record<Outlook["basis"], { text: string; tone: string; title: string }> = {
  report: { text: "Report read", tone: "good", title: "Taken from the report's own text" },
  page: { text: "Web page read", tone: "", title: "Taken from the firm's web page about the report" },
  search: { text: "Search summary", tone: "warn", title: "The firm's site refuses automated reading: check the link before relying on a number" },
};
const STANCE_TONE: Record<string, string> = { positive: "good", neutral: "", cautious: "bad" };

const stances = (counts: Record<string, number>) =>
  Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${n} ${k}`).join(", ") || "–";

/** Alternative data: what banks and asset managers forecast for the year, with links to the originals. */
export function Outlooks() {
  const q = useQuery({ queryKey: ["outlooks"], queryFn: api.outlooks, staleTime: Infinity });
  if (q.isLoading) return <Panel><Loading /></Panel>;
  if (q.error || !q.data) return <Panel><ErrorBox error={q.error} /></Panel>;
  const { consensus: c, outlooks } = q.data;
  return (
    <Panel title={`Alternative data: ${q.data.year} outlooks from banks and asset managers`}
      extra={`${c.firms} reports, collected ${q.data.collected}`}>
      <div className="stats" style={{ marginBottom: 14 }}>
        <Stat k="S&P 500 targets" v={c.sp500_range ? `${c.sp500_range[0].toLocaleString()}–${c.sp500_range[1].toLocaleString()}` : "–"} />
        <Stat k="On equities" v={stances(c.equities)} small />
        <Stat k="On bonds" v={stances(c.bonds)} small />
        <Stat k="Reports naming AI" v={`${c.mentions_ai} of ${c.firms}`} />
      </div>
      <p className="small muted">Short facts in our own words, linked to the originals. Context, not a signal: banks' year-ahead
        targets have a poor record, and a shared view is usually already in prices. No strategy uses this data.</p>
      <Table rows={outlooks} columns={[
        { key: "firm", label: "Firm", wrap: true, render: (o) => (
          <span><b>{o.firm}</b><br />
            <a className="small" href={o.url} target="_blank" rel="noreferrer">{o.title} <ExternalLink size={11} /></a><br />
            <span className="small muted">{o.published} </span>
            <span title={BASIS[o.basis].title}><Badge tone={BASIS[o.basis].tone}>{BASIS[o.basis].text}</Badge></span></span>) },
        { key: "stance", label: "Equities / bonds", render: (o) => (
          <span className="row" style={{ gap: 4 }}>
            {o.equities ? <Badge tone={STANCE_TONE[o.equities]}>{o.equities}</Badge> : <span className="muted">–</span>}
            {o.bonds ? <Badge tone={STANCE_TONE[o.bonds]}>{o.bonds}</Badge> : <span className="muted">–</span>}
          </span>) },
        { key: "calls", label: "Key calls", wrap: true, render: (o) => (
          <span className="small">{[o.sp500 && `S&P 500: ${o.sp500}`, o.us_growth && `US growth: ${o.us_growth}`,
            o.rates && `Rates: ${o.rates}`, o.inflation && `Inflation: ${o.inflation}`, o.other].filter(Boolean)
            .map((t, i) => <span key={i} style={{ display: "block" }}>{t}</span>)}</span>) },
        { key: "themes", label: "Themes", wrap: true, render: (o) => <span className="small">{o.themes.join("; ")}</span> },
        { key: "risks", label: "Risks", wrap: true, render: (o) => <span className="small">{o.risks.join("; ") || "–"}</span> },
      ]} />
    </Panel>
  );
}
