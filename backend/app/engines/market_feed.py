import asyncio
import logging
import math
import random
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import pandas as pd

from app.core.config import settings
from app.engines import ccxt_gateway
from app.engines.ws_hub import ws_hub

logger = logging.getLogger("aetherquant.market")

TIMEFRAME_SECONDS: dict[str, int] = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "4h": 14400,
    "1d": 86400,
}


@dataclass(frozen=True)
class SymbolSpec:
    symbol: str
    base: str
    quote: str
    seed_price: float
    volatility_1m: float
    spread_bps: float
    base_volume_usd: float
    decimals: int


DEFAULT_SYMBOLS: list[SymbolSpec] = [
    SymbolSpec("BTC/USDT", "BTC", "USDT", 96_420.0, 0.0014, 1.2, 2_840_000_000.0, 2),
    SymbolSpec("ETH/USDT", "ETH", "USDT", 3_415.0, 0.0019, 1.8, 1_420_000_000.0, 2),
    SymbolSpec("SOL/USDT", "SOL", "USDT", 228.40, 0.0028, 2.5, 690_000_000.0, 2),
    SymbolSpec("BNB/USDT", "BNB", "USDT", 648.50, 0.0017, 2.0, 310_000_000.0, 2),
    SymbolSpec("XRP/USDT", "XRP", "USDT", 1.4820, 0.0026, 3.0, 520_000_000.0, 4),
    SymbolSpec("AVAX/USDT", "AVAX", "USDT", 42.85, 0.0031, 3.2, 185_000_000.0, 2),
    SymbolSpec("DOGE/USDT", "DOGE", "USDT", 0.3840, 0.0034, 3.5, 410_000_000.0, 5),
    SymbolSpec("LINK/USDT", "LINK", "USDT", 19.65, 0.0025, 2.8, 165_000_000.0, 3),
]


