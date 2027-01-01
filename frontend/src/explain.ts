import type { Order, PortfolioSummary, StopResult, Target, TradingRecord } from "./types";
import { pct, signedPct } from "./format";

const list = (items: string[]) =>
  items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;

/** One portfolio's latest day in plain words: what it did, what it holds, and what the risk limits changed. */
export function explainDay(p: Pick<PortfolioSummary, "last_date" | "kill_switch" | "config">,
  targets: Target[], orders: Order[]): string {
  if (p.kill_switch) return "The kill switch is on, so it holds cash.";
  const today = orders.filter((o) => o.date === p.last_date && o.status !== "cancelled");
  const side = (s: Order["side"]) => list(today.filter((o) => o.side === s).map((o) => o.symbol));
  const [bought, sold] = [side("buy"), side("sell")];
  const monthly = p.config.risk.rebalance_frequency === "monthly";
  const did = today.length
    ? `Decided to ${[bought && `buy ${bought}`, sold && `sell ${sold}`].filter(Boolean).join(" and ")}.`
    : monthly ? "No trades: it only changes its holdings once a month." : "No trades: its holdings were already on target.";
  const wanted = targets.filter((t) => (t.approved_weight ?? t.strategy_weight) > 0.001)
    .sort((a, b) => (b.approved_weight ?? b.strategy_weight) - (a.approved_weight ?? a.strategy_weight));
  const cash = 1 - wanted.reduce((sum, t) => sum + (t.approved_weight ?? t.strategy_weight), 0);
  const parts = wanted.map((t) => `${pct(t.approved_weight ?? t.strategy_weight, 0)} ${t.symbol}`);
  if (cash > 0.01) parts.push(`${pct(cash, 0)} cash`);
  const aims = wanted.length > 6 ? `It aims for ${wanted.length} holdings.`
    : wanted.length ? `It aims for ${list(parts)}.`
      : "It aims to hold only cash.";
  const cut = targets.filter((t) => t.approved_weight != null && t.strategy_weight - t.approved_weight > 0.005)
    .map((t) => `${t.symbol} from ${pct(t.strategy_weight, 0)} to ${pct(t.approved_weight!, 0)}`);
  return [did, aims, cut.length ? `The risk limits cut ${list(cut)}.` : ""].filter(Boolean).join(" ");
}

/** What needs attention about daily trading, or null when nothing does. */
export function tradingProblem(record: TradingRecord): string | null {
  if (record.error) return `The last daily run failed and will be tried again: ${record.error}`;
  if (!record.automatic) return "Automatic trading is off, so new sessions are not traded. Turn it on in Settings › Trading.";
  const missing = record.days.filter((d) => d.missing > 0).map((d) => d.date);
  if (missing.length) return `Not recorded yet: ${list(missing)}. The next run fills them in.`;
  return null;
}

/** The last weeks in one sentence. */
export function describeRecord(days: TradingRecord["days"]): string {
  const counted = days.filter((d) => d.live + d.filled + d.missing + d.skipped > 0);
  const onTime = counted.filter((d) => !d.filled && !d.missing && !d.skipped).length;
  return `${onTime} of the last ${counted.length} sessions were traded on the day by every portfolio.`;
}

export const dayReturn = (equity: { equity: number }[]) => {
  const n = equity.length;
  return n > 1 ? signedPct(equity[n - 1].equity / equity[n - 2].equity - 1, 2) : "–";
};

/** Which portfolios an emergency stop did not fully stop (still running, or with buys left at Alpaca),
 * or null when it stopped them all. */
export function stopProblem({ stopped, failed }: StopResult): string | null {
  if (!failed.length) return null;
  return `Stopped ${stopped.length}. Not fully stopped: ${list(failed.map((f) => `${f.portfolio_id} (${f.error})`))}. Try again.`;
}

/** A trained model's facts in one line; a missing one is unknown. */
export const describeModel = (model: Record<string, unknown>) => Object.entries(model)
  .map(([k, v]) => `${k.replace(/_/g, " ")} ${Array.isArray(v) ? v.join("/") : v ?? "unknown"}`).join(" · ");
