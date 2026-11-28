from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import BotLog, Position, RiskConfig, User


@dataclass
class RiskVerdict:
    allowed: bool
    reason: str = "OK"
    risk_pct_of_equity: float = 0.0
    estimated_notional_usd: float = 0.0


async def get_or_create_risk_config(db: AsyncSession, user_id: str, initial_equity: float = 100_000.0) -> RiskConfig:
    stmt = select(RiskConfig).where(RiskConfig.user_id == user_id)
    cfg = (await db.execute(stmt)).scalar_one_or_none()
    if cfg is None:
        cfg = RiskConfig(
            user_id=user_id,
            daily_start_equity=initial_equity,
            peak_equity=initial_equity,
        )
        db.add(cfg)
        await db.commit()
        await db.refresh(cfg)
    return cfg


def calculate_position_size(
    equity_usd: float,
    risk_pct: float,
    entry_price: float,
    stop_loss_price: float | None,
    max_position_pct: float = 25.0,
) -> float:
    """Computes risk-adjusted base asset quantity given equity, max risk %, and SL distance."""
    if equity_usd <= 0 or entry_price <= 0:
        return 0.0
    max_notional = equity_usd * (max_position_pct / 100.0)
    if stop_loss_price and abs(entry_price - stop_loss_price) > 1e-9:
        dollar_risk = equity_usd * (risk_pct / 100.0)
        stop_dist_pct = abs(entry_price - stop_loss_price) / entry_price
        risk_notional = dollar_risk / max(stop_dist_pct, 0.002)
        notional = min(max_notional, risk_notional)
    else:
        notional = max_notional * 0.4
    return max(0.0, notional / entry_price)


async def compute_user_equity(db: AsyncSession, user: User) -> tuple[float, float, int]:
    stmt = select(Position).where(Position.user_id == user.id, Position.status == "OPEN")
    positions = (await db.execute(stmt)).scalars().all()
    locked_margin = sum(p.margin_used_usd for p in positions)
    unrealized = sum(p.unrealized_pnl_usd for p in positions)
    total_equity = user.paper_cash_usd + locked_margin + unrealized
    return round(total_equity, 2), round(unrealized, 2), len(positions)


