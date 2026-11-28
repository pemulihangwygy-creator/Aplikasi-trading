import { useState } from "react";
import { formatPrice, formatTimeShort } from "../lib/format";
import type { MarketTrade, OrderBook } from "../types/trading";

interface OrderBookPanelProps {
  orderBook: OrderBook | null;
  recentTrades: MarketTrade[];
  decimals: number;
  onSelectPrice: (price: number) => void;
}

export function OrderBookPanel({
  orderBook,
  recentTrades,
  decimals,
  onSelectPrice,
}: OrderBookPanelProps) {
  const [tab, setTab] = useState<"book" | "trades">("book");

  const asks = [...(orderBook?.asks ?? [])].slice(0, 10).reverse();
  const bids = (orderBook?.bids ?? []).slice(0, 10);
  const maxTotal = Math.max(
    1e-9,
    ...asks.map((a) => a.total),
    ...bids.map((b) => b.total)
  );

  return (
    <div className="bg-[#0b101b] border border-slate-800/90 rounded-xl flex flex-col h-full overflow-hidden">
      <div className="px-3 py-2 border-b border-slate-800/80 flex items-center justify-between">
        <div className="flex items-center gap-1 bg-[#070b12] p-0.5 rounded-lg border border-slate-800">
          <button
            type="button"
            onClick={() => setTab("book")}
            className={`px-2.5 py-1 rounded text-[11px] font-medium transition cursor-pointer ${
              tab === "book" ? "bg-slate-800 text-white" : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Order Book
          </button>
          <button
            type="button"
            onClick={() => setTab("trades")}
            className={`px-2.5 py-1 rounded text-[11px] font-medium transition cursor-pointer ${
              tab === "trades" ? "bg-slate-800 text-white" : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Market Tape
          </button>
        </div>

        {orderBook && (
          <span className="text-[10px] font-mono-num text-slate-400">
            Spread {orderBook.spread_bps.toFixed(1)} bps
          </span>
        )}
      </div>

      {tab === "book" ? (
        <div className="flex-1 flex flex-col text-[11px] font-mono-num p-2 overflow-hidden">
          <div className="grid grid-cols-3 text-slate-500 text-[10px] uppercase pb-1 px-1">
            <span>Price</span>
            <span className="text-right">Size</span>
            <span className="text-right">Total</span>
          </div>

          <div className="flex-1 flex flex-col justify-end gap-0.5 overflow-hidden">
            {asks.map((lvl, i) => {
              const pct = Math.min(100, (lvl.total / maxTotal) * 100);
              return (
                <button
                  key={`a-${i}`}
                  type="button"
                  onClick={() => onSelectPrice(lvl.price)}
                  className="relative grid grid-cols-3 items-center px-1.5 py-0.5 rounded hover:bg-slate-800/60 text-left cursor-pointer"
                >
                  <div
                    className="absolute right-0 top-0 bottom-0 bg-rose-500/12 pointer-events-none rounded-r"
                    style={{ width: `${pct}%` }}
                  />
                  <span className="text-rose-400 relative z-10">{formatPrice(lvl.price, decimals)}</span>
                  <span className="text-right text-slate-300 relative z-10">{lvl.quantity.toFixed(3)}</span>
                  <span className="text-right text-slate-500 relative z-10">{lvl.total.toFixed(2)}</span>
                </button>
              );
            })}
          </div>

          <div className="my-1.5 py-1 px-2 rounded bg-[#070b12] border border-slate-800/80 flex items-center justify-between">
            <span className="text-xs font-bold text-white">
              ${formatPrice(orderBook?.mid_price, decimals)}
            </span>
            <span className="text-[10px] text-slate-400">MID MARK</span>
          </div>

          <div className="flex-1 flex flex-col gap-0.5 overflow-hidden">
            {bids.map((lvl, i) => {
              const pct = Math.min(100, (lvl.total / maxTotal) * 100);
              return (
                <button
                  key={`b-${i}`}
                  type="button"
                  onClick={() => onSelectPrice(lvl.price)}
                  className="relative grid grid-cols-3 items-center px-1.5 py-0.5 rounded hover:bg-slate-800/60 text-left cursor-pointer"
                >
                  <div
                    className="absolute right-0 top-0 bottom-0 bg-emerald-500/12 pointer-events-none rounded-r"
                    style={{ width: `${pct}%` }}
                  />
                  <span className="text-emerald-400 relative z-10">{formatPrice(lvl.price, decimals)}</span>
                  <span className="text-right text-slate-300 relative z-10">{lvl.quantity.toFixed(3)}</span>
                  <span className="text-right text-slate-500 relative z-10">{lvl.total.toFixed(2)}</span>
                </button>
              );
            })}
          </div>
        </div>
      ) : (
        <div className="flex-1 overflow-y-auto p-2 text-[11px] font-mono-num">
          <div className="grid grid-cols-3 text-slate-500 text-[10px] uppercase pb-1 px-1">
            <span>Price</span>
            <span className="text-right">Qty</span>
            <span className="text-right">Time</span>
          </div>
          <div className="space-y-0.5">
            {recentTrades.map((t) => (
              <div key={t.id} className="grid grid-cols-3 px-1 py-0.5 rounded hover:bg-slate-800/40">
                <span className={t.side === "BUY" ? "text-emerald-400" : "text-rose-400"}>
                  {formatPrice(t.price, decimals)}
                </span>
                <span className="text-right text-slate-300">{t.quantity.toFixed(4)}</span>
                <span className="text-right text-slate-500">{formatTimeShort(t.timestamp)}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
