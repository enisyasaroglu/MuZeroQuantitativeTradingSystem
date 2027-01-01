import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleAlert, CircleCheck, CircleX, Trash2 } from "lucide-react";
import { useState } from "react";

import { api } from "../api";
import { Badge, ErrorBox, Loading, Panel, Stat, Table } from "../components/ui";
import { label, num, pct, tone } from "../format";
import type { CheckStatus, JournalTrade, TradePlanInput, TradeRules } from "../types";

const VERDICT: Record<CheckStatus, { text: string; tone: string }> = {
  ok: { text: "Within your rules", tone: "good" },
  warn: { text: "Allowed, with warnings", tone: "warn" },
  block: { text: "Breaks your rules", tone: "bad" },
};

function cash(value: number | null | undefined, currency: string, digits = 0): string {
  if (value == null || !Number.isFinite(value)) return "–";
  try {
    return value.toLocaleString("en-GB", { style: "currency", currency, minimumFractionDigits: digits,
      maximumFractionDigits: digits });
  } catch {
    return `${value.toFixed(digits)} ${currency}`;
  }
}

function CheckIcon({ status }: { status: CheckStatus }) {
  if (status === "ok") return <CircleCheck size={16} className="good" />;
  if (status === "warn") return <CircleAlert size={16} className="warn" />;
  return <CircleX size={16} className="bad" />;
}

const numberOrNull = (text: string) => (text.trim() === "" || !Number.isFinite(Number(text)) ? null : Number(text));

/** Manual trades: size from risk, checked against your own rules, recorded in a journal. */
export default function TradePlanner() {
  const rules = useQuery({ queryKey: ["trade-rules"], queryFn: api.tradeRules });
  if (rules.isLoading) return <Loading />;
  if (rules.error || !rules.data) return <ErrorBox error={rules.error} />;
  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Trade planner</h1>
          <div className="sub">For trades you place by hand. Size each one from what you can afford to lose,
            check it against your own rules before you trade, and keep the record honest.</div>
        </div>
      </div>
      <Planner rules={rules.data} />
      <JournalPanel />
      <RulesEditor rules={rules.data} />
    </div>
  );
}

