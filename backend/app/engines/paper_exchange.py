import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.security import vault
from app.engines import ccxt_gateway, notifier, risk_guard
from app.engines.market_feed import market_feed
from app.engines.ws_hub import ws_hub
from app.models.entities import (
    Bot,
    BotLog,
    EquitySnapshot,
    ExchangeAccount,
    Order,
    Position,
    Trade,
    User,
)

logger = logging.getLogger("aetherquant.execution")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ExecutionEngine:
    """Unified Paper Matching Engine + Real CCXT Exchange Router + Position Ledger."""

    def __init__(self) -> None:
        self._last_snapshot_ts: float = 0.0
        self._tick_lock = asyncio.Lock()

    async def _fill_paper_order(
        self,
        db: AsyncSession,
        user: User,
        order: Order,
        fill_price: float,
        fee_bps: float,
    ) -> tuple[Order, Trade, Position | None]:
        now = _utcnow()
        qty = float(order.quantity)
        notional = qty * fill_price
        fee_usd = round(notional * (fee_bps / 10_000.0), 4)

        order.status = "FILLED"
        order.filled_quantity = qty
        order.avg_fill_price = round(fill_price, 6)
        order.fee_usd = fee_usd
        order.filled_at = now

        # Check if an opposite or same-side OPEN position exists for this symbol + mode
        stmt = select(Position).where(
            Position.user_id == user.id,
            Position.symbol == order.symbol,
            Position.execution_mode == order.execution_mode,
            Position.status == "OPEN",
        )
        existing: Position | None = (await db.execute(stmt)).scalar_one_or_none()

        target_pos_side = "LONG" if order.side == "BUY" else "SHORT"
        realized_pnl = 0.0
        result_pos: Position | None = existing

        if existing is None:
            margin_used = notional / max(1.0, order.leverage)
            if margin_used + fee_usd > user.paper_cash_usd:
                raise ValueError(
                    f"Insufficient cash balance (${user.paper_cash_usd:,.2f}) for margin+fee (${margin_used + fee_usd:,.2f})"
                )
            user.paper_cash_usd = round(user.paper_cash_usd - margin_used - fee_usd, 4)
            pos = Position(
                user_id=user.id,
                bot_id=order.bot_id,
                execution_mode=order.execution_mode,
                symbol=order.symbol,
                side=target_pos_side,
                quantity=qty,
                entry_price=round(fill_price, 6),
                mark_price=round(fill_price, 6),
                leverage=order.leverage,
                margin_used_usd=round(margin_used, 4),
                stop_loss=order.stop_loss,
                take_profit=order.take_profit,
                trailing_stop_pct=order.trailing_stop_pct,
                extreme_price=round(fill_price, 6),
                unrealized_pnl_usd=0.0,
                realized_pnl_usd=0.0,
                fees_paid_usd=fee_usd,
                status="OPEN",
                opened_at=now,
            )
            db.add(pos)
            await db.flush()
            result_pos = pos

        elif existing.side == target_pos_side:
            # Increase existing position & recalculate weighted average entry
            margin_add = notional / max(1.0, order.leverage)
            if margin_add + fee_usd > user.paper_cash_usd:
                raise ValueError(
                    f"Insufficient cash balance (${user.paper_cash_usd:,.2f}) to scale position (${margin_add + fee_usd:,.2f})"
                )
            user.paper_cash_usd = round(user.paper_cash_usd - margin_add - fee_usd, 4)
            total_qty = existing.quantity + qty
            avg_entry = ((existing.entry_price * existing.quantity) + (fill_price * qty)) / total_qty
            existing.quantity = round(total_qty, 8)
            existing.entry_price = round(avg_entry, 6)
            existing.mark_price = round(fill_price, 6)
            existing.margin_used_usd = round(existing.margin_used_usd + margin_add, 4)
            existing.fees_paid_usd = round(existing.fees_paid_usd + fee_usd, 4)
            if order.stop_loss is not None:
                existing.stop_loss = order.stop_loss
            if order.take_profit is not None:
                existing.take_profit = order.take_profit
            if order.trailing_stop_pct > 0:
                existing.trailing_stop_pct = order.trailing_stop_pct
            result_pos = existing

        else:
            # Closing or reversing opposite position
            close_qty = min(existing.quantity, qty)
            if existing.side == "LONG":
                gross_pnl = (fill_price - existing.entry_price) * close_qty
            else:
                gross_pnl = (existing.entry_price - fill_price) * close_qty

            close_ratio = close_qty / max(existing.quantity, 1e-12)
            released_margin = existing.margin_used_usd * close_ratio
            net_pnl_this_fill = gross_pnl - fee_usd
            user.paper_cash_usd = round(user.paper_cash_usd + released_margin + net_pnl_this_fill, 4)

            existing.realized_pnl_usd = round(existing.realized_pnl_usd + net_pnl_this_fill, 4)
            existing.fees_paid_usd = round(existing.fees_paid_usd + fee_usd, 4)
            realized_pnl = round(net_pnl_this_fill, 4)

            if close_qty >= existing.quantity - 1e-10:
                existing.quantity = 0.0
                existing.margin_used_usd = 0.0
                existing.unrealized_pnl_usd = 0.0
                existing.mark_price = round(fill_price, 6)
                existing.status = "CLOSED"
                existing.closed_at = now
            else:
                existing.quantity = round(existing.quantity - close_qty, 8)
                existing.margin_used_usd = round(existing.margin_used_usd - released_margin, 4)
                existing.mark_price = round(fill_price, 6)

            # Update Bot performance stats if position or order belonged to a bot
            bot_id = order.bot_id or existing.bot_id
            if bot_id:
                bot = (await db.execute(select(Bot).where(Bot.id == bot_id))).scalar_one_or_none()
                if bot:
                    bot.total_trades += 1
                    if net_pnl_this_fill > 0:
                        bot.winning_trades += 1
                    bot.realized_pnl_usd = round(bot.realized_pnl_usd + net_pnl_this_fill, 4)

            # If order quantity exceeded closed position, open remainder in opposite direction
            rem_qty = qty - close_qty
            if rem_qty > 1e-9:
                rem_notional = rem_qty * fill_price
                rem_margin = rem_notional / max(1.0, order.leverage)
                if rem_margin <= user.paper_cash_usd:
                    user.paper_cash_usd = round(user.paper_cash_usd - rem_margin, 4)
                    rev_pos = Position(
                        user_id=user.id,
                        bot_id=order.bot_id,
                        execution_mode=order.execution_mode,
                        symbol=order.symbol,
                        side=target_pos_side,
                        quantity=round(rem_qty, 8),
                        entry_price=round(fill_price, 6),
                        mark_price=round(fill_price, 6),
                        leverage=order.leverage,
                        margin_used_usd=round(rem_margin, 4),
                        stop_loss=order.stop_loss,
                        take_profit=order.take_profit,
                        trailing_stop_pct=order.trailing_stop_pct,
                        extreme_price=round(fill_price, 6),
                        status="OPEN",
                        opened_at=now,
                    )
                    db.add(rev_pos)
                    await db.flush()
                    result_pos = rev_pos

        trade = Trade(
            user_id=user.id,
            order_id=order.id,
            position_id=result_pos.id if result_pos else None,
            bot_id=order.bot_id,
            execution_mode=order.execution_mode,
            symbol=order.symbol,
            side=order.side,
            quantity=qty,
            price=round(fill_price, 6),
            notional_usd=round(notional, 2),
            fee_usd=fee_usd,
            realized_pnl_usd=realized_pnl,
            executed_at=now,
        )
        db.add(trade)
        return order, trade, result_pos

    async def submit_order(
        self,
        db: AsyncSession,
        user: User,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        price: float | None = None,
        leverage: float = 1.0,
        stop_loss: float | None = None,
        take_profit: float | None = None,
        trailing_stop_pct: float = 0.0,
        execution_mode: str = "paper",
        exchange_account_id: str | None = None,
        bot_id: str | None = None,
    ) -> dict[str, Any]:
        side_u = side.upper()
        type_u = order_type.upper()
        if side_u not in ("BUY", "SELL"):
            raise ValueError("side must be BUY or SELL")
        if type_u not in ("MARKET", "LIMIT", "STOP_MARKET"):
            raise ValueError("order_type must be MARKET, LIMIT, or STOP_MARKET")
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        if type_u in ("LIMIT", "STOP_MARKET") and (price is None or price <= 0):
            raise ValueError(f"{type_u} order requires a positive price")

        ticker = market_feed.get_ticker(symbol)
        ref_price = float(price) if (type_u != "MARKET" and price) else (
            float(ticker["ask"]) if side_u == "BUY" else float(ticker["bid"])
        )

        # Determine if this order reduces/closes an existing opposite position
        opp_side = "SHORT" if side_u == "BUY" else "LONG"
        existing_opp = (
            await db.execute(
                select(Position).where(
                    Position.user_id == user.id,
                    Position.symbol == symbol,
                    Position.side == opp_side,
                    Position.status == "OPEN",
                )
            )
        ).scalar_one_or_none()
        is_closing = existing_opp is not None and quantity <= existing_opp.quantity + 1e-9

        verdict = await risk_guard.validate_order(
            db=db,
            user=user,
            symbol=symbol,
            side=side_u,
            quantity=quantity,
            price=ref_price,
            leverage=leverage,
            execution_mode=execution_mode,
            stop_loss=stop_loss,
            is_closing=is_closing,
        )

        order = Order(
            user_id=user.id,
            bot_id=bot_id,
            exchange_account_id=exchange_account_id,
            execution_mode=execution_mode,
            symbol=symbol,
            side=side_u,
            order_type=type_u,
            quantity=round(quantity, 8),
            price=round(price, 6) if price else None,
            leverage=leverage,
            stop_loss=round(stop_loss, 6) if stop_loss else None,
            take_profit=round(take_profit, 6) if take_profit else None,
            trailing_stop_pct=trailing_stop_pct,
        )

        if not verdict.allowed:
            order.status = "REJECTED"
            order.reject_reason = verdict.reason
            db.add(order)
            db.add(
                BotLog(
                    user_id=user.id,
                    bot_id=bot_id,
                    level="RISK",
                    category="ORDER_REJECTED",
                    symbol=symbol,
                    message=f"Order {side_u} {quantity:.6f} {symbol} rejected: {verdict.reason}",
                )
            )
            await db.commit()
            raise ValueError(verdict.reason)

        db.add(order)
        await db.flush()

        # Route real exchange execution when testnet/live selected
        if execution_mode in ("testnet", "live"):
            if not exchange_account_id:
                raise ValueError(f"execution_mode='{execution_mode}' requires a connected exchange_account_id")
            acct = (
                await db.execute(
                    select(ExchangeAccount).where(
                        ExchangeAccount.id == exchange_account_id,
                        ExchangeAccount.user_id == user.id,
                        ExchangeAccount.is_active.is_(True),
                    )
                )
            ).scalar_one_or_none()
            if not acct:
                raise ValueError("Selected Exchange Account not found or inactive")
            if execution_mode == "testnet" and not acct.is_testnet:
                raise ValueError("Selected exchange account is configured for LIVE, not TESTNET")
            if execution_mode == "live" and acct.is_testnet:
                raise ValueError("Selected exchange account is configured for TESTNET, not LIVE")

            api_key = vault.decrypt(acct.encrypted_api_key)
            api_secret = vault.decrypt(acct.encrypted_api_secret)
            passphrase = vault.decrypt(acct.encrypted_passphrase)

            ext = await ccxt_gateway.place_exchange_order(
                exchange_id=acct.exchange_id,
                api_key=api_key,
                api_secret=api_secret,
                passphrase=passphrase,
                is_testnet=acct.is_testnet,
                symbol=symbol,
                side=side_u,
                order_type="market" if type_u == "MARKET" else "limit",
                quantity=quantity,
                price=price,
            )
            order.external_order_id = ext["external_order_id"]
            order.status = "FILLED" if ext["status"] in ("CLOSED", "FILLED") else "OPEN"
            order.filled_quantity = ext["filled"] or (quantity if order.status == "FILLED" else 0.0)
            order.avg_fill_price = ext["avg_price"] or ref_price
            order.fee_usd = ext["fee_usd"]
            order.filled_at = _utcnow() if order.status == "FILLED" else None

            db.add(
                BotLog(
                    user_id=user.id,
                    bot_id=bot_id,
                    level="ORDER",
                    category=f"CCXT_{execution_mode.upper()}",
                    symbol=symbol,
                    message=(
                        f"{execution_mode.upper()} {side_u} {quantity:.6f} {symbol} routed to "
                        f"{acct.exchange_id} (ext_id={order.external_order_id})"
                    ),
                )
            )
            await db.commit()
            await db.refresh(order)
            return {"order": order, "trade": None, "position": None}

        # Paper Execution Engine
        slip = settings.PAPER_SLIPPAGE_BPS / 10_000.0
        trade: Trade | None = None
        pos: Position | None = None

        immediate_fill = False
        fill_price = ref_price
        fee_bps = settings.PAPER_TAKER_FEE_BPS

        if type_u == "MARKET":
            immediate_fill = True
            fill_price = float(ticker["ask"]) * (1.0 + slip) if side_u == "BUY" else float(ticker["bid"]) * (1.0 - slip)
        elif type_u == "LIMIT" and price is not None:
            if (side_u == "BUY" and price >= float(ticker["ask"])) or (
                side_u == "SELL" and price <= float(ticker["bid"])
            ):
                immediate_fill = True
                fill_price = price
                fee_bps = settings.PAPER_MAKER_FEE_BPS
            else:
                order.status = "OPEN"
        elif type_u == "STOP_MARKET" and price is not None:
            if (side_u == "BUY" and float(ticker["ask"]) >= price) or (
                side_u == "SELL" and float(ticker["bid"]) <= price
            ):
                immediate_fill = True
                fill_price = float(ticker["ask"]) * (1.0 + slip) if side_u == "BUY" else float(ticker["bid"]) * (1.0 - slip)
            else:
                order.status = "OPEN"

        if immediate_fill:
            try:
                order, trade, pos = await self._fill_paper_order(db, user, order, fill_price, fee_bps)
            except ValueError as exc:
                order.status = "REJECTED"
                order.reject_reason = str(exc)
                await db.commit()
                raise

        db.add(
            BotLog(
                user_id=user.id,
                bot_id=bot_id,
                level="ORDER",
                category="PAPER_EXECUTION",
                symbol=symbol,
                message=(
                    f"{side_u} {type_u} {quantity:.6f} {symbol} -> {order.status}"
                    + (f" @ ${order.avg_fill_price:,.4f}" if order.status == "FILLED" else f" @ ${price:,.4f}")
                ),
            )
        )
        await db.commit()
        await db.refresh(order)

        await notifier.dispatch_alert(
            db,
            user.id,
            title=f"Order {order.status}: {side_u} {symbol}",
            message=f"Qty: {quantity:.6f} | Price: ${order.avg_fill_price or ref_price:,.2f} | Mode: {execution_mode.upper()}",
            category="execution",
        )

        if ws_hub.client_count > 0:
            await ws_hub.broadcast(
                "execution",
                {
                    "order_id": order.id,
                    "symbol": order.symbol,
                    "side": order.side,
                    "status": order.status,
                    "price": order.avg_fill_price or order.price,
                    "quantity": order.quantity,
                    "pnl": trade.realized_pnl_usd if trade else 0.0,
                },
            )

        return {"order": order, "trade": trade, "position": pos}

    async def cancel_order(self, db: AsyncSession, user: User, order_id: str) -> Order:
        order = (
            await db.execute(select(Order).where(Order.id == order_id, Order.user_id == user.id))
        ).scalar_one_or_none()
        if not order:
            raise ValueError("Order not found")
        if order.status != "OPEN":
            raise ValueError(f"Cannot cancel order in status '{order.status}'")

        if order.execution_mode in ("testnet", "live") and order.exchange_account_id and order.external_order_id:
            acct = (
                await db.execute(select(ExchangeAccount).where(ExchangeAccount.id == order.exchange_account_id))
            ).scalar_one_or_none()
            if acct:
                await ccxt_gateway.cancel_exchange_order(
                    exchange_id=acct.exchange_id,
                    api_key=vault.decrypt(acct.encrypted_api_key),
                    api_secret=vault.decrypt(acct.encrypted_api_secret),
                    passphrase=vault.decrypt(acct.encrypted_passphrase),
                    is_testnet=acct.is_testnet,
                    external_order_id=order.external_order_id,
                    symbol=order.symbol,
                )

        order.status = "CANCELED"
        await db.commit()
        await db.refresh(order)
        return order

    async def close_position_by_id(self, db: AsyncSession, user: User, position_id: str) -> dict[str, Any]:
        pos = (
            await db.execute(
                select(Position).where(Position.id == position_id, Position.user_id == user.id, Position.status == "OPEN")
            )
        ).scalar_one_or_none()
        if not pos:
            raise ValueError("Open position not found")

        close_side = "SELL" if pos.side == "LONG" else "BUY"
        return await self.submit_order(
            db=db,
            user=user,
            symbol=pos.symbol,
            side=close_side,
            order_type="MARKET",
            quantity=pos.quantity,
            leverage=pos.leverage,
            execution_mode=pos.execution_mode,
            bot_id=pos.bot_id,
        )

    async def emergency_flatten_all(self, db: AsyncSession, user: User) -> dict[str, Any]:
        risk = await risk_guard.get_or_create_risk_config(db, user.id, user.paper_initial_usd)
        risk.kill_switch_active = True
        risk.live_trading_armed = False

        # Pause all running bots
        running_bots = (
            await db.execute(select(Bot).where(Bot.user_id == user.id, Bot.status == "RUNNING"))
        ).scalars().all()
        for b in running_bots:
            b.status = "PAUSED"
            b.last_reason = "Paused by Emergency Kill Switch"

        # Cancel all open orders
        open_orders = (
            await db.execute(select(Order).where(Order.user_id == user.id, Order.status == "OPEN"))
        ).scalars().all()
        for o in open_orders:
            o.status = "CANCELED"

        # Close all open positions
        open_positions = (
            await db.execute(select(Position).where(Position.user_id == user.id, Position.status == "OPEN"))
        ).scalars().all()
        closed_count = 0
        for p in open_positions:
            ticker = market_feed.get_ticker(p.symbol)
            close_side = "SELL" if p.side == "LONG" else "BUY"
            fill_p = float(ticker["bid"]) if close_side == "SELL" else float(ticker["ask"])
            close_order = Order(
                user_id=user.id,
                bot_id=p.bot_id,
                execution_mode=p.execution_mode,
                symbol=p.symbol,
                side=close_side,
                order_type="MARKET",
                quantity=p.quantity,
                leverage=p.leverage,
            )
            db.add(close_order)
            await db.flush()
            await self._fill_paper_order(db, user, close_order, fill_p, settings.PAPER_TAKER_FEE_BPS)
            closed_count += 1

        db.add(
            BotLog(
                user_id=user.id,
                level="RISK",
                category="KILL_SWITCH",
                message=f"EMERGENCY KILL SWITCH ACTIVATED: Paused {len(running_bots)} bots, canceled {len(open_orders)} orders, closed {closed_count} positions.",
            )
        )
        await db.commit()

        await notifier.dispatch_alert(
            db,
            user.id,
            title="EMERGENCY KILL SWITCH TRIGGERED",
            message=f"Paused {len(running_bots)} bots | Canceled {len(open_orders)} orders | Closed {closed_count} positions.",
            category="risk",
        )
        if ws_hub.client_count > 0:
            await ws_hub.broadcast(
                "risk_alert",
                {
                    "severity": "CRITICAL",
                    "title": "Emergency Kill Switch Active",
                    "message": f"Closed {closed_count} positions & halted {len(running_bots)} bots.",
                },
            )
        return {
            "kill_switch_active": True,
            "bots_paused": len(running_bots),
            "orders_canceled": len(open_orders),
            "positions_closed": closed_count,
        }

    async def process_market_tick(self, tickers: dict[str, dict[str, Any]]) -> None:
        if self._tick_lock.locked():
            return
        async with self._tick_lock:
            async with AsyncSessionLocal() as db:
                # 1. Fill triggered OPEN paper limit / stop orders
                open_orders = (
                    await db.execute(
                        select(Order).where(Order.status == "OPEN", Order.execution_mode == "paper")
                    )
                ).scalars().all()

                for order in open_orders:
                    t = tickers.get(order.symbol)
                    if not t or order.price is None:
                        continue
                    bid = float(t["bid"])
                    ask = float(t["ask"])
                    trigger = False
                    fill_p = float(order.price)
                    fee_bps = settings.PAPER_MAKER_FEE_BPS

                    if order.order_type == "LIMIT":
                        if (order.side == "BUY" and ask <= order.price) or (
                            order.side == "SELL" and bid >= order.price
                        ):
                            trigger = True
                    elif order.order_type == "STOP_MARKET":
                        fee_bps = settings.PAPER_TAKER_FEE_BPS
                        if order.side == "BUY" and ask >= order.price:
                            trigger = True
                            fill_p = ask
                        elif order.side == "SELL" and bid <= order.price:
                            trigger = True
                            fill_p = bid

                    if trigger:
                        user = (await db.execute(select(User).where(User.id == order.user_id))).scalar_one_or_none()
                        if user:
                            try:
                                _, trade, _ = await self._fill_paper_order(db, user, order, fill_p, fee_bps)
                                db.add(
                                    BotLog(
                                        user_id=user.id,
                                        bot_id=order.bot_id,
                                        level="ORDER",
                                        category="LIMIT_FILLED",
                                        symbol=order.symbol,
                                        message=f"{order.order_type} {order.side} {order.quantity:.6f} {order.symbol} filled @ ${fill_p:,.4f}",
                                    )
                                )
                                if ws_hub.client_count > 0:
                                    await ws_hub.broadcast(
                                        "execution",
                                        {
                                            "order_id": order.id,
                                            "symbol": order.symbol,
                                            "side": order.side,
                                            "status": "FILLED",
                                            "price": fill_p,
                                            "quantity": order.quantity,
                                            "pnl": trade.realized_pnl_usd,
                                        },
                                    )
                            except ValueError as exc:
                                order.status = "REJECTED"
                                order.reject_reason = str(exc)

                # 2. Update OPEN positions mark_price, unrealized PnL, trailing stops & SL/TP triggers
                open_positions = (
                    await db.execute(select(Position).where(Position.status == "OPEN"))
                ).scalars().all()

                for pos in open_positions:
                    t = tickers.get(pos.symbol)
                    if not t:
                        continue
                    mark = float(t["price"])
                    bid = float(t["bid"])
                    ask = float(t["ask"])
                    pos.mark_price = mark

                    if pos.side == "LONG":
                        pos.unrealized_pnl_usd = round((mark - pos.entry_price) * pos.quantity, 4)
                        if pos.extreme_price is None or mark > pos.extreme_price:
                            pos.extreme_price = mark
                            if pos.trailing_stop_pct > 0:
                                new_sl = round(mark * (1.0 - pos.trailing_stop_pct / 100.0), 6)
                                pos.stop_loss = max(pos.stop_loss or 0.0, new_sl)
                        hit_sl = pos.stop_loss is not None and bid <= pos.stop_loss
                        hit_tp = pos.take_profit is not None and bid >= pos.take_profit
                    else:
                        pos.unrealized_pnl_usd = round((pos.entry_price - mark) * pos.quantity, 4)
                        if pos.extreme_price is None or mark < pos.extreme_price:
                            pos.extreme_price = mark
                            if pos.trailing_stop_pct > 0:
                                new_sl = round(mark * (1.0 + pos.trailing_stop_pct / 100.0), 6)
                                pos.stop_loss = min(pos.stop_loss or float("inf"), new_sl)
                        hit_sl = pos.stop_loss is not None and ask >= pos.stop_loss
                        hit_tp = pos.take_profit is not None and ask <= pos.take_profit

                    if (hit_sl or hit_tp) and pos.execution_mode == "paper":
                        user = (await db.execute(select(User).where(User.id == pos.user_id))).scalar_one_or_none()
                        if user:
                            close_side = "SELL" if pos.side == "LONG" else "BUY"
                            fill_p = bid if close_side == "SELL" else ask
                            exit_tag = "TAKE_PROFIT" if hit_tp else "STOP_LOSS"
                            auto_order = Order(
                                user_id=user.id,
                                bot_id=pos.bot_id,
                                execution_mode=pos.execution_mode,
                                symbol=pos.symbol,
                                side=close_side,
                                order_type="MARKET",
                                quantity=pos.quantity,
                                leverage=pos.leverage,
                            )
                            db.add(auto_order)
                            await db.flush()
                            _, trade, _ = await self._fill_paper_order(
                                db, user, auto_order, fill_p, settings.PAPER_TAKER_FEE_BPS
                            )
                            db.add(
                                BotLog(
                                    user_id=user.id,
                                    bot_id=pos.bot_id,
                                    level="ORDER",
                                    category=exit_tag,
                                    symbol=pos.symbol,
                                    message=(
                                        f"Auto {exit_tag} closed {pos.side} {pos.symbol} @ ${fill_p:,.4f} "
                                        f"(PnL: ${trade.realized_pnl_usd:+,.2f})"
                                    ),
                                )
                            )

                # 3. Record periodic EquitySnapshot every 15 seconds
                now_ts = time.time()
                if now_ts - self._last_snapshot_ts >= 15.0:
                    self._last_snapshot_ts = now_ts
                    users = (await db.execute(select(User).where(User.is_active.is_(True)))).scalars().all()
                    for u in users:
                        eq, unr, open_cnt = await risk_guard.compute_user_equity(db, u)
                        db.add(
                            EquitySnapshot(
                                user_id=u.id,
                                total_equity_usd=eq,
                                cash_usd=round(u.paper_cash_usd, 2),
                                unrealized_pnl_usd=unr,
                                realized_pnl_usd=round(eq - u.paper_initial_usd - unr, 2),
                                open_positions_count=open_cnt,
                            )
                        )

                await db.commit()


execution_engine = ExecutionEngine()
