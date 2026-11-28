import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.engines.bot_manager import bot_manager
from app.engines.market_feed import market_feed
from app.models.entities import Bot, BotLog, User
from app.quant.strategies import STRATEGY_CATALOG
from app.schemas.trading import CreateBotRequest, UpdateBotRequest

router = APIRouter(prefix="/bots", tags=["Autonomous Bots"])


def _serialize_bot(b: Bot) -> dict:
    try:
        params = json.loads(b.params_json or "{}")
    except json.JSONDecodeError:
        params = {}
    try:
        runtime_state = json.loads(b.runtime_state_json or "{}")
    except json.JSONDecodeError:
        runtime_state = {}
    win_rate = (b.winning_trades / b.total_trades * 100.0) if b.total_trades > 0 else 0.0
    return {
        "id": b.id,
        "name": b.name,
        "symbol": b.symbol,
        "timeframe": b.timeframe,
        "strategy_id": b.strategy_id,
        "execution_mode": b.execution_mode,
        "exchange_account_id": b.exchange_account_id,
        "allocation_usd": b.allocation_usd,
        "leverage": b.leverage,
        "stop_loss_pct": b.stop_loss_pct,
        "take_profit_pct": b.take_profit_pct,
        "trailing_stop_pct": b.trailing_stop_pct,
        "poll_interval_sec": b.poll_interval_sec,
        "params": params,
        "runtime_state": runtime_state,
        "status": b.status,
        "total_trades": b.total_trades,
        "winning_trades": b.winning_trades,
        "win_rate_pct": round(win_rate, 1),
        "realized_pnl_usd": round(b.realized_pnl_usd, 2),
        "last_signal": b.last_signal,
        "last_score": b.last_score,
        "last_reason": b.last_reason,
        "last_tick_at": b.last_tick_at,
        "created_at": b.created_at,
    }


@router.get("/strategies")
async def list_strategies():
    return {"strategies": STRATEGY_CATALOG}


@router.get("")
async def list_bots(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(select(Bot).where(Bot.user_id == user.id).order_by(desc(Bot.created_at)))
    ).scalars().all()
    return {"bots": [_serialize_bot(b) for b in rows]}


