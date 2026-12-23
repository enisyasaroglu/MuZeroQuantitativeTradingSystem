import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { api } from "../api";
import { LongShort } from "../components/LongShort";
import { Badge, ErrorBox, Loading, Panel, Stat, Table, Tabs } from "../components/ui";
import { num, pct, signedPct, tone } from "../format";
import type { ValuationDetail, ValuationRow, Verdict } from "../types";

const VERDICT: Record<Verdict, { text: string; tone: string }> = {
  cheap: { text: "Cheap", tone: "good" },
  fair: { text: "Fair", tone: "" },
  expensive: { text: "Expensive", tone: "bad" },
  cant_assess: { text: "Can't assess", tone: "warn" },
};
const FILTERS: { id: Verdict | "all"; label: string }[] = [
  { id: "all", label: "All" }, { id: "cheap", label: "Cheap" }, { id: "fair", label: "Fair" },
  { id: "expensive", label: "Expensive" }, { id: "cant_assess", label: "Can't assess" },
];
const YIELD_LABEL: Record<string, string> = {
  earnings_yield: "Earnings yield", ebit_ev: "EBIT / EV", fcf_yield: "FCF yield", sales_ev: "Sales / EV",
  book_yield: "Book yield",
};

function bigMoney(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "–";
  const abs = Math.abs(value);
  if (abs >= 1e12) return `$${(value / 1e12).toFixed(2)}T`;
  if (abs >= 1e9) return `$${(value / 1e9).toFixed(1)}B`;
  return `$${(value / 1e6).toFixed(0)}M`;
}

function ScoreBar({ score }: { score: number | null }) {
  if (score == null) return <span className="muted">–</span>;
  return (
    <span className="row" style={{ flexWrap: "nowrap", gap: 6 }}>
      <span className="score-track"><span className="score-fill" style={{ width: `${score}%` }} /></span>
      <span className="small">{score.toFixed(0)}</span>
    </span>
  );
}

/** The valuation agent: which stocks look cheap or expensive against their own history and their peers, and why. */
export default function Valuation() {
  const { ticker } = useParams();
  const navigate = useNavigate();
  const list = useQuery({ queryKey: ["valuation"], queryFn: api.valuation });
  const [filter, setFilter] = useState<Verdict | "all">("all");
  const [sector, setSector] = useState("all");
  const [group, setGroup] = useState("all");
  const [view, setView] = useState<"stocks" | "test">("stocks");
  const rows = list.data?.stocks ?? [];
  const sectors = useMemo(() => [...new Set(rows.map((r) => r.sector))].sort(), [rows]);
  const shown = rows.filter((r) => (filter === "all" || r.verdict === filter) && (sector === "all" || r.sector === sector)
    && (group === "all" || r.group === group))
    .sort((a, b) => (b.value_score ?? -1) - (a.value_score ?? -1));
  const count = (v: Verdict) => rows.filter((r) => r.verdict === v).length;

  if (list.isLoading) return <Loading />;
  if (list.error) return <ErrorBox error={list.error} />;
  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Valuation</h1>
          <div className="sub">Each stock's valuation yields compared with its own last ten years and with its
            sector peers, from SEC filings as first reported. Research to challenge your instincts, not advice.</div>
        </div>
        {list.data?.as_of && <Badge>Assessed {list.data.as_of}</Badge>}
      </div>

      <Tabs tabs={[{ id: "stocks", label: "Stocks" }, { id: "test", label: "Long-short test" }]} value={view}
        onChange={setView} />
      {view === "test" ? <LongShort /> : !rows.length ? (
        <Panel title="No assessments yet">
          <p>Run the valuation agent once; it downloads SEC filings and prices (a few minutes) and records every
            verdict in its ledger:</p>
          <pre>.venv/bin/python -m src.service valuation</pre>
        </Panel>
      ) : (
        <>
          <div className="panel">
            <div className="stats">
              <Stat k="Stocks assessed" v={String(rows.length)} />
              <Stat k="Cheap" v={String(count("cheap"))} cls="good" />
              <Stat k="Fair" v={String(count("fair"))} />
              <Stat k="Expensive" v={String(count("expensive"))} cls="bad" />
              <Stat k="Can't assess" v={String(count("cant_assess"))} cls="warn" />
            </div>
          </div>
          <div className={ticker ? "grid cols-2" : "stack"} style={{ alignItems: "start" }}>
            <Panel title="Stocks" extra={
              <span className="row">
                <span className="segmented">
                  {FILTERS.map((f) => <button key={f.id} className={filter === f.id ? "on" : ""}
                    onClick={() => setFilter(f.id)}>{f.label}</button>)}
                </span>
                <select value={group} onChange={(e) => setGroup(e.target.value)} aria-label="Index">
                  <option value="all">All stocks</option>
                  <option>S&P 500</option><option>Nasdaq-100</option><option value="other">Other major</option>
                </select>
                <select value={sector} onChange={(e) => setSector(e.target.value)} aria-label="Sector">
                  <option value="all">All sectors</option>
                  {sectors.map((s) => <option key={s}>{s}</option>)}
                </select>
              </span>}>
              <Table<ValuationRow> rows={shown} empty="No stock matches." onRowClick={(r) => navigate(`/valuation/${r.ticker}`)}
                columns={[
                  { key: "ticker", label: "Stock", render: (r) => <span><b>{r.ticker}</b>{" "}
                    <span className="small muted">{r.name}</span></span> },
                  ...(ticker ? [] : [{ key: "sector", label: "Sector", render: (r: ValuationRow) => <span className="small">{r.sector}</span> }]),
                  { key: "verdict", label: "Verdict", render: (r) => <Badge tone={VERDICT[r.verdict].tone}>{VERDICT[r.verdict].text}</Badge> },
                  { key: "value_score", label: "Cheapness", render: (r) => <ScoreBar score={r.value_score} /> },
                  ...(ticker ? [] : [
                    { key: "confidence", label: "Confidence", render: (r: ValuationRow) => <span className="small">{r.confidence}</span> },
                    { key: "ey", label: "Earnings yield", right: true, render: (r: ValuationRow) => pct(r.metrics.earnings_yield) },
                    { key: "fcf", label: "FCF yield", right: true, render: (r: ValuationRow) => pct(r.metrics.fcf_yield) },
                    { key: "mom", label: "12-1 mo", right: true, render: (r: ValuationRow) =>
                      <span className={tone(r.metrics.momentum_12_1)}>{signedPct(r.metrics.momentum_12_1, 0)}</span> },
                    { key: "why", label: "Main reason", wrap: true, render: (r: ValuationRow) => <span className="small">{r.top_reason ?? "–"}</span> },
                  ]),
                ]} />
              <p className="small muted">Cheapness 0–100: the average percentile of the stock's valuation yields, against
                its own month-ends and its sector peers. 70 or more is cheap, 30 or less expensive.</p>
            </Panel>
            {ticker && <Detail ticker={ticker} onClose={() => navigate("/valuation")} />}
          </div>
        </>
      )}
    </div>
  );
}

