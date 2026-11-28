from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from app.quant.indicators import compute_indicators, detect_market_regime

STRATEGY_CATALOG: list[dict[str, Any]] = [
    {
        "id": "ema_supertrend",
        "name": "EMA + SuperTrend Trend Following",
        "category": "Trend Following",
        "description": (
            "Captures sustained directional moves using EMA 20/50 trend alignment, "
            "SuperTrend ATR breakout flips, and ADX trend-strength filtering."
        ),
        "default_params": {
            "ema_fast": 20,
            "ema_slow": 50,
            "supertrend_period": 10,
            "supertrend_multiplier": 3.0,
            "adx_threshold": 18.0,
        },
        "param_schema": [
            {"key": "ema_fast", "label": "Fast EMA", "type": "int", "min": 5, "max": 50},
            {"key": "ema_slow", "label": "Slow EMA", "type": "int", "min": 20, "max": 200},
            {"key": "supertrend_period", "label": "SuperTrend ATR", "type": "int", "min": 5, "max": 30},
            {"key": "supertrend_multiplier", "label": "SuperTrend Mult", "type": "float", "min": 1.0, "max": 6.0},
            {"key": "adx_threshold", "label": "Min ADX Filter", "type": "float", "min": 10.0, "max": 45.0},
        ],
    },
    {
        "id": "rsi_bollinger",
        "name": "RSI + Bollinger Mean Reversion",
        "category": "Mean Reversion",
        "description": (
            "Buys statistical oversold extremes near the lower Bollinger Band with Z-Score confirmation "
            "and takes profit at mean reversion / overbought extremes."
        ),
        "default_params": {
            "rsi_period": 14,
            "rsi_oversold": 33.0,
            "rsi_overbought": 68.0,
            "bb_period": 20,
            "bb_std": 2.0,
            "zscore_entry": -1.5,
        },
        "param_schema": [
            {"key": "rsi_period", "label": "RSI Period", "type": "int", "min": 5, "max": 30},
            {"key": "rsi_oversold", "label": "RSI Oversold", "type": "float", "min": 15.0, "max": 45.0},
            {"key": "rsi_overbought", "label": "RSI Overbought", "type": "float", "min": 55.0, "max": 85.0},
            {"key": "bb_period", "label": "BB Period", "type": "int", "min": 10, "max": 50},
            {"key": "bb_std", "label": "BB StdDev", "type": "float", "min": 1.2, "max": 3.5},
            {"key": "zscore_entry", "label": "Z-Score Entry", "type": "float", "min": -3.0, "max": -0.5},
        ],
    },
    {
        "id": "macd_vwap",
        "name": "MACD + VWAP Institutional Momentum",
        "category": "Momentum",
        "description": (
            "Trades institutional momentum surges when MACD histogram accelerates across zero "
            "aligned with VWAP bias and above-average volume expansion."
        ),
        "default_params": {
            "macd_fast": 12,
            "macd_slow": 26,
            "macd_signal": 9,
            "min_vol_ratio": 0.9,
        },
        "param_schema": [
            {"key": "macd_fast", "label": "MACD Fast", "type": "int", "min": 5, "max": 24},
            {"key": "macd_slow", "label": "MACD Slow", "type": "int", "min": 15, "max": 50},
            {"key": "macd_signal", "label": "MACD Signal", "type": "int", "min": 5, "max": 20},
            {"key": "min_vol_ratio", "label": "Min Volume Ratio", "type": "float", "min": 0.5, "max": 3.0},
        ],
    },
    {
        "id": "grid_trading",
        "name": "Dynamic Range Grid Bot",
        "category": "Market Making / Grid",
        "description": (
            "Places automated geometric or arithmetic buy/sell grid levels inside a price corridor, "
            "harvesting volatility oscillations continuously."
        ),
        "default_params": {
            "grid_levels": 8,
            "range_pct": 6.0,
            "take_profit_grids": 1,
        },
        "param_schema": [
            {"key": "grid_levels", "label": "Grid Levels", "type": "int", "min": 3, "max": 30},
            {"key": "range_pct", "label": "Range +/- %", "type": "float", "min": 1.0, "max": 30.0},
            {"key": "take_profit_grids", "label": "TP Grid Steps", "type": "int", "min": 1, "max": 5},
        ],
    },
    {
        "id": "smart_dca",
        "name": "Smart DCA + Safety Orders",
        "category": "Accumulation / DCA",
        "description": (
            "Scales into dips using exponentially stepped safety orders and exits the averaged "
            "position when bounce reaches target profit."
        ),
        "default_params": {
            "max_safety_orders": 4,
            "price_deviation_pct": 1.5,
            "volume_scale": 1.4,
            "step_scale": 1.2,
            "target_profit_pct": 2.2,
        },
        "param_schema": [
            {"key": "max_safety_orders", "label": "Max Safety Orders", "type": "int", "min": 1, "max": 10},
            {"key": "price_deviation_pct", "label": "Deviation %", "type": "float", "min": 0.5, "max": 10.0},
            {"key": "volume_scale", "label": "Volume Scale", "type": "float", "min": 1.0, "max": 2.5},
            {"key": "step_scale", "label": "Step Scale", "type": "float", "min": 1.0, "max": 2.0},
            {"key": "target_profit_pct", "label": "Target Profit %", "type": "float", "min": 0.5, "max": 15.0},
        ],
    },
    {
        "id": "multi_factor_ensemble",
        "name": "Multi-Factor Alpha Ensemble",
        "category": "Multi-Factor Quant",
        "description": (
            "Institutional composite alpha model scoring Trend (35%), Momentum (25%), "
            "Mean Reversion (20%), and Volatility/Volume (20%) into unified -100..+100 conviction."
        ),
        "default_params": {
            "buy_threshold": 32.0,
            "sell_threshold": -32.0,
            "ema_fast": 20,
            "ema_slow": 50,
            "rsi_period": 14,
        },
        "param_schema": [
            {"key": "buy_threshold", "label": "Buy Alpha Threshold", "type": "float", "min": 15.0, "max": 80.0},
            {"key": "sell_threshold", "label": "Sell Alpha Threshold", "type": "float", "min": -80.0, "max": -15.0},
            {"key": "ema_fast", "label": "Fast EMA", "type": "int", "min": 5, "max": 50},
            {"key": "ema_slow", "label": "Slow EMA", "type": "int", "min": 20, "max": 200},
            {"key": "rsi_period", "label": "RSI Period", "type": "int", "min": 7, "max": 28},
        ],
    },
]