function Planner({ rules }: { rules: TradeRules }) {
  const client = useQueryClient();
  const [symbol, setSymbol] = useState("SPY");
  const [direction, setDirection] = useState<"long" | "short">("long");
  const [entry, setEntry] = useState("100");
  const [stop, setStop] = useState("95");
  const [target, setTarget] = useState("110");
  const [leverage, setLeverage] = useState("1");
  const [reason, setReason] = useState("");

  const input: TradePlanInput | null = (() => {
    const e = numberOrNull(entry), s = numberOrNull(stop), l = numberOrNull(leverage) ?? 1;
    if (!symbol.trim() || e == null || s == null || e <= 0 || s <= 0) return null;
    return { symbol, direction, entry: e, stop: s, target: numberOrNull(target), leverage: l };
  })();
  const plan = useQuery({
    queryKey: ["trade-plan", input, rules], queryFn: () => api.planTrade(input!), enabled: input != null,
    retry: false,
  });
  const record = useMutation({
    mutationFn: () => api.recordTrade({ ...input!, reason }),
    onSuccess: () => { setReason(""); client.invalidateQueries({ queryKey: ["journal"] });
      client.invalidateQueries({ queryKey: ["trade-plan"] }); },
  });
  const p = plan.data;
  const c = rules.currency;

  return (
    <div className="grid cols-2" style={{ alignItems: "start" }}>
      <Panel title="Plan a trade" extra={`risk ${pct(rules.risk_per_trade)} of ${cash(rules.account_size, c)}`}>
        <form onSubmit={(e) => e.preventDefault()}>
          <div className="fields">
            <label className="field">Symbol
              <input id="tp-symbol" value={symbol} onChange={(e) => setSymbol(e.target.value)} /></label>
            <label className="field">Direction
              <span className="segmented">
                {(["long", "short"] as const).map((d) => (
                  <button key={d} type="button" className={direction === d ? "on" : ""}
                    onClick={() => setDirection(d)}>{d === "long" ? "Long (buy)" : "Short (sell)"}</button>
                ))}
              </span></label>
            <label className="field">Entry price
              <input id="tp-entry" inputMode="decimal" value={entry} onChange={(e) => setEntry(e.target.value)} /></label>
            <label className="field">Stop loss
              <input id="tp-stop" inputMode="decimal" value={stop} onChange={(e) => setStop(e.target.value)} />
              <span className="hint">Where you admit you were wrong. Decide it now.</span></label>
            <label className="field">Target (take profit)
              <input id="tp-target" inputMode="decimal" value={target} onChange={(e) => setTarget(e.target.value)} /></label>
            <label className="field">Leverage
              <input id="tp-leverage" inputMode="decimal" value={leverage} onChange={(e) => setLeverage(e.target.value)} />
              <span className="hint">Changes the margin only, never the size.</span></label>
          </div>
        </form>
        <p className="small muted" style={{ marginTop: 14 }}>
          Position size = (account × risk per trade) ÷ distance to the stop. If the stop is hit you lose the planned
          amount, whatever the leverage.</p>
      </Panel>

      <Panel title="Position size" extra={p && <Badge tone={VERDICT[p.verdict].tone}>{VERDICT[p.verdict].text}</Badge>}>
        {!input && <div className="empty">Enter a symbol, an entry and a stop.</div>}
        {plan.error && <ErrorBox error={plan.error} />}
        {input && p && !plan.error && (
          <div className="stack" style={{ gap: 14 }}>
            <div className="stats">
              <Stat k="Units to buy" v={num(p.units, p.units < 10 ? 3 : 1)} />
              <Stat k="Position value" v={cash(p.position_value, c)} />
              <Stat k="Lost if stopped out" v={cash(p.risk_amount, c)} cls="bad" />
              <Stat k="Margin needed" v={cash(p.margin, c)} small />
              <Stat k="Stop distance" v={pct(p.stop_distance, 2)} small />
              <Stat k="Reward : risk" v={p.reward_risk == null ? "–" : `${num(p.reward_risk, 1)} : 1`} small />
            </div>
            <ul className="checks">
              {p.checks.map((ch) => (
                <li key={ch.rule}><CheckIcon status={ch.status} />
                  <span><b>{label(ch.rule)}</b> <span className="muted">{ch.detail}</span></span></li>
              ))}
            </ul>
            <div className="row">
              <input value={reason} onChange={(e) => setReason(e.target.value)} style={{ flex: 1, minWidth: 200 }}
                placeholder="Why this trade? (setup, signal, plan)" />
              <button className={p.verdict === "block" ? "danger" : "primary"}
                disabled={reason.trim().length < 3 || record.isPending} onClick={() => record.mutate()}>
                {p.verdict === "block" ? "Record anyway (as a rule break)" : "Record in journal"}</button>
            </div>
            {record.error && <ErrorBox error={record.error} />}
            {record.isSuccess && <div className="notice good">Recorded. Close it in the journal when you exit.</div>}
          </div>
        )}
      </Panel>
    </div>
  );
}

