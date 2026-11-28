import json

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.security import decode_access_token, hash_password
from app.engines.risk_guard import get_or_create_risk_config
from app.models.entities import Bot, BotLog, EquitySnapshot, User

bearer_scheme = HTTPBearer(auto_error=False)

DEFAULT_OPERATOR_EMAIL = "operator@aetherquant.local"


async def ensure_default_operator(db: AsyncSession) -> User:
    user = (
        await db.execute(select(User).where(User.email == DEFAULT_OPERATOR_EMAIL))
    ).scalar_one_or_none()
    if user is None:
        user = User(
            email=DEFAULT_OPERATOR_EMAIL,
            username="QuantOperator",
            password_hash=hash_password("operator-local-pass-2026"),
            paper_cash_usd=settings.DEFAULT_PAPER_BALANCE_USD,
            paper_initial_usd=settings.DEFAULT_PAPER_BALANCE_USD,
        )
        db.add(user)
        await db.flush()
        await get_or_create_risk_config(db, user.id, user.paper_initial_usd)

        # Seed two starter ready-to-launch bots (paused/stopped) so the operator can inspect & start immediately
        starter_bots = [
            Bot(
                user_id=user.id,
                name="BTC Alpha Trend Engine",
                symbol="BTC/USDT",
                timeframe="5m",
                strategy_id="ema_supertrend",
                execution_mode="paper",
                allocation_usd=10_000.0,
                leverage=1.0,
                stop_loss_pct=2.0,
                take_profit_pct=4.5,
                trailing_stop_pct=1.2,
                poll_interval_sec=5,
                params_json=json.dumps(
                    {
                        "ema_fast": 20,
                        "ema_slow": 50,
                        "supertrend_period": 10,
                        "supertrend_multiplier": 3.0,
                        "adx_threshold": 18.0,
                    }
                ),
                status="STOPPED",
                last_reason="Ready to launch (Click Start or Force Tick)",
            ),
            Bot(
                user_id=user.id,
                name="ETH Ensemble Quant",
                symbol="ETH/USDT",
                timeframe="15m",
                strategy_id="multi_factor_ensemble",
                execution_mode="paper",
                allocation_usd=6_000.0,
                leverage=1.0,
                stop_loss_pct=2.2,
                take_profit_pct=5.0,
                trailing_stop_pct=1.5,
                poll_interval_sec=6,
                params_json=json.dumps({"buy_threshold": 30.0, "sell_threshold": -30.0}),
                status="STOPPED",
                last_reason="Ready to launch (Multi-Factor Alpha Model)",
            ),
        ]
        db.add_all(starter_bots)
        db.add(
            EquitySnapshot(
                user_id=user.id,
                total_equity_usd=settings.DEFAULT_PAPER_BALANCE_USD,
                cash_usd=settings.DEFAULT_PAPER_BALANCE_USD,
                unrealized_pnl_usd=0.0,
                realized_pnl_usd=0.0,
                open_positions_count=0,
            )
        )
        db.add(
            BotLog(
                user_id=user.id,
                level="INFO",
                category="BOOTSTRAP",
                message="AetherQuant Terminal initialized with $100,000.00 Paper Trading Equity.",
            )
        )
        await db.commit()
        await db.refresh(user)
    return user


async def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if creds and creds.credentials:
        payload = decode_access_token(creds.credentials)
        if not payload or "sub" not in payload:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired access token",
            )
        user = (await db.execute(select(User).where(User.id == payload["sub"]))).scalar_one_or_none()
        if not user or not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not active")
        return user

    if settings.ALLOW_LOCAL_AUTO_LOGIN:
        return await ensure_default_operator(db)

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication credentials required",
    )
