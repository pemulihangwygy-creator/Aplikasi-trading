import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    routes_auth,
    routes_backtest,
    routes_bots,
    routes_exchanges,
    routes_market,
    routes_risk,
    routes_trading,
)
from app.api.deps import ensure_default_operator
from app.core.config import settings
from app.core.database import AsyncSessionLocal, init_db
from app.engines.bot_manager import bot_manager
from app.engines.market_feed import market_feed
from app.engines.paper_exchange import execution_engine
from app.engines.ws_hub import ws_hub

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger("aetherquant")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    if settings.ALLOW_LOCAL_AUTO_LOGIN:
        async with AsyncSessionLocal() as db:
            await ensure_default_operator(db)

    market_feed.register_tick_callback(execution_engine.process_market_tick)
    await market_feed.start()
    await bot_manager.start()
    logger.info("AetherQuant engines active (feed_mode=%s)", market_feed.feed_mode)

    try:
        yield
    finally:
        await bot_manager.stop()
        await market_feed.stop()
        logger.info("AetherQuant engines stopped cleanly")


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Institutional Algorithmic Trading & Autonomous Multi-Exchange Bot Platform",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(routes_auth.router, prefix=settings.API_PREFIX)
app.include_router(routes_market.router, prefix=settings.API_PREFIX)
app.include_router(routes_trading.router, prefix=settings.API_PREFIX)
app.include_router(routes_bots.router, prefix=settings.API_PREFIX)
app.include_router(routes_backtest.router, prefix=settings.API_PREFIX)
app.include_router(routes_risk.router, prefix=settings.API_PREFIX)
app.include_router(routes_exchanges.router, prefix=settings.API_PREFIX)


@app.get("/health")
@app.get(f"{settings.API_PREFIX}/health")
async def health_check():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "feed_mode": market_feed.feed_mode,
        "ccxt_reachable": market_feed.ccxt_reachable,
        "ws_clients": ws_hub.client_count,
    }


@app.websocket("/ws/stream")
async def websocket_stream(ws: WebSocket):
    await ws_hub.connect(ws)
    try:
        await ws.send_json(
            {
                "type": "market_ticks",
                "data": {
                    "tickers": market_feed.get_all_tickers(),
                    "feed_mode": market_feed.feed_mode,
                },
            }
        )
        while True:
            try:
                msg = await asyncio.wait_for(ws.receive_text(), timeout=30.0)
                if msg == "ping":
                    await ws.send_json({"type": "pong", "data": {}})
            except asyncio.TimeoutError:
                await ws.send_json({"type": "heartbeat", "data": {"feed_mode": market_feed.feed_mode}})
    except WebSocketDisconnect:
        await ws_hub.disconnect(ws)
    except Exception:
        await ws_hub.disconnect(ws)
