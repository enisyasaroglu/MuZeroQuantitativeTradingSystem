import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { ErrorBoundary } from "./ErrorBoundary";

const boundary = (path: string) => new ErrorBoundary({ path, children: "the page" });

describe("a page that crashes", () => {
  it("shows a message and a way out instead of nothing", () => {
    const b = boundary("/summary");
    expect(renderToStaticMarkup(<>{b.render()}</>)).toBe("the page");
    b.state = ErrorBoundary.getDerivedStateFromError(new Error("days is undefined"));
    const shown = renderToStaticMarkup(<>{b.render()}</>);
    expect(shown).toContain("This page could not be shown");
    expect(shown).toContain("days is undefined");
    expect(shown).toContain("Reload");
    expect(shown).not.toContain("the page");
  });

  it("recovers when another page is opened, but not before", () => {
    const b = boundary("/risk");
    b.state = { error: new Error("x") };
    const set = vi.spyOn(b, "setState").mockImplementation(() => undefined);
    b.componentDidUpdate({ path: "/risk", children: null });
    expect(set).not.toHaveBeenCalled();
    b.componentDidUpdate({ path: "/summary", children: null });
    expect(set).toHaveBeenCalledWith({ error: null });
  });
});
