import { describe, expect, it } from "vitest";

import { label, money, pct, signedPct, tone } from "./format";

describe("format", () => {
  it("formats money and percentages", () => {
    expect(money(123456.7)).toBe("$123,457");
    expect(money(12.345, 2)).toBe("$12.35");
    expect(pct(0.1234)).toBe("12.3%");
    expect(signedPct(0.05)).toBe("+5.0%");
    expect(signedPct(-0.05)).toBe("-5.0%");
  });

  it("shows a dash for missing values instead of NaN", () => {
    expect(money(undefined)).toBe("–");
    expect(pct(null)).toBe("–");
    expect(pct(Number.NaN)).toBe("–");
  });

  it("colours gains and losses", () => {
    expect(tone(0.1)).toBe("good");
    expect(tone(-0.1)).toBe("bad");
    expect(tone(0)).toBe("");
  });

  it("turns API keys into labels", () => {
    expect(label("max_drawdown")).toBe("Max drawdown");
  });
});
