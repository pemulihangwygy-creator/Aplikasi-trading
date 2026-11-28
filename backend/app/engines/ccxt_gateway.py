import logging
from typing import Any

import ccxt.async_support as ccxt

logger = logging.getLogger("aetherquant.ccxt")

SUPPORTED_EXCHANGES: list[dict[str, Any]] = [
    {"id": "binance", "name": "Binance", "requires_passphrase": False, "supports_testnet": True},
    {"id": "bybit", "name": "Bybit", "requires_passphrase": False, "supports_testnet": True},
    {"id": "okx", "name": "OKX", "requires_passphrase": True, "supports_testnet": True},
    {"id": "kucoin", "name": "KuCoin", "requires_passphrase": True, "supports_testnet": True},
    {"id": "kraken", "name": "Kraken", "requires_passphrase": False, "supports_testnet": False},
    {"id": "coinbase", "name": "Coinbase Advanced", "requires_passphrase": False, "supports_testnet": True},
    {"id": "gate", "name": "Gate.io", "requires_passphrase": False, "supports_testnet": True},
    {"id": "bitget", "name": "Bitget", "requires_passphrase": True, "supports_testnet": True},
]


def _build_client(
    exchange_id: str,
    api_key: str = "",
    api_secret: str = "",
    passphrase: str = "",
    is_testnet: bool = False,
) -> ccxt.Exchange:
    cls = getattr(ccxt, exchange_id, None)
    if cls is None:
        raise ValueError(f"Unsupported exchange '{exchange_id}'")
    config: dict[str, Any] = {
        "enableRateLimit": True,
        "timeout": 8000,
    }
    if api_key and api_secret:
        config["apiKey"] = api_key
        config["secret"] = api_secret
        if passphrase:
            config["password"] = passphrase

    client: ccxt.Exchange = cls(config)
    if is_testnet:
        try:
            client.set_sandbox_mode(True)
        except Exception as exc:
            logger.warning("Exchange %s sandbox mode notice: %s", exchange_id, exc)
    return client


async def fetch_public_ticker(exchange_id: str, symbol: str) -> dict[str, Any]:
    client = _build_client(exchange_id)
    try:
        ticker = await client.fetch_ticker(symbol)
        return {
            "symbol": symbol,
            "last": float(ticker.get("last") or 0.0),
            "bid": float(ticker.get("bid") or ticker.get("last") or 0.0),
            "ask": float(ticker.get("ask") or ticker.get("last") or 0.0),
            "high": float(ticker.get("high") or 0.0),
            "low": float(ticker.get("low") or 0.0),
            "volume": float(ticker.get("quoteVolume") or ticker.get("baseVolume") or 0.0),
            "change_24h_pct": float(ticker.get("percentage") or 0.0),
        }
    finally:
        await client.close()


async def fetch_public_ohlcv(
    exchange_id: str,
    symbol: str,
    timeframe: str = "5m",
    limit: int = 200,
) -> list[dict[str, Any]]:
    client = _build_client(exchange_id)
    try:
        raw = await client.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
        candles = []
        for row in raw:
            candles.append(
                {
                    "time": int(row[0] // 1000),
                    "open": float(row[1]),
                    "high": float(row[2]),
                    "low": float(row[3]),
                    "close": float(row[4]),
                    "volume": float(row[5]),
                }
            )
        return candles
    finally:
        await client.close()


async def verify_account_and_balances(
    exchange_id: str,
    api_key: str,
    api_secret: str,
    passphrase: str = "",
    is_testnet: bool = True,
) -> dict[str, Any]:
    client = _build_client(
        exchange_id=exchange_id,
        api_key=api_key,
        api_secret=api_secret,
        passphrase=passphrase,
        is_testnet=is_testnet,
    )
    try:
        balance = await client.fetch_balance()
        totals = balance.get("total", {}) or {}
        free = balance.get("free", {}) or {}
        non_zero = {
            asset: {
                "total": float(qty),
                "free": float(free.get(asset, 0.0) or 0.0),
            }
            for asset, qty in totals.items()
            if qty and float(qty) > 0
        }
        return {
            "connected": True,
            "exchange_id": exchange_id,
            "is_testnet": is_testnet,
            "balances": non_zero,
        }
    finally:
        await client.close()


async def place_exchange_order(
    exchange_id: str,
    api_key: str,
    api_secret: str,
    passphrase: str,
    is_testnet: bool,
    symbol: str,
    side: str,
    order_type: str,
    quantity: float,
    price: float | None = None,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    client = _build_client(
        exchange_id=exchange_id,
        api_key=api_key,
        api_secret=api_secret,
        passphrase=passphrase,
        is_testnet=is_testnet,
    )
    try:
        ccxt_type = order_type.lower()
        ccxt_side = side.lower()
        order = await client.create_order(
            symbol=symbol,
            type=ccxt_type,
            side=ccxt_side,
            amount=quantity,
            price=price if ccxt_type == "limit" else None,
            params=params or {},
        )
        fee_info = order.get("fee") or {}
        return {
            "external_order_id": str(order.get("id") or ""),
            "status": str(order.get("status") or "open").upper(),
            "filled": float(order.get("filled") or 0.0),
            "avg_price": float(order.get("average") or order.get("price") or price or 0.0),
            "fee_usd": float(fee_info.get("cost") or 0.0),
            "raw": order,
        }
    finally:
        await client.close()


async def cancel_exchange_order(
    exchange_id: str,
    api_key: str,
    api_secret: str,
    passphrase: str,
    is_testnet: bool,
    external_order_id: str,
    symbol: str,
) -> dict[str, Any]:
    client = _build_client(
        exchange_id=exchange_id,
        api_key=api_key,
        api_secret=api_secret,
        passphrase=passphrase,
        is_testnet=is_testnet,
    )
    try:
        res = await client.cancel_order(external_order_id, symbol)
        return {"canceled": True, "raw": res}
    finally:
        await client.close()
