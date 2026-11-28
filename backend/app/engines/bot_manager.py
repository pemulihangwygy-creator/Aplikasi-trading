import asyncio
import json
import logging
import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.engines.market_feed import market_feed
from app.engines.paper_exchange import execution_engine
from app.engines.ws_hub import ws_hub
from app.models.entities import Bot, BotLog, Position, User
from app.quant.strategies import evaluate_strategy

logger = logging.getLogger("aetherquant.bots")


class BotManager:
    """Autonomous multi-strategy AsyncIO trading bot scheduler & execution orchestrator."""

    def __init__(self) -> None:
        self._running = False
        self._task: asyncio.Task[None] | None = None
        self._last_run: dict[str, float] = {}
        self._eval_lock = asyncio.Lock()

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._scheduler_loop(), name="bot-manager-loop")

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _scheduler_loop(self) -> None:
        while self._running:
            try:
                async with AsyncSessionLocal() as db:
                    bots = (await db.execute(select(Bot).where(Bot.status == "RUNNING"))).scalars().all()
                    now_ts = time.time()
                    for bot in bots:
                        last_ts = self._last_run.get(bot.id, 0.0)
                        if now_ts - last_ts >= max(2, bot.poll_interval_sec):
                            self._last_run[bot.id] = now_ts
                            await self.evaluate_single_bot(db, bot)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Bot scheduler loop error: %s", exc)

            await asyncio.sleep(1.0)

    async def evaluate_single_bot(self, db: AsyncSession, bot: Bot, force: bool = False) -> dict[str, Any]:
        async with self._eval_lock:
            user = (await db.execute(select(User).where(User.id == bot.user_id))).scalar_one_or_none()
            if not user:
                return {"action": "HOLD", "reason": "Owner account not found"}

            try:
                params = json.loads(bot.params_json or "{}")
            except json.JSONDecodeError:
                params = {}

            try:
                runtime_state = json.loads(bot.runtime_state_json or "{}")
            except json.JSONDecodeError:
                runtime_state = {}

            df = market_feed.get_ohlcv_df(bot.symbol, bot.timeframe, limit=220)
            ticker = market_feed.get_ticker(bot.symbol)
            price = float(ticker["price"])

            open_pos = (
                await db.execute(
                    select(Position).where(
                        Position.user_id == bot.user_id,
                        Position.symbol == bot.symbol,
                        Position.execution_mode == bot.execution_mode,
                        Position.status == "OPEN",
                    )
                )
            ).scalar_one_or_none()

            signal = evaluate_strategy(
                strategy_id=bot.strategy_id,
                df=df,
                params=params,
                has_open_position=open_pos is not None,
                open_position_side=open_pos.side if open_pos else None,
                open_entry_price=open_pos.entry_price if open_pos else None,
                runtime_state=runtime_state,
            )

            bot.last_signal = signal.action
            bot.last_score = signal.score
            bot.last_reason = signal.reason
            bot.last_tick_at = datetime.now(timezone.utc)
            bot.runtime_state_json = json.dumps(signal.runtime_state)

            order_executed: dict[str, Any] | None = None
            allow_scale_in = bot.strategy_id in ("smart_dca", "grid_trading")

            if signal.action == "BUY" and (open_pos is None or allow_scale_in):
                notional = bot.allocation_usd * max(1.0, bot.leverage) * signal.size_multiplier
                qty = round(notional / max(price, 1e-8), 6)
                sl_price = (
                    round(price * (1.0 - bot.stop_loss_pct / 100.0), 6)
                    if bot.stop_loss_pct > 0
                    else signal.suggested_sl
                )
                tp_price = (
                    round(price * (1.0 + bot.take_profit_pct / 100.0), 6)
                    if bot.take_profit_pct > 0
                    else signal.suggested_tp
                )
                try:
                    res = await execution_engine.submit_order(
                        db=db,
                        user=user,
                        symbol=bot.symbol,
                        side="BUY",
                        order_type="MARKET",
                        quantity=qty,
                        leverage=bot.leverage,
                        stop_loss=sl_price,
                        take_profit=tp_price,
                        trailing_stop_pct=bot.trailing_stop_pct,
                        execution_mode=bot.execution_mode,
                        exchange_account_id=bot.exchange_account_id,
                        bot_id=bot.id,
                    )
                    order_executed = {
                        "order_id": res["order"].id,
                        "side": "BUY",
                        "quantity": qty,
                        "status": res["order"].status,
                    }
                except ValueError as exc:
                    bot.last_reason = f"{signal.reason} | Blocked: {exc}"

            elif signal.action == "SELL" and open_pos is not None and open_pos.side == "LONG":
                sell_qty = open_pos.quantity
                if bot.strategy_id == "grid_trading":
                    sell_qty = min(open_pos.quantity, round((bot.allocation_usd * signal.size_multiplier) / max(price, 1e-8), 6))
                if sell_qty > 0:
                    try:
                        res = await execution_engine.submit_order(
                            db=db,
                            user=user,
                            symbol=bot.symbol,
                            side="SELL",
                            order_type="MARKET",
                            quantity=sell_qty,
                            leverage=bot.leverage,
                            execution_mode=bot.execution_mode,
                            exchange_account_id=bot.exchange_account_id,
                            bot_id=bot.id,
                        )
                        order_executed = {
                            "order_id": res["order"].id,
                            "side": "SELL",
                            "quantity": sell_qty,
                            "status": res["order"].status,
                        }
                    except ValueError as exc:
                        bot.last_reason = f"{signal.reason} | Blocked: {exc}"

            if signal.action != "HOLD" or force:
                db.add(
                    BotLog(
                        user_id=bot.user_id,
                        bot_id=bot.id,
                        level="SIGNAL",
                        category=bot.strategy_id.upper(),
                        symbol=bot.symbol,
                        message=f"[{bot.name}] {signal.action} (score={signal.score:+.1f}): {signal.reason}",
                        details_json=json.dumps(signal.indicators),
                    )
                )

            await db.commit()
            await db.refresh(bot)

            if ws_hub.client_count > 0:
                await ws_hub.broadcast(
                    "bot_event",
                    {
                        "bot_id": bot.id,
                        "bot_name": bot.name,
                        "symbol": bot.symbol,
                        "action": signal.action,
                        "score": signal.score,
                        "confidence": signal.confidence,
                        "reason": bot.last_reason,
                        "price": price,
                        "indicators": signal.indicators,
                        "order_executed": order_executed,
                    },
                )

            return {
                "bot_id": bot.id,
                "action": signal.action,
                "score": signal.score,
                "confidence": signal.confidence,
                "reason": bot.last_reason,
                "indicators": signal.indicators,
                "order_executed": order_executed,
            }


bot_manager = BotManager()
