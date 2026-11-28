from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.engines import risk_guard
from app.engines.paper_exchange import execution_engine
from app.models.entities import EquitySnapshot, Order, Position, Trade, User
from app.schemas.trading import CreateOrderRequest, PositionSizePreviewRequest

router = APIRouter(prefix="/trading", tags=["Trading & Portfolio"])


def _serialize_position(p: Position) -> dict:
    pnl_pct = (
        (p.unrealized_pnl_usd / max(p.margin_used_usd, 1e-9)) * 100.0
        if p.status == "OPEN"
        else (p.realized_pnl_usd / max(p.entry_price * max(p.quantity, 1e-9), 1.0)) * 100.0
    )
    return {
        "id": p.id,
        "bot_id": p.bot_id,
        "execution_mode": p.execution_mode,
        "symbol": p.symbol,
        "side": p.side,
        "quantity": p.quantity,
        "entry_price": p.entry_price,
        "mark_price": p.mark_price,
        "leverage": p.leverage,
        "margin_used_usd": p.margin_used_usd,
        "stop_loss": p.stop_loss,
        "take_profit": p.take_profit,
        "trailing_stop_pct": p.trailing_stop_pct,
        "unrealized_pnl_usd": round(p.unrealized_pnl_usd, 2),
        "realized_pnl_usd": round(p.realized_pnl_usd, 2),
        "pnl_pct": round(pnl_pct, 2),
        "fees_paid_usd": round(p.fees_paid_usd, 2),
        "status": p.status,
        "opened_at": p.opened_at,
        "closed_at": p.closed_at,
    }


def _serialize_order(o: Order) -> dict:
    return {
        "id": o.id,
        "bot_id": o.bot_id,
        "execution_mode": o.execution_mode,
        "external_order_id": o.external_order_id,
        "symbol": o.symbol,
        "side": o.side,
        "order_type": o.order_type,
        "quantity": o.quantity,
        "price": o.price,
        "filled_quantity": o.filled_quantity,
        "avg_fill_price": o.avg_fill_price,
        "fee_usd": o.fee_usd,
        "leverage": o.leverage,
        "stop_loss": o.stop_loss,
        "take_profit": o.take_profit,
        "trailing_stop_pct": o.trailing_stop_pct,
        "status": o.status,
        "reject_reason": o.reject_reason,
        "created_at": o.created_at,
        "filled_at": o.filled_at,
    }


def _serialize_trade(t: Trade) -> dict:
    return {
        "id": t.id,
        "order_id": t.order_id,
        "bot_id": t.bot_id,
        "execution_mode": t.execution_mode,
        "symbol": t.symbol,
        "side": t.side,
        "quantity": t.quantity,
        "price": t.price,
        "notional_usd": t.notional_usd,
        "fee_usd": t.fee_usd,
        "realized_pnl_usd": round(t.realized_pnl_usd, 2),
        "executed_at": t.executed_at,
    }


