import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ChartState, Table } from "./ui";

const columns = [{ key: "symbol", label: "Symbol" }];
const failed = new Error("database is locked");

describe("data that could not be loaded", () => {
  it("is shown as an error in a table, not as loading", () => {
    expect(renderToStaticMarkup(<Table rows={undefined} columns={columns} />)).toContain("Loading");
    const shown = renderToStaticMarkup(<Table rows={undefined} columns={columns} error={failed} />);
    expect(shown).toContain("database is locked");
    expect(shown).not.toContain("Loading");
  });

  it("does not hide rows that were loaded earlier", () => {
    expect(renderToStaticMarkup(<Table rows={[{ symbol: "SPY" }]} columns={columns} error={failed} />)).toContain("SPY");
  });

  it("is shown as an error in place of a chart", () => {
    const chart = (query: { data?: unknown; error: unknown }) =>
      renderToStaticMarkup(<ChartState query={query}>the chart</ChartState>);
    expect(chart({ error: failed })).toContain("database is locked");
    expect(chart({ error: null })).toContain("Loading");
    expect(chart({ data: [], error: null })).toBe("the chart");
  });
});