async def validate_order(
    db: AsyncSession,
    user: User,
    symbol: str,
    side: str,
    quantity: float,
    price: float,
    leverage: float,
    execution_mode: str,
    stop_loss: float | None,
    is_closing: bool = False,
) -> RiskVerdict:
    risk = await get_or_create_risk_config(db, user.id, user.paper_initial_usd)
    total_equity, _, open_count = await compute_user_equity(db, user)

    if total_equity > risk.peak_equity:
        risk.peak_equity = total_equity

    notional = quantity * price
    margin_needed = notional / max(1.0, leverage)
    pos_pct = (margin_needed / max(total_equity, 1.0)) * 100.0

    # 1. Kill switch check (closing orders are ALWAYS allowed to flatten risk!)
    if risk.kill_switch_active and not is_closing:
        return RiskVerdict(
            allowed=False,
            reason="Kill Switch is ACTIVE. Reset Kill Switch in Risk Guardrails before opening trades.",
            risk_pct_of_equity=pos_pct,
            estimated_notional_usd=notional,
        )

    # 2. Live execution safety lock
    if execution_mode == "live" and not risk.live_trading_armed and not is_closing:
        return RiskVerdict(
            allowed=False,
            reason="Live Exchange Execution is DISARMED. Arm Live Trading in Portfolio & Risk first.",
            risk_pct_of_equity=pos_pct,
            estimated_notional_usd=notional,
        )

    if is_closing:
        return RiskVerdict(allowed=True, reason="Closing position permitted", risk_pct_of_equity=0.0, estimated_notional_usd=notional)

    # 3. Daily loss circuit breaker
    if risk.daily_start_equity > 0:
        daily_dd_pct = ((risk.daily_start_equity - total_equity) / risk.daily_start_equity) * 100.0
        if daily_dd_pct >= risk.max_daily_loss_pct:
            risk.kill_switch_active = True
            db.add(
                BotLog(
                    user_id=user.id,
                    level="RISK",
                    category="CIRCUIT_BREAKER",
                    symbol=symbol,
                    message=f"Daily Loss Circuit Breaker tripped ({daily_dd_pct:.2f}% >= {risk.max_daily_loss_pct:.2f}%).",
                )
            )
            await db.commit()
            return RiskVerdict(
                allowed=False,
                reason=f"Daily Loss Circuit Breaker triggered ({daily_dd_pct:.2f}% drawdown).",
                risk_pct_of_equity=pos_pct,
                estimated_notional_usd=notional,
            )

    # 4. Peak drawdown kill switch
    if risk.peak_equity > 0:
        total_dd_pct = ((risk.peak_equity - total_equity) / risk.peak_equity) * 100.0
        if total_dd_pct >= risk.max_total_drawdown_pct:
            risk.kill_switch_active = True
            db.add(
                BotLog(
                    user_id=user.id,
                    level="RISK",
                    category="CIRCUIT_BREAKER",
                    symbol=symbol,
                    message=f"Max Drawdown Kill Switch tripped ({total_dd_pct:.2f}% >= {risk.max_total_drawdown_pct:.2f}%).",
                )
            )
            await db.commit()
            return RiskVerdict(
                allowed=False,
                reason=f"Max Total Drawdown limit breached ({total_dd_pct:.2f}%).",
                risk_pct_of_equity=pos_pct,
                estimated_notional_usd=notional,
            )

    # 5. Stop-loss requirement
    if risk.require_stop_loss and (stop_loss is None or stop_loss <= 0):
        return RiskVerdict(
            allowed=False,
            reason="Risk Policy requires a Stop-Loss price on every new position.",
            risk_pct_of_equity=pos_pct,
            estimated_notional_usd=notional,
        )

    # 6. Check existing same-symbol opposite or new position
    existing_same = (
        await db.execute(
            select(func.count(Position.id)).where(
                Position.user_id == user.id,
                Position.status == "OPEN",
                Position.symbol == symbol,
            )
        )
    ).scalar_one()

    if existing_same == 0 and open_count >= risk.max_open_positions:
        return RiskVerdict(
            allowed=False,
            reason=f"Max open positions limit reached ({open_count}/{risk.max_open_positions}).",
            risk_pct_of_equity=pos_pct,
            estimated_notional_usd=notional,
        )

    # 7. Max position size % of equity
    if pos_pct > risk.max_position_size_pct + 0.5:
        return RiskVerdict(
            allowed=False,
            reason=f"Order margin ({pos_pct:.1f}% equity) exceeds max position size ({risk.max_position_size_pct:.1f}%).",
            risk_pct_of_equity=pos_pct,
            estimated_notional_usd=notional,
        )

    # 8. Risk per trade % if stop loss provided
    risk_pct = pos_pct
    if stop_loss and stop_loss > 0 and price > 0:
        stop_dist_pct = abs(price - stop_loss) / price
        dollar_at_risk = notional * stop_dist_pct
        risk_pct = (dollar_at_risk / max(total_equity, 1.0)) * 100.0
        if risk_pct > risk.max_risk_per_trade_pct * 1.5:
            return RiskVerdict(
                allowed=False,
                reason=f"Stop-loss risk ({risk_pct:.2f}% equity) exceeds max risk/trade ({risk.max_risk_per_trade_pct:.2f}%).",
                risk_pct_of_equity=risk_pct,
                estimated_notional_usd=notional,
            )

    return RiskVerdict(
        allowed=True,
        reason="Passed all risk checks",
        risk_pct_of_equity=round(risk_pct, 2),
        estimated_notional_usd=round(notional, 2),
    )