@router.post("/orders")
async def create_order(
    req: CreateOrderRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        res = await execution_engine.submit_order(
            db=db,
            user=user,
            symbol=req.symbol,
            side=req.side,
            order_type=req.order_type,
            quantity=req.quantity,
            price=req.price,
            leverage=req.leverage,
            stop_loss=req.stop_loss,
            take_profit=req.take_profit,
            trailing_stop_pct=req.trailing_stop_pct,
            execution_mode=req.execution_mode,
            exchange_account_id=req.exchange_account_id,
        )
        return {
            "order": _serialize_order(res["order"]),
            "trade": _serialize_trade(res["trade"]) if res["trade"] else None,
            "position": _serialize_position(res["position"]) if res["position"] else None,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/orders")
async def list_orders(
    status: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Order).where(Order.user_id == user.id)
    if status:
        stmt = stmt.where(Order.status == status.upper())
    stmt = stmt.order_by(desc(Order.created_at)).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()
    return {"orders": [_serialize_order(r) for r in rows]}


@router.delete("/orders/{order_id}")
async def cancel_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        o = await execution_engine.cancel_order(db, user, order_id)
        return {"order": _serialize_order(o)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/positions")
async def list_positions(
    status: str = Query(default="OPEN"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Position).where(Position.user_id == user.id)
    if status != "ALL":
        stmt = stmt.where(Position.status == status.upper())
    stmt = stmt.order_by(desc(Position.opened_at)).limit(100)
    rows = (await db.execute(stmt)).scalars().all()
    return {"positions": [_serialize_position(r) for r in rows]}


@router.post("/positions/{position_id}/close")
async def close_position(
    position_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        res = await execution_engine.close_position_by_id(db, user, position_id)
        return {
            "order": _serialize_order(res["order"]),
            "trade": _serialize_trade(res["trade"]) if res["trade"] else None,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/trades")
async def list_trades(
    limit: int = Query(default=100, ge=1, le=500),
    symbol: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Trade).where(Trade.user_id == user.id)
    if symbol:
        stmt = stmt.where(Trade.symbol == symbol)
    stmt = stmt.order_by(desc(Trade.executed_at)).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()
    return {"trades": [_serialize_trade(r) for r in rows]}


@router.post("/size-preview")
async def preview_position_size(
    req: PositionSizePreviewRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    total_equity, _, _ = await risk_guard.compute_user_equity(db, user)
    risk = await risk_guard.get_or_create_risk_config(db, user.id, user.paper_initial_usd)
    qty = risk_guard.calculate_position_size(
        equity_usd=total_equity,
        risk_pct=req.risk_pct,
        entry_price=req.entry_price,
        stop_loss_price=req.stop_loss_price,
        max_position_pct=risk.max_position_size_pct,
    )
    return {
        "recommended_quantity": round(qty, 6),
        "notional_usd": round(qty * req.entry_price, 2),
        "equity_usd": total_equity,
    }


@router.get("/portfolio")
async def get_portfolio(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    total_equity, unrealized, open_count = await risk_guard.compute_user_equity(db, user)
    risk = await risk_guard.get_or_create_risk_config(db, user.id, user.paper_initial_usd)

    open_positions = (
        await db.execute(select(Position).where(Position.user_id == user.id, Position.status == "OPEN"))
    ).scalars().all()
    locked_margin = sum(p.margin_used_usd for p in open_positions)

    all_trades = (
        await db.execute(select(Trade).where(Trade.user_id == user.id))
    ).scalars().all()
    realized_total = sum(t.realized_pnl_usd for t in all_trades)
    fees_total = sum(t.fee_usd for t in all_trades)
    closing_trades = [t for t in all_trades if abs(t.realized_pnl_usd) > 1e-9]
    win_trades = [t for t in closing_trades if t.realized_pnl_usd > 0]
    win_rate = (len(win_trades) / len(closing_trades) * 100.0) if closing_trades else 0.0

    daily_pnl = total_equity - risk.daily_start_equity
    daily_pnl_pct = (daily_pnl / max(risk.daily_start_equity, 1.0)) * 100.0
    total_return_pct = ((total_equity - user.paper_initial_usd) / max(user.paper_initial_usd, 1.0)) * 100.0

    snapshots = (
        await db.execute(
            select(EquitySnapshot)
            .where(EquitySnapshot.user_id == user.id)
            .order_by(EquitySnapshot.timestamp)
            .limit(300)
        )
    ).scalars().all()

    return {
        "summary": {
            "total_equity_usd": total_equity,
            "cash_available_usd": round(user.paper_cash_usd, 2),
            "locked_margin_usd": round(locked_margin, 2),
            "unrealized_pnl_usd": unrealized,
            "realized_pnl_usd": round(realized_total, 2),
            "total_fees_usd": round(fees_total, 2),
            "daily_pnl_usd": round(daily_pnl, 2),
            "daily_pnl_pct": round(daily_pnl_pct, 2),
            "total_return_pct": round(total_return_pct, 2),
            "open_positions_count": open_count,
            "total_trades": len(all_trades),
            "win_rate_pct": round(win_rate, 2),
            "peak_equity_usd": round(max(risk.peak_equity, total_equity), 2),
        },
        "equity_history": [
            {
                "timestamp": s.timestamp,
                "total_equity_usd": s.total_equity_usd,
                "cash_usd": s.cash_usd,
                "unrealized_pnl_usd": s.unrealized_pnl_usd,
            }
            for s in snapshots
        ],
    }
