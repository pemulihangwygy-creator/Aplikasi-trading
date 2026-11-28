from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    username: str = Field(min_length=2, max_length=80)
    password: str = Field(min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: str
    password: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict[str, Any]


class FeedPreferenceRequest(BaseModel):
    mode: Literal["auto", "ccxt", "simulated"]
    exchange_id: str | None = None


class CreateOrderRequest(BaseModel):
    symbol: str
    side: Literal["BUY", "SELL"]
    order_type: Literal["MARKET", "LIMIT", "STOP_MARKET"] = "MARKET"
    quantity: float = Field(gt=0)
    price: float | None = Field(default=None, gt=0)
    leverage: float = Field(default=1.0, ge=1.0, le=50.0)
    stop_loss: float | None = Field(default=None, gt=0)
    take_profit: float | None = Field(default=None, gt=0)
    trailing_stop_pct: float = Field(default=0.0, ge=0.0, le=50.0)
    execution_mode: Literal["paper", "testnet", "live"] = "paper"
    exchange_account_id: str | None = None


class CreateBotRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    symbol: str
    timeframe: Literal["1m", "5m", "15m", "1h", "4h", "1d"] = "5m"
    strategy_id: str
    execution_mode: Literal["paper", "testnet", "live"] = "paper"
    exchange_account_id: str | None = None
    allocation_usd: float = Field(default=5000.0, gt=10.0, le=1_000_000.0)
    leverage: float = Field(default=1.0, ge=1.0, le=20.0)
    stop_loss_pct: float = Field(default=2.0, ge=0.0, le=50.0)
    take_profit_pct: float = Field(default=4.5, ge=0.0, le=200.0)
    trailing_stop_pct: float = Field(default=0.0, ge=0.0, le=50.0)
    poll_interval_sec: int = Field(default=5, ge=2, le=300)
    params: dict[str, Any] = Field(default_factory=dict)


class UpdateBotRequest(BaseModel):
    name: str | None = None
    allocation_usd: float | None = Field(default=None, gt=10.0, le=1_000_000.0)
    stop_loss_pct: float | None = Field(default=None, ge=0.0, le=50.0)
    take_profit_pct: float | None = Field(default=None, ge=0.0, le=200.0)
    trailing_stop_pct: float | None = Field(default=None, ge=0.0, le=50.0)
    poll_interval_sec: int | None = Field(default=None, ge=2, le=300)
    params: dict[str, Any] | None = None


class BacktestRequest(BaseModel):
    symbol: str = "BTC/USDT"
    timeframe: Literal["1m", "5m", "15m", "1h", "4h", "1d"] = "5m"
    strategy_id: str = "ema_supertrend"
    candle_limit: int = Field(default=240, ge=50, le=500)
    initial_capital_usd: float = Field(default=10_000.0, gt=100.0, le=10_000_000.0)
    position_size_pct: float = Field(default=90.0, gt=5.0, le=100.0)
    leverage: float = Field(default=1.0, ge=1.0, le=20.0)
    stop_loss_pct: float = Field(default=2.0, ge=0.0, le=50.0)
    take_profit_pct: float = Field(default=4.5, ge=0.0, le=200.0)
    trailing_stop_pct: float = Field(default=0.0, ge=0.0, le=50.0)
    fee_bps: float = Field(default=8.0, ge=0.0, le=100.0)
    slippage_bps: float = Field(default=2.0, ge=0.0, le=100.0)
    allow_short: bool = False
    params: dict[str, Any] = Field(default_factory=dict)


class RiskConfigUpdateRequest(BaseModel):
    max_risk_per_trade_pct: float | None = Field(default=None, gt=0.1, le=25.0)
    max_position_size_pct: float | None = Field(default=None, gt=1.0, le=100.0)
    max_open_positions: int | None = Field(default=None, ge=1, le=50)
    max_daily_loss_pct: float | None = Field(default=None, gt=0.5, le=50.0)
    max_total_drawdown_pct: float | None = Field(default=None, gt=1.0, le=80.0)
    require_stop_loss: bool | None = None
    default_stop_loss_pct: float | None = Field(default=None, gt=0.1, le=50.0)
    default_take_profit_pct: float | None = Field(default=None, gt=0.1, le=200.0)


class ArmLiveRequest(BaseModel):
    armed: bool
    confirmation_phrase: str = ""


class CreateExchangeAccountRequest(BaseModel):
    label: str = Field(min_length=2, max_length=100)
    exchange_id: str
    api_key: str = Field(min_length=6)
    api_secret: str = Field(min_length=6)
    passphrase: str = ""
    is_testnet: bool = True


class CreateWebhookRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    channel: Literal["telegram", "discord", "webhook"]
    target: str = Field(min_length=5)
    chat_id: str = ""
    notify_executions: bool = True
    notify_risk: bool = True


class PositionSizePreviewRequest(BaseModel):
    symbol: str
    entry_price: float = Field(gt=0)
    stop_loss_price: float | None = Field(default=None, gt=0)
    risk_pct: float = Field(default=2.0, gt=0.1, le=20.0)


class TimestampedBase(BaseModel):
    created_at: datetime | None = None