class MarketFeedEngine:
    """Hybrid Market Data Engine supporting real CCXT public feeds + deterministic microstructure fallback."""

    def __init__(self) -> None:
        self.specs: dict[str, SymbolSpec] = {s.symbol: s for s in DEFAULT_SYMBOLS}
        self.preference_mode: str = settings.MARKET_FEED_MODE  # auto | ccxt | simulated
        self.public_exchange: str = settings.DEFAULT_PUBLIC_EXCHANGE
        self.feed_mode: str = "SIMULATED_ENGINE"
        self.last_ccxt_error: str = ""
        self.ccxt_reachable: bool = False

        self._rng = random.Random(20261128)
        self._candles: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self._tickers: dict[str, dict[str, Any]] = {}
        self._orderbooks: dict[str, dict[str, Any]] = {}
        self._recent_trades: dict[str, deque[dict[str, Any]]] = {}
        self._regime_phase: dict[str, float] = {}
        self._tick_callbacks: list[Callable[[dict[str, dict[str, Any]]], Awaitable[None]]] = []
        self._running = False
        self._task: asyncio.Task[None] | None = None

        self._bootstrap_simulated_history()

    def register_tick_callback(self, cb: Callable[[dict[str, dict[str, Any]]], Awaitable[None]]) -> None:
        self._tick_callbacks.append(cb)

    def _bootstrap_simulated_history(self) -> None:
        now_sec = int(time.time())
        for idx, spec in enumerate(self.specs.values()):
            self._regime_phase[spec.symbol] = idx * 0.9
            self._recent_trades[spec.symbol] = deque(maxlen=40)

            # Generate 280 1m base candles and derive other timeframes cleanly or individually
            for tf, tf_sec in TIMEFRAME_SECONDS.items():
                candles: list[dict[str, Any]] = []
                count = 260
                aligned_now = (now_sec // tf_sec) * tf_sec
                start_ts = aligned_now - (count - 1) * tf_sec
                price = spec.seed_price * (0.94 + 0.03 * math.sin(idx + 1.1))
                tf_scale = math.sqrt(tf_sec / 60.0)
                vol_sigma = spec.volatility_1m * min(tf_scale, 8.0)

                for i in range(count):
                    ts = start_ts + i * tf_sec
                    # Multi-wave trend + stochastic volatility so strategies & backtests see rich dynamics
                    macro_drift = 0.0008 * math.sin((i + idx * 17) / 22.0) + 0.0005 * math.cos(i / 41.0)
                    shock = self._rng.gauss(macro_drift, vol_sigma)
                    open_p = price
                    close_p = max(open_p * 0.25, open_p * math.exp(shock))
                    wick_up = abs(self._rng.gauss(0.0, vol_sigma * 0.65))
                    wick_dn = abs(self._rng.gauss(0.0, vol_sigma * 0.65))
                    high_p = max(open_p, close_p) * (1.0 + wick_up)
                    low_p = min(open_p, close_p) * (1.0 - wick_dn)
                    vol_base = (spec.base_volume_usd / max(close_p, 0.0001)) / 1440.0 * (tf_sec / 60.0)
                    volume = vol_base * (0.55 + abs(shock / max(vol_sigma, 1e-6)) * 0.7 + self._rng.random() * 0.6)

                    candles.append(
                        {
                            "time": ts,
                            "open": round(open_p, spec.decimals),
                            "high": round(high_p, spec.decimals),
                            "low": round(low_p, spec.decimals),
                            "close": round(close_p, spec.decimals),
                            "volume": round(volume, 4),
                        }
                    )
                    price = close_p

                self._candles[(spec.symbol, tf)] = candles

            last_1m = self._candles[(spec.symbol, "1m")][-1]
            open_24h = self._candles[(spec.symbol, "1m")][0]["open"]
            self._update_ticker_and_book(spec, last_1m["close"], open_24h, last_1m["volume"])

    def _update_ticker_and_book(
        self, spec: SymbolSpec, price: float, open_ref: float, last_vol: float
    ) -> None:
        half_spread = price * (spec.spread_bps / 20_000.0)
        bid = round(price - half_spread, spec.decimals)
        ask = round(price + half_spread, spec.decimals)
        change_pct = ((price - open_ref) / max(open_ref, 1e-9)) * 100.0

        candles_1m = self._candles[(spec.symbol, "1m")]
        high_24 = max(c["high"] for c in candles_1m[-120:])
        low_24 = min(c["low"] for c in candles_1m[-120:])

        self._tickers[spec.symbol] = {
            "symbol": spec.symbol,
            "base": spec.base,
            "quote": spec.quote,
            "price": round(price, spec.decimals),
            "bid": bid,
            "ask": ask,
            "spread_bps": spec.spread_bps,
            "high_24h": round(high_24, spec.decimals),
            "low_24h": round(low_24, spec.decimals),
            "change_24h_pct": round(change_pct, 2),
            "volume_24h_usd": round(spec.base_volume_usd * (0.9 + self._rng.random() * 0.2), 0),
            "last_candle_volume": round(last_vol, 4),
            "decimals": spec.decimals,
            "feed_mode": self.feed_mode,
            "updated_at": int(time.time()),
        }

        bids = []
        asks = []
        cum_b = 0.0
        cum_a = 0.0
        for lvl in range(1, 13):
            step = price * (spec.spread_bps / 10_000.0) * lvl * 0.85
            b_price = round(bid - step, spec.decimals)
            a_price = round(ask + step, spec.decimals)
            b_qty = round((8_000.0 / max(price, 0.01)) * (0.4 + self._rng.random() * 1.8) * (1 + lvl * 0.15), 4)
            a_qty = round((8_000.0 / max(price, 0.01)) * (0.4 + self._rng.random() * 1.8) * (1 + lvl * 0.15), 4)
            cum_b += b_qty
            cum_a += a_qty
            bids.append({"price": b_price, "quantity": b_qty, "total": round(cum_b, 4)})
            asks.append({"price": a_price, "quantity": a_qty, "total": round(cum_a, 4)})

        self._orderbooks[spec.symbol] = {
            "symbol": spec.symbol,
            "bids": bids,
            "asks": asks,
            "mid_price": round(price, spec.decimals),
            "spread": round(ask - bid, spec.decimals + 2),
            "spread_bps": spec.spread_bps,
        }

    async def probe_ccxt_feed(self) -> bool:
        if self.preference_mode == "simulated":
            self.ccxt_reachable = False
            self.feed_mode = "SIMULATED_ENGINE"
            self.last_ccxt_error = "Configured to use local simulated feed"
            return False

        try:
            ticker = await asyncio.wait_for(
                ccxt_gateway.fetch_public_ticker(self.public_exchange, "BTC/USDT"),
                timeout=4.0,
            )
            if ticker.get("last", 0.0) > 0:
                self.ccxt_reachable = True
                self.feed_mode = f"CCXT_PUBLIC_{self.public_exchange.upper()}"
                self.last_ccxt_error = ""
                await self._sync_all_from_ccxt()
                return True
        except Exception as exc:
            self.ccxt_reachable = False
            self.feed_mode = "SIMULATED_ENGINE"
            self.last_ccxt_error = str(exc)[:180]
            logger.info("CCXT public feed unavailable (%s); using built-in simulated market engine.", exc)
        return False

    async def _sync_all_from_ccxt(self) -> None:
        for sym, spec in self.specs.items():
            try:
                t = await ccxt_gateway.fetch_public_ticker(self.public_exchange, sym)
                if t["last"] > 0:
                    open_ref = t["last"] / (1.0 + (t["change_24h_pct"] / 100.0)) if t["change_24h_pct"] != -100 else t["last"]
                    self._update_ticker_and_book(spec, t["last"], open_ref, t["volume"])
            except Exception:
                continue

    async def set_feed_preference(self, mode: str, exchange_id: str | None = None) -> dict[str, Any]:
        if mode not in ("auto", "ccxt", "simulated"):
            raise ValueError("mode must be 'auto', 'ccxt', or 'simulated'")
        self.preference_mode = mode
        if exchange_id:
            self.public_exchange = exchange_id
        await self.probe_ccxt_feed()
        return self.get_status()

    def get_status(self) -> dict[str, Any]:
        return {
            "preference_mode": self.preference_mode,
            "public_exchange": self.public_exchange,
            "active_feed_mode": self.feed_mode,
            "ccxt_reachable": self.ccxt_reachable,
            "last_ccxt_error": self.last_ccxt_error,
            "tracked_symbols": list(self.specs.keys()),
        }

    def get_ticker(self, symbol: str) -> dict[str, Any]:
        if symbol not in self._tickers:
            raise ValueError(f"Unsupported symbol '{symbol}'")
        return dict(self._tickers[symbol])

    def get_all_tickers(self) -> list[dict[str, Any]]:
        return [dict(self._tickers[s]) for s in self.specs]

    def get_orderbook(self, symbol: str) -> dict[str, Any]:
        if symbol not in self._orderbooks:
            raise ValueError(f"Unsupported symbol '{symbol}'")
        return dict(self._orderbooks[symbol])

    def get_recent_trades(self, symbol: str) -> list[dict[str, Any]]:
        if symbol not in self._recent_trades:
            return []
        return list(self._recent_trades[symbol])

    def get_ohlcv_candles(self, symbol: str, timeframe: str = "5m", limit: int = 200) -> list[dict[str, Any]]:
        if symbol not in self.specs:
            raise ValueError(f"Unsupported symbol '{symbol}'")
        if timeframe not in TIMEFRAME_SECONDS:
            raise ValueError(f"Unsupported timeframe '{timeframe}'")
        candles = self._candles[(symbol, timeframe)]
        return [dict(c) for c in candles[-limit:]]

    def get_ohlcv_df(self, symbol: str, timeframe: str = "5m", limit: int = 220) -> pd.DataFrame:
        candles = self.get_ohlcv_candles(symbol, timeframe, limit)
        df = pd.DataFrame(candles)
        df["timestamp"] = pd.to_datetime(df["time"], unit="s", utc=True).dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        return df

    def step_simulated_ticks(self) -> dict[str, dict[str, Any]]:
        now_sec = int(time.time())
        macro_impulse = self._rng.gauss(0.0, 0.00055)

        for sym, spec in self.specs.items():
            phase = self._regime_phase[sym] + 0.045
            self._regime_phase[sym] = phase
            cycle_drift = 0.00018 * math.sin(phase)

            curr_price = self._tickers[sym]["price"]
            beta = 1.0 if sym == "BTC/USDT" else 1.2
            ret = cycle_drift + macro_impulse * beta + self._rng.gauss(0.0, spec.volatility_1m * 0.42)
            new_price = max(curr_price * 0.5, round(curr_price * math.exp(ret), spec.decimals))
            trade_qty = round((1_500.0 / max(new_price, 0.01)) * (0.2 + self._rng.random() * 2.4), 5)

            for tf, tf_sec in TIMEFRAME_SECONDS.items():
                candles = self._candles[(sym, tf)]
                bucket = (now_sec // tf_sec) * tf_sec
                last_c = candles[-1]
                if bucket > last_c["time"]:
                    candles.append(
                        {
                            "time": bucket,
                            "open": last_c["close"],
                            "high": max(last_c["close"], new_price),
                            "low": min(last_c["close"], new_price),
                            "close": new_price,
                            "volume": round(trade_qty, 4),
                        }
                    )
                    if len(candles) > 500:
                        del candles[: len(candles) - 500]
                else:
                    last_c["close"] = new_price
                    last_c["high"] = round(max(last_c["high"], new_price), spec.decimals)
                    last_c["low"] = round(min(last_c["low"], new_price), spec.decimals)
                    last_c["volume"] = round(last_c["volume"] + trade_qty, 4)

            open_ref = self._candles[(sym, "1m")][0]["open"]
            last_vol = self._candles[(sym, "1m")][-1]["volume"]
            self._update_ticker_and_book(spec, new_price, open_ref, last_vol)

            self._recent_trades[sym].appendleft(
                {
                    "id": f"mkt-{now_sec}-{self._rng.randint(1000, 9999)}",
                    "price": new_price,
                    "quantity": trade_qty,
                    "side": "BUY" if ret >= 0 else "SELL",
                    "timestamp": now_sec,
                }
            )

        return {sym: self._tickers[sym] for sym in self.specs}

    async def start(self) -> None:
        if self._running:
            return
        await self.probe_ccxt_feed()
        self._running = True
        self._task = asyncio.create_task(self._run_loop(), name="market-feed-loop")

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run_loop(self) -> None:
        tick_count = 0
        while self._running:
            try:
                if self.ccxt_reachable and self.preference_mode != "simulated" and tick_count % 3 == 0:
                    await self._sync_all_from_ccxt()
                    tickers = {sym: self._tickers[sym] for sym in self.specs}
                else:
                    tickers = self.step_simulated_ticks()

                for cb in self._tick_callbacks:
                    try:
                        await cb(tickers)
                    except Exception as exc:
                        logger.warning("Tick callback error: %s", exc)

                if ws_hub.client_count > 0:
                    await ws_hub.broadcast(
                        "market_ticks",
                        {
                            "tickers": list(tickers.values()),
                            "feed_mode": self.feed_mode,
                        },
                    )
                tick_count += 1
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Market feed loop error: %s", exc)

            await asyncio.sleep(1.0)


market_feed = MarketFeedEngine()
