import { useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, ExternalLink, Plus, RotateCcw, Settings2, X } from "lucide-react";
import { type FormEvent, type ReactNode, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api";
import { type Overlays, PriceChart, Sparkline } from "../components/PriceChart";
import { useStrategyTitle } from "../components/StrategySettings";
import { Badge, ErrorBox, Loading, Panel, Table } from "../components/ui";
import { useMarketStream } from "../hooks/useMarketStream";
import { money, num, pct, signedPct, tone } from "../format";
import type { MacroSeries, MarketSnapshot, PeriodKey, PeriodReturns, Quote } from "../types";

const WIDGETS = [
  { id: "overview", label: "Market cards" },
  { id: "portfolios", label: "Your portfolios" },
  { id: "chart", label: "Chart and watchlist" },
  { id: "sectors", label: "Sector heatmap" },
  { id: "internals", label: "Breadth and volatility" },
  { id: "movers", label: "Top movers" },
  { id: "news", label: "News and headline tone" },
  { id: "macro", label: "Economic data" },
] as const;
type WidgetId = (typeof WIDGETS)[number]["id"];
const DEFAULT_ORDER: WidgetId[] = WIDGETS.map((w) => w.id);

const DEFAULT_WATCHLIST = ["SPY", "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "TLT", "GLD"];
type Period = PeriodKey;
/** One set of periods for the whole dashboard: cards, portfolios, chart, watchlist and heatmap. */
const PERIODS: [Period, string][] = [["1d", "1D"], ["5d", "5D"], ["1m", "1M"], ["3m", "3M"], ["6m", "6M"],
  ["1y", "1Y"], ["5y", "5Y"], ["ytd", "YTD"]];
const PERIOD_LABEL = Object.fromEntries(PERIODS) as Record<Period, string>;
// The chart's range for each period (the price history endpoint's names).
const CHART_RANGE: Record<Period, string> = { "1d": "1d", "5d": "5d", "1m": "1mo", "3m": "3mo", "6m": "6mo",
  "1y": "1y", "5y": "5y", ytd: "ytd" };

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

/** 1D to 5Y and YTD returns (dividends included); the indices and sectors by default. */
function usePeriodReturns(symbols: string[] = []) {
  return useQuery({ queryKey: ["period-returns", [...symbols].sort().join(",")],
    queryFn: () => api.periodReturns(symbols), refetchInterval: 900_000, staleTime: 600_000 });
}

function periodValue(period: Period, q?: Quote, r?: PeriodReturns): number | null | undefined {
  return period === "1d" ? (q?.change_pct ?? r?.["1d"]) : r?.[period];
}

// ---------- customising ----------

// The market cards shown by default: the main indices and asset classes. Rates are left to the
// economic data section, so the 10-year yield is not shown twice with two different sources.
const DEFAULT_CARDS = ["^GSPC", "^IXIC", "^DJI", "^RUT", "^VIX", "GC=F", "CL=F", "EURUSD=X", "BTC-USD"];

function Customise({ snapshot, order, setOrder, hidden, setHidden, cards, setCards, onClose }: {
  snapshot?: MarketSnapshot; order: WidgetId[]; setOrder: (v: WidgetId[]) => void; hidden: WidgetId[];
  setHidden: (v: WidgetId[]) => void; cards: string[]; setCards: (v: string[]) => void; onClose: () => void;
}) {
  const move = (i: number, by: number) => {
    const next = [...order];
    [next[i], next[i + by]] = [next[i + by], next[i]];
    setOrder(next);
  };
  const groups: [string, string[]][] = snapshot ? [["Indices and markets", snapshot.groups.indices],
    ["Volatility", snapshot.groups.volatility], ["Sectors", snapshot.groups.sectors]] : [];
  return (
    <div className="panel customise">
      <div className="panel-head"><h2>Customise the dashboard</h2>
        <div className="row">
          <button className="ghost" onClick={() => { setOrder(DEFAULT_ORDER); setHidden([]); setCards(DEFAULT_CARDS); }}>
            <RotateCcw size={14} /> Reset</button>
          <button className="primary" onClick={onClose}>Done</button>
        </div>
      </div>
      <div className="grid cols-2">
        <div>
          <h3>Sections and their order</h3>
          <div className="order-list">
            {order.map((id, i) => {
              const w = WIDGETS.find((x) => x.id === id)!;
              const shown = !hidden.includes(id);
              return (
                <div key={id} className={`order-item ${shown ? "" : "off"}`}>
                  <label><input type="checkbox" checked={shown}
                    onChange={(e) => setHidden(e.target.checked ? hidden.filter((h) => h !== id) : [...hidden, id])} />{w.label}</label>
                  <span className="row" style={{ gap: 2 }}>
                    <button className="ghost icon" disabled={i === 0} aria-label={`Move ${w.label} up`} onClick={() => move(i, -1)}><ArrowUp size={14} /></button>
                    <button className="ghost icon" disabled={i === order.length - 1} aria-label={`Move ${w.label} down`} onClick={() => move(i, 1)}><ArrowDown size={14} /></button>
                  </span>
                </div>
              );
            })}
          </div>
        </div>
        <div>
          <h3>Market cards</h3>
          {groups.map(([title, symbols]) => (
            <div key={title} style={{ marginBottom: 10 }}>
              <div className="small muted" style={{ marginBottom: 4 }}>{title}</div>
              <div className="checks">
                {symbols.map((sym) => (
                  <label key={sym}><input type="checkbox" checked={cards.includes(sym)}
                    onChange={(e) => setCards(e.target.checked ? [...cards, sym] : cards.filter((x) => x !== sym))} />
                    {snapshot?.quotes[sym]?.name ?? sym}</label>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
      <p className="small muted">Saved in this browser.</p>
    </div>
  );
}

// ---------- the page ----------

export default function Dashboard() {
  const { snapshot, error, live } = useMarketStream();
  const [hidden, setHidden] = stored<WidgetId[]>("qmind-hidden-widgets", []);
  const [savedOrder, setOrder] = stored<WidgetId[]>("qmind-widget-order", DEFAULT_ORDER);
  const [cards, setCards] = stored<string[]>("qmind-market-cards", DEFAULT_CARDS);
  const [period, setPeriod] = stored<Period>("qmind-period", "1d");
  const [customizing, setCustomizing] = useState(false);
  const [symbol, setSymbol] = useState("SPY");
  // Sections added in a later version are appended to a saved order; removed ones are dropped.
  const order = [...savedOrder.filter((id) => DEFAULT_ORDER.includes(id)),
    ...DEFAULT_ORDER.filter((id) => !savedOrder.includes(id))];
  const updated = snapshot ? new Date(snapshot.updated_at).toLocaleTimeString() : null;

  const sections: Record<WidgetId, ReactNode> = {
    overview: <Overview snapshot={snapshot} onPick={setSymbol} period={period} cards={cards} />,
    portfolios: <Portfolios period={period} />,
    chart: (
      <div className="grid dash-main">
        <ChartWidget symbol={symbol} setSymbol={setSymbol} quote={snapshot?.quotes[symbol]} period={period} />
        <Watchlist snapshot={snapshot} onPick={setSymbol} active={symbol} period={period} />
      </div>
    ),
    sectors: <Sectors snapshot={snapshot} onPick={setSymbol} period={period} />,
    internals: <div className="grid cols-2"><BreadthWidget /><VolatilityWidget snapshot={snapshot} /></div>,
    movers: <Movers onPick={setSymbol} />,
    news: <News symbol={symbol} />,
    macro: <Macro />,
  };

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
        <div className="row">
          <Segmented value={period} onChange={setPeriod} options={PERIODS} label="Period for returns" />
          <button onClick={() => setCustomizing(!customizing)}><Settings2 size={15} /> Customise</button>
        </div>
      </div>
      {customizing && <Customise snapshot={snapshot} order={order} setOrder={setOrder} hidden={hidden}
        setHidden={setHidden} cards={cards} setCards={setCards} onClose={() => setCustomizing(false)} />}
      {error && !snapshot && <ErrorBox error={error} />}
      {snapshot?.error && <div className="notice bad">Latest refresh failed ({snapshot.error}); showing the last good data.</div>}
      {order.filter((id) => !hidden.includes(id)).map((id) => <div key={id}>{sections[id]}</div>)}
    </div>
  );
}

function Overview({ snapshot, onPick, period, cards }: {
  snapshot?: MarketSnapshot; onPick: (s: string) => void; period: Period; cards: string[];
}) {
  const intraday = useQuery({ queryKey: ["intraday"], queryFn: api.intraday, refetchInterval: 120_000 });
  const perf = usePeriodReturns();
  if (!snapshot) return <Loading />;
  return (
    <div className="quote-strip">
      {cards.filter((s) => snapshot.quotes[s]).map((s) => {
        const q = snapshot.quotes[s];
        const change = period === "1d" ? null : perf.data?.[s]?.[period];
        return (
          <button key={s} className="panel tight quote-card" onClick={() => onPick(s)}>
            <div className="muted small">{q?.name ?? s}</div>
            <div className="quote-price">{fmtPrice(q)}</div>
            <div className="small"><span className={tone(q?.change_pct)}>{signedPct(q?.change_pct, 2)}</span>
              {change != null && <span className="muted"> · {PERIOD_LABEL[period]}{" "}
                <span className={tone(change)}>{signedPct(change, 1)}</span></span>}</div>
            <Sparkline values={(intraday.data?.[s] ?? []).map((p) => p.value)} />
          </button>
        );
      })}
    </div>
  );
}

/** The chart's range is the dashboard's period (chosen in the page header). */
function ChartWidget({ symbol, setSymbol, quote, period }: {
  symbol: string; setSymbol: (s: string) => void; quote?: Quote; period: Period;
}) {
  const range = CHART_RANGE[period];
  const [overlays, setOverlays] = stored<Overlays>("qmind-chart-overlays",
    { sma20: false, sma50: true, sma200: true, bollinger: false });
  const [input, setInput] = useState(symbol);
  useEffect(() => setInput(symbol), [symbol]);
  const history = useQuery({ queryKey: ["history", symbol, range], queryFn: () => api.history(symbol, range),
    refetchInterval: range === "1d" || range === "5d" ? 60_000 : false });
  const perf = usePeriodReturns([symbol]);
  const r = perf.data?.[symbol];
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
            {r && period !== "1d" && <span className="muted">{PERIOD_LABEL[period]}{" "}
              <span className={tone(r[period])}>{signedPct(r[period])}</span></span>}
            {r && <span className="muted">{pct(r.from_52w_high)} from 52-week high
              {r.volatility_30d != null && <> · volatility {pct(r.volatility_30d, 0)}</>}</span>}
            {last?.rsi != null && <span className="muted">RSI {num(last.rsi, 0)}</span>}
          </div>
        </div>
        <form onSubmit={submit} className="row">
          <input value={input} onChange={(e) => setInput(e.target.value)} style={{ width: 120 }} aria-label="Symbol" />
          <button type="submit">Go</button>
        </form>
      </div>
      <div className="row" style={{ marginBottom: 8 }}>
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

function Watchlist({ snapshot, onPick, active, period }: {
  snapshot?: MarketSnapshot; onPick: (s: string) => void; active: string; period: Period;
}) {
  const [symbols, setSymbols] = stored<string[]>("qmind-watchlist", DEFAULT_WATCHLIST);
  const [adding, setAdding] = useState("");
  const perf = usePeriodReturns(symbols);
  const add = (e: FormEvent) => {
    e.preventDefault();
    const s = adding.trim().toUpperCase();
    if (s && !symbols.includes(s)) setSymbols([...symbols, s]);
    setAdding("");
  };
  return (
    <Panel title="Watchlist" extra={`${PERIOD_LABEL[period]} change`}>
      <form onSubmit={add} className="add-row">
        <input value={adding} onChange={(e) => setAdding(e.target.value)} placeholder="Add symbol" aria-label="Add symbol" />
        <button type="submit" className="icon" aria-label="Add to watchlist"><Plus size={15} /></button>
      </form>
      <div className="watchlist">
        {symbols.map((s) => {
          const q = snapshot?.quotes[s];
          const r = perf.data?.[s];
          const change = periodValue(period, q, r);
          return (
            <div key={s} role="button" tabIndex={0} className={`watch-row ${active === s ? "selected" : ""}`}
              onClick={() => onPick(s)} onKeyDown={(e) => e.key === "Enter" && onPick(s)}>
              <div className="watch-name"><b>{s}</b><span className="muted small">{q?.name ?? r?.name ?? ""}</span></div>
              <span className="num">{q ? fmtPrice(q) : r ? num(r.last) : "–"}</span>
              <span className={`num watch-change ${tone(change)}`}>{signedPct(change, period === "1d" ? 2 : 1)}</span>
              <button className="ghost icon watch-remove" aria-label={`Remove ${s}`}
                onClick={(e) => { e.stopPropagation(); setSymbols(symbols.filter((x) => x !== s)); }}><X size={13} /></button>
            </div>
          );
        })}
        {!symbols.length && <div className="empty">Add a symbol to follow it.</div>}
      </div>
      <p className="small muted" style={{ marginTop: 8 }}>Live prices for the indices, sectors and tradable assets;
        other symbols show the latest close. Click a row to chart it.</p>
    </Panel>
  );
}

function Segmented<T extends string>({ value, onChange, options, label }: {
  value: T; onChange: (v: T) => void; options: [T, string][]; label: string;
}) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      {options.map(([id, text]) => (
        <button key={id} className={value === id ? "on" : ""} aria-pressed={value === id} onClick={() => onChange(id)}>{text}</button>))}
    </div>
  );
}

// The colour scale widens with the period: a 2.5% day is as strong as a 20% year.
const HEAT_SCALE: Record<Period, number> = { "1d": 0.025, "5d": 0.05, "1m": 0.08, "3m": 0.12, "6m": 0.16,
  "1y": 0.25, "5y": 0.6, ytd: 0.2 };

function heat(change: number | null | undefined, scale = 0.025): string {
  if (change == null) return "var(--panel-2)";
  const strength = Math.min(1, Math.abs(change) / scale) * 55 + 8;
  return `color-mix(in srgb, ${change >= 0 ? "var(--good)" : "var(--bad)"} ${strength}%, var(--panel))`;
}

function Sectors({ snapshot, onPick, period }: { snapshot?: MarketSnapshot; onPick: (s: string) => void; period: Period }) {
  const perf = usePeriodReturns();
  if (!snapshot) return null;
  const sectors = snapshot.groups.sectors
    .map((s) => ({ s, q: snapshot.quotes[s], change: periodValue(period, snapshot.quotes[s], perf.data?.[s]) }))
    .filter((x) => x.q)
    .sort((a, b) => (b.change ?? -Infinity) - (a.change ?? -Infinity));
  return (
    <Panel title="Sector heatmap" extra={`S&P 500 sector ETFs, ${PERIOD_LABEL[period]} change · click to chart`}>
      <div className="heatmap">
        {sectors.map(({ s, q, change }) => (
          <button key={s} className="heat-tile" style={{ background: heat(change, HEAT_SCALE[period]) }} onClick={() => onPick(s)}>
            <span className="small">{q.name}</span>
            <b>{signedPct(change, period === "1d" ? 2 : 1)}</b>
            <span className="small muted">{s}</span>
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

/** Totals over the dashboard's period (portfolios younger than it are left out), then each portfolio. */
function Portfolios({ period }: { period: Period }) {
  const titleOf = useStrategyTitle();
  const portfolios = useQuery({ queryKey: ["portfolios"], queryFn: api.portfolios });
  const all = portfolios.data ?? [];
  const covered = all.filter((p) => p.returns?.[period] != null);
  const start = covered.reduce((s, p) => s + p.equity / (1 + (p.returns?.[period] ?? 0)), 0);
  const end = covered.reduce((s, p) => s + p.equity, 0);
  const label = PERIOD_LABEL[period];
  return (
    <Panel title="Your portfolios" extra={<Link to="/portfolios">all portfolios</Link>}>
      {!!all.length && (
        <div className="stats" style={{ marginBottom: 12 }}>
          <div className="stat"><div className="k">Total equity</div><div className="v">{money(all.reduce((s, p) => s + p.equity, 0))}</div></div>
          <div className="stat"><div className="k">Profit and loss, {label}</div>
            <div className={`v ${tone(end - start)}`}>{covered.length ? money(end - start) : "–"}</div></div>
          <div className="stat"><div className="k">Return, {label}</div>
            <div className={`v ${tone(end - start)}`}>{start > 0 ? signedPct(end / start - 1, 2) : "–"}</div></div>
        </div>
      )}
      {covered.length < all.length && <p className="small muted">Totals leave out {all.length - covered.length} portfolio(s)
        younger than {label}.</p>}
      <Table rows={portfolios.data} empty="No portfolios yet." columns={[
        { key: "portfolio_id", label: "Portfolio", render: (p) => <Link to={`/portfolios/${p.portfolio_id}`}>{p.portfolio_id}</Link> },
        { key: "strategy", label: "Strategy", render: (p) => titleOf(p.strategy) },
        { key: "equity", label: "Equity", right: true, render: (p) => money(p.equity) },
        { key: "period", label: label, right: true, render: (p) => {
          const r = p.returns?.[period];
          return <span className={tone(r)}>{signedPct(r, period === "1d" ? 2 : 1)}</span>;
        } },
        { key: "total_return", label: "Since start", right: true,
          render: (p) => <span className={tone(p.total_return)}>{signedPct(p.total_return)}</span> },
        { key: "sharpe", label: "Sharpe", right: true, render: (p) => num(p.sharpe) },
        { key: "drawdown", label: "Drawdown", right: true, render: (p) => pct(-p.drawdown) },
      ]} />
    </Panel>
  );
}
