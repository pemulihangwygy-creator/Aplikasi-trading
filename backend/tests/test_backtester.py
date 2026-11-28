import numpy as np
import pandas as pd

from app.quant.backtester import BacktestConfig, run_backtest


def _make_wave_df(n: int = 240) -> pd.DataFrame:
    t0 = 1_700_000_000
    x = np.linspace(0, 12 * np.pi, n)
    close = 50_000.0 + 3_500.0 * np.sin(x) + np.linspace(0, 4_000.0, n)
    open_ = np.roll(close, 1)
    open_[0] = close[0]
    high = np.maximum(open_, close) * 1.004
    low = np.minimum(open_, close) * 0.996
    vol = np.full(n, 250.0)
    return pd.DataFrame(
        {
            "time": [t0 + i * 300 for i in range(n)],
            "timestamp": [f"2026-02-01T{i//60:02d}:{i%60:02d}:00Z" for i in range(n)],
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": vol,
        }
    )


def test_backtest_produces_valid_equity_and_metrics():
    df = _make_wave_df(240)
    cfg = BacktestConfig(
        symbol="BTC/USDT",
        timeframe="5m",
        strategy_id="ema_supertrend",
        initial_capital_usd=10_000.0,
        position_size_pct=85.0,
        stop_loss_pct=2.5,
        take_profit_pct=5.0,
        trailing_stop_pct=1.5,
    )
    res = run_backtest(df, cfg)

    assert res.initial_capital_usd == 10_000.0
    assert res.final_equity_usd > 0.0
    assert len(res.equity_curve) > 150
    assert res.total_trades >= 1
    assert 0.0 <= res.win_rate_pct <= 100.0
    assert res.max_drawdown_pct >= 0.0
    assert res.total_fees_usd >= 0.0
    for pt in res.equity_curve:
        assert "equity" in pt and "drawdown_pct" in pt
