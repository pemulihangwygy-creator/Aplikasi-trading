export type NavTab = "terminal" | "bots" | "backtest" | "risk" | "vault" | "logs";

export type ExecutionMode = "paper" | "testnet" | "live";

export interface Ticker {
  symbol: string;
  base: string;
  quote: string;
  price: number;
  bid: number;
  ask: number;
  spread_bps: number;
  high_24h: number;
  low_24h: number;
  change_24h_pct: number;
  volume_24h_usd: number;
  last_candle_volume: number;
  decimals: number;
  feed_mode: string;
  updated_at: number;
}

export interface Candle {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface LinePoint {
  time: number;
  value: number;
  dir?: number;
}

export interface OhlcvResponse {
  symbol: string;
  timeframe: string;
  feed_mode: string;
  regime: string;
  candles: Candle[];
  overlays: {
    ema_20: LinePoint[];
    ema_50: LinePoint[];
    ema_200: LinePoint[];
    bb_upper: LinePoint[];
    bb_lower: LinePoint[];
    supertrend: LinePoint[];
    vwap: LinePoint[];
  };
  latest_indicators: {
    rsi: number;
    stoch_k: number;
    macd: number;
    macd_signal: number;
    macd_hist: number;
    atr: number;
    adx: number;
    zscore: number;
    supertrend_dir: number;
    vol_ratio: number;
  };
}

export interface OrderBookLevel {
  price: number;
  quantity: number;
  total: number;
}

export interface OrderBook {
  symbol: string;
  bids: OrderBookLevel[];
  asks: OrderBookLevel[];
  mid_price: number;
  spread: number;
  spread_bps: number;
}

export interface MarketTrade {
  id: string;
  price: number;
  quantity: number;
  side: "BUY" | "SELL";
  timestamp: number;
}

export interface Position {
  id: string;
  bot_id: string | null;
  execution_mode: ExecutionMode;
  symbol: string;
  side: "LONG" | "SHORT";
  quantity: number;
  entry_price: number;
  mark_price: number;
  leverage: number;
  margin_used_usd: number;
  stop_loss: number | null;
  take_profit: number | null;
  trailing_stop_pct: number;
  unrealized_pnl_usd: number;
  realized_pnl_usd: number;
  pnl_pct: number;
  fees_paid_usd: number;
  status: "OPEN" | "CLOSED";
  opened_at: string;
  closed_at: string | null;
}

export interface Order {
  id: string;
  bot_id: string | null;
  execution_mode: ExecutionMode;
  external_order_id: string | null;
  symbol: string;
  side: "BUY" | "SELL";
  order_type: "MARKET" | "LIMIT" | "STOP_MARKET";
  quantity: number;
  price: number | null;
  filled_quantity: number;
  avg_fill_price: number;
  fee_usd: number;
  leverage: number;
  stop_loss: number | null;
  take_profit: number | null;
  trailing_stop_pct: number;
  status: "OPEN" | "FILLED" | "CANCELED" | "REJECTED";
  reject_reason: string;
  created_at: string;
  filled_at: string | null;
}

export interface Trade {
  id: string;
  order_id: string;
  bot_id: string | null;
  execution_mode: ExecutionMode;
  symbol: string;
  side: "BUY" | "SELL";
  quantity: number;
  price: number;
  notional_usd: number;
  fee_usd: number;
  realized_pnl_usd: number;
  executed_at: string;
}

export interface PortfolioSummary {
  total_equity_usd: number;
  cash_available_usd: number;
  locked_margin_usd: number;
  unrealized_pnl_usd: number;
  realized_pnl_usd: number;
  total_fees_usd: number;
  daily_pnl_usd: number;
  daily_pnl_pct: number;
  total_return_pct: number;
  open_positions_count: number;
  total_trades: number;
  win_rate_pct: number;
  peak_equity_usd: number;
}

export interface EquitySnapshotPoint {
  timestamp: string;
  total_equity_usd: number;
  cash_usd: number;
  unrealized_pnl_usd: number;
}

export interface StrategyParamField {
  key: string;
  label: string;
  type: "int" | "float";
  min: number;
  max: number;
}

export interface StrategySpec {
  id: string;
  name: string;
  category: string;
  description: string;
  default_params: Record<string, number>;
  param_schema: StrategyParamField[];
}

export interface Bot {
  id: string;
  name: string;
  symbol: string;
  timeframe: string;
  strategy_id: string;
  execution_mode: ExecutionMode;
  exchange_account_id: string | null;
  allocation_usd: number;
  leverage: number;
  stop_loss_pct: number;
  take_profit_pct: number;
  trailing_stop_pct: number;
  poll_interval_sec: number;
  params: Record<string, number>;
  runtime_state: Record<string, unknown>;
  status: "STOPPED" | "RUNNING" | "PAUSED" | "ERROR";
  total_trades: number;
  winning_trades: number;
  win_rate_pct: number;
  realized_pnl_usd: number;
  last_signal: string;
  last_score: number;
  last_reason: string;
  last_tick_at: string | null;
  created_at: string;
}

export interface BotLog {
  id: string;
  bot_id: string | null;
  level: "INFO" | "SIGNAL" | "ORDER" | "RISK" | "ERROR";
  category: string;
  symbol: string;
  message: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface BacktestTrade {
  side: string;
  entry_time: string;
  exit_time: string;
  entry_price: number;
  exit_price: number;
  quantity: number;
  gross_pnl_usd: number;
  fees_usd: number;
  net_pnl_usd: number;
  return_pct: number;
  exit_reason: string;
}

export interface BacktestResult {
  id: string;
  symbol: string;
  timeframe: string;
  strategy_id: string;
  params: Record<string, number>;
  initial_capital_usd: number;
  final_equity_usd: number;
  total_return_pct: number;
  max_drawdown_pct: number;
  sharpe_ratio: number;
  sortino_ratio: number;
  calmar_ratio: number;
  win_rate_pct: number;
  profit_factor: number;
  total_trades: number;
  metrics?: {
    total_pnl_usd: number;
    max_drawdown_usd: number;
    expectancy_usd: number;
    avg_win_usd: number;
    avg_loss_usd: number;
    max_consecutive_losses: number;
    winning_trades: number;
    losing_trades: number;
    total_fees_usd: number;
  };
  equity_curve?: Array<{
    timestamp: string;
    equity: number;
    drawdown_pct: number;
    price: number;
  }>;
  trades?: BacktestTrade[];
  created_at: string;
}

export interface RiskConfig {
  max_risk_per_trade_pct: number;
  max_position_size_pct: number;
  max_open_positions: number;
  max_daily_loss_pct: number;
  max_total_drawdown_pct: number;
  require_stop_loss: boolean;
  default_stop_loss_pct: number;
  default_take_profit_pct: number;
  live_trading_armed: boolean;
  kill_switch_active: boolean;
  daily_start_equity: number;
  peak_equity: number;
  updated_at: string;
}

export interface SupportedExchange {
  id: string;
  name: string;
  requires_passphrase: boolean;
  supports_testnet: boolean;
}

export interface ExchangeAccount {
  id: string;
  label: string;
  exchange_id: string;
  api_key_masked: string;
  is_testnet: boolean;
  is_active: boolean;
  last_status: string;
  last_checked_at: string | null;
  created_at: string;
}

export interface AlertWebhook {
  id: string;
  name: string;
  channel: "telegram" | "discord" | "webhook";
  target_masked: string;
  chat_id: string;
  notify_executions: boolean;
  notify_risk: boolean;
  is_active: boolean;
  created_at: string;
}

export interface FeedStatus {
  preference_mode: "auto" | "ccxt" | "simulated";
  public_exchange: string;
  active_feed_mode: string;
  ccxt_reachable: boolean;
  last_ccxt_error: string;
  tracked_symbols: string[];
}
