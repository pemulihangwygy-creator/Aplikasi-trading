import { Calculator, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { formatPrice, formatUsd } from "../lib/format";
import type { ExchangeAccount, ExecutionMode, PortfolioSummary, RiskConfig, Ticker } from "../types/trading";

interface OrderTicketProps {
  symbol: string;
  ticker: Ticker | undefined;
  portfolio: PortfolioSummary | null;
  risk: RiskConfig | null;
  accounts: ExchangeAccount[];
  selectedBookPrice: number | null;
  onOrderSuccess: () => void;
}

export function OrderTicket({
  symbol,
  ticker,
  portfolio,
  risk,
  accounts,
  selectedBookPrice,
  onOrderSuccess,
}: OrderTicketProps) {
  const [executionMode, setExecutionMode] = useState<ExecutionMode>("paper");
  const [accountId, setAccountId] = useState<string>("");
  const [side, setSide] = useState<"BUY" | "SELL">("BUY");
  const [orderType, setOrderType] = useState<"MARKET" | "LIMIT" | "STOP_MARKET">("MARKET");
  const [priceStr, setPriceStr] = useState<string>("");
  const [qtyStr, setQtyStr] = useState<string>("0.05");
  const [leverage, setLeverage] = useState<number>(1);
  const [slStr, setSlStr] = useState<string>("");
  const [tpStr, setTpStr] = useState<string>("");
  const [tslStr, setTslStr] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{ ok: boolean; msg: string } | null>(null);

  useEffect(() => {
    if (selectedBookPrice !== null) {
      setOrderType("LIMIT");
      setPriceStr(String(selectedBookPrice));
    }
  }, [selectedBookPrice]);

  useEffect(() => {
    const matching = accounts.filter((a) =>
      executionMode === "testnet" ? a.is_testnet : executionMode === "live" ? !a.is_testnet : false
    );
    setAccountId(matching[0]?.id ?? "");
  }, [executionMode, accounts]);

  const livePrice = ticker?.price ?? 0;
  const effectivePrice =
    orderType === "MARKET" ? livePrice : parseFloat(priceStr) || livePrice;
  const qty = parseFloat(qtyStr) || 0;
  const notional = qty * effectivePrice;
  const margin = notional / Math.max(1, leverage);
  const estFee = notional * (orderType === "LIMIT" ? 0.0004 : 0.0008);

  const handlePercentFill = (pct: number) => {
    const avail = portfolio?.cash_available_usd ?? 0;
    if (avail <= 0 || effectivePrice <= 0) return;
    const targetMargin = avail * (pct / 100);
    const computedQty = (targetMargin * leverage) / effectivePrice;
    setQtyStr(computedQty.toFixed(5));
  };

  const handleAutoRiskSize = async () => {
    if (effectivePrice <= 0) return;
    const sl = parseFloat(slStr) || undefined;
    try {
      const res = await api.previewPositionSize({
        symbol,
        entry_price: effectivePrice,
        stop_loss_price: sl,
        risk_pct: risk?.max_risk_per_trade_pct ?? 2.0,
      });
      setQtyStr(String(res.recommended_quantity));
      setFeedback({
        ok: true,
        msg: `Risk-sized ${res.recommended_quantity} (${formatUsd(res.notional_usd)})`,
      });
    } catch (err) {
      setFeedback({ ok: false, msg: (err as Error).message });
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFeedback(null);
    if (qty <= 0) {
      setFeedback({ ok: false, msg: "Quantity must be positive" });
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.placeOrder({
        symbol,
        side,
        order_type: orderType,
        quantity: qty,
        price: orderType === "MARKET" ? undefined : parseFloat(priceStr) || undefined,
        leverage,
        stop_loss: parseFloat(slStr) || undefined,
        take_profit: parseFloat(tpStr) || undefined,
        trailing_stop_pct: parseFloat(tslStr) || 0,
        execution_mode: executionMode,
        exchange_account_id: executionMode === "paper" ? undefined : accountId || undefined,
      });
      setFeedback({
        ok: true,
        msg: `${res.order.side} ${res.order.status} @ $${formatPrice(
          res.order.avg_fill_price || res.order.price,
          ticker?.decimals ?? 2
        )}`,
      });
      onOrderSuccess();
    } catch (err) {
      setFeedback({ ok: false, msg: (err as Error).message });
    } finally {
      setSubmitting(false);
    }
  };

  const matchingAccounts = accounts.filter((a) =>
    executionMode === "testnet" ? a.is_testnet : executionMode === "live" ? !a.is_testnet : false
  );

  return (
    <div className="bg-[#0b101b] border border-slate-800/90 rounded-xl p-3.5 flex flex-col gap-3 h-full overflow-y-auto">
      <div className="flex items-center justify-between">
        <span className="text-xs font-bold uppercase tracking-wider text-slate-300">
          Order Execution
        </span>
        <span className="text-[11px] font-mono-num text-slate-400">
          Avail: <span className="text-slate-200">{formatUsd(portfolio?.cash_available_usd)}</span>
        </span>
      </div>

      {/* Execution Mode */}
      <div className="grid grid-cols-3 gap-1 bg-[#070b12] p-1 rounded-lg border border-slate-800 text-[11px]">
        {(["paper", "testnet", "live"] as ExecutionMode[]).map((m) => (
          <button
            key={m}
            type="button"
            onClick={() => setExecutionMode(m)}
            className={`py-1 rounded font-semibold uppercase transition cursor-pointer ${
              executionMode === m
                ? m === "live"
                  ? "bg-rose-600/30 text-rose-300 border border-rose-500/40"
                  : m === "testnet"
                  ? "bg-amber-500/20 text-amber-300 border border-amber-500/40"
                  : "bg-cyan-500/20 text-cyan-300 border border-cyan-500/40"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            {m}
          </button>
        ))}
      </div>

      {executionMode !== "paper" && (
        <div>
          <label className="text-[10px] uppercase text-slate-400 block mb-1">
            Connected {executionMode.toUpperCase()} Exchange
          </label>
          {matchingAccounts.length > 0 ? (
            <select
              value={accountId}
              onChange={(e) => setAccountId(e.target.value)}
              className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-cyan-500"
            >
              {matchingAccounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.label} ({a.exchange_id.toUpperCase()})
                </option>
              ))}
            </select>
          ) : (
            <div className="text-[11px] text-amber-300 bg-amber-500/10 border border-amber-500/30 rounded-lg p-2">
              No {executionMode.toUpperCase()} API keys configured. Add one in Exchange Vault first.
            </div>
          )}
        </div>
      )}

      {/* Side Tabs */}
      <div className="grid grid-cols-2 gap-1.5">
        <button
          type="button"
          onClick={() => setSide("BUY")}
          className={`py-2 rounded-lg text-xs font-bold transition cursor-pointer border ${
            side === "BUY"
              ? "bg-emerald-500/20 border-emerald-500/50 text-emerald-300"
              : "bg-[#070b12] border-slate-800 text-slate-400 hover:text-slate-200"
          }`}
        >
          BUY / LONG
        </button>
        <button
          type="button"
          onClick={() => setSide("SELL")}
          className={`py-2 rounded-lg text-xs font-bold transition cursor-pointer border ${
            side === "SELL"
              ? "bg-rose-500/20 border-rose-500/50 text-rose-300"
              : "bg-[#070b12] border-slate-800 text-slate-400 hover:text-slate-200"
          }`}
        >
          SELL / SHORT
        </button>
      </div>

      {/* Order Type */}
      <div className="grid grid-cols-3 gap-1 text-[11px]">
        {(["MARKET", "LIMIT", "STOP_MARKET"] as const).map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => {
              setOrderType(t);
              if (t !== "MARKET" && !priceStr && livePrice > 0) setPriceStr(String(livePrice));
            }}
            className={`py-1.5 rounded border font-medium transition cursor-pointer ${
              orderType === t
                ? "bg-slate-800 border-slate-600 text-white"
                : "bg-[#070b12] border-slate-800 text-slate-400 hover:text-slate-200"
            }`}
          >
            {t === "STOP_MARKET" ? "STOP" : t}
          </button>
        ))}
      </div>

      <form onSubmit={handleSubmit} className="flex flex-col gap-2.5">
        {orderType !== "MARKET" && (
          <div>
            <label className="text-[10px] uppercase text-slate-400 block mb-1">
              {orderType === "LIMIT" ? "Limit Price (USDT)" : "Stop Trigger Price (USDT)"}
            </label>
            <input
              type="number"
              step="any"
              value={priceStr}
              onChange={(e) => setPriceStr(e.target.value)}
              placeholder={String(livePrice)}
              className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs font-mono-num text-white focus:outline-none focus:border-cyan-500"
            />
          </div>
        )}

        <div>
          <div className="flex items-center justify-between mb-1">
            <label className="text-[10px] uppercase text-slate-400">
              Quantity ({ticker?.base ?? "BASE"})
            </label>
            <button
              type="button"
              onClick={handleAutoRiskSize}
              className="inline-flex items-center gap-1 text-[10px] text-cyan-400 hover:text-cyan-300 cursor-pointer"
            >
              <Calculator className="w-3 h-3" />
              Risk Size ({risk?.max_risk_per_trade_pct ?? 2}%)
            </button>
          </div>
          <input
            type="number"
            step="any"
            value={qtyStr}
            onChange={(e) => setQtyStr(e.target.value)}
            className="w-full bg-[#070b12] border border-slate-700 rounded-lg px-2.5 py-1.5 text-xs font-mono-num text-white focus:outline-none focus:border-cyan-500"
          />
          <div className="grid grid-cols-4 gap-1 mt-1.5">
            {[10, 25, 50, 90].map((pct) => (
              <button
                key={pct}
                type="button"
                onClick={() => handlePercentFill(pct)}
                className="py-1 rounded bg-slate-800/70 hover:bg-slate-700 text-[10px] font-mono-num text-slate-300 transition cursor-pointer"
              >
                {pct}%
              </button>
            ))}
          </div>
        </div>

        {/* Leverage */}
        <div>
          <div className="flex items-center justify-between text-[10px] uppercase text-slate-400 mb-1">
            <span>Leverage</span>
            <span className="font-mono-num text-cyan-300 font-bold">{leverage}x</span>
          </div>
          <input
            type="range"
            min={1}
            max={20}
            step={1}
            value={leverage}
            onChange={(e) => setLeverage(Number(e.target.value))}
            className="w-full accent-cyan-400 cursor-pointer"
          />
        </div>

        {/* Risk Protection SL / TP / Trailing */}
        <div className="grid grid-cols-3 gap-1.5">
          <div>
            <label className="text-[10px] text-slate-400 block mb-0.5">Stop Loss</label>
            <input
              type="number"
              step="any"
              value={slStr}
              onChange={(e) => setSlStr(e.target.value)}
              placeholder="Optional"
              className="w-full bg-[#070b12] border border-slate-800 rounded px-2 py-1 text-[11px] font-mono-num text-white focus:outline-none focus:border-rose-500"
            />
          </div>
          <div>
            <label className="text-[10px] text-slate-400 block mb-0.5">Take Profit</label>
            <input
              type="number"
              step="any"
              value={tpStr}
              onChange={(e) => setTpStr(e.target.value)}
              placeholder="Optional"
              className="w-full bg-[#070b12] border border-slate-800 rounded px-2 py-1 text-[11px] font-mono-num text-white focus:outline-none focus:border-emerald-500"
            />
          </div>
          <div>
            <label className="text-[10px] text-slate-400 block mb-0.5">Trail %</label>
            <input
              type="number"
              step="any"
              value={tslStr}
              onChange={(e) => setTslStr(e.target.value)}
              placeholder="0"
              className="w-full bg-[#070b12] border border-slate-800 rounded px-2 py-1 text-[11px] font-mono-num text-white focus:outline-none focus:border-cyan-500"
            />
          </div>
        </div>

        {/* Summary */}
        <div className="bg-[#070b12] border border-slate-800/80 rounded-lg p-2.5 text-[11px] font-mono-num space-y-1">
          <div className="flex justify-between text-slate-400">
            <span>Est. Notional</span>
            <span className="text-slate-200">{formatUsd(notional)}</span>
          </div>
          <div className="flex justify-between text-slate-400">
            <span>Required Margin</span>
            <span className="text-slate-200">{formatUsd(margin)}</span>
          </div>
          <div className="flex justify-between text-slate-400">
            <span>Est. Fee</span>
            <span className="text-slate-300">{formatUsd(estFee)}</span>
          </div>
        </div>

        {feedback && (
          <div
            className={`text-[11px] p-2 rounded-lg border ${
              feedback.ok
                ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                : "bg-rose-500/10 border-rose-500/30 text-rose-300"
            }`}
          >
            {feedback.msg}
          </div>
        )}

        <button
          type="submit"
          disabled={submitting}
          className={`w-full py-2.5 rounded-lg text-xs font-bold uppercase tracking-wider transition flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50 ${
            side === "BUY"
              ? "bg-emerald-500 hover:bg-emerald-400 text-slate-950"
              : "bg-rose-500 hover:bg-rose-400 text-white"
          }`}
        >
          <ShieldCheck className="w-4 h-4" />
          {submitting ? "Routing Order..." : `${side} ${symbol} (${executionMode.toUpperCase()})`}
        </button>
      </form>
    </div>
  );
}
