import numpy as np
import pandas as pd


def sma(series: pd.Series, period: int) -> pd.Series:
    return series.rolling(window=max(1, period), min_periods=1).mean()


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=max(1, period), adjust=False).mean()


def rma(series: pd.Series, period: int) -> pd.Series:
    """Wilder's Moving Average (matches TradingView PineScript ta.rma)."""
    p = max(1, period)
    return series.ewm(alpha=1.0 / p, adjust=False).mean()


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff().fillna(0.0)
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = rma(gain, period)
    avg_loss = rma(loss, period)

    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    result = 100.0 - (100.0 / (1.0 + rs))
    # When avg_loss == 0 and avg_gain > 0, RSI is 100.0; when both == 0, RSI is 50.0
    result = np.where((avg_loss <= 1e-12) & (avg_gain > 1e-12), 100.0, result)
    result = np.where((avg_gain <= 1e-12) & (avg_loss <= 1e-12), 50.0, result)
    return pd.Series(result, index=close.index, dtype=float).fillna(50.0).clip(0.0, 100.0)


def stoch_rsi(
    close: pd.Series,
    rsi_period: int = 14,
    stoch_period: int = 14,
    smooth_k: int = 3,
    smooth_d: int = 3,
) -> tuple[pd.Series, pd.Series]:
    r = rsi(close, rsi_period)
    lowest = r.rolling(window=stoch_period, min_periods=1).min()
    highest = r.rolling(window=stoch_period, min_periods=1).max()
    denom = (highest - lowest).replace(0.0, np.nan)
    raw_k = ((r - lowest) / denom * 100.0).fillna(50.0)
    k = sma(raw_k, smooth_k)
    d = sma(k, smooth_d)
    return k, d


