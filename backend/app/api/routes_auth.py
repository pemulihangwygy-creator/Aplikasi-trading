from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ensure_default_operator, get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.engines.risk_guard import get_or_create_risk_config
from app.models.entities import BotLog, EquitySnapshot, Order, Position, Trade, User
from app.schemas.trading import AuthResponse, LoginRequest, RegisterRequest

router = APIRouter(prefix="/auth", tags=["Auth & Account"])


def _user_dict(u: User) -> dict:
    return {
        "id": u.id,
        "email": u.email,
        "username": u.username,
        "paper_cash_usd": round(u.paper_cash_usd, 2),
        "paper_initial_usd": round(u.paper_initial_usd, 2),
        "created_at": u.created_at,
    }


@router.get("/session", response_model=AuthResponse)
async def get_local_session(db: AsyncSession = Depends(get_db)):
    if not settings.ALLOW_LOCAL_AUTO_LOGIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Auto-login disabled in production; use /auth/login",
        )
    user = await ensure_default_operator(db)
    token = create_access_token(user.id, {"email": user.email})
    return AuthResponse(access_token=token, user=_user_dict(user))


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register_user(req: RegisterRequest, db: AsyncSession = Depends(get_db)):
    existing = (await db.execute(select(User).where(User.email == req.email.lower()))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="Email is already registered")
    user = User(
        email=req.email.lower(),
        username=req.username,
        password_hash=hash_password(req.password),
        paper_cash_usd=settings.DEFAULT_PAPER_BALANCE_USD,
        paper_initial_usd=settings.DEFAULT_PAPER_BALANCE_USD,
    )
    db.add(user)
    await db.flush()
    await get_or_create_risk_config(db, user.id, user.paper_initial_usd)
    await db.commit()
    await db.refresh(user)
    token = create_access_token(user.id, {"email": user.email})
    return AuthResponse(access_token=token, user=_user_dict(user))


@router.post("/login", response_model=AuthResponse)
async def login_user(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    user = (await db.execute(select(User).where(User.email == req.email.lower()))).scalar_one_or_none()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    token = create_access_token(user.id, {"email": user.email})
    return AuthResponse(access_token=token, user=_user_dict(user))


@router.get("/me")
async def get_me(user: User = Depends(get_current_user)):
    return _user_dict(user)


@router.post("/reset-paper-account")
async def reset_paper_account(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(delete(Position).where(Position.user_id == user.id, Position.execution_mode == "paper"))
    await db.execute(delete(Order).where(Order.user_id == user.id, Order.execution_mode == "paper"))
    await db.execute(delete(Trade).where(Trade.user_id == user.id, Trade.execution_mode == "paper"))
    await db.execute(delete(EquitySnapshot).where(EquitySnapshot.user_id == user.id))

    user.paper_cash_usd = settings.DEFAULT_PAPER_BALANCE_USD
    user.paper_initial_usd = settings.DEFAULT_PAPER_BALANCE_USD
    risk = await get_or_create_risk_config(db, user.id, settings.DEFAULT_PAPER_BALANCE_USD)
    risk.daily_start_equity = settings.DEFAULT_PAPER_BALANCE_USD
    risk.peak_equity = settings.DEFAULT_PAPER_BALANCE_USD
    risk.kill_switch_active = False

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
            category="ACCOUNT_RESET",
            message=f"Paper trading account reset to ${settings.DEFAULT_PAPER_BALANCE_USD:,.2f}",
        )
    )
    await db.commit()
    return {"status": "reset", "paper_cash_usd": user.paper_cash_usd}
