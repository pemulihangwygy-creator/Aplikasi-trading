import logging

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import vault
from app.models.entities import AlertWebhook

logger = logging.getLogger("aetherquant.notifier")


async def dispatch_alert(
    db: AsyncSession,
    user_id: str,
    title: str,
    message: str,
    category: str = "execution",
) -> int:
    """Send real alerts to configured Telegram bots, Discord webhooks, or custom HTTP webhooks."""
    sent = 0
    stmt = select(AlertWebhook).where(
        AlertWebhook.user_id == user_id,
        AlertWebhook.is_active.is_(True),
    )
    rows = (await db.execute(stmt)).scalars().all()

    targets: list[tuple[str, str, str]] = []
    for row in rows:
        if category == "execution" and not row.notify_executions:
            continue
        if category == "risk" and not row.notify_risk:
            continue
        try:
            secret_target = vault.decrypt(row.target)
            targets.append((row.channel, secret_target, row.chat_id))
        except Exception:
            continue

    if settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_CHAT_ID:
        targets.append(("telegram", settings.TELEGRAM_BOT_TOKEN, settings.TELEGRAM_CHAT_ID))
    if settings.DISCORD_WEBHOOK_URL:
        targets.append(("discord", settings.DISCORD_WEBHOOK_URL, ""))

    if not targets:
        return 0

    formatted = f"[{title}]\n{message}"
    async with httpx.AsyncClient(timeout=5.0) as client:
        for channel, target, chat_id in targets:
            try:
                if channel == "telegram" and chat_id:
                    url = f"https://api.telegram.org/bot{target}/sendMessage"
                    resp = await client.post(url, json={"chat_id": chat_id, "text": formatted})
                    if resp.status_code < 300:
                        sent += 1
                elif channel == "discord":
                    resp = await client.post(target, json={"content": f"**{title}**\n{message}"})
                    if resp.status_code < 300:
                        sent += 1
                elif channel == "webhook":
                    resp = await client.post(
                        target,
                        json={"title": title, "message": message, "category": category},
                    )
                    if resp.status_code < 300:
                        sent += 1
            except Exception as exc:
                logger.debug("Alert dispatch to %s skipped/failed: %s", channel, exc)
    return sent
