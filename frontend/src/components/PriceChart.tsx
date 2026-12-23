import {
  ColorType, createChart, CrosshairMode, type IChartApi, type ISeriesApi, LineStyle, type Time,
} from "lightweight-charts";
import { useEffect, useRef } from "react";

import type { Bar } from "../types";

export interface Overlays {
  sma20: boolean;
  sma50: boolean;
  sma200: boolean;
  bollinger: boolean;
}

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

const line = (bars: Bar[], key: keyof Bar) =>
  bars.filter((b) => b[key] != null).map((b) => ({ time: newYork(b.time), value: b[key] as number }));

/** Candlesticks with volume and optional overlays, plus RSI and MACD panels underneath. */
export function PriceChart({ bars, overlays }: { bars: Bar[]; overlays: Overlays }) {
  const main = useRef<HTMLDivElement>(null);
  const rsiBox = useRef<HTMLDivElement>(null);
  const macdBox = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!main.current || !rsiBox.current || !macdBox.current || !bars.length) return;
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
    const addLine = (key: keyof Bar, color: string, dashed = false): ISeriesApi<"Line"> => {
      const series = price.addLineSeries({ color, lineWidth: 1, priceLineVisible: false, lastValueVisible: false,
        lineStyle: dashed ? LineStyle.Dashed : LineStyle.Solid, crosshairMarkerVisible: false });
      series.setData(line(bars, key));
      return series;
    };
    if (overlays.sma20) addLine("sma20", css("--c5"));
    if (overlays.sma50) addLine("sma50", css("--c1"));
    if (overlays.sma200) addLine("sma200", css("--c4"));
    if (overlays.bollinger) {
      addLine("bb_upper", css("--muted"), true);
      addLine("bb_lower", css("--muted"), true);
    }
    price.timeScale().fitContent();

    const rsi = createChart(rsiBox.current, baseOptions(110));
    charts.push(rsi);
    const rsiLine = rsi.addLineSeries({ color: css("--c3"), lineWidth: 1, priceLineVisible: false,
      autoscaleInfoProvider: () => ({ priceRange: { minValue: 0, maxValue: 100 } }) });  // RSI is 0 to 100
    rsiLine.setData(line(bars, "rsi"));
    rsiLine.createPriceLine({ price: 70, color: css("--bad"), lineWidth: 1, lineStyle: LineStyle.Dotted, title: "70" });
    rsiLine.createPriceLine({ price: 30, color: css("--good"), lineWidth: 1, lineStyle: LineStyle.Dotted, title: "30" });
    rsi.timeScale().fitContent();

    const macd = createChart(macdBox.current, baseOptions(110));
    charts.push(macd);
    const hist = macd.addHistogramSeries({ priceLineVisible: false });
    hist.setData(bars.filter((b) => b.macd_hist != null).map((b) => ({
      time: newYork(b.time), value: b.macd_hist as number, color: (b.macd_hist as number) >= 0 ? `${up}99` : `${down}99`,
    })));
    macd.addLineSeries({ color: css("--c1"), lineWidth: 1, priceLineVisible: false }).setData(line(bars, "macd"));
    macd.addLineSeries({ color: css("--c5"), lineWidth: 1, priceLineVisible: false }).setData(line(bars, "macd_signal"));
    macd.timeScale().fitContent();

    // Keep the three panels scrolled and zoomed together, whichever one is moved.
    let syncing = false;
    charts.forEach((source) => source.timeScale().subscribeVisibleLogicalRangeChange((range) => {
      if (!range || syncing) return;
      syncing = true;
      charts.filter((c) => c !== source).forEach((c) => c.timeScale().setVisibleLogicalRange(range));
      syncing = false;
    }));

    return () => charts.forEach((c) => c.remove());
  }, [bars, overlays]);

  return (
    <div>
      <div ref={main} style={{ height: 340 }} />
      <div className="chart-label">RSI (14)</div>
      <div ref={rsiBox} style={{ height: 110 }} />
      <div className="chart-label">MACD (12, 26, 9)</div>
      <div ref={macdBox} style={{ height: 110 }} />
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
