import { useCallback, useEffect, useMemo, useState } from "react";
import { AuditLogsView } from "./components/AuditLogsView";
import { BacktestLab } from "./components/BacktestLab";
import { BotCommandCenter } from "./components/BotCommandCenter";
import { CandlestickChart } from "./components/CandlestickChart";
import { ExchangeVaultView } from "./components/ExchangeVaultView";
import { OrderBookPanel } from "./components/OrderBookPanel";
import { OrderTicket } from "./components/OrderTicket";
import { PositionsOrdersTable } from "./components/PositionsOrdersTable";
import { RiskPortfolioView } from "./components/RiskPortfolioView";
import { SidebarNav } from "./components/SidebarNav";
import { TopBar } from "./components/TopBar";
import { api, createStreamSocket } from "./lib/api";
import { formatPct, formatPrice } from "./lib/format";
import type {
  AlertWebhook,
  Bot,
  BotLog,
  EquitySnapshotPoint,
  ExchangeAccount,
  FeedStatus,
  MarketTrade,
  NavTab,
  OhlcvResponse,
  Order,
  OrderBook,
  PortfolioSummary,
  Position,
  RiskConfig,
  StrategySpec,
  SupportedExchange,
  Ticker,
  Trade,
} from "./types/trading";

export default function App() {
  const [ready, setReady] = useState(false);
  const [activeTab, setActiveTab] = useState<NavTab>("terminal");
  const [wsConnected, setWsConnected] = useState(false);

  const [symbol, setSymbol] = useState("BTC/USDT");
  const [timeframe, setTimeframe] = useState("5m");
  const [selectedBookPrice, setSelectedBookPrice] = useState<number | null>(null);

  const [tickers, setTickers] = useState<Ticker[]>([]);
  const [feedStatus, setFeedStatus] = useState<FeedStatus | null>(null);
  const [ohlcv, setOhlcv] = useState<OhlcvResponse | null>(null);
  const [orderBook, setOrderBook] = useState<OrderBook | null>(null);
  const [recentTrades, setRecentTrades] = useState<MarketTrade[]>([]);

  const [portfolio, setPortfolio] = useState<PortfolioSummary | null>(null);
  const [equityHistory, setEquityHistory] = useState<EquitySnapshotPoint[]>([]);
  const [positions, setPositions] = useState<Position[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [trades, setTrades] = useState<Trade[]>([]);

  const [strategies, setStrategies] = useState<StrategySpec[]>([]);
  const [bots, setBots] = useState<Bot[]>([]);
  const [logs, setLogs] = useState<BotLog[]>([]);
  const [risk, setRisk] = useState<RiskConfig | null>(null);
  const [supportedExchanges, setSupportedExchanges] = useState<SupportedExchange[]>([]);
  const [accounts, setAccounts] = useState<ExchangeAccount[]>([]);
  const [webhooks, setWebhooks] = useState<AlertWebhook[]>([]);

  const [prefillBot, setPrefillBot] = useState<{
    symbol: string;
    timeframe: string;
    strategy_id: string;
    params: Record<string, number>;
  } | null>(null);

  const [toast, setToast] = useState<{ title: string; tone: "ok" | "warn" | "err" } | null>(null);

  const showToast = useCallback((title: string, tone: "ok" | "warn" | "err" = "ok") => {
    setToast({ title, tone });
    window.setTimeout(() => setToast(null), 4000);
  }, []);

  const refreshAccountData = useCallback(async () => {
    try {
      const [pf, pos, ord, trd, bts, rsk, lgs, accts, whs] = await Promise.all([
        api.getPortfolio(),
        api.getPositions("OPEN"),
        api.getOrders(),
        api.getTrades(100),
        api.getBots(),
        api.getRiskConfig(),
        api.getBotLogs(120),
        api.getExchangeAccounts(),
        api.getWebhooks(),
      ]);
      setPortfolio(pf.summary);
      setEquityHistory(pf.equity_history);
      setPositions(pos.positions);
      setOrders(ord.orders);
      setTrades(trd.trades);
      setBots(bts.bots);
      setRisk(rsk.risk);
      setLogs(lgs.logs);
      setAccounts(accts.accounts);
      setWebhooks(whs.webhooks);
    } catch {
      // handled silently during background poll
    }
  }, []);

  const refreshMarketSymbolData = useCallback(async (sym: string, tf: string) => {
    try {
      const [oh, ob, rt] = await Promise.all([
        api.getOhlcv(sym, tf, 200),
        api.getOrderBook(sym),
        api.getRecentTrades(sym),
      ]);
      setOhlcv(oh);
      setOrderBook(ob);
      setRecentTrades(rt.trades);
    } catch {
      // ignore transient errors
    }
  }, []);

  // Bootstrap initial session & metadata
  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        await api.bootstrapSession();
        const [tk, fs, strats, ex] = await Promise.all([
          api.getTickers(),
          api.getFeedStatus(),
          api.getStrategies(),
          api.getSupportedExchanges(),
        ]);
        if (!mounted) return;
        setTickers(tk.tickers);
        setFeedStatus(fs);
        setStrategies(strats.strategies);
        setSupportedExchanges(ex.exchanges);
        await Promise.all([refreshAccountData(), refreshMarketSymbolData(symbol, timeframe)]);
        if (mounted) setReady(true);
      } catch {
        if (mounted) setReady(true);
      }
    })();
    return () => {
      mounted = false;
    };
  }, []);

  // Refresh chart + book whenever symbol or timeframe changes + 2s refresh loop
  useEffect(() => {
    if (!ready) return;
    refreshMarketSymbolData(symbol, timeframe);
    const id = window.setInterval(() => {
      refreshMarketSymbolData(symbol, timeframe);
      refreshAccountData();
    }, 2500);
    return () => window.clearInterval(id);
  }, [ready, symbol, timeframe, refreshMarketSymbolData, refreshAccountData]);

  // WebSocket live stream subscription
  useEffect(() => {
    if (!ready) return;
    const close = createStreamSocket(
      (evt) => {
        if (evt.type === "market_ticks") {
          const list = evt.data.tickers as Ticker[] | undefined;
          if (Array.isArray(list) && list.length > 0) {
            setTickers(list);
          }
        } else if (evt.type === "execution") {
          const d = evt.data;
          showToast(`Execution: ${d.side} ${d.symbol} (${d.status})`, "ok");
          refreshAccountData();
        } else if (evt.type === "bot_event") {
          const d = evt.data;
          if (d.action !== "HOLD") {
            showToast(`Bot ${d.bot_name}: ${d.action} ${d.symbol}`, "ok");
          }
          refreshAccountData();
        } else if (evt.type === "risk_alert") {
          showToast(String(evt.data.title || "Risk Circuit Breaker"), "err");
          refreshAccountData();
        }
      },
      setWsConnected
    );
    return close;
  }, [ready, refreshAccountData, showToast]);

  const activeTicker = useMemo(
    () => tickers.find((t) => t.symbol === symbol),
    [tickers, symbol]
  );
  const runningBotsCount = useMemo(
    () => bots.filter((b) => b.status === "RUNNING").length,
    [bots]
  );

  const handleTriggerKillSwitch = async () => {
    await api.activateKillSwitch();
    showToast("EMERGENCY KILL SWITCH ACTIVATED — All positions closed & bots paused", "err");
    refreshAccountData();
  };

  const handleResetKillSwitch = async () => {
    await api.resetKillSwitch();
    showToast("Kill Switch cleared — trading permitted", "ok");
    refreshAccountData();
  };

  const handleSwitchFeedMode = async (mode: "auto" | "ccxt" | "simulated") => {
    const res = await api.setFeedPreference(mode);
    setFeedStatus(res);
    showToast(`Feed mode: ${res.active_feed_mode}`, "ok");
  };

  if (!ready) {
    return (
      <div className="h-screen w-screen bg-[#070b12] flex items-center justify-center text-slate-300 text-sm font-mono-num">
        Initializing AetherQuant Engines...
      </div>
    );
  }

  return (
    <div className="h-screen w-screen flex flex-col bg-[#070b12] text-slate-100 overflow-hidden">
      <TopBar
        portfolio={portfolio}
        risk={risk}
        feedStatus={feedStatus}
        wsConnected={wsConnected}
        runningBotsCount={runningBotsCount}
        onTriggerKillSwitch={handleTriggerKillSwitch}
        onResetKillSwitch={handleResetKillSwitch}
        onSwitchFeedMode={handleSwitchFeedMode}
      />

      <div className="flex-1 flex min-h-0 overflow-hidden">
        <SidebarNav
          activeTab={activeTab}
          onSelect={setActiveTab}
          runningBotsCount={runningBotsCount}
          openPositionsCount={positions.length}
        />

        <main className="flex-1 flex flex-col min-w-0 overflow-hidden p-3 gap-3">
          {activeTab === "terminal" && (
            <>
              {/* Ticker Watchlist Bar */}
              <div className="flex items-center gap-2 overflow-x-auto pb-0.5 shrink-0">
                {tickers.map((t) => {
                  const selected = t.symbol === symbol;
                  const up = t.change_24h_pct >= 0;
                  return (
                    <button
                      key={t.symbol}
                      type="button"
                      onClick={() => {
                        setSymbol(t.symbol);
                        setSelectedBookPrice(null);
                      }}
                      className={`px-3 py-1.5 rounded-lg border text-left transition shrink-0 cursor-pointer ${
                        selected
                          ? "bg-cyan-500/15 border-cyan-500/40"
                          : "bg-[#0b101b] border-slate-800/80 hover:border-slate-700"
                      }`}
                    >
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-bold text-white">{t.symbol}</span>
                        <span
                          className={`text-[10px] font-mono-num font-semibold ${
                            up ? "text-emerald-400" : "text-rose-400"
                          }`}
                        >
                          {formatPct(t.change_24h_pct)}
                        </span>
                      </div>
                      <div className="text-xs font-mono-num text-slate-300 mt-0.5">
                        ${formatPrice(t.price, t.decimals)}
                      </div>
                    </button>
                  );
                })}
              </div>

              {/* Terminal Workspace Grid */}
              <div className="flex-1 min-h-0 flex flex-col gap-3 overflow-y-auto xl:overflow-hidden">
                <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 xl:flex-1 min-h-[420px]">
                  <div className="lg:col-span-7 xl:col-span-7 h-full min-h-[380px]">
                    <CandlestickChart
                      symbol={symbol}
                      timeframe={timeframe}
                      onChangeTimeframe={setTimeframe}
                      ohlcv={ohlcv}
                      ticker={activeTicker}
                      trades={trades}
                    />
                  </div>
                  <div className="lg:col-span-2 xl:col-span-2 h-full min-h-[340px]">
                    <OrderBookPanel
                      orderBook={orderBook}
                      recentTrades={recentTrades}
                      decimals={activeTicker?.decimals ?? 2}
                      onSelectPrice={(p) => setSelectedBookPrice(p)}
                    />
                  </div>
                  <div className="lg:col-span-3 xl:col-span-3 h-full min-h-[380px]">
                    <OrderTicket
                      symbol={symbol}
                      ticker={activeTicker}
                      portfolio={portfolio}
                      risk={risk}
                      accounts={accounts}
                      selectedBookPrice={selectedBookPrice}
                      onOrderSuccess={refreshAccountData}
                    />
                  </div>
                </div>

                <div className="xl:h-[240px] shrink-0">
                  <PositionsOrdersTable
                    positions={positions}
                    orders={orders}
                    trades={trades}
                    onClosePosition={async (id) => {
                      await api.closePosition(id);
                      showToast("Position closed at market", "ok");
                      refreshAccountData();
                    }}
                    onCancelOrder={async (id) => {
                      await api.cancelOrder(id);
                      showToast("Limit order canceled", "warn");
                      refreshAccountData();
                    }}
                  />
                </div>
              </div>
            </>
          )}

          {activeTab === "bots" && (
            <BotCommandCenter
              bots={bots}
              strategies={strategies}
              tickers={tickers}
              accounts={accounts}
              prefillBot={prefillBot}
              onRefresh={refreshAccountData}
            />
          )}

          {activeTab === "backtest" && (
            <BacktestLab
              strategies={strategies}
              tickers={tickers}
              onDeployToBot={(cfg) => {
                setPrefillBot(cfg);
                setActiveTab("bots");
                showToast(`Loaded ${cfg.strategy_id} parameters into Bot Builder`, "ok");
              }}
            />
          )}

          {activeTab === "risk" && (
            <RiskPortfolioView
              portfolio={portfolio}
              equityHistory={equityHistory}
              risk={risk}
              onRefresh={refreshAccountData}
            />
          )}

          {activeTab === "vault" && (
            <ExchangeVaultView
              supportedExchanges={supportedExchanges}
              accounts={accounts}
              webhooks={webhooks}
              onRefresh={refreshAccountData}
            />
          )}

          {activeTab === "logs" && <AuditLogsView logs={logs} onRefresh={refreshAccountData} />}
        </main>
      </div>

      {/* Live Execution / Alert Toast */}
      {toast && (
        <div
          className={`fixed bottom-4 right-4 z-50 px-4 py-2.5 rounded-xl border shadow-2xl text-xs font-semibold backdrop-blur ${
            toast.tone === "err"
              ? "bg-rose-950/90 border-rose-500/50 text-rose-200"
              : toast.tone === "warn"
              ? "bg-amber-950/90 border-amber-500/50 text-amber-200"
              : "bg-slate-900/95 border-cyan-500/40 text-cyan-200"
          }`}
        >
          {toast.title}
        </div>
      )}
    </div>
  );
}
