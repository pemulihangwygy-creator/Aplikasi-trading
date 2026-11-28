import { X } from "lucide-react";
import { useState } from "react";
import { formatDateTime, formatPct, formatPrice, formatUsd } from "../lib/format";
import type { Order, Position, Trade } from "../types/trading";

interface PositionsOrdersTableProps {
  positions: Position[];
  orders: Order[];
  trades: Trade[];
  onClosePosition: (id: string) => void;
  onCancelOrder: (id: string) => void;
}

export function PositionsOrdersTable({
  positions,
  orders,
  trades,
  onClosePosition,
  onCancelOrder,
}: PositionsOrdersTableProps) {
  const [tab, setTab] = useState<"positions" | "open_orders" | "orders" | "trades">("positions");

  const openOrders = orders.filter((o) => o.status === "OPEN");

  return (
    <div className="bg-[#0b101b] border border-slate-800/90 rounded-xl flex flex-col overflow-hidden min-h-[220px]">
      <div className="px-3.5 py-2 border-b border-slate-800/80 flex items-center gap-2 overflow-x-auto">
        <button
          type="button"
          onClick={() => setTab("positions")}
          className={`px-3 py-1 rounded-md text-xs font-medium transition cursor-pointer shrink-0 ${
            tab === "positions"
              ? "bg-cyan-500/15 text-cyan-300 border border-cyan-500/30"
              : "text-slate-400 hover:text-slate-200"
          }`}
        >
          Open Positions ({positions.length})
        </button>
        <button
          type="button"
          onClick={() => setTab("open_orders")}
          className={`px-3 py-1 rounded-md text-xs font-medium transition cursor-pointer shrink-0 ${
            tab === "open_orders"
              ? "bg-cyan-500/15 text-cyan-300 border border-cyan-500/30"
              : "text-slate-400 hover:text-slate-200"
          }`}
        >
          Open Orders ({openOrders.length})
        </button>
        <button
          type="button"
          onClick={() => setTab("orders")}
          className={`px-3 py-1 rounded-md text-xs font-medium transition cursor-pointer shrink-0 ${
            tab === "orders"
              ? "bg-cyan-500/15 text-cyan-300 border border-cyan-500/30"
              : "text-slate-400 hover:text-slate-200"
          }`}
        >
          Order History ({orders.length})
        </button>
        <button
          type="button"
          onClick={() => setTab("trades")}
          className={`px-3 py-1 rounded-md text-xs font-medium transition cursor-pointer shrink-0 ${
            tab === "trades"
              ? "bg-cyan-500/15 text-cyan-300 border border-cyan-500/30"
              : "text-slate-400 hover:text-slate-200"
          }`}
        >
          Trade Fills ({trades.length})
        </button>
      </div>

      <div className="flex-1 overflow-auto">
        {tab === "positions" && (
          <table className="w-full text-xs text-left">
            <thead className="text-[10px] uppercase text-slate-500 border-b border-slate-800/70 bg-[#090e18] sticky top-0">
              <tr>
                <th className="py-2 px-3">Symbol</th>
                <th className="py-2 px-3">Side</th>
                <th className="py-2 px-3 text-right">Qty</th>
                <th className="py-2 px-3 text-right">Entry</th>
                <th className="py-2 px-3 text-right">Mark</th>
                <th className="py-2 px-3 text-right">SL / TP</th>
                <th className="py-2 px-3 text-right">Unrealized PnL</th>
                <th className="py-2 px-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/50 font-mono-num">
              {positions.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-slate-500 font-sans">
                    No open positions. Execute a trade or start an Autonomous Bot.
                  </td>
                </tr>
              ) : (
                positions.map((p) => (
                  <tr key={p.id} className="hover:bg-slate-800/30">
                    <td className="py-2 px-3 font-sans font-semibold text-white">
                      {p.symbol}{" "}
                      <span className="text-[10px] text-slate-400 font-normal uppercase">
                        {p.leverage}x · {p.execution_mode}
                      </span>
                    </td>
                    <td className="py-2 px-3">
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                          p.side === "LONG"
                            ? "bg-emerald-500/15 text-emerald-400"
                            : "bg-rose-500/15 text-rose-400"
                        }`}
                      >
                        {p.side}
                      </span>
                    </td>
                    <td className="py-2 px-3 text-right text-slate-200">{p.quantity.toFixed(5)}</td>
                    <td className="py-2 px-3 text-right text-slate-300">${formatPrice(p.entry_price)}</td>
                    <td className="py-2 px-3 text-right text-white">${formatPrice(p.mark_price)}</td>
                    <td className="py-2 px-3 text-right text-slate-400 text-[11px]">
                      {p.stop_loss ? `$${formatPrice(p.stop_loss)}` : "—"} /{" "}
                      {p.take_profit ? `$${formatPrice(p.take_profit)}` : "—"}
                    </td>
                    <td
                      className={`py-2 px-3 text-right font-semibold ${
                        p.unrealized_pnl_usd >= 0 ? "text-emerald-400" : "text-rose-400"
                      }`}
                    >
                      {formatUsd(p.unrealized_pnl_usd, true)} ({formatPct(p.pnl_pct)})
                    </td>
                    <td className="py-2 px-3 text-right">
                      <button
                        type="button"
                        onClick={() => onClosePosition(p.id)}
                        className="px-2.5 py-1 rounded bg-rose-500/15 hover:bg-rose-500/30 border border-rose-500/40 text-rose-300 text-[11px] font-sans font-semibold cursor-pointer"
                      >
                        Close Market
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        )}

        {(tab === "open_orders" || tab === "orders") && (
          <table className="w-full text-xs text-left">
            <thead className="text-[10px] uppercase text-slate-500 border-b border-slate-800/70 bg-[#090e18] sticky top-0">
              <tr>
                <th className="py-2 px-3">Time</th>
                <th className="py-2 px-3">Symbol</th>
                <th className="py-2 px-3">Type / Side</th>
                <th className="py-2 px-3 text-right">Qty</th>
                <th className="py-2 px-3 text-right">Price</th>
                <th className="py-2 px-3 text-right">Fee</th>
                <th className="py-2 px-3">Status</th>
                <th className="py-2 px-3 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/50 font-mono-num">
              {(tab === "open_orders" ? openOrders : orders).length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-slate-500 font-sans">
                    No {tab === "open_orders" ? "open" : ""} orders found.
                  </td>
                </tr>
              ) : (
                (tab === "open_orders" ? openOrders : orders).map((o) => (
                  <tr key={o.id} className="hover:bg-slate-800/30">
                    <td className="py-2 px-3 text-slate-400 text-[11px]">{formatDateTime(o.created_at)}</td>
                    <td className="py-2 px-3 font-sans font-semibold text-white">{o.symbol}</td>
                    <td className="py-2 px-3">
                      <span className={o.side === "BUY" ? "text-emerald-400" : "text-rose-400"}>
                        {o.side}
                      </span>{" "}
                      <span className="text-slate-400">{o.order_type}</span>
                    </td>
                    <td className="py-2 px-3 text-right text-slate-200">{o.quantity.toFixed(5)}</td>
                    <td className="py-2 px-3 text-right text-slate-200">
                      ${formatPrice(o.avg_fill_price || o.price)}
                    </td>
                    <td className="py-2 px-3 text-right text-slate-400">{formatUsd(o.fee_usd)}</td>
                    <td className="py-2 px-3">
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                          o.status === "FILLED"
                            ? "bg-emerald-500/15 text-emerald-400"
                            : o.status === "OPEN"
                            ? "bg-cyan-500/15 text-cyan-300"
                            : o.status === "REJECTED"
                            ? "bg-rose-500/15 text-rose-400"
                            : "bg-slate-700 text-slate-300"
                        }`}
                      >
                        {o.status}
                      </span>
                    </td>
                    <td className="py-2 px-3 text-right">
                      {o.status === "OPEN" ? (
                        <button
                          type="button"
                          onClick={() => onCancelOrder(o.id)}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-800 hover:bg-rose-500/20 text-slate-300 hover:text-rose-300 text-[11px] font-sans cursor-pointer"
                        >
                          <X className="w-3 h-3" /> Cancel
                        </button>
                      ) : (
                        <span className="text-slate-600 text-[10px]">{o.reject_reason || "—"}</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        )}

        {tab === "trades" && (
          <table className="w-full text-xs text-left">
            <thead className="text-[10px] uppercase text-slate-500 border-b border-slate-800/70 bg-[#090e18] sticky top-0">
              <tr>
                <th className="py-2 px-3">Time</th>
                <th className="py-2 px-3">Symbol</th>
                <th className="py-2 px-3">Side</th>
                <th className="py-2 px-3 text-right">Qty</th>
                <th className="py-2 px-3 text-right">Fill Price</th>
                <th className="py-2 px-3 text-right">Notional</th>
                <th className="py-2 px-3 text-right">Fee</th>
                <th className="py-2 px-3 text-right">Realized PnL</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/50 font-mono-num">
              {trades.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-slate-500 font-sans">
                    No executed fills yet.
                  </td>
                </tr>
              ) : (
                trades.map((t) => (
                  <tr key={t.id} className="hover:bg-slate-800/30">
                    <td className="py-2 px-3 text-slate-400 text-[11px]">{formatDateTime(t.executed_at)}</td>
                    <td className="py-2 px-3 font-sans font-semibold text-white">{t.symbol}</td>
                    <td className={`py-2 px-3 font-bold ${t.side === "BUY" ? "text-emerald-400" : "text-rose-400"}`}>
                      {t.side}
                    </td>
                    <td className="py-2 px-3 text-right text-slate-200">{t.quantity.toFixed(5)}</td>
                    <td className="py-2 px-3 text-right text-slate-200">${formatPrice(t.price)}</td>
                    <td className="py-2 px-3 text-right text-slate-300">{formatUsd(t.notional_usd)}</td>
                    <td className="py-2 px-3 text-right text-slate-400">{formatUsd(t.fee_usd)}</td>
                    <td
                      className={`py-2 px-3 text-right font-semibold ${
                        t.realized_pnl_usd > 0
                          ? "text-emerald-400"
                          : t.realized_pnl_usd < 0
                          ? "text-rose-400"
                          : "text-slate-400"
                      }`}
                    >
                      {t.realized_pnl_usd === 0 ? "—" : formatUsd(t.realized_pnl_usd, true)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
