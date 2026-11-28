import { AreaSeries, ColorType, createChart, type IChartApi, type ISeriesApi, type Time } from "lightweight-charts";
import { AlertOctagon, Lock, RefreshCw, ShieldCheck, Unlock } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { formatPct, formatUsd } from "../lib/format";
import type { EquitySnapshotPoint, PortfolioSummary, RiskConfig } from "../types/trading";

interface RiskPortfolioViewProps {
  portfolio: PortfolioSummary | null;
  equityHistory: EquitySnapshotPoint[];
  risk: RiskConfig | null;
  onRefresh: () => void;
}

export function RiskPortfolioView({
  portfolio,
  equityHistory,
  risk,
  onRefresh,
}: RiskPortfolioViewProps) {
  const [form, setForm] = useState({
    max_risk_per_trade_pct: 2.0,
    max_position_size_pct: 25.0,
    max_open_positions: 8,
    max_daily_loss_pct: 5.0,
    max_total_drawdown_pct: 15.0,
    require_stop_loss: false,
    default_stop_loss_pct: 2.0,
    default_take_profit_pct: 4.5,
  });
  const [armPhrase, setArmPhrase] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [saving, setSaving] = useState(false);

  const chartBoxRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const areaRef = useRef<ISeriesApi<"Area"> | null>(null);

  useEffect(() => {
    if (risk) {
      setForm({
        max_risk_per_trade_pct: risk.max_risk_per_trade_pct,
        max_position_size_pct: risk.max_position_size_pct,
        max_open_positions: risk.max_open_positions,
        max_daily_loss_pct: risk.max_daily_loss_pct,
        max_total_drawdown_pct: risk.max_total_drawdown_pct,
        require_stop_loss: risk.require_stop_loss,
        default_stop_loss_pct: risk.default_stop_loss_pct,
        default_take_profit_pct: risk.default_take_profit_pct,
      });
    }
  }, [risk]);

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
      height: 220,
    });
    const area = chart.addSeries(AreaSeries, {
      lineColor: "#10b981",
      topColor: "rgba(16, 185, 129, 0.28)",
      bottomColor: "rgba(16, 185, 129, 0.02)",
      lineWidth: 2,
    });
    chartRef.current = chart;
    areaRef.current = area;
    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        if (entry.contentRect.width > 0) chart.applyOptions({ width: entry.contentRect.width });
      }
    });
    ro.observe(el);
    return () => {
      ro.disconnect();
      chart.remove();
    };
  }, []);

  useEffect(() => {
    if (!areaRef.current || equityHistory.length === 0) return;
    const unique: Array<{ time: Time; value: number }> = [];
    let lastT = -1;
    for (const pt of equityHistory) {
      const ts = Math.floor(new Date(pt.timestamp).getTime() / 1000);
      const safe = ts > lastT ? ts : lastT + 1;
      lastT = safe;
      unique.push({ time: safe as Time, value: pt.total_equity_usd });
    }
    areaRef.current.setData(unique);
    chartRef.current?.timeScale().fitContent();
  }, [equityHistory]);

  const handleSaveRisk = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setMsg(null);
    try {
      await api.updateRiskConfig(form);
      setMsg({ ok: true, text: "Risk guardrails updated and active across all manual & bot orders." });
      onRefresh();
    } catch (err) {
      setMsg({ ok: false, text: (err as Error).message });
    } finally {
      setSaving(false);
    }
  };

  const handleToggleLiveArm = async () => {
    setMsg(null);
    try {
      const targetArm = !(risk?.live_trading_armed ?? false);
      await api.armLiveTrading(targetArm, armPhrase);
      setArmPhrase("");
      setMsg({
        ok: true,
        text: targetArm
          ? "LIVE EXCHANGE ORDERS ARMED — Real capital execution enabled."
          : "Live execution disarmed safely.",
      });
      onRefresh();
    } catch (err) {
      setMsg({ ok: false, text: (err as Error).message });
    }
  };

  const handleResetPaper = async () => {
    await api.resetPaperAccount();
    setMsg({ ok: true, text: "Paper trading account reset cleanly to $100,000.00." });
    onRefresh();
  };

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 h-full overflow-y-auto">
      {/* Portfolio Equity & Metrics */}
      <div className="xl:col-span-7 flex flex-col gap-4">
        <div className="bg-[#0b101b] border border-slate-800/90 rounded-xl p-4">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h2 className="text-sm font-bold text-white">Portfolio Equity Curve</h2>
              <p className="text-xs text-slate-400">Real-time mark-to-market equity snapshots</p>
            </div>
            <button
              type="button"
              onClick={handleResetPaper}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 flex items-center gap-1.5 cursor-pointer"
            >
              <RefreshCw className="w-3.5 h-3.5" /> Reset Paper ($100k)
            </button>
          </div>

          <div ref={chartBoxRef} className="w-full h-[220px]" />

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-4 font-mono-num">
            <div className="bg-[#070b12] border border-slate-800 rounded-lg p-3">
              <div className="text-[10px] text-slate-500 uppercase">Total Equity</div>
              <div className="text-base font-bold text-white">{formatUsd(portfolio?.total_equity_usd)}</div>
              <div
                className={`text-[11px] ${
                  (portfolio?.total_return_pct ?? 0) >= 0 ? "text-emerald-400" : "text-rose-400"
                }`}
              >
                {formatPct(portfolio?.total_return_pct)} all-time
              </div>
            </div>

            <div className="bg-[#070b12] border border-slate-800 rounded-lg p-3">
              <div className="text-[10px] text-slate-500 uppercase">Realized PnL</div>
              <div
                className={`text-base font-bold ${
                  (portfolio?.realized_pnl_usd ?? 0) >= 0 ? "text-emerald-400" : "text-rose-400"
                }`}
              >
                {formatUsd(portfolio?.realized_pnl_usd, true)}
              </div>
              <div className="text-[11px] text-slate-400">
                Fees {formatUsd(portfolio?.total_fees_usd)}
              </div>
            </div>

            <div className="bg-[#070b12] border border-slate-800 rounded-lg p-3">
              <div className="text-[10px] text-slate-500 uppercase">Win Rate</div>
              <div className="text-base font-bold text-cyan-300">
                {(portfolio?.win_rate_pct ?? 0).toFixed(1)}%
              </div>
              <div className="text-[11px] text-slate-400">{portfolio?.total_trades ?? 0} total fills</div>
            </div>

            <div className="bg-[#070b12] border border-slate-800 rounded-lg p-3">
              <div className="text-[10px] text-slate-500 uppercase">Locked Margin</div>
              <div className="text-base font-bold text-white">
                {formatUsd(portfolio?.locked_margin_usd)}
              </div>
              <div className="text-[11px] text-slate-400">
                Peak {formatUsd(portfolio?.peak_equity_usd)}
              </div>
            </div>
          </div>
        </div>

        {/* Live Trading Arm Safety Lock */}
        <div
          className={`border rounded-xl p-4 ${
            risk?.live_trading_armed
              ? "bg-rose-950/20 border-rose-500/40"
              : "bg-[#0b101b] border-slate-800/90"
          }`}
        >
          <div className="flex items-start justify-between gap-4">
            <div className="flex items-start gap-3">
              {risk?.live_trading_armed ? (
                <Unlock className="w-5 h-5 text-rose-400 shrink-0 mt-0.5" />
              ) : (
                <Lock className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5" />
              )}
              <div>
                <h3 className="text-sm font-bold text-white">
                  Live Exchange Execution Lock:{" "}
                  <span className={risk?.live_trading_armed ? "text-rose-400" : "text-emerald-400"}>
                    {risk?.live_trading_armed ? "ARMED (REAL FUNDS)" : "DISARMED (SAFE)"}
                  </span>
                </h3>
                <p className="text-xs text-slate-400 mt-1">
                  To protect against accidental real-money orders, live exchange routing is locked by
                  default. Paper and Testnet execution work freely without arming.
                </p>
              </div>
            </div>
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-2">
            {!risk?.live_trading_armed && (
              <input
                type="text"
                value={armPhrase}
                onChange={(e) => setArmPhrase(e.target.value)}
                placeholder='Type "ARM LIVE" to unlock'
                className="bg-[#070b12] border border-slate-700 rounded-lg px-3 py-1.5 text-xs font-mono-num text-white focus:outline-none focus:border-rose-500"
              />
            )}
            <button
              type="button"
              onClick={handleToggleLiveArm}
              className={`px-4 py-1.5 rounded-lg text-xs font-bold cursor-pointer transition ${
                risk?.live_trading_armed
                  ? "bg-emerald-500 hover:bg-emerald-400 text-slate-950"
                  : "bg-rose-500/20 hover:bg-rose-500/35 border border-rose-500/50 text-rose-300"
              }`}
            >
              {risk?.live_trading_armed ? "Disarm Live Trading" : "Arm Live Trading"}
            </button>
          </div>
        </div>
      </div>

      {/* Institutional Risk Guardrails Config */}
      <div className="xl:col-span-5 bg-[#0b101b] border border-slate-800/90 rounded-xl p-4 flex flex-col gap-3">
        <div className="flex items-center gap-2 border-b border-slate-800 pb-2.5">
          <ShieldCheck className="w-4 h-4 text-cyan-400" />
          <h2 className="text-sm font-bold text-white">Institutional Risk Guardrails</h2>
        </div>

        {risk?.kill_switch_active && (
          <div className="p-3 rounded-lg bg-rose-500/15 border border-rose-500/40 text-rose-300 text-xs flex items-center gap-2">
            <AlertOctagon className="w-4 h-4 shrink-0" />
            Kill Switch is ACTIVE — all new orders are blocked until reset.
          </div>
        )}

        <form onSubmit={handleSaveRisk} className="space-y-3 text-xs">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">
                Max Risk / Trade (%)
              </label>
              <input
                type="number"
                step="0.1"
                value={form.max_risk_per_trade_pct}
                onChange={(e) => setForm({ ...form, max_risk_per_trade_pct: Number(e.target.value) })}
                className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono-num text-white"
              />
            </div>
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">
                Max Position Size (% Equity)
              </label>
              <input
                type="number"
                step="1"
                value={form.max_position_size_pct}
                onChange={(e) => setForm({ ...form, max_position_size_pct: Number(e.target.value) })}
                className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono-num text-white"
              />
            </div>
          </div>

          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">
                Max Positions
              </label>
              <input
                type="number"
                value={form.max_open_positions}
                onChange={(e) => setForm({ ...form, max_open_positions: Number(e.target.value) })}
                className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono-num text-white"
              />
            </div>
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">
                Daily Loss Cap (%)
              </label>
              <input
                type="number"
                step="0.5"
                value={form.max_daily_loss_pct}
                onChange={(e) => setForm({ ...form, max_daily_loss_pct: Number(e.target.value) })}
                className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono-num text-white"
              />
            </div>
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">
                Max Drawdown (%)
              </label>
              <input
                type="number"
                step="0.5"
                value={form.max_total_drawdown_pct}
                onChange={(e) => setForm({ ...form, max_total_drawdown_pct: Number(e.target.value) })}
                className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono-num text-white"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">Default SL (%)</label>
              <input
                type="number"
                step="0.1"
                value={form.default_stop_loss_pct}
                onChange={(e) => setForm({ ...form, default_stop_loss_pct: Number(e.target.value) })}
                className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono-num text-white"
              />
            </div>
            <div>
              <label className="text-[10px] uppercase text-slate-400 block mb-1">Default TP (%)</label>
              <input
                type="number"
                step="0.1"
                value={form.default_take_profit_pct}
                onChange={(e) => setForm({ ...form, default_take_profit_pct: Number(e.target.value) })}
                className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2.5 py-1.5 font-mono-num text-white"
              />
            </div>
          </div>

          <label className="flex items-center gap-2 text-slate-300 cursor-pointer pt-1">
            <input
              type="checkbox"
              checked={form.require_stop_loss}
              onChange={(e) => setForm({ ...form, require_stop_loss: e.target.checked })}
              className="accent-cyan-500"
            />
            Require Stop-Loss on every new manual or bot order
          </label>

          {msg && (
            <div
              className={`p-2.5 rounded-lg border text-[11px] ${
                msg.ok
                  ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                  : "bg-rose-500/10 border-rose-500/30 text-rose-300"
              }`}
            >
              {msg.text}
            </div>
          )}

          <button
            type="submit"
            disabled={saving}
            className="w-full py-2.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold cursor-pointer"
          >
            {saving ? "Saving..." : "Save Risk Guardrails"}
          </button>
        </form>
      </div>
    </div>
  );
}
