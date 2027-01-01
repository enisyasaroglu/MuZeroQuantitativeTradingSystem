import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip,
  XAxis, YAxis,
} from "recharts";

export const SERIES_COLORS = ["var(--c1)", "var(--c2)", "var(--c3)", "var(--c4)", "var(--c5)", "var(--c6)", "var(--c7)"];
const AXIS = { stroke: "var(--muted)", fontSize: 11, tickLine: false, axisLine: false } as const;

type Point = Record<string, number | string | null>;

export interface Series {
  key: string;
  label: string;
  color?: string;
  dashed?: boolean;
  dash?: string;   // explicit SVG dash pattern, e.g. "2 3"
  width?: number;
}

function TooltipBox({ active, payload, label, format }: {
  active?: boolean; payload?: { name: string; value: number; color: string }[]; label?: string;
  format: (v: number) => string;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="tip">
      <div style={{ fontWeight: 650, marginBottom: 4 }}>{label}</div>
      {payload.map((p) => (
        <div key={p.name}>
          <span className="swatch" style={{ background: p.color }} />
          {p.name}: <b>{format(p.value)}</b>
        </div>
      ))}
    </div>
  );
}

export function MultiLine({ data, series, xKey = "date", format = (v) => v.toFixed(2), height = 300,
  marker, yDomain, xFormat }: {
  data: Point[]; series: Series[]; xKey?: string; format?: (v: number) => string; height?: number;
  marker?: { x: string; label: string }; yDomain?: [number | string, number | string];
  xFormat?: (v: string) => string;
}) {
  if (!data.length) return <div className="empty">No data yet.</div>;
  return (
    <div style={{ width: "100%", height }}>
      <ResponsiveContainer>
        <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="var(--line)" vertical={false} />
          <XAxis dataKey={xKey} {...AXIS} minTickGap={48} tickFormatter={xFormat} />
          <YAxis {...AXIS} width={56} tickFormatter={format} domain={yDomain ?? ["auto", "auto"]} />
          <Tooltip content={<TooltipBox format={format} />} labelFormatter={xFormat} />
          {marker && <ReferenceLine x={marker.x} stroke="var(--muted)" strokeDasharray="4 4"
            label={{ value: marker.label, position: "insideTopLeft", fill: "var(--muted)", fontSize: 11 }} />}
          {series.map((s, i) => (
            <Line key={s.key} type="monotone" dataKey={s.key} name={s.label} dot={false} isAnimationActive={false}
              stroke={s.color ?? SERIES_COLORS[i % SERIES_COLORS.length]} strokeWidth={s.width ?? 1.8}
              strokeDasharray={s.dash ?? (s.dashed ? "5 4" : undefined)} connectNulls />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function DrawdownArea({ data, height = 180 }: { data: { date: string; drawdown: number }[]; height?: number }) {
  if (!data.length) return <div className="empty">No data yet.</div>;
  const format = (v: number) => `${(v * 100).toFixed(1)}%`;
  return (
    <div style={{ width: "100%", height }}>
      <ResponsiveContainer>
        <AreaChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="var(--line)" vertical={false} />
          <XAxis dataKey="date" {...AXIS} minTickGap={48} />
          <YAxis {...AXIS} width={56} tickFormatter={format} />
          <Tooltip content={<TooltipBox format={format} />} />
          <Area type="monotone" dataKey="drawdown" name="Drawdown" stroke="var(--bad)" fill="var(--bad)"
            fillOpacity={0.15} isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

export function Bars({ data, bars, height = 220, format = (v) => `${(v * 100).toFixed(1)}%` }: {
  data: Point[]; bars: Series[]; height?: number; format?: (v: number) => string;
}) {
  if (!data.length) return <div className="empty">No data yet.</div>;
  return (
    <div style={{ width: "100%", height }}>
      <ResponsiveContainer>
        <BarChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="var(--line)" vertical={false} />
          <XAxis dataKey="name" {...AXIS} />
          <YAxis {...AXIS} width={56} tickFormatter={format} />
          <Tooltip content={<TooltipBox format={format} />} cursor={{ fill: "var(--panel-2)" }} />
          {bars.map((b, i) => (
            <Bar key={b.key} dataKey={b.key} name={b.label} fill={b.color ?? SERIES_COLORS[i]} radius={[4, 4, 0, 0]}
              isAnimationActive={false} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function Legend({ series }: { series: Series[] }) {
  return (
    <div className="legend">
      {series.map((s, i) => (
        <span key={s.key} className="row" style={{ gap: 6 }}>
          <svg width="22" height="8" aria-hidden="true">
            <line x1="1" y1="4" x2="21" y2="4" stroke={s.color ?? SERIES_COLORS[i % SERIES_COLORS.length]}
              strokeWidth="2.5" strokeDasharray={s.dash ?? (s.dashed ? "5 4" : undefined)} />
          </svg>
          {s.label}
        </span>
      ))}
    </div>
  );
}

export function Heatmap({ symbols, matrix }: { symbols: string[]; matrix: number[][] }) {
  const shade = (v: number) => {
    const strength = Math.round(Math.min(1, Math.abs(v)) * 55);
    const color = v >= 0 ? "var(--c1)" : "var(--c5)";
    return `color-mix(in srgb, ${color} ${strength}%, transparent)`;
  };
  return (
    <div className="table-wrap">
      <table className="heat">
        <thead><tr><th />{symbols.map((s) => <th key={s} style={{ textAlign: "center" }}>{s}</th>)}</tr></thead>
        <tbody>
          {matrix.map((row, i) => (
            <tr key={symbols[i]}>
              <th>{symbols[i]}</th>
              {row.map((v, j) => <td key={j} style={{ background: shade(v) }}>{v.toFixed(2)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Join several {date, value} series into rows keyed by date, for MultiLine. */
export function joinByDate(series: Record<string, { date: string; value: number }[]>): Point[] {
  const rows = new Map<string, Point>();
  for (const [name, points] of Object.entries(series)) {
    for (const p of points) {
      const row = rows.get(p.date) ?? { date: p.date };
      row[name] = p.value;
      rows.set(p.date, row);
    }
  }
  return [...rows.values()].sort((a, b) => String(a.date).localeCompare(String(b.date)));
}
