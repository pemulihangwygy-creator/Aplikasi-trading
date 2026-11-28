from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.engines import risk_guard
from app.engines.paper_exchange import execution_engine
from app.models.entities import BotLog, RiskConfig, User
from app.schemas.trading import ArmLiveRequest, RiskConfigUpdateRequest

router = APIRouter(prefix="/risk", tags=["Risk Guardrails"])


def _serialize_risk(r: RiskConfig) -> dict:
    return {
        "max_risk_per_trade_pct": r.max_risk_per_trade_pct,
        "max_position_size_pct": r.max_position_size_pct,
        "max_open_positions": r.max_open_positions,
        "max_daily_loss_pct": r.max_daily_loss_pct,
        "max_total_drawdown_pct": r.max_total_drawdown_pct,
        "require_stop_loss": r.require_stop_loss,
        "default_stop_loss_pct": r.default_stop_loss_pct,
        "default_take_profit_pct": r.default_take_profit_pct,
        "live_trading_armed": r.live_trading_armed,
        "kill_switch_active": r.kill_switch_active,
        "daily_start_equity": round(r.daily_start_equity, 2),
        "peak_equity": round(r.peak_equity, 2),
        "updated_at": r.updated_at,
    }


@router.get("/config")
async def get_risk_config(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cfg = await risk_guard.get_or_create_risk_config(db, user.id, user.paper_initial_usd)
    return {"risk": _serialize_risk(cfg)}


@router.put("/config")
async def update_risk_config(
    req: RiskConfigUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cfg = await risk_guard.get_or_create_risk_config(db, user.id, user.paper_initial_usd)
    for field_name, val in req.model_dump(exclude_none=True).items():
        setattr(cfg, field_name, val)

    db.add(
        BotLog(
            user_id=user.id,
            level="INFO",
            category="RISK_UPDATED",
            message="Institutional risk guardrails updated",
        )
    )
    await db.commit()
    await db.refresh(cfg)
    return {"risk": _serialize_risk(cfg)}


@router.post("/arm-live")
async def arm_live_trading(
    req: ArmLiveRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cfg = await risk_guard.get_or_create_risk_config(db, user.id, user.paper_initial_usd)
    if req.armed:
        if req.confirmation_phrase.strip().upper() != "ARM LIVE":
            raise HTTPException(
                status_code=400,
                detail="To arm real live exchange orders, send confirmation_phrase='ARM LIVE'",
            )
        if cfg.kill_switch_active:
            raise HTTPException(
                status_code=400,
                detail="Cannot arm Live Trading while Emergency Kill Switch is active",
            )
        cfg.live_trading_armed = True
        msg = "LIVE EXCHANGE EXECUTION ARMED — Real money orders permitted"
    else:
        cfg.live_trading_armed = False
        msg = "Live exchange execution DISARMED (safe mode)"

    db.add(BotLog(user_id=user.id, level="RISK", category="LIVE_SAFETY_LOCK", message=msg))
    await db.commit()
    await db.refresh(cfg)
    return {"risk": _serialize_risk(cfg)}


@router.post("/kill-switch/activate")
async def trigger_kill_switch(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await execution_engine.emergency_flatten_all(db, user)
    cfg = await risk_guard.get_or_create_risk_config(db, user.id, user.paper_initial_usd)
    return {"result": result, "risk": _serialize_risk(cfg)}


@router.post("/kill-switch/reset")
async def reset_kill_switch(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cfg = await risk_guard.get_or_create_risk_config(db, user.id, user.paper_initial_usd)
    eq, _, _ = await risk_guard.compute_user_equity(db, user)
    cfg.kill_switch_active = False
    cfg.daily_start_equity = eq
    cfg.peak_equity = max(cfg.peak_equity, eq)
    db.add(
        BotLog(
            user_id=user.id,
            level="INFO",
            category="KILL_SWITCH_RESET",
            message=f"Kill Switch cleared; daily equity baseline reset to ${eq:,.2f}",
        )
    )
    await db.commit()
    await db.refresh(cfg)
    return {"risk": _serialize_risk(cfg)}
