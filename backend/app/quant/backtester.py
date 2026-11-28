from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from app.quant.indicators import compute_indicators
from app.quant.strategies import evaluate_strategy

TIMEFRAME_ANNUAL_BARS: dict[str, int] = {
    "1m": 525_600,
    "5m": 105_120,
    "15m": 35_040,
    "1h": 8_760,
    "4h": 2_190,
    "1d": 365,
}


@dataclass
class BacktestConfig:
    symbol: str
    timeframe: str
    strategy_id: str
    params: dict[str, Any] = field(default_factory=dict)
    initial_capital_usd: float = 10_000.0
    position_size_pct: float = 95.0
    leverage: float = 1.0
    stop_loss_pct: float = 2.0
    take_profit_pct: float = 4.5
    trailing_stop_pct: float = 0.0
    fee_bps: float = 8.0
    slippage_bps: float = 2.0
    allow_short: bool = False


@dataclass
class BacktestResult:
    initial_capital_usd: float
    final_equity_usd: float
    total_pnl_usd: float
    total_return_pct: float
    max_drawdown_pct: float
    max_drawdown_usd: float
    sharpe_ratio: float
    sortino_ratio: float
    calmar_ratio: float
    win_rate_pct: float
    profit_factor: float
    expectancy_usd: float
    avg_win_usd: float
    avg_loss_usd: float
    max_consecutive_losses: int
    total_trades: int
    winning_trades: int
    losing_trades: int
    total_fees_usd: float
    equity_curve: list[dict[str, Any]]
    trades: list[dict[str, Any]]


