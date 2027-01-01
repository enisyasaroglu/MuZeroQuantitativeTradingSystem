import { python } from "@codemirror/lang-python";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import CodeMirror from "@uiw/react-codemirror";
import { FlaskConical, Play, Plus, Save, Wallet } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { ApiError, api } from "../api";
import { AssetPicker } from "../components/AssetPicker";
import { DEFAULT_LIMITS, describeLimits, RiskLimitsForm } from "../components/RiskLimitsForm";
import { paramsFromUrl } from "../components/StrategySettings";
import { Badge, Panel, Table, Tabs } from "../components/ui";
import { pct } from "../format";
import type { Backtest, CheckResult, RiskLimits } from "../types";
import { Result } from "./Backtests";

const BLANK = `# A strategy returns target weights: long-only, adding up to at most 1.
# Whatever is not allocated stays in cash. It runs once a day after the
# close and only ever sees prices up to that day.

def initialize(context):
    context.lookback = 126          # days of history you need

def target_weights(context, data):
    prices = data.history()         # adjusted closes: rows = days, columns = assets
    scores = momentum(prices, 126)
    return equal_weight(top(scores[scores > 0], 3))
`;

const isoDaysAgo = (days: number) => new Date(Date.now() - days * 86_400_000).toISOString().slice(0, 10);
const prefersDark = () => typeof window !== "undefined" && window.matchMedia?.("(prefers-color-scheme: dark)").matches;

type Tab = "code" | "library" | "versions";
type Output = { kind: "check"; result: CheckResult } | { kind: "backtest"; result: Backtest } | null;

