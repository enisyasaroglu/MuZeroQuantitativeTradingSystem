import type { MouseEvent, ReactNode } from "react";
import { Link } from "react-router-dom";

import { ApiError } from "../api";

import type { Grade, PortfolioSummary } from "../types";

export function Panel({ title, extra, children, tight }: {
  title?: ReactNode; extra?: ReactNode; children: ReactNode; tight?: boolean;
}) {
  return (
    <section className={`panel${tight ? " tight" : ""}`}>
      {(title || extra) && (
        <div className="panel-head">
          {title && <h2>{title}</h2>}
          {extra && <div className="row small muted">{extra}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function Stat({ k, v, cls = "", small }: { k: string; v: ReactNode; cls?: string; small?: boolean }) {
  return (
    <div className="stat">
      <div className="k">{k}</div>
      <div className={`v ${small ? "sm" : ""} ${cls}`}>{v}</div>
    </div>
  );
}

export function Badge({ children, tone = "" }: { children: ReactNode; tone?: string }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}

/** A backtest's grade against SPY: green good, yellow fine, orange danger, red fail. */
export function GradeBadge({ grade }: { grade?: Grade | null }) {
  if (!grade) return <span className="badge" title="Under a year, or run before grading existed">Not graded</span>;
  return <span className={`badge grade-${grade.level}`} title={grade.reason}>{grade.label}</span>;
}

export function StatusBadge({ p }: { p: PortfolioSummary }) {
  if (p.kill_switch) return <Badge tone="bad">Kill switch</Badge>;
  if (!p.active) return <Badge tone="warn">Paused</Badge>;
  return <Badge tone="good">Active</Badge>;
}

export interface Column<T> {
  key: string;
  label: string;
  render?: (row: T) => ReactNode;
  right?: boolean;
  wrap?: boolean;
}

/** One line of text cut with "…"; on hover it slides along to show the rest. */
export function Slide({ text, className = "" }: { text: string; className?: string }) {
  const measure = (e: MouseEvent<HTMLSpanElement>) => {
    const box = e.currentTarget;
    const inner = box.firstElementChild as HTMLElement;
    const shift = Math.max(0, inner.scrollWidth - box.clientWidth);
    box.style.setProperty("--shift", `-${shift}px`);
    box.style.setProperty("--slide-time", `${Math.max(0.4, shift / 60)}s`);
  };
  return (
    <span className={`slide ${className}`} title={text} onMouseEnter={measure}><span>{text}</span></span>
  );
}

/** A portfolio's name in bold with what it trades underneath. */
export function PortfolioName({ p }: { p: PortfolioSummary }) {
  return (
    <span className="strategy-name">
      <b>{p.name}</b>
      <Slide className="small muted" text={p.scope} />
    </span>
  );
}

/** `error`: why the rows could not be loaded. Rows loaded earlier stay on screen. */
export function Table<T>({ rows, columns, empty = "Nothing yet.", onRowClick, error }: {
  rows: T[] | undefined; columns: Column<T>[]; empty?: string; onRowClick?: (row: T) => void; error?: unknown;
}) {
  if (!rows) return error ? <ErrorBox error={error} /> : <Loading />;
  if (!rows.length) return <div className="empty">{empty}</div>;
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>{columns.map((c) => <th key={c.key + c.label} className={c.right ? "r" : ""}>{c.label}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className={onRowClick ? "clickable" : undefined} onClick={onRowClick && (() => onRowClick(row))}>
              {columns.map((c) => (
                <td key={c.key + c.label} className={`${c.right ? "r" : ""} ${c.wrap ? "wrap" : ""}`}>
                  {c.render ? c.render(row) : String((row as Record<string, unknown>)[c.key] ?? "–")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** A chart once its data has arrived; until then, whether it is loading or has failed. */
export function ChartState({ query, children }: { query: { data?: unknown; error: unknown }; children: ReactNode }) {
  if (query.data) return <>{children}</>;
  return query.error ? <ErrorBox error={query.error} /> : <Loading />;
}

export function Loading() {
  return <div className="empty">Loading…</div>;
}

export function ErrorBox({ error }: { error: unknown }) {
  const message = error instanceof Error ? error.message : String(error);
  // Not signed in (or the session ended): say where to sign in.
  const signIn = error instanceof ApiError && error.status === 401;
  return (
    <div className="notice bad">{message}
      {signIn && <> · <Link to="/settings/access">Sign in on Settings › Access</Link></>}</div>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: {
  tabs: { id: T; label: string }[]; value: T; onChange: (id: T) => void;
}) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} className={value === t.id ? "on" : ""}
          onClick={() => onChange(t.id)}>{t.label}</button>
      ))}
    </div>
  );
}

export function WeightBar({ value, max = 1, alt }: { value: number; max?: number; alt?: boolean }) {
  const width = Math.max(0, Math.min(1, value / max)) * 120;
  return <span className={`bar ${alt ? "alt" : ""}`} style={{ width }} />;
}