@dataclass
class StrategySignal:
    action: str  # "BUY" | "SELL" | "HOLD"
    score: float  # -100 to +100
    confidence: float  # 0.0 to 1.0
    reason: str
    suggested_sl: float | None = None
    suggested_tp: float | None = None
    size_multiplier: float = 1.0
    indicators: dict[str, Any] = field(default_factory=dict)
    runtime_state: dict[str, Any] = field(default_factory=dict)


def _snapshot(df: pd.DataFrame) -> dict[str, Any]:
    row = df.iloc[-1]
    return {
        "close": round(float(row["close"]), 6),
        "ema_20": round(float(row["ema_20"]), 6),
        "ema_50": round(float(row["ema_50"]), 6),
        "rsi": round(float(row["rsi"]), 2),
        "macd_hist": round(float(row["macd_hist"]), 6),
        "bb_upper": round(float(row["bb_upper"]), 6),
        "bb_lower": round(float(row["bb_lower"]), 6),
        "adx": round(float(row["adx"]), 2),
        "atr": round(float(row["atr"]), 6),
        "supertrend_dir": int(row["supertrend_dir"]),
        "vwap": round(float(row["vwap"]), 6),
        "zscore": round(float(row["zscore"]), 3),
        "vol_ratio": round(float(row["vol_ratio"]), 2),
        "regime": detect_market_regime(df),
    }


