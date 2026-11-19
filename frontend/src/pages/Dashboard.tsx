import { useQuery } from "@tanstack/react-query";
import { ExternalLink, Plus, Settings2, X } from "lucide-react";
import { type FormEvent, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api";
import { type Overlays, PriceChart, Sparkline } from "../components/PriceChart";
import { Badge, ErrorBox, Loading, Panel, Table } from "../components/ui";
import { useMarketStream } from "../hooks/useMarketStream";
import { money, num, pct, signedPct, tone } from "../format";
import type { MacroSeries, MarketSnapshot, Quote } from "../types";

const WIDGETS = [
  { id: "overview", label: "Market overview" },
  { id: "chart", label: "Chart and watchlist" },
  { id: "sectors", label: "Sector heatmap" },
  { id: "internals", label: "Breadth and volatility" },
  { id: "movers", label: "Top movers" },
  { id: "news", label: "News and headline tone" },
  { id: "macro", label: "Economic data" },
  { id: "portfolios", label: "Your portfolios" },
] as const;
type WidgetId = (typeof WIDGETS)[number]["id"];

const DEFAULT_WATCHLIST = ["SPY", "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "TLT", "GLD"];
const RANGES = [["1d", "1D"], ["5d", "5D"], ["1mo", "1M"], ["6mo", "6M"], ["1y", "1Y"], ["5y", "5Y"]] as const;

function stored<T>(key: string, fallback: T): [T, (v: T) => void] {
  const [value, setValue] = useState<T>(() => {
    try {
      const raw = localStorage.getItem(key);
      return raw ? (JSON.parse(raw) as T) : fallback;
    } catch {
      return fallback;
    }
  });
  const save = (v: T) => {
    setValue(v);
    try { localStorage.setItem(key, JSON.stringify(v)); } catch { /* per-page only */ }
  };
  return [value, save];
}

const fmtPrice = (q?: Quote) => {
  if (!q) return "–";
  const digits = q.price < 10 ? 4 : 2;
  return q.price.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
};

export default function Dashboard() {
  const { snapshot, error, live } = useMarketStream();
  const [hidden, setHidden] = stored<WidgetId[]>("qmind-hidden-widgets", []);
  const [customizing, setCustomizing] = useState(false);
  const [symbol, setSymbol] = useState("SPY");
  const show = (id: WidgetId) => !hidden.includes(id);
  const updated = snapshot ? new Date(snapshot.updated_at).toLocaleTimeString() : null;

  return (
    <div className="stack">
      <div className="page-head">
        <div>
          <h1>Dashboard</h1>
          <div className="sub row" style={{ gap: 8 }}>
            {snapshot && <Badge tone={snapshot.market.open ? "good" : ""}>{snapshot.market.label} · {snapshot.market.local_time}</Badge>}
            <span className={`live-dot ${live ? "on" : ""}`} />{live ? "Live" : "Connecting…"}
            {updated && <span>· updated {updated} · {snapshot!.source}</span>}
          </div>
        </div>
        <button onClick={() => setCustomizing(!customizing)}><Settings2 size={15} /> Customize</button>
      </div>
      {customizing && (
        <div className="panel tight checks">
          {WIDGETS.map((w) => (
            <label key={w.id}><input type="checkbox" checked={show(w.id)}
              onChange={(e) => setHidden(e.target.checked ? hidden.filter((h) => h !== w.id) : [...hidden, w.id])} />{w.label}</label>
          ))}
        </div>
      )}
      {error && !snapshot && <ErrorBox error={error} />}
      {snapshot?.error && <div className="notice bad">Latest refresh failed ({snapshot.error}); showing the last good data.</div>}

      {show("overview") && <Overview snapshot={snapshot} onPick={setSymbol} />}
      {show("chart") && (
        <div className="grid dash-main">
          <ChartWidget symbol={symbol} setSymbol={setSymbol} quote={snapshot?.quotes[symbol]} />
          <Watchlist snapshot={snapshot} onPick={setSymbol} active={symbol} />
        </div>
      )}
      {show("sectors") && <Sectors snapshot={snapshot} onPick={setSymbol} />}
      {show("internals") && (
        <div className="grid cols-2">
          <BreadthWidget />
          <VolatilityWidget snapshot={snapshot} />
        </div>
      )}
      {(show("movers") || show("news")) && (
        <div className="grid cols-2">
          {show("movers") && <Movers onPick={setSymbol} />}
          {show("news") && <News symbol={symbol} />}
        </div>
      )}
      {show("macro") && <Macro />}
      {show("portfolios") && <Portfolios />}
    </div>
  );
}

function Overview({ snapshot, onPick }: { snapshot?: MarketSnapshot; onPick: (s: string) => void }) {
  const intraday = useQuery({ queryKey: ["intraday"], queryFn: api.intraday, refetchInterval: 120_000 });
  if (!snapshot) return <Loading />;
  return (
    <div className="quote-strip">
      {snapshot.groups.indices.map((s) => {
        const q = snapshot.quotes[s];
        return (
          <button key={s} className="panel tight quote-card" onClick={() => onPick(s)}>
            <div className="muted small">{q?.name ?? s}</div>
            <div className="quote-price">{fmtPrice(q)}</div>
            <div className={`small ${tone(q?.change_pct)}`}>{signedPct(q?.change_pct, 2)}</div>
            <Sparkline values={(intraday.data?.[s] ?? []).map((p) => p.value)} />
          </button>
        );
      })}
    </div>
  );
}

function ChartWidget({ symbol, setSymbol, quote }: { symbol: string; setSymbol: (s: string) => void; quote?: Quote }) {
  const [range, setRange] = stored<string>("qmind-chart-range", "6mo");
  const [overlays, setOverlays] = stored<Overlays>("qmind-chart-overlays",
    { sma20: false, sma50: true, sma200: true, bollinger: false });
  const [input, setInput] = useState(symbol);
  useEffect(() => setInput(symbol), [symbol]);
  const history = useQuery({ queryKey: ["history", symbol, range], queryFn: () => api.history(symbol, range),
    refetchInterval: range === "1d" || range === "5d" ? 60_000 : false });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (input.trim()) setSymbol(input.trim().toUpperCase());
  };
  const bars = history.data?.bars ?? [];
  const last = bars.length ? bars[bars.length - 1] : undefined;
  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <h2 className="row" style={{ gap: 8 }}>{history.data?.name ?? symbol} <span className="muted">{symbol}</span></h2>
          <div className="row small" style={{ gap: 10 }}>
            <b className="num">{quote ? fmtPrice(quote) : last ? num(last.close) : "–"}</b>
            {quote && <span className={tone(quote.change_pct)}>{signedPct(quote.change_pct, 2)} today</span>}
            {last?.rsi != null && <span className="muted">RSI {num(last.rsi, 0)}</span>}
          </div>
        </div>
        <form onSubmit={submit} className="row">
          <input value={input} onChange={(e) => setInput(e.target.value)} style={{ width: 120 }} aria-label="Symbol" />
          <button type="submit">Go</button>
        </form>
      </div>
      <div className="row" style={{ marginBottom: 8 }}>
        <div className="segmented">
          {RANGES.map(([id, text]) => (
            <button key={id} className={range === id ? "on" : ""} onClick={() => setRange(id)}>{text}</button>
          ))}
        </div>
        <div className="checks small">
          {(["sma20", "sma50", "sma200", "bollinger"] as const).map((k) => (
            <label key={k}><input type="checkbox" checked={overlays[k]}
              onChange={(e) => setOverlays({ ...overlays, [k]: e.target.checked })} />{k === "bollinger" ? "Bollinger" : k.toUpperCase()}</label>
          ))}
        </div>
      </div>
      {history.isError ? <ErrorBox error={history.error} /> : history.data ? (
        <PriceChart bars={history.data.bars} overlays={overlays} />
      ) : <div style={{ height: 600 }}><Loading /></div>}
    </section>
  );
}

