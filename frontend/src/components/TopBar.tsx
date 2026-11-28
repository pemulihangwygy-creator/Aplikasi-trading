import { Activity, AlertTriangle, Bot, Radio, ShieldAlert, Wifi, WifiOff } from "lucide-react";
import { formatPct, formatUsd } from "../lib/format";
import type { FeedStatus, PortfolioSummary, RiskConfig } from "../types/trading";

interface TopBarProps {
  portfolio: PortfolioSummary | null;
  risk: RiskConfig | null;
  feedStatus: FeedStatus | null;
  wsConnected: boolean;
  runningBotsCount: number;
  onTriggerKillSwitch: () => void;
  onResetKillSwitch: () => void;
  onSwitchFeedMode: (mode: "auto" | "ccxt" | "simulated") => void;
}

export function TopBar({
  portfolio,
  risk,
  feedStatus,
  wsConnected,
  runningBotsCount,
  onTriggerKillSwitch,
  onResetKillSwitch,
  onSwitchFeedMode,
}: TopBarProps) {
  const isCcxt = feedStatus?.active_feed_mode?.startsWith("CCXT");

  return (
    <header className="h-14 shrink-0 border-b border-slate-800/90 bg-[#0b101b] px-4 flex items-center justify-between gap-4">
      <div className="flex items-center gap-4 min-w-0">
        <div className="flex items-center gap-2.5 shrink-0">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-cyan-500 to-blue-600 flex items-center justify-center shadow-lg shadow-cyan-500/20">
            <Activity className="w-4 h-4 text-white" />
          </div>
          <div>
            <div className="text-sm font-bold tracking-tight text-white leading-none">
              AETHER<span className="text-cyan-400">QUANT</span>
            </div>
            <div className="text-[10px] text-slate-400 tracking-wider uppercase mt-0.5">
              Algo Terminal v1.0
            </div>
          </div>
        </div>

        <div className="h-6 w-px bg-slate-800 hidden md:block" />

        {/* Feed & Connection Status */}
        <div className="hidden lg:flex items-center gap-2">
          <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[11px] font-medium border ${
              wsConnected
                ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/30"
                : "bg-amber-500/10 text-amber-400 border-amber-500/30"
            }`}
          >
            {wsConnected ? <Wifi className="w-3 h-3" /> : <WifiOff className="w-3 h-3" />}
            {wsConnected ? "WS LIVE" : "RECONNECTING"}
          </span>

          <button
            type="button"
            onClick={() =>
              onSwitchFeedMode(feedStatus?.preference_mode === "simulated" ? "auto" : "simulated")
            }
            title={
              feedStatus?.last_ccxt_error
                ? `Feed Mode (${feedStatus.last_ccxt_error})`
                : "Click to toggle Auto CCXT / Simulated Feed"
            }
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[11px] font-medium border transition ${
              isCcxt
                ? "bg-cyan-500/10 text-cyan-300 border-cyan-500/30 hover:bg-cyan-500/20"
                : "bg-slate-800/80 text-slate-300 border-slate-700 hover:bg-slate-700/80"
            }`}
          >
            <Radio className="w-3 h-3" />
            {isCcxt ? feedStatus?.active_feed_mode : "PAPER SIM FEED"}
          </button>

          {risk?.live_trading_armed ? (
            <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-bold bg-rose-500/20 text-rose-300 border border-rose-500/40 animate-pulse">
              <AlertTriangle className="w-3 h-3" />
              LIVE ARMED
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium bg-slate-800/70 text-slate-400 border border-slate-700/70">
              SAFE MODE
            </span>
          )}
        </div>
      </div>

      {/* Portfolio KPI Strip */}
      <div className="flex items-center gap-5 overflow-x-auto">
        <div className="text-right shrink-0">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Total Equity</div>
          <div className="text-sm font-bold font-mono-num text-white">
            {formatUsd(portfolio?.total_equity_usd)}
          </div>
        </div>

        <div className="text-right shrink-0 hidden sm:block">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Available Cash</div>
          <div className="text-xs font-semibold font-mono-num text-slate-200">
            {formatUsd(portfolio?.cash_available_usd)}
          </div>
        </div>

        <div className="text-right shrink-0 hidden md:block">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Unrealized PnL</div>
          <div
            className={`text-xs font-semibold font-mono-num ${
              (portfolio?.unrealized_pnl_usd ?? 0) >= 0 ? "text-emerald-400" : "text-rose-400"
            }`}
          >
            {formatUsd(portfolio?.unrealized_pnl_usd, true)}
          </div>
        </div>

        <div className="text-right shrink-0 hidden xl:block">
          <div className="text-[10px] uppercase tracking-wider text-slate-400">Daily PnL</div>
          <div
            className={`text-xs font-semibold font-mono-num ${
              (portfolio?.daily_pnl_usd ?? 0) >= 0 ? "text-emerald-400" : "text-rose-400"
            }`}
          >
            {formatUsd(portfolio?.daily_pnl_usd, true)} ({formatPct(portfolio?.daily_pnl_pct)})
          </div>
        </div>

        <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-slate-800/80 border border-slate-700/80 shrink-0">
          <Bot className={`w-3.5 h-3.5 ${runningBotsCount > 0 ? "text-emerald-400" : "text-slate-400"}`} />
          <span className="text-xs font-mono-num text-slate-200">
            {runningBotsCount} <span className="text-slate-400 text-[10px]">ACTIVE</span>
          </span>
        </div>

        {risk?.kill_switch_active ? (
          <button
            type="button"
            onClick={onResetKillSwitch}
            className="px-3 py-1.5 rounded-md bg-amber-500/20 hover:bg-amber-500/30 border border-amber-500/50 text-amber-300 text-xs font-bold flex items-center gap-1.5 shrink-0 transition cursor-pointer"
          >
            <ShieldAlert className="w-3.5 h-3.5" />
            RESET KILL SWITCH
          </button>
        ) : (
          <button
            type="button"
            onClick={onTriggerKillSwitch}
            className="px-3 py-1.5 rounded-md bg-rose-600/20 hover:bg-rose-600/35 border border-rose-500/50 text-rose-300 text-xs font-bold flex items-center gap-1.5 shrink-0 transition cursor-pointer"
            title="Emergency Kill Switch: pauses all bots, cancels all open orders, closes all positions"
          >
            <ShieldAlert className="w-3.5 h-3.5" />
            KILL SWITCH
          </button>
        )}
      </div>
    </header>
  );
}