function Detail({ ticker, onClose }: { ticker: string; onClose: () => void }) {
  const q = useQuery({ queryKey: ["valuation", ticker], queryFn: () => api.valuationDetail(ticker) });
  if (q.isLoading) return <Panel><Loading /></Panel>;
  if (q.error || !q.data) return <Panel><ErrorBox error={q.error} /></Panel>;
  const d: ValuationDetail = q.data;
  const m = d.metrics;
  return (
    <Panel title={<span>{d.ticker} <span className="muted small">{d.name} · {d.sector}</span></span>}
      extra={<button className="ghost" onClick={onClose}>Close</button>}>
      <div className="stack" style={{ gap: 16 }}>
        <div className="row">
          <Badge tone={VERDICT[d.verdict].tone}>{VERDICT[d.verdict].text}</Badge>
          <span className="small">cheapness {d.value_score == null ? "–" : d.value_score.toFixed(0)} / 100,
            {" "}{d.confidence} confidence, price ${num(d.price)}</span>
        </div>
        <div>
          <h3 className="small muted">Why</h3>
          <ul className="checks">
            {d.reasons.map((r, i) => <li key={i}><Badge tone={r.kind.includes("cheap") || r.kind === "quality_good" ? "good"
              : r.kind.includes("expensive") || r.kind === "risk" || r.kind === "quality_weak" ? "bad" : ""}>
              {r.kind.replace("valuation_", "").replace("_", " ")}</Badge><span>{r.text}</span></li>)}
          </ul>
        </div>
        <div>
          <h3 className="small muted">Valuation against its own history and its peers</h3>
          <Table rows={Object.entries(d.percentiles).map(([k, p]) => ({ k, ...p }))} columns={[
            { key: "k", label: "Yield", render: (r) => YIELD_LABEL[r.k] ?? r.k },
            { key: "v", label: "Now", right: true, render: (r) => r.k === "sales_ev" ? `${num(m[r.k])}x` : pct(m[r.k]) },
            { key: "own", label: "vs own history", render: (r) => <ScoreBar score={r.own} /> },
            { key: "sector", label: "vs peers", render: (r) => <ScoreBar score={r.sector} /> },
          ]} />
        </div>
        <div className="stats">
          <Stat small k="Market value" v={bigMoney(m.market_value)} />
          <Stat small k="Enterprise value" v={bigMoney(m.enterprise_value)} />
          <Stat small k="Revenue (TTM)" v={bigMoney(m.revenue)} />
          <Stat small k="Net income (TTM)" v={bigMoney(m.net_income)} />
          <Stat small k="Free cash flow" v={bigMoney(m.free_cash_flow)} />
          <Stat small k="Net debt" v={bigMoney((m.debt ?? 0) - (m.cash ?? 0))} />
          <Stat small k="Return on capital" v={pct(m.return_on_capital)} />
          <Stat small k="Operating margin" v={pct(m.operating_margin)} />
          <Stat small k="12-1 momentum" v={signedPct(m.momentum_12_1, 0)} cls={tone(m.momentum_12_1)} />
          <Stat small k="From 52-week high" v={signedPct(m.from_52w_high, 0)} />
        </div>
        {d.history.length > 1 && (
          <div>
            <h3 className="small muted">Earlier verdicts (the ledger)</h3>
            <Table rows={d.history} columns={[
              { key: "as_of", label: "Date" },
              { key: "verdict", label: "Verdict", render: (h) => VERDICT[h.verdict].text },
              { key: "value_score", label: "Score", right: true, render: (h) => h.value_score == null ? "–" : h.value_score.toFixed(0) },
              { key: "price", label: "Price", right: true, render: (h) => `$${num(h.price)}` },
            ]} />
          </div>
        )}
        <p className="small muted">Figures from SEC filings as first reported, trailing twelve months; {d.model_version}.
          Debt excludes leases. Research output, not investment advice.</p>
      </div>
    </Panel>
  );
}
