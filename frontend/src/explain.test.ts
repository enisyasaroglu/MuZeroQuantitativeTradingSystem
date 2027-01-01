import { describe, expect, it } from "vitest";

import { describeModel, describeRecord, explainDay, stopProblem, tradingProblem } from "./explain";
import type { Order, PortfolioSummary, Target } from "./types";

const portfolio = (frequency: string) => ({ last_date: "2026-12-24", kill_switch: false,
  config: { risk: { rebalance_frequency: frequency } } }) as unknown as PortfolioSummary;
const target = (symbol: string, strategy_weight: number, approved_weight: number | null = strategy_weight) =>
  ({ symbol, strategy_weight, approved_weight }) as Target;
const order = (symbol: string, side: string, date = "2026-12-24") => ({ symbol, side, date, status: "filled" }) as Order;
const day = (date: string, live: number, filled = 0, missing = 0, skipped = 0) => ({ date, live, filled, missing, skipped });

describe("explaining a day", () => {
  it("names the trades, the aim and what risk cut", () => {
    expect(explainDay(portfolio("daily"), [target("IEF", 0.48, 0.4), target("SPY", 0.1), target("GLD", 0)],
      [order("IEF", "buy"), order("SPY", "sell"), order("EFA", "sell"), order("TLT", "buy", "2026-12-23")]))
      .toBe("Decided to buy IEF and sell SPY and EFA. It aims for 40% IEF, 10% SPY and 50% cash. The risk limits cut IEF from 48% to 40%.");
  });
  it("says why nothing was traded", () => {
    expect(explainDay(portfolio("monthly"), [target("SPY", 1)], [])).toContain("once a month");
    expect(explainDay(portfolio("daily"), [], [])).toBe("No trades: its holdings were already on target. It aims to hold only cash.");
  });
});

describe("the trading record", () => {
  it("reports the most serious problem, or none", () => {
    const days = [day("2026-12-23", 5), day("2026-12-24", 3, 0, 2)];
    expect(tradingProblem({ days, automatic: true, error: "DataError: late" })).toContain("DataError: late");
    expect(tradingProblem({ days, automatic: false, error: null })).toContain("is off");
    expect(tradingProblem({ days, automatic: true, error: null })).toContain("2026-12-24");
    expect(tradingProblem({ days: [days[0], day("2026-12-24", 3, 0, 0, 2)], automatic: true, error: null })).toBeNull();
  });
  it("counts only sessions traded on the day, and skips days before live trading", () => {
    expect(describeRecord([day("2026-12-21", 0), day("2026-12-22", 5), day("2026-12-23", 4, 1), day("2026-12-24", 4, 0, 0, 1)]))
      .toBe("1 of the last 3 sessions were traded on the day by every portfolio.");
  });
});

describe("the emergency stop", () => {
  it("names every portfolio that is not fully stopped", () => {
    expect(stopProblem({ stopped: ["a"], failed: [{ portfolio_id: "b", error: "database is locked" },
      { portfolio_id: "c", error: "timeout" }] }))
      .toBe("Stopped 1. Not fully stopped: b (database is locked) and c (timeout). Try again.");
    expect(stopProblem({ stopped: ["a", "b"], failed: [] })).toBeNull();
  });
});

describe("a trained model", () => {
  it("says a missing value is unknown", () => {
    expect(describeModel({ model: "muzero_v2", assets: ["EEM", "SPY"], trained_until: null }))
      .toBe("model muzero_v2 · assets EEM/SPY · trained until unknown");
  });
});