function JournalPanel() {
  const journal = useQuery({ queryKey: ["journal"], queryFn: api.journal });
  const [closing, setClosing] = useState<number | null>(null);
  if (journal.isLoading) return <Loading />;
  if (journal.error || !journal.data) return <ErrorBox error={journal.error} />;
  const { trades, stats, rules } = journal.data;
  const c = rules.currency;
  const r = (t: JournalTrade) => (t.pnl == null || t.risk_amount <= 0 ? null : t.pnl / t.risk_amount);

  return (
    <Panel title="Journal" extra={`${stats.trades} trades, ${stats.open} open`}>
      <div className="stats" style={{ marginBottom: 14 }}>
        <Stat k="Win rate" v={pct(stats.win_rate, 0)} />
        <Stat k="Average win" v={cash(stats.avg_win, c)} cls="good" />
        <Stat k="Average loss" v={cash(stats.avg_loss, c)} cls="bad" />
        <Stat k="Win ÷ loss size" v={stats.payoff == null ? "–" : num(stats.payoff, 2)}
          cls={stats.payoff == null ? "" : stats.payoff >= 1 ? "good" : "bad"} />
        <Stat k="Average result (R)" v={stats.avg_r == null ? "–" : `${num(stats.avg_r, 2)} R`} cls={tone(stats.avg_r)} />
        <Stat k="Total closed" v={cash(stats.total_pnl, c)} cls={tone(stats.total_pnl)} />
        <Stat k="Rule breaks" v={String(stats.rule_breaks)} cls={stats.rule_breaks ? "bad" : "good"} />
      </div>
      <Table rows={trades} empty="No trades yet. Plan one above and record it." columns={[
        { key: "opened_on", label: "Opened" },
        { key: "symbol", label: "Symbol", render: (t) => <b>{t.symbol}</b> },
        { key: "direction", label: "Side", render: (t) => (t.direction === "long" ? "Long" : "Short") },
        { key: "entry", label: "Entry", right: true, render: (t) => num(t.entry) },
        { key: "stop", label: "Stop", right: true, render: (t) => num(t.stop) },
        { key: "units", label: "Units", right: true, render: (t) => num(t.units, t.units < 10 ? 3 : 1) },
        { key: "risk_amount", label: "Risked", right: true, render: (t) => cash(t.risk_amount, c) },
        { key: "verdict", label: "Rules", render: (t) => (
          <span title={t.checks.filter((x) => x.status !== "ok").map((x) => x.detail).join("\n")}>
            <Badge tone={VERDICT[t.verdict].tone}>{t.verdict === "block" ? "Broken" : t.verdict === "warn" ? "Warnings" : "Kept"}</Badge>
          </span>) },
        { key: "pnl", label: "Result", right: true, render: (t) => (t.pnl == null ? <span className="muted">open</span>
          : <span className={tone(t.pnl)}>{cash(t.pnl, c)} <span className="small">({num(r(t), 1)} R)</span></span>) },
        { key: "reason", label: "Why", wrap: true, render: (t) => <span className="small">{t.reason}</span> },
        { key: "actions", label: "", right: true, render: (t) => <TradeActions trade={t} open={closing === t.id}
          onToggle={() => setClosing(closing === t.id ? null : t.id)} /> },
      ]} />
      <p className="small muted">R is the result divided by the amount risked: +2 R made twice the risk, −1 R
        lost exactly the plan. A stop that holds keeps losses near −1 R.</p>
    </Panel>
  );
}

function TradeActions({ trade, open, onToggle }: { trade: JournalTrade; open: boolean; onToggle: () => void }) {
  const client = useQueryClient();
  const [exit, setExit] = useState("");
  const [fees, setFees] = useState("0");
  const [notes, setNotes] = useState("");
  const done = () => { client.invalidateQueries({ queryKey: ["journal"] });
    client.invalidateQueries({ queryKey: ["trade-plan"] }); };
  const close = useMutation({
    mutationFn: () => api.closeTrade(trade.id, Number(exit), numberOrNull(fees) ?? 0, notes),
    onSuccess: () => { onToggle(); done(); },
  });
  const remove = useMutation({ mutationFn: () => api.deleteTrade(trade.id), onSuccess: done });
  const exitPrice = numberOrNull(exit);
  if (open) {
    return (
      <form className="row" style={{ justifyContent: "flex-end" }}
        onSubmit={(e) => { e.preventDefault(); close.mutate(); }}>
        <input autoFocus inputMode="decimal" placeholder="Exit price" value={exit} style={{ width: 96 }}
          onChange={(e) => setExit(e.target.value)} />
        <input inputMode="decimal" placeholder="Fees" value={fees} style={{ width: 64 }}
          onChange={(e) => setFees(e.target.value)} />
        <input placeholder="What happened?" value={notes} style={{ width: 160 }} onChange={(e) => setNotes(e.target.value)} />
        <button type="submit" className="primary" disabled={exitPrice == null || exitPrice <= 0 || close.isPending}>Close</button>
        <button type="button" className="ghost" onClick={onToggle}>Cancel</button>
        {close.error && <ErrorBox error={close.error} />}
      </form>
    );
  }
  return (
    <span className="row" style={{ justifyContent: "flex-end", flexWrap: "nowrap" }}>
      {trade.pnl == null && <button onClick={onToggle}>Close trade</button>}
      <button className="icon ghost" title="Delete this record" aria-label="Delete this record"
        onClick={() => { if (window.confirm(`Delete the ${trade.symbol} trade from ${trade.opened_on}?`)) remove.mutate(); }}>
        <Trash2 size={15} /></button>
    </span>
  );
}

