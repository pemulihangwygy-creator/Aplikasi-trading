import { AreaSeries, ColorType, createChart, type IChartApi, type ISeriesApi, type Time } from "lightweight-charts";
import { FlaskConical, Play, Rocket } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { formatDateTime, formatPct, formatPrice, formatUsd } from "../lib/format";
import type { BacktestResult, StrategySpec, Ticker } from "../types/trading";

interface BacktestLabProps {
  strategies: StrategySpec[];
  tickers: Ticker[];
  onDeployToBot: (cfg: {
    symbol: string;
    timeframe: string;
    strategy_id: string;
    params: Record<string, number>;
  }) => void;
}

export function BacktestLab({ strategies, tickers, onDeployToBot }: BacktestLabProps) {
  const [symbol, setSymbol] = useState("BTC/USDT");
  const [timeframe, setTimeframe] = useState("5m");
  const [strategyId, setStrategyId] = useState(strategies[0]?.id ?? "ema_supertrend");
  const [candleLimit, setCandleLimit] = useState(240);
  const [initialCapital, setInitialCapital] = useState(10000);
  const [positionSizePct, setPositionSizePct] = useState(90);
  const [slPct, setSlPct] = useState(2.0);
  const [tpPct, setTpPct] = useState(4.5);
  const [tslPct, setTslPct] = useState(1.2);
  const [feeBps, setFeeBps] = useState(8);
  const [slippageBps, setSlippageBps] = useState(2);
  const [allowShort, setAllowShort] = useState(false);
  const [params, setParams] = useState<Record<string, number>>({});

  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<BacktestResult | null>(null);
  const [history, setHistory] = useState<BacktestResult[]>([]);
  const [errorMsg, setErrorMsg] = useState("");

  const chartBoxRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const areaRef = useRef<ISeriesApi<"Area"> | null>(null);

  const selectedStrategy = strategies.find((s) => s.id === strategyId) ?? strategies[0];

  useEffect(() => {
    if (selectedStrategy) {
      setParams({ ...selectedStrategy.default_params });
    }
  }, [strategyId, strategies.length]);

  useEffect(() => {
    api.getBacktestHistory().then((r) => setHistory(r.runs)).catch(() => {});
  }, []);

  useEffect(() => {
    const el = chartBoxRef.current;
    if (!el) return;
    const chart = createChart(el, {
      layout: {
        background: { type: ColorType.Solid, color: "#0b101b" },
        textColor: "#94a3b8",
        fontFamily: "JetBrains Mono, ui-monospace, monospace",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: "rgba(30, 41, 59, 0.4)" },
        horzLines: { color: "rgba(30, 41, 59, 0.4)" },
      },
      rightPriceScale: { borderColor: "#1e293b" },
      timeScale: { borderColor: "#1e293b", timeVisible: true },
      width: el.clientWidth,
      height: 240,
    });
    const area = chart.addSeries(AreaSeries, {
      lineColor: "#22d3ee",
      topColor: "rgba(34, 211, 238, 0.28)",
      bottomColor: "rgba(34, 211, 238, 0.02)",
      lineWidth: 2,
    });
    chartRef.current = chart;
    areaRef.current = area;

    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        if (entry.contentRect.width > 0) {
          chart.applyOptions({ width: entry.contentRect.width });
        }
      }
    });
    ro.observe(el);
    return () => {
      ro.disconnect();
      chart.remove();
    };
  }, []);

  useEffect(() => {
    if (!result?.equity_curve || !areaRef.current) return;
    const pts = result.equity_curve.map((pt, idx) => {
      const parsed = Math.floor(new Date(pt.timestamp).getTime() / 1000);
      const t = (Number.isNaN(parsed) ? 1700000000 + idx * 300 : parsed) as Time;
      return { time: t, value: pt.equity };
    });
    // Ensure strictly ascending unique timestamps for lightweight-charts
    const unique: Array<{ time: Time; value: number }> = [];
    let lastT = -1;
    for (const p of pts) {
      const cur = Number(p.time);
      const safeT = cur > lastT ? cur : lastT + 1;
      lastT = safeT;
      unique.push({ time: safeT as Time, value: p.value });
    }
    areaRef.current.setData(unique);
    chartRef.current?.timeScale().fitContent();
  }, [result]);

  const handleRun = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg("");
    setRunning(true);
    try {
      const res = await api.runBacktest({
        symbol,
        timeframe,
        strategy_id: strategyId,
        candle_limit: candleLimit,
        initial_capital_usd: initialCapital,
        position_size_pct: positionSizePct,
        leverage: 1,
        stop_loss_pct: slPct,
        take_profit_pct: tpPct,
        trailing_stop_pct: tslPct,
        fee_bps: feeBps,
        slippage_bps: slippageBps,
        allow_short: allowShort,
        params,
      });
      setResult(res);
      const hist = await api.getBacktestHistory();
      setHistory(hist.runs);
    } catch (err) {
      setErrorMsg((err as Error).message);
    } finally {
      setRunning(false);
    }
  };

  const loadRun = async (id: string) => {
    try {
      const detail = await api.getBacktestDetail(id);
      setResult(detail);
    } catch {
      // ignore
    }
  };

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 h-full">
      {/* Left Config Panel */}
      <div className="xl:col-span-4 bg-[#0b101b] border border-slate-800/90 rounded-xl p-4 flex flex-col gap-3 overflow-y-auto">
        <div className="flex items-center gap-2 border-b border-slate-800 pb-2.5">
          <FlaskConical className="w-4 h-4 text-cyan-400" />
          <h2 className="text-sm font-bold text-white">Quantitative Backtest Lab</h2>
        </div>

        <form onSubmit={handleRun} className="space-y-3 text-xs">
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">Symbol</label>
              <select
                value={symbol}
                onChange={(e) => setSymbol(e.target.value)}
                className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2 py-1.5 text-white"
              >
                {tickers.map((t) => (
                  <option key={t.symbol} value={t.symbol}>
                    {t.symbol}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">Timeframe</label>
              <select
                value={timeframe}
                onChange={(e) => setTimeframe(e.target.value)}
                className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2 py-1.5 text-white"
              >
                {["1m", "5m", "15m", "1h", "4h", "1d"].map((tf) => (
                  <option key={tf} value={tf}>
                    {tf}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="text-[10px] uppercase text-slate-400 block mb-1">Strategy</label>
            <select
              value={strategyId}
              onChange={(e) => setStrategyId(e.target.value)}
              className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2 py-1.5 text-white"
            >
              {strategies.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>

          {selectedStrategy && (
            <div className="bg-[#070b12] border border-slate-800 rounded-lg p-2.5 grid grid-cols-2 gap-2">
              {selectedStrategy.param_schema.map((f) => (
                <div key={f.key}>
                  <label className="text-[10px] text-slate-400 block mb-0.5">{f.label}</label>
                  <input
                    type="number"
                    step={f.type === "float" ? "0.1" : "1"}
                    value={params[f.key] ?? selectedStrategy.default_params[f.key] ?? 0}
                    onChange={(e) =>
                      setParams((prev) => ({ ...prev, [f.key]: Number(e.target.value) }))
                    }
                    className="w-full bg-[#0b101b] border border-slate-700 rounded px-2 py-1 font-mono-num text-white"
                  />
                </div>
              ))}
            </div>
          )}

          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="text-[10px] text-slate-400 block mb-1">Capital ($)</label>
              <input
                type="number"
                value={initialCapital}
                onChange={(e) => setInitialCapital(Number(e.target.value))}
                className="w-full bg-[#070b12] border border-slate-700 rounded px-2 py-1.5 font-mono-num text-white"
              />
            </div>
            <div>
              <label className="text-[10px] text-slate-400 block mb-1">Size %</label>
              <input
                type="number"
                min={10}
                max={100}
                value={positionSizePct}
                onChange={(e) => setPositionSizePct(Number(e.target.value))}
                className="w-full bg-[#070b12] border border-slate-700 rounded px-2 py-1.5 font-mono-num text-white"
              />
            </div>
            <div>
              <label className="text-[10px] text-slate-400 block mb-1">Candles</label>
              <input
                type="number"
                min={60}
                max={500}
                value={candleLimit}
                onChange={(e) => setCandleLimit(Number(e.target.value))}
                className="w-full bg-[#070b12] border border-slate-700 rounded px-2 py-1.5 font-mono-num text-white"
              />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="text-[10px] text-slate-400 block mb-1">SL %</label>
              <input
                type="number"
                step="0.1"
                value={slPct}
                onChange={(e) => setSlPct(Number(e.target.value))}
                className="w-full bg-[#070b12] border border-slate-700 rounded px-2 py-1.5 font-mono-num text-white"
              />
            </div>
            <div>
              <label className="text-[10px] text-slate-400 block mb-1">TP %</label>
              <input
                type="number"
                step="0.1"
                value={tpPct}
                onChange={(e) => setTpPct(Number(e.target.value))}
                className="w-full bg-[#070b12] border border-slate-700 rounded px-2 py-1.5 font-mono-num text-white"
              />
            </div>
            <div>
              <label className="text-[10px] text-slate-400 block mb-1">Trail %</label>
              <input
                type="number"
                step="0.1"
                value={tslPct}
                onChange={(e) => setTslPct(Number(e.target.value))}
                className="w-full bg-[#070b12] border border-slate-700 rounded px-2 py-1.5 font-mono-num text-white"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-[10px] text-slate-400 block mb-1">Fee (bps)</label>
              <input
                type="number"
                value={feeBps}
                onChange={(e) => setFeeBps(Number(e.target.value))}
                className="w-full bg-[#070b12] border border-slate-700 rounded px-2 py-1.5 font-mono-num text-white"
              />
            </div>
            <div>
              <label className="text-[10px] text-slate-400 block mb-1">Slippage (bps)</label>
              <input
                type="number"
                value={slippageBps}
                onChange={(e) => setSlippageBps(Number(e.target.value))}
                className="w-full bg-[#070b12] border border-slate-700 rounded px-2 py-1.5 font-mono-num text-white"
              />
            </div>
          </div>

          <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={allowShort}
              onChange={(e) => setAllowShort(e.target.checked)}
              className="accent-cyan-500"
            />
            Allow Short Signals (Futures / Margin simulation)
          </label>

          {errorMsg && (
            <div className="p-2 rounded bg-rose-500/15 border border-rose-500/40 text-rose-300 text-[11px]">
              {errorMsg}
            </div>
          )}

          <button
            type="submit"
            disabled={running}
            className="w-full py-2.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold flex items-center justify-center gap-1.5 cursor-pointer"
          >
            <Play className="w-4 h-4" />
            {running ? "Running Simulation..." : "Execute Backtest"}
          </button>
        </form>

        {/* Recent Backtest Runs */}
        {history.length > 0 && (
          <div className="pt-2 border-t border-slate-800 space-y-1.5">
            <div className="text-[10px] uppercase text-slate-400 font-semibold">Saved Runs</div>
            <div className="space-y-1 max-h-40 overflow-y-auto">
              {history.slice(0, 8).map((r) => (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => loadRun(r.id)}
                  className="w-full text-left px-2.5 py-1.5 rounded bg-[#070b12] hover:bg-slate-800/80 border border-slate-800 flex items-center justify-between text-[11px] cursor-pointer"
                >
                  <div>
                    <div className="font-semibold text-slate-200">
                      {r.symbol} ({r.timeframe})
                    </div>
                    <div className="text-[10px] text-slate-500">{r.strategy_id}</div>
                  </div>
                  <div className="text-right font-mono-num">
                    <div className={r.total_return_pct >= 0 ? "text-emerald-400" : "text-rose-400"}>
                      {formatPct(r.total_return_pct)}
                    </div>
                    <div className="text-[10px] text-slate-500">Sharpe {r.sharpe_ratio}</div>
                  </div>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Right Analytics & Equity Curve */}
      <div className="xl:col-span-8 flex flex-col gap-3 overflow-y-auto">
        <div className="bg-[#0b101b] border border-slate-800/90 rounded-xl p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <div>
              <h3 className="text-sm font-bold text-white">
                {result
                  ? `${result.symbol} · ${result.strategy_id} (${result.timeframe})`
                  : "Walk-Forward Equity Curve Simulation"}
              </h3>
              <p className="text-xs text-slate-400">
                Zero-lookahead bar-by-bar execution with intra-bar SL/TP & slippage modeling
              </p>
            </div>
            {result && (
              <button
                type="button"
                onClick={() =>
                  onDeployToBot({
                    symbol: result.symbol,
                    timeframe: result.timeframe,
                    strategy_id: result.strategy_id,
                    params: result.params,
                  })
                }
                className="px-3 py-1.5 rounded-lg bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-500/40 text-emerald-300 text-xs font-bold flex items-center gap-1.5 cursor-pointer"
              >
                <Rocket className="w-3.5 h-3.5" />
                Deploy to Live Bot
              </button>
            )}
          </div>

          <div ref={chartBoxRef} className="w-full h-[240px]" />

          {result && (
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5 mt-4 font-mono-num">
              <div className="bg-[#070b12] border border-slate-800 rounded-lg p-2.5">
                <div className="text-[10px] text-slate-500 uppercase">Total Return</div>
                <div
                  className={`text-sm font-bold ${
                    result.total_return_pct >= 0 ? "text-emerald-400" : "text-rose-400"
                  }`}
                >
                  {formatPct(result.total_return_pct)}
                </div>
                <div className="text-[10px] text-slate-400">{formatUsd(result.final_equity_usd)}</div>
              </div>

              <div className="bg-[#070b12] border border-slate-800 rounded-lg p-2.5">
                <div className="text-[10px] text-slate-500 uppercase">Sharpe / Sortino</div>
                <div className="text-sm font-bold text-cyan-300">
                  {result.sharpe_ratio.toFixed(2)} / {result.sortino_ratio.toFixed(2)}
                </div>
                <div className="text-[10px] text-slate-400">Calmar {result.calmar_ratio.toFixed(2)}</div>
              </div>

              <div className="bg-[#070b12] border border-slate-800 rounded-lg p-2.5">
                <div className="text-[10px] text-slate-500 uppercase">Max Drawdown</div>
                <div className="text-sm font-bold text-rose-400">-{result.max_drawdown_pct.toFixed(2)}%</div>
                <div className="text-[10px] text-slate-400">
                  {formatUsd(result.metrics?.max_drawdown_usd)}
                </div>
              </div>

              <div className="bg-[#070b12] border border-slate-800 rounded-lg p-2.5">
                <div className="text-[10px] text-slate-500 uppercase">Win Rate</div>
                <div className="text-sm font-bold text-white">{result.win_rate_pct.toFixed(1)}%</div>
                <div className="text-[10px] text-slate-400">{result.total_trades} trades</div>
              </div>

              <div className="bg-[#070b12] border border-slate-800 rounded-lg p-2.5">
                <div className="text-[10px] text-slate-500 uppercase">Profit Factor</div>
                <div className="text-sm font-bold text-emerald-300">{result.profit_factor.toFixed(2)}</div>
                <div className="text-[10px] text-slate-400">
                  Exp {formatUsd(result.metrics?.expectancy_usd, true)}
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Simulated Trade Ledger */}
        {result?.trades && (
          <div className="bg-[#0b101b] border border-slate-800/90 rounded-xl overflow-hidden flex-1 min-h-[240px]">
            <div className="px-4 py-2.5 border-b border-slate-800 text-xs font-bold text-white">
              Simulated Trade Ledger ({result.trades.length})
            </div>
            <div className="overflow-auto max-h-[320px]">
              <table className="w-full text-xs text-left">
                <thead className="text-[10px] uppercase text-slate-500 bg-[#090e18] border-b border-slate-800 sticky top-0">
                  <tr>
                    <th className="py-2 px-3">Side</th>
                    <th className="py-2 px-3">Entry Time</th>
                    <th className="py-2 px-3 text-right">Entry</th>
                    <th className="py-2 px-3 text-right">Exit</th>
                    <th className="py-2 px-3">Exit Reason</th>
                    <th className="py-2 px-3 text-right">Net PnL</th>
                    <th className="py-2 px-3 text-right">Return</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/50 font-mono-num">
                  {result.trades.map((tr, i) => (
                    <tr key={i} className="hover:bg-slate-800/30">
                      <td className="py-1.5 px-3">
                        <span
                          className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                            tr.side === "LONG"
                              ? "bg-emerald-500/15 text-emerald-400"
                              : "bg-rose-500/15 text-rose-400"
                          }`}
                        >
                          {tr.side}
                        </span>
                      </td>
                      <td className="py-1.5 px-3 text-slate-400 text-[11px]">
                        {formatDateTime(tr.entry_time)}
                      </td>
                      <td className="py-1.5 px-3 text-right text-slate-200">${formatPrice(tr.entry_price)}</td>
                      <td className="py-1.5 px-3 text-right text-slate-200">${formatPrice(tr.exit_price)}</td>
                      <td className="py-1.5 px-3 text-[11px] text-cyan-300">{tr.exit_reason}</td>
                      <td
                        className={`py-1.5 px-3 text-right font-semibold ${
                          tr.net_pnl_usd >= 0 ? "text-emerald-400" : "text-rose-400"
                        }`}
                      >
                        {formatUsd(tr.net_pnl_usd, true)}
                      </td>
                      <td
                        className={`py-1.5 px-3 text-right ${
                          tr.return_pct >= 0 ? "text-emerald-400" : "text-rose-400"
                        }`}
                      >
                        {formatPct(tr.return_pct)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
