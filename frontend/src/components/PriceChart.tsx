import {
  ColorType, createChart, CrosshairMode, type IChartApi, LineStyle, type Time,
} from "lightweight-charts";
import { useEffect, useRef } from "react";

import type { Bar, IndicatorField } from "../types";

type Line = { field: IndicatorField; color: string; dashed?: boolean };

interface Indicator {
  key: string;
  label: string;
  help: string;
  lines: Line[];
}

/** Drawn over the price. */
export const OVERLAYS: Indicator[] = [
  { key: "sma20", label: "SMA20", help: "Average close of the last 20 bars", lines: [{ field: "sma20", color: "--c5" }] },
  { key: "sma50", label: "SMA50", help: "Average close of the last 50 bars", lines: [{ field: "sma50", color: "--c1" }] },
  { key: "sma200", label: "SMA200", help: "Average close of the last 200 bars: the usual long-term trend line",
    lines: [{ field: "sma200", color: "--c4" }] },
  { key: "ema20", label: "EMA20", help: "20-bar average that weighs recent bars more, so it turns sooner",
    lines: [{ field: "ema20", color: "--c7" }] },
  { key: "vwap", label: "VWAP", help: "Average price paid, weighted by volume: since the open on 1D and 5D, over 20 days otherwise",
    lines: [{ field: "vwap", color: "--c2" }] },
  { key: "bollinger", label: "Bollinger", help: "20-bar average plus and minus two standard deviations. Narrow bands mean a quiet market",
    lines: [{ field: "bb_upper", color: "--muted", dashed: true }, { field: "bb_lower", color: "--muted", dashed: true }] },
  { key: "keltner", label: "Keltner", help: "EMA20 plus and minus two average daily ranges",
    lines: [{ field: "kc_upper", color: "--c3", dashed: true }, { field: "kc_lower", color: "--c3", dashed: true }] },
  { key: "donchian", label: "Donchian", help: "Highest high and lowest low of the previous 20 bars. A close outside is a breakout",
    lines: [{ field: "dc_upper", color: "--c6" }, { field: "dc_lower", color: "--c6" }] },
  { key: "supertrend", label: "Supertrend", help: "A trailing stop: green below the price in an uptrend, red above it in a downtrend",
    lines: [{ field: "supertrend_up", color: "--good" }, { field: "supertrend_down", color: "--bad" }] },
  { key: "ichimoku", label: "Ichimoku", help: "Fast and slow midlines, and the two dashed edges of the cloud. Above the cloud is an uptrend",
    lines: [{ field: "ichi_fast", color: "--c1" }, { field: "ichi_slow", color: "--c5" },
      { field: "ichi_a", color: "--good", dashed: true }, { field: "ichi_b", color: "--bad", dashed: true }] },
];

interface PanelIndicator extends Indicator {
  title: string;
  levels?: [number, string][];  // dotted lines, with their colour
  percent?: boolean;            // always drawn from 0 to 100
  bars?: IndicatorField;        // drawn as columns, green above zero
}

