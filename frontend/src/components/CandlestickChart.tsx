import {
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  HistogramSeries,
  LineSeries,
  createChart,
  createSeriesMarkers,
  type IChartApi,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type SeriesMarker,
  type Time,
} from "lightweight-charts";
import { useEffect, useRef, useState } from "react";
import { formatPct, formatPrice } from "../lib/format";
import type { OhlcvResponse, Ticker, Trade } from "../types/trading";

interface CandlestickChartProps {
  symbol: string;
  timeframe: string;
  onChangeTimeframe: (tf: string) => void;
  ohlcv: OhlcvResponse | null;
  ticker: Ticker | undefined;
  trades: Trade[];
}

const TIMEFRAMES = ["1m", "5m", "15m", "1h", "4h", "1d"];

export function CandlestickChart({
  symbol,
  timeframe,
  onChangeTimeframe,
  ohlcv,
  ticker,
  trades,
}: CandlestickChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const volSeriesRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const ema20SeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const ema50SeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const bbUpperRef = useRef<ISeriesApi<"Line"> | null>(null);
  const bbLowerRef = useRef<ISeriesApi<"Line"> | null>(null);
  const vwapRef = useRef<ISeriesApi<"Line"> | null>(null);
  const stRef = useRef<ISeriesApi<"Line"> | null>(null);
  const markersPluginRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);

  const [showEma, setShowEma] = useState(true);
  const [showBb, setShowBb] = useState(false);
  const [showVwap, setShowVwap] = useState(false);
  const [showSupertrend, setShowSupertrend] = useState(true);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart = createChart(el, {
      layout: {
        background: { type: ColorType.Solid, color: "#0b101b" },
        textColor: "#94a3b8",
        fontFamily: "JetBrains Mono, ui-monospace, monospace",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: "rgba(30, 41, 59, 0.45)" },
        horzLines: { color: "rgba(30, 41, 59, 0.45)" },
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: { color: "rgba(34, 211, 238, 0.4)" },
        horzLine: { color: "rgba(34, 211, 238, 0.4)" },
      },
      rightPriceScale: {
        borderColor: "#1e293b",
      },
      timeScale: {
        borderColor: "#1e293b",
        timeVisible: true,
        secondsVisible: false,
      },
      width: el.clientWidth,
      height: el.clientHeight || 400,
    });

    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: "#10b981",
      downColor: "#f43f5e",
      borderVisible: false,
      wickUpColor: "#10b981",
      wickDownColor: "#f43f5e",
    });

    const volSeries = chart.addSeries(HistogramSeries, {
      priceFormat: { type: "volume" },
      priceScaleId: "vol",
    });
    chart.priceScale("vol").applyOptions({
      scaleMargins: { top: 0.82, bottom: 0 },
    });

    const ema20Series = chart.addSeries(LineSeries, {
      color: "#22d3ee",
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
    });
    const ema50Series = chart.addSeries(LineSeries, {
      color: "#f59e0b",
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
    });
    const bbUpper = chart.addSeries(LineSeries, {
      color: "rgba(168, 85, 247, 0.55)",
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
    });
    const bbLower = chart.addSeries(LineSeries, {
      color: "rgba(168, 85, 247, 0.55)",
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
    });
    const vwapSeries = chart.addSeries(LineSeries, {
      color: "#eab308",
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
    });
    const stSeries = chart.addSeries(LineSeries, {
      color: "#38bdf8",
      lineWidth: 2,
      priceLineVisible: false,
      lastValueVisible: false,
    });

    const markersPlugin = createSeriesMarkers(candleSeries, []);

    chartRef.current = chart;
    candleSeriesRef.current = candleSeries;
    volSeriesRef.current = volSeries;
    ema20SeriesRef.current = ema20Series;
    ema50SeriesRef.current = ema50Series;
    bbUpperRef.current = bbUpper;
    bbLowerRef.current = bbLower;
    vwapRef.current = vwapSeries;
    stRef.current = stSeries;
    markersPluginRef.current = markersPlugin;

    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const { width, height } = entry.contentRect;
        if (width > 0 && height > 0) {
          chart.applyOptions({ width, height });
        }
      }
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      chart.remove();
      chartRef.current = null;
    };
  }, []);

  // Populate series whenever OHLCV payload or overlay toggles change
  useEffect(() => {
    if (!ohlcv || !candleSeriesRef.current || !volSeriesRef.current) return;

    const precision = ticker?.decimals ?? 2;
    candleSeriesRef.current.applyOptions({
      priceFormat: {
        type: "price",
        precision,
        minMove: Number((10 ** -precision).toFixed(precision)),
      },
    });

    const candleData = ohlcv.candles.map((c) => ({
      time: c.time as Time,
      open: c.open,
      high: c.high,
      low: c.low,
      close: c.close,
    }));
    const volData = ohlcv.candles.map((c) => ({
      time: c.time as Time,
      value: c.volume,
      color: c.close >= c.open ? "rgba(16, 185, 129, 0.25)" : "rgba(244, 63, 94, 0.25)",
    }));

    candleSeriesRef.current.setData(candleData);
    volSeriesRef.current.setData(volData);

    ema20SeriesRef.current?.setData(
      showEma ? ohlcv.overlays.ema_20.map((p) => ({ time: p.time as Time, value: p.value })) : []
    );
    ema50SeriesRef.current?.setData(
      showEma ? ohlcv.overlays.ema_50.map((p) => ({ time: p.time as Time, value: p.value })) : []
    );
    bbUpperRef.current?.setData(
      showBb ? ohlcv.overlays.bb_upper.map((p) => ({ time: p.time as Time, value: p.value })) : []
    );
    bbLowerRef.current?.setData(
      showBb ? ohlcv.overlays.bb_lower.map((p) => ({ time: p.time as Time, value: p.value })) : []
    );
    vwapRef.current?.setData(
      showVwap ? ohlcv.overlays.vwap.map((p) => ({ time: p.time as Time, value: p.value })) : []
    );
    stRef.current?.setData(
      showSupertrend
        ? ohlcv.overlays.supertrend.map((p) => ({
            time: p.time as Time,
            value: p.value,
            color: p.dir === 1 ? "#10b981" : "#f43f5e",
          }))
        : []
    );

    // Plot trade markers on matching candle timestamps
    if (markersPluginRef.current && ohlcv.candles.length > 0) {
      const symbolTrades = trades
        .filter((t) => t.symbol === symbol)
        .slice(0, 25)
        .reverse();
      const firstTs = ohlcv.candles[0].time;
      const lastTs = ohlcv.candles[ohlcv.candles.length - 1].time;
      const markers: SeriesMarker<Time>[] = [];
      for (const tr of symbolTrades) {
        const ts = Math.floor(new Date(tr.executed_at).getTime() / 1000);
        if (Number.isNaN(ts) || ts < firstTs) continue;
        // Snap marker to nearest candle time <= lastTs
        let snapTime = lastTs;
        for (let i = ohlcv.candles.length - 1; i >= 0; i--) {
          if (ohlcv.candles[i].time <= ts) {
            snapTime = ohlcv.candles[i].time;
            break;
          }
        }
        markers.push({
          time: snapTime as Time,
          position: tr.side === "BUY" ? "belowBar" : "aboveBar",
          color: tr.side === "BUY" ? "#10b981" : "#f43f5e",
          shape: tr.side === "BUY" ? "arrowUp" : "arrowDown",
          text: `${tr.side} @ ${formatPrice(tr.price, precision)}`,
        });
      }
      markers.sort((a, b) => Number(a.time) - Number(b.time));
      markersPluginRef.current.setMarkers(markers);
    }
  }, [ohlcv, showEma, showBb, showVwap, showSupertrend, symbol, trades, ticker?.decimals]);

  // Live rightmost candle update from real-time ticker stream
  useEffect(() => {
    if (!ticker || !ohlcv?.candles.length || !candleSeriesRef.current) return;
    const last = ohlcv.candles[ohlcv.candles.length - 1];
    candleSeriesRef.current.update({
      time: last.time as Time,
      open: last.open,
      high: Math.max(last.high, ticker.price),
      low: Math.min(last.low, ticker.price),
      close: ticker.price,
    });
  }, [ticker, ohlcv?.candles]);

  const ind = ohlcv?.latest_indicators;
  const priceUp = (ticker?.change_24h_pct ?? 0) >= 0;

  return (
    <div className="flex flex-col h-full bg-[#0b101b] border border-slate-800/90 rounded-xl overflow-hidden">
      {/* Chart Header */}
      <div className="px-3.5 py-2.5 border-b border-slate-800/80 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-bold text-white">{symbol}</span>
              <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-cyan-300 font-semibold">
                {ohlcv?.regime ?? "ANALYZING"}
              </span>
            </div>
            <div className="flex items-center gap-2 mt-0.5">
              <span className={`text-base font-bold font-mono-num ${priceUp ? "text-emerald-400" : "text-rose-400"}`}>
                ${formatPrice(ticker?.price, ticker?.decimals ?? 2)}
              </span>
              <span className={`text-xs font-mono-num ${priceUp ? "text-emerald-400" : "text-rose-400"}`}>
                {formatPct(ticker?.change_24h_pct)}
              </span>
              <span className="text-[11px] text-slate-500 font-mono-num hidden sm:inline">
                H ${formatPrice(ticker?.high_24h, ticker?.decimals ?? 2)} · L ${formatPrice(ticker?.low_24h, ticker?.decimals ?? 2)}
              </span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Timeframes */}
          <div className="flex items-center bg-[#070b12] p-0.5 rounded-lg border border-slate-800">
            {TIMEFRAMES.map((tf) => (
              <button
                key={tf}
                type="button"
                onClick={() => onChangeTimeframe(tf)}
                className={`px-2 py-1 rounded-md text-[11px] font-mono-num font-medium transition cursor-pointer ${
                  timeframe === tf
                    ? "bg-cyan-500/20 text-cyan-300"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {tf}
              </button>
            ))}
          </div>

          {/* Indicator Toggles */}
          <div className="flex items-center gap-1 text-[11px]">
            <button
              type="button"
              onClick={() => setShowEma((v) => !v)}
              className={`px-2 py-1 rounded border transition cursor-pointer ${
                showEma
                  ? "bg-cyan-500/15 border-cyan-500/40 text-cyan-300"
                  : "border-slate-800 text-slate-400 hover:text-slate-200"
              }`}
            >
              EMA 20/50
            </button>
            <button
              type="button"
              onClick={() => setShowSupertrend((v) => !v)}
              className={`px-2 py-1 rounded border transition cursor-pointer ${
                showSupertrend
                  ? "bg-emerald-500/15 border-emerald-500/40 text-emerald-300"
                  : "border-slate-800 text-slate-400 hover:text-slate-200"
              }`}
            >
              SuperTrend
            </button>
            <button
              type="button"
              onClick={() => setShowBb((v) => !v)}
              className={`px-2 py-1 rounded border transition cursor-pointer ${
                showBb
                  ? "bg-purple-500/15 border-purple-500/40 text-purple-300"
                  : "border-slate-800 text-slate-400 hover:text-slate-200"
              }`}
            >
              BB
            </button>
            <button
              type="button"
              onClick={() => setShowVwap((v) => !v)}
              className={`px-2 py-1 rounded border transition cursor-pointer ${
                showVwap
                  ? "bg-amber-500/15 border-amber-500/40 text-amber-300"
                  : "border-slate-800 text-slate-400 hover:text-slate-200"
              }`}
            >
              VWAP
            </button>
          </div>
        </div>
      </div>

      {/* Live Quant Indicator Telemetry Strip */}
      {ind && (
        <div className="px-3.5 py-1.5 border-b border-slate-800/60 bg-[#090e18] flex flex-wrap items-center gap-4 text-[11px] font-mono-num">
          <div>
            <span className="text-slate-500">RSI(14) </span>
            <span className={ind.rsi > 70 ? "text-rose-400" : ind.rsi < 30 ? "text-emerald-400" : "text-slate-200"}>
              {ind.rsi.toFixed(1)}
            </span>
          </div>
          <div>
            <span className="text-slate-500">MACD Hist </span>
            <span className={ind.macd_hist >= 0 ? "text-emerald-400" : "text-rose-400"}>
              {ind.macd_hist >= 0 ? "+" : ""}
              {ind.macd_hist.toFixed(2)}
            </span>
          </div>
          <div>
            <span className="text-slate-500">ADX </span>
            <span className="text-slate-200">{ind.adx.toFixed(1)}</span>
          </div>
          <div>
            <span className="text-slate-500">ATR </span>
            <span className="text-slate-200">{formatPrice(ind.atr, ticker?.decimals ?? 2)}</span>
          </div>
          <div>
            <span className="text-slate-500">Z-Score </span>
            <span className={ind.zscore <= -1.5 ? "text-emerald-400" : ind.zscore >= 1.5 ? "text-rose-400" : "text-slate-200"}>
              {ind.zscore.toFixed(2)}
            </span>
          </div>
          <div>
            <span className="text-slate-500">ST </span>
            <span className={ind.supertrend_dir === 1 ? "text-emerald-400" : "text-rose-400"}>
              {ind.supertrend_dir === 1 ? "BULL (+1)" : "BEAR (-1)"}
            </span>
          </div>
          <div>
            <span className="text-slate-500">Vol Ratio </span>
            <span className="text-cyan-300">{ind.vol_ratio.toFixed(2)}x</span>
          </div>
        </div>
      )}

      {/* Chart Canvas */}
      <div ref={containerRef} className="flex-1 min-h-[340px] w-full" />
    </div>
  );
}