export default function StrategyBuilder() {
  const client = useQueryClient();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const selected = params.get("name");
  const saved = useQuery({ queryKey: ["code-strategies"], queryFn: api.codeStrategies });
  const builtIn = useQuery({ queryKey: ["strategies"], queryFn: api.strategies });
  const library = useQuery({ queryKey: ["code-library"], queryFn: api.codeLibrary });
  const detail = useQuery({ queryKey: ["code-strategy", selected], queryFn: () => api.codeStrategy(selected!),
    enabled: !!selected });

  const [tab, setTab] = useState<Tab>("code");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [code, setCode] = useState(BLANK);
  const [savedCode, setSavedCode] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [tickers, setTickers] = useState<string[]>([]);
  const [start, setStart] = useState(isoDaysAgo(365 * 3));
  const [end, setEnd] = useState(isoDaysAgo(1));
  const [cash, setCash] = useState(100000);
  const [limits, setLimits] = useState<RiskLimits>(DEFAULT_LIMITS);
  const [output, setOutput] = useState<Output>(null);
  const [error, setError] = useState<ApiError | Error | null>(null);

  // Load a saved strategy into the editor.
  useEffect(() => {
    if (detail.data) {
      setName(detail.data.name);
      setDescription(detail.data.description);
      setCode(detail.data.code);
      setSavedCode(detail.data.code);
      setOutput(null);
      setError(null);
    }
  }, [detail.data]);

  // "Open in editor" from the Library: start a new strategy from a copy of a built-in one.
  const copyOf = params.get("from");
  useEffect(() => {
    if (!copyOf) return;
    api.strategyCode(copyOf, paramsFromUrl(params.get("params")))
      .then((c) => newStrategy(c.code, `my_${c.name}`.slice(0, 63), `Customised copy of ${c.name}`))
      .catch(setError);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [copyOf]);
  const copyBuiltIn = (strategy: string) => setParams({ from: strategy });

  const dirty = savedCode === null || code !== savedCode;
  const latest = detail.data?.versions?.[0]?.version;

  const newStrategy = (template?: string, suggestedName = "", about = "") => {
    setParams({});
    setName(suggestedName);
    setDescription(about);
    setCode(template ?? BLANK);
    setSavedCode(null);
    setOutput(null);
    setError(null);
    setTab("code");
  };

  const fail = (e: Error) => { setError(e); setOutput(null); };
  const save = useMutation({
    mutationFn: () => api.saveCodeStrategy({ name, description, code, tickers, note }),
    onSuccess: (d) => {
      setSavedCode(d.code);
      setNote("");
      setError(null);
      client.invalidateQueries({ queryKey: ["code-strategies"] });
      client.invalidateQueries({ queryKey: ["strategies"] });
      client.setQueryData(["code-strategy", d.name], d);
      if (selected !== d.name) setParams({ name: d.name });
    },
    onError: fail,
  });
  const check = useMutation({
    mutationFn: () => api.checkCode(code, tickers, 5),
    onSuccess: (result) => { setOutput({ kind: "check", result }); setError(null); },
    onError: fail,
  });
  const backtest = useMutation({
    // Every backtest runs a saved version, so its result can always be traced to the exact code.
    mutationFn: async () => {
      const version = dirty ? (await save.mutateAsync()).version : latest!;
      return api.runBacktest({ name: `${name} v${version}`, start, end, strategy: `user:${name}@${version}`,
        initial_cash: cash, fee_rate: 0.001, slippage: 0.0002, tickers, risk: limits, execution: "next_close" });
    },
    onSuccess: (result) => {
      setOutput({ kind: "backtest", result });
      setError(null);
      client.invalidateQueries({ queryKey: ["backtests"] });
    },
    onError: fail,
  });
  const busy = save.isPending || check.isPending || backtest.isPending;
  const nameOk = /^[a-z0-9][a-z0-9_-]{1,62}$/.test(name);

  const extensions = useMemo(() => [python()], []);
  const errorLine = error instanceof ApiError ? error.line : null;

  return (
    <div className="stack">
      <div className="toolbar">
        <p className="muted">Write a strategy in Python, or start from a copy of a built-in one.</p>
        <div className="row">
          <select value="" onChange={(e) => {
            const [kind, key] = e.target.value.split(":");
            if (kind === "template") newStrategy(library.data?.templates[key]);
            if (kind === "built-in") copyBuiltIn(key);
          }}>
            <option value="">Start from…</option>
            <optgroup label="Copy of a built-in strategy">
              {(builtIn.data ?? []).filter((s) => s.code).map((s) => (
                <option key={s.name} value={`built-in:${s.name}`}>{s.title ?? s.name}</option>))}
            </optgroup>
            <optgroup label="Template">
              {Object.keys(library.data?.templates ?? {}).map((t) => <option key={t} value={`template:${t}`}>{t}</option>)}
            </optgroup>
          </select>
          <button onClick={() => newStrategy()}><Plus size={15} /> New</button>
        </div>
      </div>

      <div className="builder">
        <aside className="builder-list panel tight">
          <h3>Your strategies</h3>
          {(saved.data ?? []).map((s) => (
            <button key={s.name} className={`list-item ${selected === s.name ? "on" : ""}`}
              onClick={() => setParams({ name: s.name })}>
              <span>{s.name}</span><span className="muted small">v{s.latest_version}</span>
            </button>
          ))}
          {!saved.data?.length && <p className="small muted">None yet. Start from a template or the example.</p>}
          <h3 style={{ marginTop: 16 }}>Start from a built-in</h3>
          {(builtIn.data ?? []).filter((s) => s.code).map((s) => (
            <button key={s.name} className="list-item" title={s.summary} onClick={() => copyBuiltIn(s.name)}>
              <span>{s.title ?? s.name}</span><span className="muted small">copy</span>
            </button>
          ))}
          <p className="small muted" style={{ marginTop: 8 }}>Opens the built-in rule as editable code; your copy is
            saved under its own name, and the built-in stays as it is.</p>
        </aside>

        <section className="stack" style={{ gap: 14, minWidth: 0 }}>
          <div className="panel tight">
            <div className="fields">
              <label className="field">Name
                <input value={name} onChange={(e) => setName(e.target.value.toLowerCase())} placeholder="e.g. trend_follow"
                  disabled={!!selected} />
                <span className="hint">{selected ? "saving creates a new version" : "lower case, digits, _ or -"}</span>
              </label>
              <label className="field" style={{ gridColumn: "span 2" }}>Description
                <input value={description} onChange={(e) => setDescription(e.target.value)}
                  placeholder="What it does, in one sentence" /></label>
              <label className="field">Version note
                <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="what changed" /></label>
            </div>
          </div>

          <div className="panel">
            <Tabs value={tab} onChange={setTab} tabs={[
              { id: "code", label: `Code editor${dirty ? " •" : ""}` },
              { id: "library", label: "Function library" },
              { id: "versions", label: `Versions${detail.data ? ` (${detail.data.versions.length})` : ""}` },
            ]} />
            {tab === "code" && (
              <div className="editor">
                <CodeMirror value={code} height="440px" extensions={extensions} onChange={setCode}
                  theme={prefersDark() ? "dark" : "light"} basicSetup={{ tabSize: 4 }} />
              </div>
            )}
            {tab === "library" && <LibraryTab />}
            {tab === "versions" && (detail.data ? (
              <Table rows={detail.data.versions} columns={[
                { key: "version", label: "Version", render: (v) => <span>v{v.version}
                  {v.version === detail.data!.version && <Badge tone="accent">open</Badge>}</span> },
                { key: "saved_at", label: "Saved (UTC)" },
                { key: "lookback", label: "Lookback", right: true, render: (v) => `${v.lookback} days` },
                { key: "note", label: "Note", wrap: true, render: (v) => v.note || "–" },
                { key: "open", label: "", render: (v) => (
                  <button className="ghost" onClick={async () => {
                    const old = await api.codeStrategy(detail.data!.name, v.version);
                    setCode(old.code);
                    setTab("code");
                  }}>Load into editor</button>) },
              ]} />
            ) : <div className="empty">Save the strategy to start its version history.</div>)}

            <div className="row" style={{ marginTop: 12 }}>
              <button disabled={busy || !tickers.length} onClick={() => check.mutate()}>
                <Play size={15} /> {check.isPending ? "Checking…" : "Check on latest prices"}</button>
              <button disabled={busy || !nameOk || !tickers.length || !dirty} onClick={() => save.mutate()}>
                <Save size={15} /> {save.isPending && !backtest.isPending ? "Saving…" : dirty ? "Save version" : "Saved"}</button>
              <button className="primary" disabled={busy || !nameOk || !tickers.length} onClick={() => backtest.mutate()}>
                <FlaskConical size={15} /> {backtest.isPending ? "Backtesting…" : "Run backtest"}</button>
              {selected && !dirty && latest && (
                <button onClick={() => navigate(`/portfolios/new?strategy=user:${name}@${latest}&tickers=${tickers.join(",")}`)}>
                  <Wallet size={15} /> Trade in a portfolio</button>
              )}
              {!nameOk && <span className="small muted">Name the strategy to save or backtest it.</span>}
            </div>
          </div>
          {error && <CodeErrorBox error={error} line={errorLine} code={code} />}
          {output?.kind === "check" && <CheckOutput result={output.result} />}
          {output?.kind === "backtest" && (
            <div className="stack">
              <div className="row small muted">Saved as backtest #{output.result.id} ·
                <Link to={`/strategies/backtest/${output.result.id}`}>open in Backtest</Link></div>
              <Result b={output.result} />
            </div>
          )}
        </section>

        <aside className="stack" style={{ gap: 14 }}>
          <Panel title="Assets" tight>
            <AssetPicker value={tickers} onChange={setTickers} />
          </Panel>
          <Panel title="Backtest settings" tight>
            <div className="stack" style={{ gap: 10 }}>
              <label className="field">Start<input type="date" value={start} onChange={(e) => setStart(e.target.value)} /></label>
              <label className="field">End<input type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></label>
              <label className="field">Starting cash ($)
                <input type="number" min="1000" step="1000" value={cash} onChange={(e) => setCash(Number(e.target.value))} /></label>
              <details>
                <summary className="small" style={{ cursor: "pointer", fontWeight: 600 }}>Risk rules</summary>
                <div className="small muted" style={{ margin: "6px 0" }}>{describeLimits(limits).join(" · ")}</div>
                <RiskLimitsForm value={limits} onChange={setLimits} />
              </details>
              <p className="small muted">Fees 0.1%, slippage 0.02%. Stock lists are today's large caps, so backtests
                of past years are optimistic (survivorship bias).</p>
            </div>
          </Panel>
        </aside>
      </div>
    </div>
  );
}

function CodeErrorBox({ error, line, code }: { error: Error; line: number | null; code: string }) {
  const source = line ? code.split("\n")[line - 1] : null;
  const logs = error instanceof ApiError ? error.logs : "";
  return (
    <div className="notice bad">
      <b>{line ? `Line ${line}: ` : ""}</b>{error.message}
      {source != null && <pre className="code-line">{line} | {source}</pre>}
      {logs && <pre className="logs">{logs}</pre>}
    </div>
  );
}

function CheckOutput({ result }: { result: CheckResult }) {
  const days = Object.keys(result.targets);
  const assets = [...new Set(days.flatMap((d) => Object.keys(result.targets[d])))].sort();
  const rows = assets.map((a) => ({ asset: a, ...Object.fromEntries(days.map((d) => [d, result.targets[d][a] ?? 0])) }));
  const cash = days.map((d) => 1 - Object.values(result.targets[d]).reduce((s, w) => s + w, 0));
  return (
    <Panel title="Check: target weights on the latest days" extra={`lookback ${result.lookback} days · ${result.assets.length} assets`}>
      <Table rows={[...rows, { asset: "Cash", ...Object.fromEntries(days.map((d, i) => [d, cash[i]])) }]}
        empty="The strategy holds only cash on these days." columns={[
          { key: "asset", label: "Asset" },
          ...days.map((d) => ({ key: d, label: d, right: true,
            render: (r: Record<string, number | string>) => pct(r[d] as number) })),
        ]} />
      {result.logs && <><h3 style={{ marginTop: 12 }}>Printed output</h3><pre className="logs">{result.logs}</pre></>}
    </Panel>
  );
}

function LibraryTab() {
  const library = useQuery({ queryKey: ["code-library"], queryFn: api.codeLibrary });
  return (
    <div className="stack" style={{ gap: 6 }}>
      <p className="small muted">Available in every strategy without importing. Indicators take a price table and
        return the latest value for each asset. You may also import math, statistics, numpy and pandas.</p>
      <Table rows={library.data?.functions} error={library.error} columns={[
        { key: "signature", label: "Function", render: (f) => <code>{f.signature}</code> },
        { key: "doc", label: "What it does", wrap: true },
      ]} />
      <p className="small muted">Not available: files, network, other modules, and anything starting with
        an underscore. Each run is limited in time and memory.</p>
    </div>
  );
}
