import { Cpu, Pause, Play, Plus, Square, Trash2, Zap } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { formatTimeShort, formatUsd } from "../lib/format";
import type { Bot, ExchangeAccount, ExecutionMode, StrategySpec, Ticker } from "../types/trading";

interface BotCommandCenterProps {
  bots: Bot[];
  strategies: StrategySpec[];
  tickers: Ticker[];
  accounts: ExchangeAccount[];
  prefillBot?: {
    symbol: string;
    timeframe: string;
    strategy_id: string;
    params: Record<string, number>;
  } | null;
  onRefresh: () => void;
}

export function BotCommandCenter({
  bots,
  strategies,
  tickers,
  accounts,
  prefillBot,
  onRefresh,
}: BotCommandCenterProps) {
  const [name, setName] = useState("Alpha Momentum Bot");
  const [symbol, setSymbol] = useState("BTC/USDT");
  const [timeframe, setTimeframe] = useState("5m");
  const [strategyId, setStrategyId] = useState(strategies[0]?.id ?? "ema_supertrend");
  const [executionMode, setExecutionMode] = useState<ExecutionMode>("paper");
  const [exchangeAccountId, setExchangeAccountId] = useState<string>("");
  const [allocationUsd, setAllocationUsd] = useState(5000);
  const [leverage, setLeverage] = useState(1);
  const [slPct, setSlPct] = useState(2.0);
  const [tpPct, setTpPct] = useState(4.5);
  const [tslPct, setTslPct] = useState(1.2);
  const [pollSec, setPollSec] = useState(5);
  const [params, setParams] = useState<Record<string, number>>({});
  const [creating, setCreating] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);

  const selectedStrategy = strategies.find((s) => s.id === strategyId) ?? strategies[0];

  useEffect(() => {
    if (selectedStrategy) {
      setParams({ ...selectedStrategy.default_params });
    }
  }, [strategyId, strategies.length]);

  useEffect(() => {
    if (prefillBot) {
      setSymbol(prefillBot.symbol);
      setTimeframe(prefillBot.timeframe);
      setStrategyId(prefillBot.strategy_id);
      setParams({ ...prefillBot.params });
      setName(`${prefillBot.symbol.split("/")[0]} ${prefillBot.strategy_id.toUpperCase()} Bot`);
    }
  }, [prefillBot]);

  const matchingAccounts = accounts.filter((a) =>
    executionMode === "testnet" ? a.is_testnet : executionMode === "live" ? !a.is_testnet : false
  );

  useEffect(() => {
    setExchangeAccountId(matchingAccounts[0]?.id ?? "");
  }, [executionMode, accounts]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg("");
    setCreating(true);
    try {
      await api.createBot({
        name,
        symbol,
        timeframe,
        strategy_id: strategyId,
        execution_mode: executionMode,
        exchange_account_id: executionMode === "paper" ? undefined : exchangeAccountId || undefined,
        allocation_usd: allocationUsd,
        leverage,
        stop_loss_pct: slPct,
        take_profit_pct: tpPct,
        trailing_stop_pct: tslPct,
        poll_interval_sec: pollSec,
        params,
      });
      onRefresh();
    } catch (err) {
      setErrorMsg((err as Error).message);
    } finally {
      setCreating(false);
    }
  };

  const runAction = async (id: string, action: "start" | "pause" | "stop" | "tick" | "delete") => {
    setBusyId(id);
    try {
      if (action === "start") await api.startBot(id);
      else if (action === "pause") await api.pauseBot(id);
      else if (action === "stop") await api.stopBot(id);
      else if (action === "tick") await api.tickBot(id);
      else if (action === "delete") await api.deleteBot(id);
      onRefresh();
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 h-full">
      {/* Left: Create Autonomous Bot Builder */}
      <div className="xl:col-span-4 bg-[#0b101b] border border-slate-800/90 rounded-xl p-4 flex flex-col gap-3 overflow-y-auto">
        <div className="flex items-center gap-2 border-b border-slate-800 pb-2.5">
          <Cpu className="w-4 h-4 text-cyan-400" />
          <h2 className="text-sm font-bold text-white">Deploy Autonomous Bot</h2>
        </div>

        <form onSubmit={handleCreate} className="space-y-3 text-xs">
          <div>
            <label className="text-[10px] uppercase text-slate-400 block mb-1">Bot Name</label>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2.5 py-1.5 text-white focus:outline-none focus:border-cyan-500"
            />
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">Market Pair</label>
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
            <label className="text-[10px] uppercase text-slate-400 block mb-1">Algorithmic Strategy</label>
            <select
              value={strategyId}
              onChange={(e) => setStrategyId(e.target.value)}
              className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2 py-1.5 text-white"
            >
              {strategies.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} ({s.category})
                </option>
              ))}
            </select>
            {selectedStrategy && (
              <p className="text-[11px] text-slate-400 mt-1.5 leading-relaxed">
                {selectedStrategy.description}
              </p>
            )}
          </div>

          {/* Dynamic Hyper-Parameters */}
          {selectedStrategy && selectedStrategy.param_schema.length > 0 && (
            <div className="bg-[#070b12] border border-slate-800 rounded-lg p-2.5 space-y-2">
              <div className="text-[10px] uppercase tracking-wider text-cyan-400 font-semibold">
                Strategy Hyper-Parameters
              </div>
              <div className="grid grid-cols-2 gap-2">
                {selectedStrategy.param_schema.map((field) => (
                  <div key={field.key}>
                    <label className="text-[10px] text-slate-400 block mb-0.5">{field.label}</label>
                    <input
                      type="number"
                      step={field.type === "float" ? "0.1" : "1"}
                      min={field.min}
                      max={field.max}
                      value={params[field.key] ?? selectedStrategy.default_params[field.key] ?? 0}
                      onChange={(e) =>
                        setParams((prev) => ({
                          ...prev,
                          [field.key]: Number(e.target.value),
                        }))
                      }
                      className="w-full bg-[#0b101b] border border-slate-700 rounded px-2 py-1 text-xs font-mono-num text-white"
                    />
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">Allocation ($)</label>
              <input
                type="number"
                min={50}
                value={allocationUsd}
                onChange={(e) => setAllocationUsd(Number(e.target.value))}
                className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2 py-1.5 font-mono-num text-white"
              />
            </div>
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">Leverage</label>
              <input
                type="number"
                min={1}
                max={20}
                value={leverage}
                onChange={(e) => setLeverage(Number(e.target.value))}
                className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2 py-1.5 font-mono-num text-white"
              />
            </div>
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">Poll (sec)</label>
              <input
                type="number"
                min={2}
                max={300}
                value={pollSec}
                onChange={(e) => setPollSec(Number(e.target.value))}
                className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2 py-1.5 font-mono-num text-white"
              />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="text-[10px] text-slate-400 block mb-1">Stop Loss %</label>
              <input
                type="number"
                step="0.1"
                min={0}
                value={slPct}
                onChange={(e) => setSlPct(Number(e.target.value))}
                className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2 py-1.5 font-mono-num text-white"
              />
            </div>
            <div>
              <label className="text-[10px] text-slate-400 block mb-1">Take Profit %</label>
              <input
                type="number"
                step="0.1"
                min={0}
                value={tpPct}
                onChange={(e) => setTpPct(Number(e.target.value))}
                className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2 py-1.5 font-mono-num text-white"
              />
            </div>
            <div>
              <label className="text-[10px] text-slate-400 block mb-1">Trailing SL %</label>
              <input
                type="number"
                step="0.1"
                min={0}
                value={tslPct}
                onChange={(e) => setTslPct(Number(e.target.value))}
                className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2 py-1.5 font-mono-num text-white"
              />
            </div>
          </div>

          <div>
            <label className="text-[10px] uppercase text-slate-400 block mb-1">Execution Engine</label>
            <div className="grid grid-cols-3 gap-1">
              {(["paper", "testnet", "live"] as ExecutionMode[]).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setExecutionMode(m)}
                  className={`py-1.5 rounded border uppercase font-semibold cursor-pointer ${
                    executionMode === m
                      ? "bg-cyan-500/20 border-cyan-500/40 text-cyan-300"
                      : "bg-[#070b12] border-slate-800 text-slate-400"
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>
          </div>

          {executionMode !== "paper" && (
            <select
              value={exchangeAccountId}
              onChange={(e) => setExchangeAccountId(e.target.value)}
              className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2.5 py-1.5 text-white"
            >
              {matchingAccounts.length === 0 ? (
                <option value="">No {executionMode.toUpperCase()} account in Vault</option>
              ) : (
                matchingAccounts.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.label} ({a.exchange_id.toUpperCase()})
                  </option>
                ))
              )}
            </select>
          )}

          {errorMsg && (
            <div className="p-2 rounded bg-rose-500/15 border border-rose-500/40 text-rose-300 text-[11px]">
              {errorMsg}
            </div>
          )}

          <button
            type="submit"
            disabled={creating}
            className="w-full py-2.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold flex items-center justify-center gap-1.5 cursor-pointer transition"
          >
            <Plus className="w-4 h-4" />
            {creating ? "Deploying Bot..." : "Create Autonomous Bot"}
          </button>
        </form>
      </div>

      {/* Right: Bot Fleet Grid */}
      <div className="xl:col-span-8 flex flex-col gap-3 overflow-y-auto">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-bold text-white">Active Algorithmic Bot Fleet</h2>
            <p className="text-xs text-slate-400">
              Real AsyncIO strategy evaluators polling market candles & executing risk-guarded orders
            </p>
          </div>
          <span className="text-xs font-mono-num text-slate-400">{bots.length} Configured</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {bots.map((b) => {
            const running = b.status === "RUNNING";
            const scorePct = Math.max(0, Math.min(100, (b.last_score + 100) / 2));
            return (
              <div
                key={b.id}
                className={`bg-[#0b101b] border rounded-xl p-4 flex flex-col gap-3 transition ${
                  running ? "border-emerald-500/40 shadow-lg shadow-emerald-500/5" : "border-slate-800/90"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-bold text-white">{b.name}</span>
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-bold uppercase ${
                          running
                            ? "bg-emerald-500/20 text-emerald-300 animate-pulse"
                            : b.status === "PAUSED"
                            ? "bg-amber-500/20 text-amber-300"
                            : "bg-slate-800 text-slate-400"
                        }`}
                      >
                        {b.status}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-400 mt-0.5 font-mono-num">
                      {b.symbol} · {b.timeframe} · {b.strategy_id} ·{" "}
                      <span className="uppercase text-cyan-400">{b.execution_mode}</span>
                    </div>
                  </div>

                  <div
                    className={`px-2 py-1 rounded text-[11px] font-mono-num font-bold ${
                      b.last_signal === "BUY"
                        ? "bg-emerald-500/20 text-emerald-300"
                        : b.last_signal === "SELL"
                        ? "bg-rose-500/20 text-rose-300"
                        : "bg-slate-800 text-slate-300"
                    }`}
                  >
                    {b.last_signal} ({b.last_score > 0 ? "+" : ""}
                    {b.last_score.toFixed(0)})
                  </div>
                </div>

                {/* Alpha Score Meter */}
                <div>
                  <div className="flex justify-between text-[10px] font-mono-num text-slate-500 mb-1">
                    <span>BEAR (-100)</span>
                    <span>ALPHA CONVICTION</span>
                    <span>BULL (+100)</span>
                  </div>
                  <div className="h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
                    <div
                      className={`h-full transition-all ${
                        b.last_score >= 25
                          ? "bg-emerald-400"
                          : b.last_score <= -25
                          ? "bg-rose-400"
                          : "bg-cyan-400"
                      }`}
                      style={{ width: `${scorePct}%` }}
                    />
                  </div>
                </div>

                {/* Stats Grid */}
                <div className="grid grid-cols-4 gap-2 bg-[#070b12] border border-slate-800/80 rounded-lg p-2 text-[11px] font-mono-num">
                  <div>
                    <div className="text-[9px] text-slate-500 uppercase">Alloc</div>
                    <div className="text-slate-200">{formatUsd(b.allocation_usd)}</div>
                  </div>
                  <div>
                    <div className="text-[9px] text-slate-500 uppercase">Trades</div>
                    <div className="text-slate-200">{b.total_trades}</div>
                  </div>
                  <div>
                    <div className="text-[9px] text-slate-500 uppercase">Win Rate</div>
                    <div className="text-slate-200">{b.win_rate_pct.toFixed(1)}%</div>
                  </div>
                  <div>
                    <div className="text-[9px] text-slate-500 uppercase">Realized PnL</div>
                    <div className={b.realized_pnl_usd >= 0 ? "text-emerald-400 font-bold" : "text-rose-400 font-bold"}>
                      {formatUsd(b.realized_pnl_usd, true)}
                    </div>
                  </div>
                </div>

                {/* Live Brain Telemetry Reason */}
                <div className="text-[11px] text-slate-300 bg-slate-900/70 border border-slate-800 rounded-lg px-2.5 py-2 leading-snug">
                  <span className="text-cyan-400 font-semibold">Brain: </span>
                  {b.last_reason}
                  {b.last_tick_at && (
                    <span className="text-slate-500 font-mono-num ml-1.5">
                      @{formatTimeShort(b.last_tick_at)}
                    </span>
                  )}
                </div>

                {/* Action Controls */}
                <div className="flex items-center gap-1.5 pt-1">
                  {!running ? (
                    <button
                      type="button"
                      disabled={busyId === b.id}
                      onClick={() => runAction(b.id, "start")}
                      className="flex-1 py-1.5 rounded-lg bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-500/40 text-emerald-300 text-xs font-semibold flex items-center justify-center gap-1 cursor-pointer"
                    >
                      <Play className="w-3.5 h-3.5" /> Start
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={busyId === b.id}
                      onClick={() => runAction(b.id, "pause")}
                      className="flex-1 py-1.5 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 border border-amber-500/40 text-amber-300 text-xs font-semibold flex items-center justify-center gap-1 cursor-pointer"
                    >
                      <Pause className="w-3.5 h-3.5" /> Pause
                    </button>
                  )}

                  <button
                    type="button"
                    disabled={busyId === b.id}
                    onClick={() => runAction(b.id, "tick")}
                    title="Force evaluate strategy signal right now"
                    className="px-2.5 py-1.5 rounded-lg bg-cyan-500/15 hover:bg-cyan-500/30 border border-cyan-500/40 text-cyan-300 text-xs font-semibold flex items-center gap-1 cursor-pointer"
                  >
                    <Zap className="w-3.5 h-3.5" /> Tick
                  </button>

                  <button
                    type="button"
                    disabled={busyId === b.id}
                    onClick={() => runAction(b.id, "stop")}
                    title="Stop & reset bot runtime state"
                    className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs flex items-center cursor-pointer"
                  >
                    <Square className="w-3.5 h-3.5" />
                  </button>

                  <button
                    type="button"
                    disabled={busyId === b.id}
                    onClick={() => runAction(b.id, "delete")}
                    title="Delete bot"
                    className="px-2.5 py-1.5 rounded-lg bg-rose-500/10 hover:bg-rose-500/25 text-rose-400 text-xs flex items-center cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