/** Each in its own panel under the price. */
export const PANELS: PanelIndicator[] = [
  { key: "rsi", label: "RSI", title: "RSI (14)", help: "Speed of recent gains against losses. Above 70 is stretched, below 30 washed out",
    percent: true, levels: [[70, "--bad"], [30, "--good"]], lines: [{ field: "rsi", color: "--c3" }] },
  { key: "macd", label: "MACD", title: "MACD (12, 26, 9)", help: "Gap between a fast and a slow average, and its own average",
    bars: "macd_hist", lines: [{ field: "macd", color: "--c1" }, { field: "macd_signal", color: "--c5" }] },
  { key: "stochastic", label: "Stochastic", title: "Stochastic (14, 3, 3)",
    help: "Where the close sits in the last 14 bars' range. Above 80 is near the top, below 20 near the bottom",
    percent: true, levels: [[80, "--bad"], [20, "--good"]],
    lines: [{ field: "stoch_k", color: "--c1" }, { field: "stoch_d", color: "--c5" }] },
  { key: "adx", label: "ADX", title: "ADX (14), with +DI green and −DI red",
    help: "How strong the trend is, in either direction. Above 25 is usually called a trend. Green above red: buyers lead",
    levels: [[25, "--muted"]],
    lines: [{ field: "adx", color: "--c4" }, { field: "di_plus", color: "--good" }, { field: "di_minus", color: "--bad" }] },
  { key: "atr", label: "ATR", title: "ATR (14), % of the price", help: "Average range of a bar: how much it usually moves",
    lines: [{ field: "atr_pct", color: "--c7" }] },
  { key: "mfi", label: "Money flow", title: "Money Flow Index (14)", help: "Like RSI, but weighted by volume",
    percent: true, levels: [[80, "--bad"], [20, "--good"]], lines: [{ field: "mfi", color: "--c2" }] },
  { key: "obv", label: "OBV", title: "On-balance volume", help: "Volume added on up bars and taken off on down bars. Only its direction matters",
    lines: [{ field: "obv", color: "--c6" }] },
];

/** Which indicators are switched on, by key. */
export type Shown = Record<string, boolean>;
export const DEFAULT_SHOWN: Shown = { sma50: true, sma200: true, rsi: true, macd: true };

function css(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "#888";
}

function baseOptions(height: number) {
  return {
    height,
    autoSize: true,
    layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: css("--muted"), fontSize: 11 },
    grid: { vertLines: { color: css("--line") }, horzLines: { color: css("--line") } },
    // The same axis width on all three panels, so their times line up.
    rightPriceScale: { borderColor: css("--line"), minimumWidth: 72 },
    // Zooming out stops at the data (no empty chart beside it), and a resize keeps the same span.
    timeScale: { borderColor: css("--line"), timeVisible: true, secondsVisible: false, fixLeftEdge: true,
      fixRightEdge: true, lockVisibleTimeRangeOnResize: true },
    crosshair: { mode: CrosshairMode.Normal },
  };
}

/** The chart library shows timestamps as UTC; shift intraday ones so the axis reads New York time. */
const NEW_YORK = new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", hourCycle: "h23",
  year: "numeric", month: "numeric", day: "numeric", hour: "numeric", minute: "numeric", second: "numeric" });

function newYork(time: Bar["time"]): Time {
  if (typeof time !== "number") return time as Time;  // daily bars: a date
  const p = Object.fromEntries(NEW_YORK.formatToParts(new Date(time * 1000)).map((x) => [x.type, x.value]));
  return (Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute, +p.second) / 1000) as Time;
}

const line = (bars: Bar[], key: IndicatorField) =>
  bars.filter((b) => b[key] != null).map((b) => ({ time: newYork(b.time), value: b[key] as number }));

/** The bars in unbroken runs of a value: the chart would otherwise draw straight across a gap (Supertrend has them). */
function runs(bars: Bar[], key: IndicatorField): Bar[][] {
  const out: Bar[][] = [];
  bars.forEach((b, i) => {
    if (b[key] == null) return;
    if (i === 0 || bars[i - 1][key] == null) out.push([]);
    out[out.length - 1].push(b);
  });
  return out;
}