const RULE_FIELDS: { key: keyof TradeRules; label: string; percent?: boolean; hint: string }[] = [
  { key: "account_size", label: "Account size", hint: "What the trading account holds now" },
  { key: "risk_per_trade", label: "Risk per trade (%)", percent: true, hint: "Lost if the stop is hit; 0.5–1% is common" },
  { key: "max_position", label: "Largest position (%)", percent: true, hint: "Of the account, in one trade" },
  { key: "max_leverage", label: "Maximum leverage (x)", hint: "1 means none" },
  { key: "max_trades_per_week", label: "Trades per week", hint: "Monday to Sunday" },
  { key: "daily_loss_limit", label: "Daily loss limit (%)", percent: true, hint: "Stop for the day after this" },
  { key: "big_win", label: "Big win (%)", percent: true, hint: "A win this size starts a cooling-off" },
  { key: "cooldown_days", label: "Cooling-off days", hint: "Risk is halved; 0 turns it off" },
  { key: "min_reward_risk", label: "Minimum reward : risk", hint: "Target distance ÷ stop distance" },
];

function RulesEditor({ rules }: { rules: TradeRules }) {
  const client = useQueryClient();
  const toText = (r: TradeRules) => Object.fromEntries(RULE_FIELDS.map((f) =>
    [f.key, String(f.percent ? +(Number(r[f.key]) * 100).toFixed(4) : r[f.key])])) as Record<string, string>;
  const [draft, setDraft] = useState<Record<string, string>>(() => toText(rules));
  const [currency, setCurrency] = useState(rules.currency);
  const save = useMutation({
    mutationFn: () => api.saveTradeRules({ ...rules, currency: currency.trim().toUpperCase(),
      ...Object.fromEntries(RULE_FIELDS.map((f) => [f.key, Number(draft[f.key]) / (f.percent ? 100 : 1)])) }),
    onSuccess: (saved) => { client.setQueryData(["trade-rules"], saved); client.invalidateQueries({ queryKey: ["journal"] });
      setDraft(toText(saved)); },
  });
  const changed = currency !== rules.currency || RULE_FIELDS.some((f) => draft[f.key] !== toText(rules)[f.key]);
  const valid = RULE_FIELDS.every((f) => numberOrNull(draft[f.key]) != null);
  return (
    <Panel title="Your rules" extra="written while calm, applied to every plan">
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <div className="fields">
          {RULE_FIELDS.map((f) => (
            <label key={f.key} className="field">{f.label}
              <input id={`rule-${f.key}`} inputMode="decimal" value={draft[f.key]}
                onChange={(e) => setDraft({ ...draft, [f.key]: e.target.value })} />
              <span className="hint">{f.hint}</span></label>
          ))}
          <label className="field">Currency
            <input id="rule-currency" value={currency} maxLength={8} onChange={(e) => setCurrency(e.target.value)} /></label>
        </div>
        <div className="row" style={{ marginTop: 14 }}>
          <button type="submit" className="primary" disabled={!changed || !valid || save.isPending}>
            {save.isPending ? "Saving…" : "Save rules"}</button>
          <button type="button" className="ghost" disabled={!changed}
            onClick={() => { setDraft(toText(rules)); setCurrency(rules.currency); }}>Discard</button>
          {save.isSuccess && !changed && <span className="small good">Saved.</span>}
        </div>
        {save.error && <ErrorBox error={save.error} />}
      </form>
    </Panel>
  );
}
