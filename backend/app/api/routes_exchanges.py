from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import mask_secret, vault
from app.engines import ccxt_gateway, notifier
from app.models.entities import AlertWebhook, BotLog, ExchangeAccount, User
from app.schemas.trading import CreateExchangeAccountRequest, CreateWebhookRequest

router = APIRouter(prefix="/exchanges", tags=["Exchange Vault & Alerts"])


def _serialize_account(a: ExchangeAccount) -> dict:
    return {
        "id": a.id,
        "label": a.label,
        "exchange_id": a.exchange_id,
        "api_key_masked": a.api_key_masked,
        "is_testnet": a.is_testnet,
        "is_active": a.is_active,
        "last_status": a.last_status,
        "last_checked_at": a.last_checked_at,
        "created_at": a.created_at,
    }


def _serialize_webhook(w: AlertWebhook) -> dict:
    return {
        "id": w.id,
        "name": w.name,
        "channel": w.channel,
        "target_masked": w.target_masked,
        "chat_id": w.chat_id,
        "notify_executions": w.notify_executions,
        "notify_risk": w.notify_risk,
        "is_active": w.is_active,
        "created_at": w.created_at,
    }


@router.get("/supported")
async def get_supported_exchanges():
    return {"exchanges": ccxt_gateway.SUPPORTED_EXCHANGES}


@router.get("/accounts")
async def list_exchange_accounts(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(ExchangeAccount)
            .where(ExchangeAccount.user_id == user.id)
            .order_by(desc(ExchangeAccount.created_at))
        )
    ).scalars().all()
    return {"accounts": [_serialize_account(r) for r in rows]}


@router.post("/accounts", status_code=201)
async def create_exchange_account(
    req: CreateExchangeAccountRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    supported_ids = {e["id"] for e in ccxt_gateway.SUPPORTED_EXCHANGES}
    if req.exchange_id.lower() not in supported_ids:
        raise HTTPException(status_code=400, detail=f"Unsupported exchange '{req.exchange_id}'")

    acct = ExchangeAccount(
        user_id=user.id,
        label=req.label,
        exchange_id=req.exchange_id.lower(),
        encrypted_api_key=vault.encrypt(req.api_key.strip()),
        encrypted_api_secret=vault.encrypt(req.api_secret.strip()),
        encrypted_passphrase=vault.encrypt(req.passphrase.strip()) if req.passphrase else "",
        api_key_masked=mask_secret(req.api_key.strip()),
        is_testnet=req.is_testnet,
        last_status="ENCRYPTED_STORED",
    )
    db.add(acct)
    db.add(
        BotLog(
            user_id=user.id,
            level="INFO",
            category="EXCHANGE_VAULT",
            message=f"Added encrypted {acct.exchange_id.upper()} {'Testnet' if acct.is_testnet else 'Live'} key '{acct.label}'",
        )
    )
    await db.commit()
    await db.refresh(acct)
    return {"account": _serialize_account(acct)}


@router.post("/accounts/{account_id}/verify")
async def verify_exchange_account(
    account_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    acct = (
        await db.execute(
            select(ExchangeAccount).where(
                ExchangeAccount.id == account_id,
                ExchangeAccount.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if not acct:
        raise HTTPException(status_code=404, detail="Exchange account not found")

    api_key = vault.decrypt(acct.encrypted_api_key)
    api_secret = vault.decrypt(acct.encrypted_api_secret)
    passphrase = vault.decrypt(acct.encrypted_passphrase)

    acct.last_checked_at = datetime.now(timezone.utc)
    try:
        res = await ccxt_gateway.verify_account_and_balances(
            exchange_id=acct.exchange_id,
            api_key=api_key,
            api_secret=api_secret,
            passphrase=passphrase,
            is_testnet=acct.is_testnet,
        )
        acct.last_status = "CONNECTED_OK"
        await db.commit()
        await db.refresh(acct)
        return {"verified": True, "account": _serialize_account(acct), "balances": res["balances"]}
    except Exception as exc:
        acct.last_status = f"ERROR: {str(exc)[:180]}"
        await db.commit()
        await db.refresh(acct)
        return {"verified": False, "account": _serialize_account(acct), "error": str(exc)}


@router.delete("/accounts/{account_id}")
async def delete_exchange_account(
    account_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    acct = (
        await db.execute(
            select(ExchangeAccount).where(
                ExchangeAccount.id == account_id,
                ExchangeAccount.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if not acct:
        raise HTTPException(status_code=404, detail="Exchange account not found")
    await db.delete(acct)
    await db.commit()
    return {"deleted": True}


@router.get("/webhooks")
async def list_webhooks(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(AlertWebhook)
            .where(AlertWebhook.user_id == user.id)
            .order_by(desc(AlertWebhook.created_at))
        )
    ).scalars().all()
    return {"webhooks": [_serialize_webhook(w) for w in rows]}


@router.post("/webhooks", status_code=201)
async def create_webhook(
    req: CreateWebhookRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    w = AlertWebhook(
        user_id=user.id,
        name=req.name,
        channel=req.channel,
        target=vault.encrypt(req.target.strip()),
        target_masked=mask_secret(req.target.strip()),
        chat_id=req.chat_id.strip(),
        notify_executions=req.notify_executions,
        notify_risk=req.notify_risk,
    )
    db.add(w)
    await db.commit()
    await db.refresh(w)
    return {"webhook": _serialize_webhook(w)}


@router.post("/webhooks/test")
async def test_webhooks(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sent = await notifier.dispatch_alert(
        db=db,
        user_id=user.id,
        title="AetherQuant Test Alert",
        message="Real-time Telegram / Discord / Webhook alert channel verified.",
        category="execution",
    )
    return {"sent_count": sent}


@router.delete("/webhooks/{webhook_id}")
async def delete_webhook(
    webhook_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    w = (
        await db.execute(
            select(AlertWebhook).where(
                AlertWebhook.id == webhook_id,
                AlertWebhook.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if not w:
        raise HTTPException(status_code=404, detail="Webhook not found")
    await db.delete(w)
    await db.commit()
    return {"deleted": True}