/** Candlesticks with volume, the chosen overlays, and a panel for each chosen indicator underneath. */
export function PriceChart({ bars, shown = DEFAULT_SHOWN }: { bars: Bar[]; shown?: Shown }) {
  const main = useRef<HTMLDivElement>(null);
  const boxes = useRef<Record<string, HTMLDivElement | null>>({});
  const panels = PANELS.filter((p) => shown[p.key]);

  useEffect(() => {
    if (!main.current || !bars.length) return;
    const up = css("--good");
    const down = css("--bad");
    const charts: IChartApi[] = [];

    const price = createChart(main.current, baseOptions(340));
    charts.push(price);
    const candles = price.addCandlestickSeries({ upColor: up, downColor: down, wickUpColor: up, wickDownColor: down,
      borderVisible: false });
    candles.setData(bars.map((b) => ({ time: newYork(b.time), open: b.open, high: b.high, low: b.low, close: b.close })));
    const volume = price.addHistogramSeries({ priceScaleId: "volume", priceFormat: { type: "volume" } });
    volume.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    volume.setData(bars.filter((b) => b.volume != null).map((b) => ({
      time: newYork(b.time), value: b.volume as number,
      color: b.close >= b.open ? `${up}55` : `${down}55`,
    })));
    for (const { field, color, dashed } of OVERLAYS.filter((o) => shown[o.key]).flatMap((o) => o.lines)) {
      for (const run of runs(bars, field)) {
        price.addLineSeries({ color: css(color), lineWidth: 1, priceLineVisible: false, lastValueVisible: false,
          lineStyle: dashed ? LineStyle.Dashed : LineStyle.Solid, crosshairMarkerVisible: false }).setData(line(run, field));
      }
    }
    price.timeScale().fitContent();

    for (const panel of panels) {
      const box = boxes.current[panel.key];
      if (!box) continue;
      const chart = createChart(box, baseOptions(110));
      charts.push(chart);
      if (panel.bars) {
        const field = panel.bars;
        chart.addHistogramSeries({ priceLineVisible: false }).setData(bars.filter((b) => b[field] != null).map((b) => ({
          time: newYork(b.time), value: b[field] as number, color: (b[field] as number) >= 0 ? `${up}99` : `${down}99` })));
      }
      panel.lines.forEach(({ field, color }, i) => {
        const series = chart.addLineSeries({ color: css(color), lineWidth: 1, priceLineVisible: false,
          ...(panel.key === "obv" ? { priceFormat: { type: "volume" as const } } : {}),
          ...(panel.percent ? { autoscaleInfoProvider: () => ({ priceRange: { minValue: 0, maxValue: 100 } }) } : {}) });
        series.setData(line(bars, field));
        if (i === 0) {
          for (const [level, tone] of panel.levels ?? []) {
            series.createPriceLine({ price: level, color: css(tone), lineWidth: 1, lineStyle: LineStyle.Dotted, title: `${level}` });
          }
        }
      });
      chart.timeScale().fitContent();
    }

    // Keep the panels scrolled and zoomed together, whichever one is moved.
    let syncing = false;
    charts.forEach((source) => source.timeScale().subscribeVisibleLogicalRangeChange((range) => {
      if (!range || syncing) return;
      syncing = true;
      charts.filter((c) => c !== source).forEach((c) => c.timeScale().setVisibleLogicalRange(range));
      syncing = false;
    }));

    return () => charts.forEach((c) => c.remove());
  }, [bars, shown]);

  return (
    <div>
      <div ref={main} style={{ height: 340 }} />
      {panels.map((p) => (
        <div key={p.key}>
          <div className="chart-label" title={p.help}>{p.title}</div>
          <div ref={(el) => { boxes.current[p.key] = el; }} style={{ height: 110 }} />
        </div>
      ))}
    </div>
  );
}

/** A tiny line, for quote cards. */
export function Sparkline({ values, width = 110, height = 32 }: { values: number[]; width?: number; height?: number }) {
  // Shrinks to fit its box (up to `width`), so it never spills out of a narrow card.
  const style = { width: "100%", maxWidth: width, height, display: "block" };
  if (values.length < 2) return <svg style={style} />;
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const span = hi - lo || 1;
  const points = values.map((v, i) => `${(i / (values.length - 1)) * width},${height - ((v - lo) / span) * (height - 4) - 2}`);
  const rising = values[values.length - 1] >= values[0];
  return (
    <svg style={style} viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" aria-hidden="true">
      <polyline points={points.join(" ")} fill="none" stroke={rising ? "var(--good)" : "var(--bad)"} strokeWidth="1.5"
        vectorEffect="non-scaling-stroke" />
    </svg>
  );
}
