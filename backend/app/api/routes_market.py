from fastapi import APIRouter, HTTPException, Query

from app.engines.market_feed import market_feed
from app.quant.indicators import compute_indicators, detect_market_regime
from app.schemas.trading import FeedPreferenceRequest

router = APIRouter(prefix="/market", tags=["Market Data"])


@router.get("/status")
async def get_feed_status():
    return market_feed.get_status()


@router.post("/feed-preference")
async def update_feed_preference(req: FeedPreferenceRequest):
    try:
        return await market_feed.set_feed_preference(req.mode, req.exchange_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/tickers")
async def list_tickers():
    return {"tickers": market_feed.get_all_tickers(), "feed_mode": market_feed.feed_mode}


@router.get("/orderbook")
async def get_orderbook(symbol: str = Query(default="BTC/USDT")):
    try:
        return market_feed.get_orderbook(symbol)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/recent-trades")
async def get_recent_trades(symbol: str = Query(default="BTC/USDT")):
    return {"symbol": symbol, "trades": market_feed.get_recent_trades(symbol)}


@router.get("/ohlcv")
async def get_ohlcv_with_indicators(
    symbol: str = Query(default="BTC/USDT"),
    timeframe: str = Query(default="5m"),
    limit: int = Query(default=200, ge=30, le=500),
):
    try:
        df = market_feed.get_ohlcv_df(symbol, timeframe, limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    ind = compute_indicators(df)
    regime = detect_market_regime(ind)
    last = ind.iloc[-1]

    candles = []
    overlays = {
        "ema_20": [],
        "ema_50": [],
        "ema_200": [],
        "bb_upper": [],
        "bb_lower": [],
        "supertrend": [],
        "vwap": [],
    }
    for _, row in ind.iterrows():
        t = int(row["time"])
        candles.append(
            {
                "time": t,
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
                "volume": float(row["volume"]),
            }
        )
        overlays["ema_20"].append({"time": t, "value": round(float(row["ema_20"]), 6)})
        overlays["ema_50"].append({"time": t, "value": round(float(row["ema_50"]), 6)})
        overlays["ema_200"].append({"time": t, "value": round(float(row["ema_200"]), 6)})
        overlays["bb_upper"].append({"time": t, "value": round(float(row["bb_upper"]), 6)})
        overlays["bb_lower"].append({"time": t, "value": round(float(row["bb_lower"]), 6)})
        overlays["supertrend"].append(
            {
                "time": t,
                "value": round(float(row["supertrend"]), 6),
                "dir": int(row["supertrend_dir"]),
            }
        )
        overlays["vwap"].append({"time": t, "value": round(float(row["vwap"]), 6)})

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "feed_mode": market_feed.feed_mode,
        "regime": regime,
        "candles": candles,
        "overlays": overlays,
        "latest_indicators": {
            "rsi": round(float(last["rsi"]), 2),
            "stoch_k": round(float(last["stoch_k"]), 2),
            "macd": round(float(last["macd"]), 4),
            "macd_signal": round(float(last["macd_signal"]), 4),
            "macd_hist": round(float(last["macd_hist"]), 4),
            "atr": round(float(last["atr"]), 4),
            "adx": round(float(last["adx"]), 2),
            "zscore": round(float(last["zscore"]), 3),
            "supertrend_dir": int(last["supertrend_dir"]),
            "vol_ratio": round(float(last["vol_ratio"]), 2),
        },
    }