@router.post("", status_code=201)
async def create_bot(
    req: CreateBotRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    valid_strategies = {s["id"] for s in STRATEGY_CATALOG}
    if req.strategy_id not in valid_strategies:
        raise HTTPException(status_code=400, detail=f"Unknown strategy '{req.strategy_id}'")
    try:
        market_feed.get_ticker(req.symbol)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if req.execution_mode in ("testnet", "live") and not req.exchange_account_id:
        raise HTTPException(status_code=400, detail="exchange_account_id is required for testnet/live execution")

    default_params = next(s["default_params"] for s in STRATEGY_CATALOG if s["id"] == req.strategy_id)
    merged_params = {**default_params, **req.params}

    bot = Bot(
        user_id=user.id,
        name=req.name,
        symbol=req.symbol,
        timeframe=req.timeframe,
        strategy_id=req.strategy_id,
        execution_mode=req.execution_mode,
        exchange_account_id=req.exchange_account_id,
        allocation_usd=req.allocation_usd,
        leverage=req.leverage,
        stop_loss_pct=req.stop_loss_pct,
        take_profit_pct=req.take_profit_pct,
        trailing_stop_pct=req.trailing_stop_pct,
        poll_interval_sec=req.poll_interval_sec,
        params_json=json.dumps(merged_params),
        status="STOPPED",
        last_reason="Created and ready to start",
    )
    db.add(bot)
    await db.flush()
    db.add(
        BotLog(
            user_id=user.id,
            bot_id=bot.id,
            level="INFO",
            category="BOT_CREATED",
            symbol=bot.symbol,
            message=f"Created bot '{bot.name}' ({bot.strategy_id} on {bot.symbol} {bot.timeframe})",
        )
    )
    await db.commit()
    await db.refresh(bot)
    return {"bot": _serialize_bot(bot)}


@router.patch("/{bot_id}")
async def update_bot(
    bot_id: str,
    req: UpdateBotRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    bot = (await db.execute(select(Bot).where(Bot.id == bot_id, Bot.user_id == user.id))).scalar_one_or_none()
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")
    if req.name is not None:
        bot.name = req.name
    if req.allocation_usd is not None:
        bot.allocation_usd = req.allocation_usd
    if req.stop_loss_pct is not None:
        bot.stop_loss_pct = req.stop_loss_pct
    if req.take_profit_pct is not None:
        bot.take_profit_pct = req.take_profit_pct
    if req.trailing_stop_pct is not None:
        bot.trailing_stop_pct = req.trailing_stop_pct
    if req.poll_interval_sec is not None:
        bot.poll_interval_sec = req.poll_interval_sec
    if req.params is not None:
        try:
            curr = json.loads(bot.params_json or "{}")
        except json.JSONDecodeError:
            curr = {}
        curr.update(req.params)
        bot.params_json = json.dumps(curr)

    await db.commit()
    await db.refresh(bot)
    return {"bot": _serialize_bot(bot)}


@router.post("/{bot_id}/start")
async def start_bot(
    bot_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    bot = (await db.execute(select(Bot).where(Bot.id == bot_id, Bot.user_id == user.id))).scalar_one_or_none()
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")
    bot.status = "RUNNING"
    bot.last_reason = "Bot started — evaluating strategy ticks"
    db.add(
        BotLog(
            user_id=user.id,
            bot_id=bot.id,
            level="INFO",
            category="BOT_START",
            symbol=bot.symbol,
            message=f"Bot '{bot.name}' STARTED ({bot.execution_mode.upper()})",
        )
    )
    await db.commit()
    await db.refresh(bot)
    # Run initial evaluation immediately so operator sees live brain output
    eval_res = await bot_manager.evaluate_single_bot(db, bot, force=True)
    return {"bot": _serialize_bot(bot), "evaluation": eval_res}


@router.post("/{bot_id}/pause")
async def pause_bot(
    bot_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    bot = (await db.execute(select(Bot).where(Bot.id == bot_id, Bot.user_id == user.id))).scalar_one_or_none()
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")
    bot.status = "PAUSED"
    bot.last_reason = "Paused by operator"
    db.add(
        BotLog(
            user_id=user.id,
            bot_id=bot.id,
            level="INFO",
            category="BOT_PAUSE",
            symbol=bot.symbol,
            message=f"Bot '{bot.name}' PAUSED",
        )
    )
    await db.commit()
    await db.refresh(bot)
    return {"bot": _serialize_bot(bot)}


@router.post("/{bot_id}/stop")
async def stop_bot(
    bot_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    bot = (await db.execute(select(Bot).where(Bot.id == bot_id, Bot.user_id == user.id))).scalar_one_or_none()
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")
    bot.status = "STOPPED"
    bot.runtime_state_json = "{}"
    bot.last_reason = "Stopped & runtime state cleared"
    await db.commit()
    await db.refresh(bot)
    return {"bot": _serialize_bot(bot)}


@router.post("/{bot_id}/tick")
async def force_tick_bot(
    bot_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    bot = (await db.execute(select(Bot).where(Bot.id == bot_id, Bot.user_id == user.id))).scalar_one_or_none()
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")
    eval_res = await bot_manager.evaluate_single_bot(db, bot, force=True)
    return {"bot": _serialize_bot(bot), "evaluation": eval_res}


@router.delete("/{bot_id}")
async def delete_bot(
    bot_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    bot = (await db.execute(select(Bot).where(Bot.id == bot_id, Bot.user_id == user.id))).scalar_one_or_none()
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")
    await db.delete(bot)
    await db.commit()
    return {"deleted": True, "bot_id": bot_id}


@router.get("/logs")
async def list_bot_logs(
    bot_id: str | None = Query(default=None),
    level: str | None = Query(default=None),
    limit: int = Query(default=120, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(BotLog).where(BotLog.user_id == user.id)
    if bot_id:
        stmt = stmt.where(BotLog.bot_id == bot_id)
    if level:
        stmt = stmt.where(BotLog.level == level.upper())
    stmt = stmt.order_by(desc(BotLog.created_at)).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "logs": [
            {
                "id": r.id,
                "bot_id": r.bot_id,
                "level": r.level,
                "category": r.category,
                "symbol": r.symbol,
                "message": r.message,
                "details": json.loads(r.details_json or "{}"),
                "created_at": r.created_at,
            }
            for r in rows
        ]
    }
