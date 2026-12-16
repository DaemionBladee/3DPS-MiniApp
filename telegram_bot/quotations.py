"""Small M08 outbox consumer. Only private, role-checked Mini App links leave the service."""

import asyncio
import logging
from datetime import timedelta
from uuid import UUID

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.database.business_models import NotificationOutbox, ServiceRequest
from app.database.models import User
from app.pricing.configuration import configuration_lock
from app.services.capacity import reconcile
from app.services.quotations import OWNER_ALERTS, clock, expire_one

MESSAGES = {
    "review": "A new request is ready for review.",
    "clarify": "The workshop needs a few details.",
    "reject": "The workshop has declined your request.",
    "published": "Your simulation quotation is ready to review.",
    "reissued": "A revised simulation quotation is ready.",
    "expired": "Your simulation quotation has expired.",
    "superseded": "Your previous quotation has been withdrawn for revision.",
    "accepted": "A customer accepted a simulation quotation.",
    "declined": "A customer declined a simulation quotation.",
    "reply": "A customer replied to your question.",
    "request_change": "A customer has a question about a quotation.",
}


async def deliver_one(db: AsyncSession, bot: Bot, settings: Settings) -> bool:
    event = await db.scalar(
        select(NotificationOutbox)
        .where(
            NotificationOutbox.event_type.in_(["quotation." + k for k in MESSAGES]),
            NotificationOutbox.status == "pending",
            NotificationOutbox.next_attempt_at <= func.now(),
        )
        .order_by(NotificationOutbox.next_attempt_at, NotificationOutbox.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if event is None:
        return False
    action = event.event_type.split(".")[-1]
    owner = action in OWNER_ALERTS
    rid = UUID(event.payload_minimized["request_id"])
    row = await db.get(ServiceRequest, rid)
    recipient = None
    if row and owner and event.recipient_user_id is None:
        recipient = await db.scalar(
            select(User)
            .where(
                User.active, User.telegram_id.in_(settings.owner_ids), User.id != row.customer_id
            )
            .order_by(User.telegram_id)
            .limit(1)
        )
    elif row and not owner and event.recipient_user_id == row.customer_id:
        recipient = await db.scalar(
            select(User).where(
                User.id == row.customer_id, User.active, User.telegram_id.not_in(settings.owner_ids)
            )
        )
    event.attempts += 1
    if recipient:
        path = "owner" if owner else "app"
        url = f"{settings.origin.rstrip('/')}/{path}/quotations/{rid}"
        button = InlineKeyboardButton(text="Review in 3DPS", web_app=WebAppInfo(url=url))
        try:
            await asyncio.wait_for(
                bot.send_message(
                    chat_id=recipient.telegram_id,
                    text=MESSAGES[action],
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[[button]]),
                ),
                timeout=10,
            )
        except Exception:
            logging.warning("quotation_notification_deferred")
        else:
            event.status = "sent"
            return True
    event.next_attempt_at = await clock(db) + timedelta(
        seconds=min(3600, 15 * 2 ** min(event.attempts, 8))
    )
    return True


async def consume(factory: async_sessionmaker[AsyncSession], bot: Bot, settings: Settings) -> None:
    while True:
        try:
            async with factory.begin() as db:
                await configuration_lock(db)
                await reconcile(db, await clock(db))
            async with factory.begin() as db:
                expired = await expire_one(db)
            async with factory.begin() as db:
                delivered = await deliver_one(db, bot, settings)
            if expired or delivered:
                continue
        except Exception:
            logging.error("quotation_poll_failed")
        await asyncio.sleep(5)