def macd(
    close: pd.Series,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    ema_fast = ema(close, fast)
    ema_slow = ema(close, slow)
    macd_line = ema_fast - ema_slow
    signal_line = ema(macd_line, signal)
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def bollinger_bands(
    close: pd.Series,
    period: int = 20,
    std_dev: float = 2.0,
) -> tuple[pd.Series, pd.Series, pd.Series, pd.Series, pd.Series]:
    middle = sma(close, period)
    std = close.rolling(window=max(2, period), min_periods=1).std(ddof=0).fillna(0.0)
    upper = middle + std_dev * std
    lower = middle - std_dev * std
    width = ((upper - lower) / middle.replace(0.0, np.nan)).fillna(0.0)
    pct_b = ((close - lower) / (upper - lower).replace(0.0, np.nan)).fillna(0.5)
    return upper, middle, lower, width, pct_b


def atr(high: pd.Series, low: pd.Series, close: pd.Series, period: int = 14) -> pd.Series:
    prev_close = close.shift(1).fillna(close)
    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return rma(tr, period)


def adx(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = 14,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    up_move = high.diff().fillna(0.0)
    down_move = (-low.diff()).fillna(0.0)

    plus_dm = np.where((up_move > down_move) & (up_move > 0.0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0.0), down_move, 0.0)

    atr_val = atr(high, low, close, period).replace(0.0, np.nan)
    plus_di = 100.0 * rma(pd.Series(plus_dm, index=high.index), period) / atr_val
    minus_di = 100.0 * rma(pd.Series(minus_dm, index=high.index), period) / atr_val

    di_sum = (plus_di + minus_di).replace(0.0, np.nan)
    dx = 100.0 * (plus_di - minus_di).abs() / di_sum
    adx_series = rma(dx.fillna(0.0), period)
    return adx_series.fillna(20.0), plus_di.fillna(20.0), minus_di.fillna(20.0)


def supertrend(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = 10,
    multiplier: float = 3.0,
) -> tuple[pd.Series, pd.Series]:
    """Computes SuperTrend line and direction (+1 bullish, -1 bearish)."""
    n = len(close)
    if n == 0:
        return pd.Series(dtype=float), pd.Series(dtype=float)

    hl2 = ((high + low) / 2.0).to_numpy(dtype=float)
    atr_arr = atr(high, low, close, period).to_numpy(dtype=float)
    close_arr = close.to_numpy(dtype=float)

    basic_upper = hl2 + multiplier * atr_arr
    basic_lower = hl2 - multiplier * atr_arr

    final_upper = np.copy(basic_upper)
    final_lower = np.copy(basic_lower)
    st_line = np.zeros(n, dtype=float)
    direction = np.ones(n, dtype=int)

    for i in range(1, n):
        if basic_upper[i] < final_upper[i - 1] or close_arr[i - 1] > final_upper[i - 1]:
            final_upper[i] = basic_upper[i]
        else:
            final_upper[i] = final_upper[i - 1]

        if basic_lower[i] > final_lower[i - 1] or close_arr[i - 1] < final_lower[i - 1]:
            final_lower[i] = basic_lower[i]
        else:
            final_lower[i] = final_lower[i - 1]

        prev_dir = direction[i - 1]
        if prev_dir == 1:
            if close_arr[i] < final_lower[i]:
                direction[i] = -1
            else:
                direction[i] = 1
        else:
            if close_arr[i] > final_upper[i]:
                direction[i] = 1
            else:
                direction[i] = -1

        st_line[i] = final_lower[i] if direction[i] == 1 else final_upper[i]

    st_line[0] = final_lower[0]
    return pd.Series(st_line, index=close.index), pd.Series(direction, index=close.index)


def rolling_vwap(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    volume: pd.Series,
    window: int = 24,
) -> pd.Series:
    typical_price = (high + low + close) / 3.0
    pv = typical_price * volume
    cum_pv = pv.rolling(window=max(1, window), min_periods=1).sum()
    cum_vol = volume.rolling(window=max(1, window), min_periods=1).sum().replace(0.0, np.nan)
    return (cum_pv / cum_vol).fillna(close)


def zscore(close: pd.Series, period: int = 20) -> pd.Series:
    mean = sma(close, period)
    std = close.rolling(window=max(2, period), min_periods=1).std(ddof=0).replace(0.0, np.nan)
    return ((close - mean) / std).fillna(0.0)


def detect_market_regime(df: pd.DataFrame) -> str:
    if len(df) < 20:
        return "RANGING"
    last_adx = float(df["adx"].iloc[-1])
    last_ema20 = float(df["ema_20"].iloc[-1])
    last_ema50 = float(df["ema_50"].iloc[-1])
    last_bb_width = float(df["bb_width"].iloc[-1])

    if last_bb_width > 0.08:
        return "HIGH_VOLATILITY"
    if last_adx >= 24.0:
        if last_ema20 > last_ema50:
            return "TRENDING_UP"
        return "TRENDING_DOWN"
    return "RANGING"


def compute_indicators(df: pd.DataFrame, params: dict | None = None) -> pd.DataFrame:
    """Enrich OHLCV DataFrame with full suite of institutional technical indicators."""
    p = params or {}
    out = df.copy()

    close = out["close"].astype(float)
    high = out["high"].astype(float)
    low = out["low"].astype(float)
    volume = out["volume"].astype(float)

    ema_fast = int(p.get("ema_fast", 20))
    ema_slow = int(p.get("ema_slow", 50))
    rsi_len = int(p.get("rsi_period", 14))
    bb_len = int(p.get("bb_period", 20))
    bb_std = float(p.get("bb_std", 2.0))
    st_len = int(p.get("supertrend_period", 10))
    st_mult = float(p.get("supertrend_multiplier", 3.0))

    out["ema_9"] = ema(close, 9)
    out["ema_20"] = ema(close, ema_fast)
    out["ema_50"] = ema(close, ema_slow)
    out["ema_200"] = ema(close, 200)

    out["rsi"] = rsi(close, rsi_len)
    stoch_k, stoch_d = stoch_rsi(close, rsi_len)
    out["stoch_k"] = stoch_k
    out["stoch_d"] = stoch_d

    macd_line, macd_signal, macd_hist = macd(
        close,
        int(p.get("macd_fast", 12)),
        int(p.get("macd_slow", 26)),
        int(p.get("macd_signal", 9)),
    )
    out["macd"] = macd_line
    out["macd_signal"] = macd_signal
    out["macd_hist"] = macd_hist

    bb_u, bb_m, bb_l, bb_w, bb_pct = bollinger_bands(close, bb_len, bb_std)
    out["bb_upper"] = bb_u
    out["bb_middle"] = bb_m
    out["bb_lower"] = bb_l
    out["bb_width"] = bb_w
    out["bb_pct"] = bb_pct

    out["atr"] = atr(high, low, close, 14)
    adx_s, pdi, mdi = adx(high, low, close, 14)
    out["adx"] = adx_s
    out["plus_di"] = pdi
    out["minus_di"] = mdi

    st_line, st_dir = supertrend(high, low, close, st_len, st_mult)
    out["supertrend"] = st_line
    out["supertrend_dir"] = st_dir

    out["vwap"] = rolling_vwap(high, low, close, volume, window=24)
    out["zscore"] = zscore(close, 20)
    out["vol_sma_20"] = sma(volume, 20)
    out["vol_ratio"] = (volume / out["vol_sma_20"].replace(0.0, np.nan)).fillna(1.0)

    return out