def run_backtest(df: pd.DataFrame, cfg: BacktestConfig) -> BacktestResult:
    if len(df) < 35:
        raise ValueError("Backtest requires at least 35 candles")

    ind_df = compute_indicators(df, cfg.params).reset_index(drop=True)
    fee_rate = cfg.fee_bps / 10_000.0
    slip_rate = cfg.slippage_bps / 10_000.0

    cash = float(cfg.initial_capital_usd)
    total_fees = 0.0
    pos_side: str | None = None
    pos_qty = 0.0
    pos_entry = 0.0
    pos_margin = 0.0
    pos_sl: float | None = None
    pos_tp: float | None = None
    pos_extreme = 0.0
    pos_entry_time = ""
    pos_entry_fee = 0.0

    runtime_state: dict[str, Any] = {}
    equity_curve: list[dict[str, Any]] = []
    trades: list[dict[str, Any]] = []

    peak_equity = cash
    max_dd_pct = 0.0
    max_dd_usd = 0.0

    warmup = min(30, len(ind_df) - 5)

    def _close_position(exit_price_raw: float, ts_str: str, reason: str) -> None:
        nonlocal cash, total_fees, pos_side, pos_qty, pos_entry, pos_margin
        nonlocal pos_sl, pos_tp, pos_extreme, pos_entry_fee

        if pos_side is None or pos_qty <= 0:
            return
        if pos_side == "LONG":
            fill_price = exit_price_raw * (1.0 - slip_rate)
            gross_pnl = (fill_price - pos_entry) * pos_qty
        else:
            fill_price = exit_price_raw * (1.0 + slip_rate)
            gross_pnl = (pos_entry - fill_price) * pos_qty

        exit_fee = fill_price * pos_qty * fee_rate
        total_fees += exit_fee
        net_pnl = gross_pnl - exit_fee - pos_entry_fee
        cash += pos_margin + gross_pnl - exit_fee
        pnl_pct = (net_pnl / max(pos_margin, 1e-9)) * 100.0

        trades.append(
            {
                "side": pos_side,
                "entry_time": pos_entry_time,
                "exit_time": ts_str,
                "entry_price": round(pos_entry, 6),
                "exit_price": round(fill_price, 6),
                "quantity": round(pos_qty, 8),
                "gross_pnl_usd": round(gross_pnl, 2),
                "fees_usd": round(exit_fee + pos_entry_fee, 2),
                "net_pnl_usd": round(net_pnl, 2),
                "return_pct": round(pnl_pct, 2),
                "exit_reason": reason,
            }
        )
        pos_side = None
        pos_qty = 0.0
        pos_entry = 0.0
        pos_margin = 0.0
        pos_sl = None
        pos_tp = None
        pos_extreme = 0.0
        pos_entry_fee = 0.0

    def _open_position(side: str, entry_price_raw: float, ts_str: str, size_mult: float = 1.0) -> None:
        nonlocal cash, total_fees, pos_side, pos_qty, pos_entry, pos_margin
        nonlocal pos_sl, pos_tp, pos_extreme, pos_entry_time, pos_entry_fee

        alloc_ratio = min(1.0, max(0.05, (cfg.position_size_pct / 100.0) * size_mult))
        margin = cash * alloc_ratio
        if margin <= 5.0:
            return
        fill_price = entry_price_raw * (1.0 + slip_rate) if side == "LONG" else entry_price_raw * (1.0 - slip_rate)
        notional = margin * max(1.0, cfg.leverage)
        qty = notional / fill_price
        entry_fee = notional * fee_rate

        if margin + entry_fee > cash:
            margin = cash / (1.0 + max(1.0, cfg.leverage) * fee_rate)
            notional = margin * max(1.0, cfg.leverage)
            qty = notional / fill_price
            entry_fee = notional * fee_rate

        cash -= margin + entry_fee
        total_fees += entry_fee

        pos_side = side
        pos_qty = qty
        pos_entry = fill_price
        pos_margin = margin
        pos_extreme = fill_price
        pos_entry_time = ts_str
        pos_entry_fee = entry_fee

        if cfg.stop_loss_pct > 0:
            pos_sl = (
                fill_price * (1.0 - cfg.stop_loss_pct / 100.0)
                if side == "LONG"
                else fill_price * (1.0 + cfg.stop_loss_pct / 100.0)
            )
        if cfg.take_profit_pct > 0:
            pos_tp = (
                fill_price * (1.0 + cfg.take_profit_pct / 100.0)
                if side == "LONG"
                else fill_price * (1.0 - cfg.take_profit_pct / 100.0)
            )

    for i in range(warmup, len(ind_df)):
        row = ind_df.iloc[i]
        ts = str(row["timestamp"])
        high_p = float(row["high"])
        low_p = float(row["low"])
        close_p = float(row["close"])

        # 1. Check intra-bar SL / TP / Trailing Stop if position open
        if pos_side is not None:
            if pos_side == "LONG":
                if high_p > pos_extreme:
                    pos_extreme = high_p
                    if cfg.trailing_stop_pct > 0:
                        trail_sl = pos_extreme * (1.0 - cfg.trailing_stop_pct / 100.0)
                        pos_sl = max(pos_sl or 0.0, trail_sl)
                if pos_sl is not None and low_p <= pos_sl:
                    reason = "TRAILING_STOP" if cfg.trailing_stop_pct > 0 else "STOP_LOSS"
                    _close_position(pos_sl, ts, reason)
                elif pos_tp is not None and high_p >= pos_tp:
                    _close_position(pos_tp, ts, "TAKE_PROFIT")
            else:
                if low_p < pos_extreme or pos_extreme == 0.0:
                    pos_extreme = low_p
                    if cfg.trailing_stop_pct > 0:
                        trail_sl = pos_extreme * (1.0 + cfg.trailing_stop_pct / 100.0)
                        pos_sl = min(pos_sl or float("inf"), trail_sl)
                if pos_sl is not None and high_p >= pos_sl:
                    reason = "TRAILING_STOP" if cfg.trailing_stop_pct > 0 else "STOP_LOSS"
                    _close_position(pos_sl, ts, reason)
                elif pos_tp is not None and low_p <= pos_tp:
                    _close_position(pos_tp, ts, "TAKE_PROFIT")

        # 2. Evaluate strategy signal on slice ending at bar i (zero lookahead)
        window_df = ind_df.iloc[: i + 1]
        signal = evaluate_strategy(
            strategy_id=cfg.strategy_id,
            df=window_df,
            params=cfg.params,
            has_open_position=pos_side is not None,
            open_position_side=pos_side,
            open_entry_price=pos_entry if pos_side is not None else None,
            runtime_state=runtime_state,
            precomputed=True,
        )
        runtime_state = signal.runtime_state

        if signal.action == "BUY":
            if pos_side == "SHORT":
                _close_position(close_p, ts, "SIGNAL_REVERSE")
            if pos_side is None:
                _open_position("LONG", close_p, ts, signal.size_multiplier)
        elif signal.action == "SELL":
            if pos_side == "LONG":
                _close_position(close_p, ts, "SIGNAL_EXIT")
            if pos_side is None and cfg.allow_short:
                _open_position("SHORT", close_p, ts, signal.size_multiplier)

        # 3. Mark-to-market equity
        unrealized = 0.0
        if pos_side == "LONG":
            unrealized = (close_p - pos_entry) * pos_qty
        elif pos_side == "SHORT":
            unrealized = (pos_entry - close_p) * pos_qty
        equity = cash + pos_margin + unrealized

        if equity > peak_equity:
            peak_equity = equity
        dd_usd = peak_equity - equity
        dd_pct = (dd_usd / peak_equity * 100.0) if peak_equity > 0 else 0.0
        if dd_pct > max_dd_pct:
            max_dd_pct = dd_pct
        if dd_usd > max_dd_usd:
            max_dd_usd = dd_usd

        equity_curve.append(
            {
                "timestamp": ts,
                "equity": round(equity, 2),
                "drawdown_pct": round(dd_pct, 3),
                "price": round(close_p, 6),
            }
        )

    # Close remaining open position at final close
    if pos_side is not None:
        last_row = ind_df.iloc[-1]
        _close_position(float(last_row["close"]), str(last_row["timestamp"]), "END_OF_TEST")
        if equity_curve:
            equity_curve[-1]["equity"] = round(cash, 2)

    final_equity = round(cash, 2)
    total_pnl = final_equity - cfg.initial_capital_usd
    total_ret_pct = (total_pnl / cfg.initial_capital_usd) * 100.0 if cfg.initial_capital_usd > 0 else 0.0

    # Risk-adjusted ratios
    eq_series = pd.Series([pt["equity"] for pt in equity_curve], dtype=float)
    returns = eq_series.pct_change().dropna()
    annual_bars = TIMEFRAME_ANNUAL_BARS.get(cfg.timeframe, 8_760)
    ann_factor = np.sqrt(annual_bars)

    if len(returns) > 2 and returns.std() > 1e-12:
        sharpe = float((returns.mean() / returns.std()) * ann_factor)
        downside = returns[returns < 0]
        downside_std = float(downside.std()) if len(downside) > 1 else 0.0
        sortino = float((returns.mean() / downside_std) * ann_factor) if downside_std > 1e-12 else sharpe
    else:
        sharpe = 0.0
        sortino = 0.0

    calmar = float(total_ret_pct / max_dd_pct) if max_dd_pct > 0.05 else 0.0

    wins = [t["net_pnl_usd"] for t in trades if t["net_pnl_usd"] > 0]
    losses = [t["net_pnl_usd"] for t in trades if t["net_pnl_usd"] <= 0]
    total_trades = len(trades)
    win_rate = (len(wins) / total_trades * 100.0) if total_trades > 0 else 0.0
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    profit_factor = (gross_profit / gross_loss) if gross_loss > 1e-9 else (gross_profit if gross_profit > 0 else 0.0)
    expectancy = (sum(t["net_pnl_usd"] for t in trades) / total_trades) if total_trades > 0 else 0.0
    avg_win = (gross_profit / len(wins)) if wins else 0.0
    avg_loss = (sum(losses) / len(losses)) if losses else 0.0

    max_consec_losses = 0
    curr_streak = 0
    for t in trades:
        if t["net_pnl_usd"] <= 0:
            curr_streak += 1
            max_consec_losses = max(max_consec_losses, curr_streak)
        else:
            curr_streak = 0

    return BacktestResult(
        initial_capital_usd=round(cfg.initial_capital_usd, 2),
        final_equity_usd=final_equity,
        total_pnl_usd=round(total_pnl, 2),
        total_return_pct=round(total_ret_pct, 2),
        max_drawdown_pct=round(max_dd_pct, 2),
        max_drawdown_usd=round(max_dd_usd, 2),
        sharpe_ratio=round(sharpe, 3),
        sortino_ratio=round(sortino, 3),
        calmar_ratio=round(calmar, 3),
        win_rate_pct=round(win_rate, 2),
        profit_factor=round(min(profit_factor, 99.99), 3),
        expectancy_usd=round(expectancy, 2),
        avg_win_usd=round(avg_win, 2),
        avg_loss_usd=round(avg_loss, 2),
        max_consecutive_losses=max_consec_losses,
        total_trades=total_trades,
        winning_trades=len(wins),
        losing_trades=len(losses),
        total_fees_usd=round(total_fees, 2),
        equity_curve=equity_curve,
        trades=trades,
    )