function Watchlist({ snapshot, onPick, active }: { snapshot?: MarketSnapshot; onPick: (s: string) => void; active: string }) {
  const [symbols, setSymbols] = stored<string[]>("qmind-watchlist", DEFAULT_WATCHLIST);
  const [adding, setAdding] = useState("");
  const add = (e: FormEvent) => {
    e.preventDefault();
    const s = adding.trim().toUpperCase();
    if (s && !symbols.includes(s)) setSymbols([...symbols, s]);
    setAdding("");
  };
  return (
    <Panel title="Watchlist" extra="click to chart">
      <form onSubmit={add} className="row" style={{ marginBottom: 8 }}>
        <input value={adding} onChange={(e) => setAdding(e.target.value)} placeholder="Add symbol" />
        <button type="submit" aria-label="Add"><Plus size={15} /></button>
      </form>
      <table>
        <tbody>
          {symbols.map((s) => {
            const q = snapshot?.quotes[s];
            return (
              <tr key={s} className={`clickable ${active === s ? "selected" : ""}`} onClick={() => onPick(s)}>
                <td><b>{s}</b><div className="muted small" style={{ maxWidth: 120, overflow: "hidden", textOverflow: "ellipsis" }}>
                  {q?.name ?? "not in live list"}</div></td>
                <td className="r">{fmtPrice(q)}</td>
                <td className={`r ${tone(q?.change_pct)}`}>{signedPct(q?.change_pct, 2)}</td>
                <td className="r"><button className="ghost" aria-label={`Remove ${s}`}
                  onClick={(e) => { e.stopPropagation(); setSymbols(symbols.filter((x) => x !== s)); }}><X size={13} /></button></td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="small muted" style={{ marginTop: 8 }}>Live prices cover the indices, sector ETFs and the 109
        tradable assets; any other symbol still charts.</p>
    </Panel>
  );
}

function heat(change: number | null | undefined): string {
  if (change == null) return "var(--panel-2)";
  const strength = Math.min(1, Math.abs(change) / 0.025) * 55 + 8;
  return `color-mix(in srgb, ${change >= 0 ? "var(--good)" : "var(--bad)"} ${strength}%, var(--panel))`;
}

function Sectors({ snapshot, onPick }: { snapshot?: MarketSnapshot; onPick: (s: string) => void }) {
  if (!snapshot) return null;
  const sectors = snapshot.groups.sectors.map((s) => snapshot.quotes[s]).filter(Boolean)
    .sort((a, b) => (b.change_pct ?? 0) - (a.change_pct ?? 0));
  return (
    <Panel title="Sector heatmap" extra="S&P 500 sector ETFs, change on the day · click to chart">
      <div className="heatmap">
        {sectors.map((q) => (
          <button key={q.symbol} className="heat-tile" style={{ background: heat(q.change_pct) }} onClick={() => onPick(q.symbol)}>
            <span className="small">{q.name}</span>
            <b>{signedPct(q.change_pct, 2)}</b>
            <span className="small muted">{q.symbol}</span>
          </button>
        ))}
      </div>
    </Panel>
  );
}

function BreadthWidget() {
  const breadth = useQuery({ queryKey: ["breadth"], queryFn: api.breadth, refetchInterval: 300_000 });
  const b = breadth.data;
  return (
    <Panel title="Market breadth" extra={b ? `${b.count} US large caps` : ""}>
      {breadth.isError ? <ErrorBox error={breadth.error} /> : !b ? <Loading /> : (
        <div className="stack" style={{ gap: 12 }}>
          <div>
            <div className="split-bar">
              <div style={{ flex: b.advancers, background: "var(--good)" }} />
              <div style={{ flex: b.unchanged, background: "var(--line)" }} />
              <div style={{ flex: b.decliners, background: "var(--bad)" }} />
            </div>
            <div className="row small" style={{ justifyContent: "space-between", marginTop: 4 }}>
              <span className="good">{b.advancers} rising</span><span className="bad">{b.decliners} falling</span>
            </div>
          </div>
          <div className="stats">
            <div className="stat"><div className="k">Above 50-day average</div><div className="v sm">{pct(b.pct_above_50d, 0)}</div></div>
            <div className="stat"><div className="k">Above 200-day average</div><div className="v sm">{pct(b.pct_above_200d, 0)}</div></div>
            <div className="stat"><div className="k">52-week highs</div><div className="v sm good">{b.new_highs}</div></div>
            <div className="stat"><div className="k">52-week lows</div><div className="v sm bad">{b.new_lows}</div></div>
          </div>
          <p className="small muted">Breadth shows how many stocks take part in a move: an index rising while most
            stocks fall is a narrow, fragile rally.</p>
        </div>
      )}
    </Panel>
  );
}

function VolatilityWidget({ snapshot }: { snapshot?: MarketSnapshot }) {
  if (!snapshot) return <Panel title="Volatility curve"><Loading /></Panel>;
  const points = snapshot.groups.volatility.map((s, i) => ({ s, q: snapshot.quotes[s], label: ["9 days", "30 days", "3 months", "6 months"][i] }));
  const vix = snapshot.quotes["^VIX"]?.price;
  const vix3m = snapshot.quotes["^VIX3M"]?.price;
  const inverted = vix != null && vix3m != null && vix > vix3m;
  const max = Math.max(...points.map((p) => p.q?.price ?? 0), 1);
  return (
    <Panel title="Volatility curve" extra="expected S&P 500 volatility over each horizon (VIX family)">
      <div className="vol-curve">
        {points.map((p) => (
          <div key={p.s} className="vol-col">
            <div className="vol-bar" style={{ height: `${((p.q?.price ?? 0) / max) * 110}px` }} />
            <b className="num">{p.q ? num(p.q.price, 1) : "–"}</b>
            <span className="small muted">{p.label}</span>
          </div>
        ))}
      </div>
      <div className={`notice ${inverted ? "bad" : ""}`} style={{ marginTop: 10 }}>
        {vix == null ? "No VIX data." : inverted
          ? "Inverted: near-term fear is above longer-term expectations, typical of stressed markets."
          : "Normal (upward sloping): markets expect calm now and price more uncertainty further out."}
      </div>
    </Panel>
  );
}

function Movers({ onPick }: { onPick: (s: string) => void }) {
  const breadth = useQuery({ queryKey: ["breadth"], queryFn: api.breadth, refetchInterval: 300_000 });
  const columns = [
    { key: "symbol", label: "Symbol", render: (r: { symbol: string; name: string }) =>
      <span><b>{r.symbol}</b> <span className="muted small">{r.name}</span></span> },
    { key: "price", label: "Price", right: true, render: (r: { price: number }) => num(r.price) },
    { key: "change_pct", label: "Change", right: true,
      render: (r: { change_pct: number }) => <span className={tone(r.change_pct)}>{signedPct(r.change_pct, 2)}</span> },
  ];
  return (
    <Panel title="Top movers" extra="US large caps, latest session · click to chart">
      {breadth.isError ? <ErrorBox error={breadth.error} /> : !breadth.data ? <Loading /> : (
        <div className="grid cols-2" style={{ gap: 12 }}>
          <div><h3>Gainers</h3><Table rows={breadth.data.top_gainers} columns={columns} onRowClick={(r) => onPick(r.symbol)} /></div>
          <div><h3>Losers</h3><Table rows={breadth.data.top_losers} columns={columns} onRowClick={(r) => onPick(r.symbol)} /></div>
        </div>
      )}
    </Panel>
  );
}

function News({ symbol }: { symbol: string }) {
  const news = useQuery({ queryKey: ["news", symbol], queryFn: () => api.news(symbol), refetchInterval: 600_000 });
  const items = news.data ?? [];
  const counts = useMemo(() => ({
    positive: items.filter((n) => n.tone.label === "positive").length,
    negative: items.filter((n) => n.tone.label === "negative").length,
  }), [items]);
  return (
    <Panel title={`News · ${symbol}`} extra="tone from a finance word list, not a prediction">
      {news.isError ? <div className="notice">Headlines are unavailable right now ({(news.error as Error).message}).</div>
        : !news.data ? <Loading /> : (
        <>
          <div className="row small" style={{ marginBottom: 8 }}>
            <Badge tone="good">{counts.positive} positive</Badge>
            <Badge tone="bad">{counts.negative} negative</Badge>
            <Badge>{items.length - counts.positive - counts.negative} neutral</Badge>
          </div>
          <div className="news-list">
            {items.slice(0, 12).map((n) => (
              <a key={n.link + n.title} href={n.link} target="_blank" rel="noreferrer" className="news-item">
                <span className={`tone-dot ${n.tone.label}`} />
                <span>{n.title}</span>
                <span className="muted small">{n.published ? new Date(n.published).toLocaleString() : ""} <ExternalLink size={11} /></span>
              </a>
            ))}
            {!items.length && <div className="empty">No recent headlines.</div>}
          </div>
        </>
      )}
    </Panel>
  );
}

function MacroCard({ m }: { m: MacroSeries }) {
  const digits = m.unit === "index" || m.unit === "thousands" ? 1 : 2;
  return (
    <div className="panel tight macro-card" title={m.why}>
      <div className="muted small">{m.name}</div>
      {m.error ? <div className="small bad">{m.error}</div> : (
        <>
          <div className="row" style={{ justifyContent: "space-between" }}>
            <div className="quote-price">{num(m.value, digits)}<span className="muted small"> {m.unit}</span></div>
            <Sparkline values={(m.history ?? []).map((h) => h.value)} width={80} height={28} />
          </div>
          <div className="small">
            <span className={m.id === "UNRATE" || m.id === "ICSA" || m.id === "BAMLH0A0HYM2" ? tone(-(m.change ?? 0)) : tone(m.change)}>
              {m.change == null ? "" : `${m.change >= 0 ? "+" : ""}${num(m.change, digits)}`}</span>
            <span className="muted"> · {m.date}</span>
          </div>
          <div className="small muted macro-why">{m.why}</div>
        </>
      )}
    </div>
  );
}

function Macro() {
  const macro = useQuery({ queryKey: ["macro"], queryFn: api.macro, refetchInterval: 3_600_000 });
  const groups = useMemo(() => {
    const out = new Map<string, MacroSeries[]>();
    for (const m of macro.data ?? []) out.set(m.group, [...(out.get(m.group) ?? []), m]);
    return [...out.entries()];
  }, [macro.data]);
  return (
    <Panel title="Economic and alternative data" extra="FRED (St. Louis Fed) · values refer to the date shown">
      {macro.isError ? <ErrorBox error={macro.error} /> : !macro.data ? <Loading /> : (
        <div className="stack" style={{ gap: 12 }}>
          {groups.map(([group, items]) => (
            <div key={group}>
              <h3>{group}</h3>
              <div className="grid macro-grid">{items.map((m) => <MacroCard key={m.id} m={m} />)}</div>
            </div>
          ))}
        </div>
      )}
    </Panel>
  );
}

function Portfolios() {
  const portfolios = useQuery({ queryKey: ["portfolios"], queryFn: api.portfolios });
  return (
    <Panel title="Your portfolios" extra={<Link to="/portfolios">all portfolios</Link>}>
      <Table rows={portfolios.data} empty="No portfolios yet." columns={[
        { key: "portfolio_id", label: "Portfolio", render: (p) => <Link to={`/portfolios/${p.portfolio_id}`}>{p.portfolio_id}</Link> },
        { key: "strategy", label: "Strategy" },
        { key: "equity", label: "Equity", right: true, render: (p) => money(p.equity) },
        { key: "total_return", label: "Return", right: true,
          render: (p) => <span className={tone(p.total_return)}>{signedPct(p.total_return)}</span> },
        { key: "drawdown", label: "Drawdown", right: true, render: (p) => pct(-p.drawdown) },
      ]} />
    </Panel>
  );
}
