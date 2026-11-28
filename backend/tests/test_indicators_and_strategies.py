import numpy as np
import pandas as pd

from app.quant.indicators import (
    adx,
    atr,
    bollinger_bands,
    compute_indicators,
    ema,
    macd,
    rsi,
    supertrend,
)
from app.quant.strategies import STRATEGY_CATALOG, evaluate_strategy


def _make_trend_df(n: int = 120, direction: int = 1) -> pd.DataFrame:
    t0 = 1_700_000_000
    times = [t0 + i * 300 for i in range(n)]
    base = 100.0 + direction * np.linspace(0, 35, n) + np.sin(np.linspace(0, 8, n)) * 1.5
    close = np.maximum(10.0, base)
    open_ = np.roll(close, 1)
    open_[0] = close[0]
    high = np.maximum(open_, close) + 1.2
    low = np.minimum(open_, close) - 1.2
    vol = np.full(n, 1000.0)
    return pd.DataFrame(
        {
            "time": times,
            "timestamp": [f"2026-01-01T00:{i%60:02d}:00Z" for i in range(n)],
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": vol,
        }
    )


def test_technical_indicators_bounded_and_finite():
    df = _make_trend_df(150, direction=1)
    ind = compute_indicators(df)

    assert len(ind) == 150
    for col in ["ema_20", "ema_50", "rsi", "macd_hist", "bb_upper", "bb_lower", "atr", "adx", "supertrend"]:
        assert not ind[col].isna().any(), f"Column {col} contains NaN"

    assert (ind["rsi"] >= 0.0).all() and (ind["rsi"] <= 100.0).all()
    assert (ind["bb_upper"] >= ind["bb_middle"]).all()
    assert (ind["bb_middle"] >= ind["bb_lower"]).all()
    assert (ind["atr"] > 0.0).all()

    r_up = rsi(df["close"], 14)
    assert float(r_up.iloc[-1]) > 55.0

    _, st_dir = supertrend(df["high"], df["low"], df["close"])
    assert int(st_dir.iloc[-1]) == 1

    e_fast = ema(df["close"], 12)
    e_slow = ema(df["close"], 26)
    m, s, h = macd(df["close"])
    assert abs(float((e_fast - e_slow).iloc[-1] - m.iloc[-1])) < 1e-9
    assert abs(float((m - s).iloc[-1] - h.iloc[-1])) < 1e-9

    adx_s, _, _ = adx(df["high"], df["low"], df["close"])
    assert float(adx_s.iloc[-1]) > 15.0

    atr_s = atr(df["high"], df["low"], df["close"])
    assert float(atr_s.iloc[-1]) > 0.0

    u, mid, low, _, _ = bollinger_bands(df["close"])
    assert float(u.iloc[-1]) > float(mid.iloc[-1]) > float(low.iloc[-1])


def test_all_six_strategies_evaluate_cleanly():
    up_df = _make_trend_df(120, direction=1)
    dn_df = _make_trend_df(120, direction=-1)

    assert len(STRATEGY_CATALOG) == 6
    for strat in STRATEGY_CATALOG:
        sid = strat["id"]
        sig_up = evaluate_strategy(sid, up_df, strat["default_params"])
        sig_dn = evaluate_strategy(sid, dn_df, strat["default_params"], has_open_position=True, open_position_side="LONG", open_entry_price=120.0)
        assert sig_up.action in ("BUY", "SELL", "HOLD")
        assert sig_dn.action in ("BUY", "SELL", "HOLD")
        assert -100.0 <= sig_up.score <= 100.0
        assert 0.0 <= sig_up.confidence <= 1.0
        assert isinstance(sig_up.reason, str) and len(sig_up.reason) > 0