def evaluate_strategy(
    strategy_id: str,
    df: pd.DataFrame,
    params: dict[str, Any] | None = None,
    has_open_position: bool = False,
    open_position_side: str | None = None,
    open_entry_price: float | None = None,
    runtime_state: dict[str, Any] | None = None,
    precomputed: bool = False,
) -> StrategySignal:
    if len(df) < 5:
        return StrategySignal(action="HOLD", score=0.0, confidence=0.0, reason="Insufficient candle history")

    p = params or {}
    state = dict(runtime_state or {})
    ind_df = df if precomputed else compute_indicators(df, p)
    snap = _snapshot(ind_df)

    curr = ind_df.iloc[-1]
    prev = ind_df.iloc[-2]
    price = float(curr["close"])
    atr_val = max(float(curr["atr"]), price * 0.002)

    if strategy_id == "ema_supertrend":
        adx_min = float(p.get("adx_threshold", 18.0))
        st_curr = int(curr["supertrend_dir"])
        st_prev = int(prev["supertrend_dir"])
        ema_fast = float(curr["ema_20"])
        ema_slow = float(curr["ema_50"])
        adx_val = float(curr["adx"])

        bull_aligned = ema_fast > ema_slow and st_curr == 1
        bear_aligned = ema_fast < ema_slow and st_curr == -1
        bull_flip = st_prev == -1 and st_curr == 1
        bear_flip = st_prev == 1 and st_curr == -1

        score = 0.0
        score += 35.0 if ema_fast > ema_slow else -35.0
        score += 35.0 if st_curr == 1 else -35.0
        score += 20.0 if price > ema_fast else -20.0
        if adx_val < adx_min:
            score *= 0.5

        if (bull_flip or (bull_aligned and not has_open_position)) and adx_val >= adx_min:
            return StrategySignal(
                action="BUY",
                score=round(min(100.0, max(20.0, score)), 2),
                confidence=round(min(0.95, 0.55 + adx_val / 100.0), 2),
                suggested_sl=round(price - 2.0 * atr_val, 6),
                suggested_tp=round(price + 3.8 * atr_val, 6),
                reason=f"Bullish EMA20>{round(ema_slow,2)} & SuperTrend(+1) with ADX={adx_val:.1f}",
                indicators=snap,
                runtime_state=state,
            )
        if bear_flip or (bear_aligned and open_position_side == "LONG"):
            return StrategySignal(
                action="SELL",
                score=round(max(-100.0, min(-20.0, score)), 2),
                confidence=round(min(0.95, 0.55 + adx_val / 100.0), 2),
                suggested_sl=round(price + 2.0 * atr_val, 6),
                suggested_tp=round(price - 3.8 * atr_val, 6),
                reason=f"Bearish SuperTrend(-1) / EMA20<EMA50 crossover (ADX={adx_val:.1f})",
                indicators=snap,
                runtime_state=state,
            )
        return StrategySignal(
            action="HOLD",
            score=round(score, 2),
            confidence=0.3,
            reason=f"Awaiting clean trend alignment (ST={st_curr}, ADX={adx_val:.1f})",
            indicators=snap,
            runtime_state=state,
        )

    if strategy_id == "rsi_bollinger":
        rsi_val = float(curr["rsi"])
        rsi_os = float(p.get("rsi_oversold", 33.0))
        rsi_ob = float(p.get("rsi_overbought", 68.0))
        bb_lower = float(curr["bb_lower"])
        bb_upper = float(curr["bb_upper"])
        bb_mid = float(curr["bb_middle"])
        z_val = float(curr["zscore"])
        z_entry = float(p.get("zscore_entry", -1.5))

        score = (50.0 - rsi_val) * 1.4 - z_val * 18.0
        score = max(-100.0, min(100.0, score))

        if (rsi_val <= rsi_os and (price <= bb_lower * 1.004 or z_val <= z_entry)) or (
            z_val <= z_entry - 0.6 and rsi_val < 42.0
        ):
            return StrategySignal(
                action="BUY",
                score=round(max(35.0, score), 2),
                confidence=round(min(0.92, 0.55 + abs(z_val) * 0.12), 2),
                suggested_sl=round(price - 2.2 * atr_val, 6),
                suggested_tp=round(max(bb_mid, price + 2.5 * atr_val), 6),
                reason=f"Oversold mean-reversion trigger: RSI={rsi_val:.1f}, Z={z_val:.2f}, near BB lower",
                indicators=snap,
                runtime_state=state,
            )
        if rsi_val >= rsi_ob or (open_position_side == "LONG" and price >= bb_upper * 0.997 and z_val >= 1.4):
            return StrategySignal(
                action="SELL",
                score=round(min(-35.0, score), 2),
                confidence=round(min(0.9, 0.55 + abs(z_val) * 0.12), 2),
                suggested_sl=round(price + 2.2 * atr_val, 6),
                suggested_tp=round(min(bb_mid, price - 2.5 * atr_val), 6),
                reason=f"Overbought mean-reversion exit/short: RSI={rsi_val:.1f}, Z={z_val:.2f}",
                indicators=snap,
                runtime_state=state,
            )
        return StrategySignal(
            action="HOLD",
            score=round(score, 2),
            confidence=0.25,
            reason=f"Within equilibrium band (RSI={rsi_val:.1f}, Z={z_val:.2f})",
            indicators=snap,
            runtime_state=state,
        )

    if strategy_id == "macd_vwap":
        hist_curr = float(curr["macd_hist"])
        hist_prev = float(prev["macd_hist"])
        vwap_val = float(curr["vwap"])
        vol_ratio = float(curr["vol_ratio"])
        min_vol = float(p.get("min_vol_ratio", 0.9))

        hist_rising = hist_curr > hist_prev
        bull_cross = hist_prev <= 0.0 < hist_curr or (hist_curr > 0 and hist_rising and price > vwap_val)
        bear_cross = hist_prev >= 0.0 > hist_curr or (hist_curr < 0 and not hist_rising and price < vwap_val)

        score = (35.0 if price > vwap_val else -35.0) + (35.0 if hist_curr > 0 else -35.0) + (
            20.0 if hist_rising else -20.0
        )

        if bull_cross and price > vwap_val and vol_ratio >= min_vol:
            return StrategySignal(
                action="BUY",
                score=round(max(30.0, score), 2),
                confidence=round(min(0.92, 0.52 + min(vol_ratio, 2.5) * 0.15), 2),
                suggested_sl=round(min(vwap_val, price - 1.8 * atr_val), 6),
                suggested_tp=round(price + 3.4 * atr_val, 6),
                reason=f"MACD bullish momentum above VWAP with {vol_ratio:.2f}x volume",
                indicators=snap,
                runtime_state=state,
            )
        if bear_cross and (price < vwap_val or open_position_side == "LONG"):
            return StrategySignal(
                action="SELL",
                score=round(min(-30.0, score), 2),
                confidence=round(min(0.90, 0.52 + min(vol_ratio, 2.5) * 0.14), 2),
                suggested_sl=round(max(vwap_val, price + 1.8 * atr_val), 6),
                suggested_tp=round(price - 3.4 * atr_val, 6),
                reason=f"MACD bearish momentum breakdown vs VWAP (hist={hist_curr:.4f})",
                indicators=snap,
                runtime_state=state,
            )
        return StrategySignal(
            action="HOLD",
            score=round(score, 2),
            confidence=0.25,
            reason=f"Momentum neutral (MACD_hist={hist_curr:.4f}, Vol={vol_ratio:.2f}x)",
            indicators=snap,
            runtime_state=state,
        )

    if strategy_id == "grid_trading":
        levels_count = max(3, int(p.get("grid_levels", 8)))
        range_pct = max(1.0, float(p.get("range_pct", 6.0))) / 100.0
        anchor = float(state.get("grid_anchor") or price)
        if abs(price - anchor) / anchor > range_pct * 1.35:
            anchor = price
            state["filled_levels"] = []
        state["grid_anchor"] = anchor

        lower = anchor * (1.0 - range_pct)
        upper = anchor * (1.0 + range_pct)
        step = (upper - lower) / levels_count
        grid_prices = [round(lower + i * step, 6) for i in range(levels_count + 1)]
        filled_levels: list[int] = list(state.get("filled_levels", []))

        current_level = max(0, min(levels_count, int((price - lower) / step)))
        prev_level = int(state.get("last_level", current_level))
        state["last_level"] = current_level
        state["grid_bounds"] = {"lower": round(lower, 4), "upper": round(upper, 4), "step": round(step, 4)}

        if current_level < prev_level and current_level not in filled_levels:
            filled_levels.append(current_level)
            state["filled_levels"] = filled_levels
            return StrategySignal(
                action="BUY",
                score=55.0,
                confidence=0.78,
                size_multiplier=round(1.0 / max(2, levels_count // 2), 3),
                suggested_sl=round(lower * 0.985, 6),
                suggested_tp=round(price + step * int(p.get("take_profit_grids", 1)), 6),
                reason=f"Grid Buy triggered at level {current_level}/{levels_count} (${grid_prices[current_level]:,.2f})",
                indicators=snap,
                runtime_state=state,
            )
        if current_level > prev_level and (len(filled_levels) > 0 or has_open_position):
            if filled_levels:
                filled_levels.pop(0)
            state["filled_levels"] = filled_levels
            return StrategySignal(
                action="SELL",
                score=-55.0,
                confidence=0.78,
                size_multiplier=round(1.0 / max(2, levels_count // 2), 3),
                reason=f"Grid Take-Profit Sell at level {current_level}/{levels_count} (${grid_prices[current_level]:,.2f})",
                indicators=snap,
                runtime_state=state,
            )
        return StrategySignal(
            action="HOLD",
            score=0.0,
            confidence=0.4,
            reason=f"Price in Grid Zone [{lower:,.2f} - {upper:,.2f}] (Level {current_level}/{levels_count})",
            indicators=snap,
            runtime_state=state,
        )

    if strategy_id == "smart_dca":
        max_so = int(p.get("max_safety_orders", 4))
        dev_pct = float(p.get("price_deviation_pct", 1.5)) / 100.0
        vol_scale = float(p.get("volume_scale", 1.4))
        step_scale = float(p.get("step_scale", 1.2))
        tp_pct = float(p.get("target_profit_pct", 2.2)) / 100.0

        so_count = int(state.get("safety_orders_filled", 0))
        base_price = float(state.get("base_entry_price", open_entry_price or 0.0))

        if not has_open_position:
            state["safety_orders_filled"] = 0
            state["base_entry_price"] = price
            rsi_val = float(curr["rsi"])
            if rsi_val <= 62.0:
                return StrategySignal(
                    action="BUY",
                    score=48.0,
                    confidence=0.72,
                    size_multiplier=0.35,
                    suggested_tp=round(price * (1.0 + tp_pct), 6),
                    reason=f"Smart DCA Base Order triggered at ${price:,.2f} (RSI={rsi_val:.1f})",
                    indicators=snap,
                    runtime_state=state,
                )
            return StrategySignal(
                action="HOLD",
                score=10.0,
                confidence=0.3,
                reason=f"Smart DCA waiting for non-overbought entry (RSI={rsi_val:.1f})",
                indicators=snap,
                runtime_state=state,
            )

        avg_entry = open_entry_price or base_price or price
        if price >= avg_entry * (1.0 + tp_pct):
            state["safety_orders_filled"] = 0
            state["base_entry_price"] = 0.0
            return StrategySignal(
                action="SELL",
                score=-70.0,
                confidence=0.88,
                reason=f"Smart DCA Take Profit reached (+{((price / avg_entry) - 1) * 100:.2f}%)",
                indicators=snap,
                runtime_state=state,
            )

        if so_count < max_so and base_price > 0:
            cumulative_drop = dev_pct * sum(step_scale ** i for i in range(so_count + 1))
            next_so_price = base_price * (1.0 - cumulative_drop)
            if price <= next_so_price:
                so_count += 1
                state["safety_orders_filled"] = so_count
                mult = round(0.35 * (vol_scale ** so_count), 3)
                return StrategySignal(
                    action="BUY",
                    score=65.0,
                    confidence=0.8,
                    size_multiplier=min(mult, 1.5),
                    reason=f"DCA Safety Order #{so_count}/{max_so} filled at ${price:,.2f} (avg=${avg_entry:,.2f})",
                    indicators=snap,
                    runtime_state=state,
                )

        return StrategySignal(
            action="HOLD",
            score=15.0,
            confidence=0.4,
            reason=f"DCA holding ({so_count}/{max_so} safety orders active, avg=${avg_entry:,.2f})",
            indicators=snap,
            runtime_state=state,
        )

    # Default / multi_factor_ensemble
    buy_thresh = float(p.get("buy_threshold", 32.0))
    sell_thresh = float(p.get("sell_threshold", -32.0))

    ema_fast = float(curr["ema_20"])
    ema_slow = float(curr["ema_50"])
    st_dir = int(curr["supertrend_dir"])
    rsi_val = float(curr["rsi"])
    macd_h = float(curr["macd_hist"])
    macd_h_prev = float(prev["macd_hist"])
    z_val = float(curr["zscore"])
    vwap_val = float(curr["vwap"])
    vol_ratio = float(curr["vol_ratio"])

    # 1. Trend factor (-35..+35)
    trend_score = (18.0 if ema_fast > ema_slow else -18.0) + (17.0 if st_dir == 1 else -17.0)
    # 2. Momentum factor (-25..+25)
    mom_score = (15.0 if macd_h > 0 else -15.0) + (10.0 if macd_h > macd_h_prev else -10.0)
    # 3. Mean Reversion factor (-20..+20)
    mr_score = max(-20.0, min(20.0, (50.0 - rsi_val) * 0.45 - z_val * 6.0))
    # 4. Volume & VWAP confirmation (-20..+20)
    vwap_score = (12.0 if price > vwap_val else -12.0) * min(1.6, max(0.6, vol_ratio))

    total_score = max(-100.0, min(100.0, trend_score + mom_score + mr_score + vwap_score))
    confidence = round(min(0.96, abs(total_score) / 100.0 + 0.15), 2)

    if total_score >= buy_thresh:
        return StrategySignal(
            action="BUY",
            score=round(total_score, 2),
            confidence=confidence,
            suggested_sl=round(price - 2.0 * atr_val, 6),
            suggested_tp=round(price + 3.5 * atr_val, 6),
            reason=(
                f"Ensemble Alpha={total_score:+.1f} >= {buy_thresh} "
                f"[Trend:{trend_score:+.0f} Mom:{mom_score:+.0f} MR:{mr_score:+.0f}]"
            ),
            indicators=snap,
            runtime_state=state,
        )
    if total_score <= sell_thresh:
        return StrategySignal(
            action="SELL",
            score=round(total_score, 2),
            confidence=confidence,
            suggested_sl=round(price + 2.0 * atr_val, 6),
            suggested_tp=round(price - 3.5 * atr_val, 6),
            reason=(
                f"Ensemble Alpha={total_score:+.1f} <= {sell_thresh} "
                f"[Trend:{trend_score:+.0f} Mom:{mom_score:+.0f} MR:{mr_score:+.0f}]"
            ),
            indicators=snap,
            runtime_state=state,
        )
    return StrategySignal(
        action="HOLD",
        score=round(total_score, 2),
        confidence=confidence,
        reason=f"Ensemble neutral (Alpha={total_score:+.1f}, Regime={snap['regime']})",
        indicators=snap,
        runtime_state=state,
    )
