import type {
  AlertWebhook,
  BacktestResult,
  Bot,
  BotLog,
  EquitySnapshotPoint,
  ExchangeAccount,
  ExecutionMode,
  FeedStatus,
  MarketTrade,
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
} from "../types/trading";

const API_BASE = "/api/v1";

let authToken: string | null =
  typeof window !== "undefined" ? window.localStorage.getItem("aq_token") : null;

export function setAuthToken(token: string | null): void {
  authToken = token;
  if (typeof window !== "undefined") {
    if (token) window.localStorage.setItem("aq_token", token);
    else window.localStorage.removeItem("aq_token");
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string> | undefined),
  };
  if (authToken) {
    headers.Authorization = `Bearer ${authToken}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
  });

  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      msg = errBody.detail || errBody.message || msg;
    } catch {
      // ignore parse errors
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  bootstrapSession: async () => {
    const res = await request<{ access_token: string; user: Record<string, unknown> }>("/auth/session");
    setAuthToken(res.access_token);
    return res;
  },
  resetPaperAccount: () => request<{ status: string; paper_cash_usd: number }>("/auth/reset-paper-account", { method: "POST" }),

  // Market
  getFeedStatus: () => request<FeedStatus>("/market/status"),
  setFeedPreference: (mode: "auto" | "ccxt" | "simulated", exchange_id?: string) =>
    request<FeedStatus>("/market/feed-preference", {
      method: "POST",
      body: JSON.stringify({ mode, exchange_id }),
    }),
  getTickers: () => request<{ tickers: Ticker[]; feed_mode: string }>("/market/tickers"),
  getOhlcv: (symbol: string, timeframe: string, limit = 200) =>
    request<OhlcvResponse>(
      `/market/ohlcv?symbol=${encodeURIComponent(symbol)}&timeframe=${encodeURIComponent(timeframe)}&limit=${limit}`
    ),
  getOrderBook: (symbol: string) =>
    request<OrderBook>(`/market/orderbook?symbol=${encodeURIComponent(symbol)}`),
  getRecentTrades: (symbol: string) =>
    request<{ symbol: string; trades: MarketTrade[] }>(
      `/market/recent-trades?symbol=${encodeURIComponent(symbol)}`
    ),

  // Trading & Portfolio
  getPortfolio: () =>
    request<{ summary: PortfolioSummary; equity_history: EquitySnapshotPoint[] }>("/trading/portfolio"),
  getPositions: (status: "OPEN" | "CLOSED" | "ALL" = "OPEN") =>
    request<{ positions: Position[] }>(`/trading/positions?status=${status}`),
  closePosition: (positionId: string) =>
    request<{ order: Order; trade: Trade | null }>(`/trading/positions/${positionId}/close`, {
      method: "POST",
    }),
  getOrders: (status?: string) =>
    request<{ orders: Order[] }>(`/trading/orders${status ? `?status=${status}` : ""}`),
  placeOrder: (payload: {
    symbol: string;
    side: "BUY" | "SELL";
    order_type: "MARKET" | "LIMIT" | "STOP_MARKET";
    quantity: number;
    price?: number;
    leverage?: number;
    stop_loss?: number;
    take_profit?: number;
    trailing_stop_pct?: number;
    execution_mode?: ExecutionMode;
    exchange_account_id?: string | null;
  }) =>
    request<{ order: Order; trade: Trade | null; position: Position | null }>("/trading/orders", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  cancelOrder: (orderId: string) =>
    request<{ order: Order }>(`/trading/orders/${orderId}`, { method: "DELETE" }),
  getTrades: (limit = 100) => request<{ trades: Trade[] }>(`/trading/trades?limit=${limit}`),
  previewPositionSize: (payload: {
    symbol: string;
    entry_price: number;
    stop_loss_price?: number;
    risk_pct: number;
  }) =>
    request<{ recommended_quantity: number; notional_usd: number; equity_usd: number }>(
      "/trading/size-preview",
      { method: "POST", body: JSON.stringify(payload) }
    ),

  // Bots
  getStrategies: () => request<{ strategies: StrategySpec[] }>("/bots/strategies"),
  getBots: () => request<{ bots: Bot[] }>("/bots"),
  createBot: (payload: {
    name: string;
    symbol: string;
    timeframe: string;
    strategy_id: string;
    execution_mode: ExecutionMode;
    exchange_account_id?: string | null;
    allocation_usd: number;
    leverage: number;
    stop_loss_pct: number;
    take_profit_pct: number;
    trailing_stop_pct: number;
    poll_interval_sec: number;
    params: Record<string, number>;
  }) =>
    request<{ bot: Bot }>("/bots", { method: "POST", body: JSON.stringify(payload) }),
  startBot: (botId: string) =>
    request<{ bot: Bot; evaluation: Record<string, unknown> }>(`/bots/${botId}/start`, {
      method: "POST",
    }),
  pauseBot: (botId: string) => request<{ bot: Bot }>(`/bots/${botId}/pause`, { method: "POST" }),
  stopBot: (botId: string) => request<{ bot: Bot }>(`/bots/${botId}/stop`, { method: "POST" }),
  tickBot: (botId: string) =>
    request<{ bot: Bot; evaluation: Record<string, unknown> }>(`/bots/${botId}/tick`, {
      method: "POST",
    }),
  deleteBot: (botId: string) => request<{ deleted: boolean }>(`/bots/${botId}`, { method: "DELETE" }),
  getBotLogs: (limit = 120, level?: string) =>
    request<{ logs: BotLog[] }>(`/bots/logs?limit=${limit}${level ? `&level=${level}` : ""}`),

  // Backtest
  runBacktest: (payload: {
    symbol: string;
    timeframe: string;
    strategy_id: string;
    candle_limit: number;
    initial_capital_usd: number;
    position_size_pct: number;
    leverage: number;
    stop_loss_pct: number;
    take_profit_pct: number;
    trailing_stop_pct: number;
    fee_bps: number;
    slippage_bps: number;
    allow_short: boolean;
    params: Record<string, number>;
  }) => request<BacktestResult>("/backtest/run", { method: "POST", body: JSON.stringify(payload) }),
  getBacktestHistory: () => request<{ runs: BacktestResult[] }>("/backtest/history"),
  getBacktestDetail: (runId: string) => request<BacktestResult>(`/backtest/${runId}`),

  // Risk
  getRiskConfig: () => request<{ risk: RiskConfig }>("/risk/config"),
  updateRiskConfig: (payload: Partial<RiskConfig>) =>
    request<{ risk: RiskConfig }>("/risk/config", { method: "PUT", body: JSON.stringify(payload) }),
  armLiveTrading: (armed: boolean, confirmation_phrase = "") =>
    request<{ risk: RiskConfig }>("/risk/arm-live", {
      method: "POST",
      body: JSON.stringify({ armed, confirmation_phrase }),
    }),
  activateKillSwitch: () =>
    request<{ result: Record<string, unknown>; risk: RiskConfig }>("/risk/kill-switch/activate", {
      method: "POST",
    }),
  resetKillSwitch: () =>
    request<{ risk: RiskConfig }>("/risk/kill-switch/reset", { method: "POST" }),

  // Exchange Vault & Webhooks
  getSupportedExchanges: () =>
    request<{ exchanges: SupportedExchange[] }>("/exchanges/supported"),
  getExchangeAccounts: () => request<{ accounts: ExchangeAccount[] }>("/exchanges/accounts"),
  createExchangeAccount: (payload: {
    label: string;
    exchange_id: string;
    api_key: string;
    api_secret: string;
    passphrase?: string;
    is_testnet: boolean;
  }) =>
    request<{ account: ExchangeAccount }>("/exchanges/accounts", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  verifyExchangeAccount: (accountId: string) =>
    request<{
      verified: boolean;
      account: ExchangeAccount;
      balances?: Record<string, { total: number; free: number }>;
      error?: string;
    }>(`/exchanges/accounts/${accountId}/verify`, { method: "POST" }),
  deleteExchangeAccount: (accountId: string) =>
    request<{ deleted: boolean }>(`/exchanges/accounts/${accountId}`, { method: "DELETE" }),

  getWebhooks: () => request<{ webhooks: AlertWebhook[] }>("/exchanges/webhooks"),
  createWebhook: (payload: {
    name: string;
    channel: "telegram" | "discord" | "webhook";
    target: string;
    chat_id?: string;
    notify_executions: boolean;
    notify_risk: boolean;
  }) =>
    request<{ webhook: AlertWebhook }>("/exchanges/webhooks", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  testWebhooks: () => request<{ sent_count: number }>("/exchanges/webhooks/test", { method: "POST" }),
  deleteWebhook: (id: string) =>
    request<{ deleted: boolean }>(`/exchanges/webhooks/${id}`, { method: "DELETE" }),
};

export function createStreamSocket(
  onMessage: (event: { type: string; data: Record<string, unknown> }) => void,
  onStatus: (connected: boolean) => void
): () => void {
  let active = true;
  let ws: WebSocket | null = null;
  let timer: number | null = null;

  const connect = () => {
    if (!active) return;
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${proto}//${window.location.host}/ws/stream`;
    ws = new WebSocket(url);

    ws.onopen = () => {
      onStatus(true);
    };

    ws.onmessage = (evt) => {
      try {
        const parsed = JSON.parse(evt.data);
        onMessage(parsed);
      } catch {
        // ignore non-json
      }
    };

    ws.onclose = () => {
      onStatus(false);
      if (active) {
        timer = window.setTimeout(connect, 2500);
      }
    };

    ws.onerror = () => {
      ws?.close();
    };
  };

  connect();

  return () => {
    active = false;
    if (timer !== null) clearTimeout(timer);
    ws?.close();
  };
}
