"""Single transactional outbox consumer for private Mini App updates."""

import asyncio
import logging
from datetime import timedelta
from uuid import uuid4

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.database.business_models import AuditLog, NotificationOutbox, ServiceRequest
from app.database.communication_models import DeliveryLog, Preferences
from app.database.models import User
from app.pricing.configuration import configuration_lock
from app.services.alerts import ALERTS
from app.services.capacity import reconcile
from app.services.quotations import clock, expire_one

MAX_FAILURES = 6
PRIORITY = [key for key, rule in ALERTS.items() if rule.priority]


async def deliver_one(db: AsyncSession, bot: Bot, settings: Settings) -> bool:
    # The lock spans the bounded send. A crashed worker releases it on rollback.
    event = await db.scalar(
        select(NotificationOutbox)
        .where(
            NotificationOutbox.event_type.in_(list(ALERTS)),
            NotificationOutbox.status == "pending",
            NotificationOutbox.next_attempt_at <= func.clock_timestamp(),
        )
        .order_by(
            case(
                (
                    (NotificationOutbox.attempts == 0)
                    & NotificationOutbox.event_type.in_(PRIORITY),
                    0,
                ),
                else_=1,
            ),
            NotificationOutbox.next_attempt_at,
            NotificationOutbox.id,
        )
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if event is None:
        return False
    rule = ALERTS[event.event_type]
    audit = await db.get(AuditLog, event.audit_log_id)
    assert audit
    row = await db.get(ServiceRequest, audit.entity_id) if audit.entity_id else None
    recipient = None
    # Derive the link from the immutable journal, never from free text or a client URL.
    if (
        row
        and audit.action == event.event_type
        and event.payload_minimized.get("request_id") == str(row.id)
    ):
        if rule.owner and event.recipient_user_id is None:
            recipient = await db.scalar(
                select(User)
                .where(
                    User.active,
                    User.telegram_id.in_(settings.owner_ids),
                    User.id != row.customer_id,
                )
                .order_by(User.telegram_id)
                .limit(1)
            )
        elif not rule.owner and event.recipient_user_id == row.customer_id:
            recipient = await db.scalar(
                select(User).where(
                    User.id == row.customer_id,
                    User.active,
                    User.telegram_id.not_in(settings.owner_ids),
                )
            )
    event.attempts += 1
    error = None
    delay = 0
    terminal = False
    if not recipient or not row or not settings.permits_tester(recipient.telegram_id):
        error = "recipient_unavailable"
    else:
        role = "owner" if rule.owner else "customer"
        prefs = await db.get(Preferences, (recipient.id, role))
        if prefs and not getattr(prefs, rule.category):
            event.status = "suppressed"
        else:
            button = InlineKeyboardButton(
                text="Open in 3DPS",
                web_app=WebAppInfo(url=settings.origin.rstrip("/") + rule.path(row.id)),
            )
            try:
                await asyncio.wait_for(
                    bot.send_message(
                        chat_id=recipient.telegram_id,
                        text="3DPS · Simulation\n" + rule.title,
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[button]]),
                    ),
                    timeout=10,
                )
            except TelegramRetryAfter as rate:
                error = "rate_limited"
                delay = rate.retry_after
            except (TelegramForbiddenError, TelegramBadRequest):
                error = "provider_rejected"
                terminal = True
            except TimeoutError:
                error = "timeout"
            except Exception:
                error = "provider_unavailable"
            else:
                event.status = "sent"
                event.delivered_at = await clock(db)
    event.last_error = error
    if error:
        event.failures += 1
        if terminal or event.failures >= MAX_FAILURES:
            event.status = "dead"
        else:
            event.next_attempt_at = await clock(db) + timedelta(
                seconds=max(delay, 30 * 2 ** (event.failures - 1))
            )
        logging.warning(
            "notification_delivery status=%s error=%s correlation=%s",
            event.status,
            error,
            audit.correlation_id,
        )
    db.add(
        DeliveryLog(
            event_id=event.id,
            attempt=event.attempts,
            result="retry" if event.status == "pending" else event.status,
            error_code=error,
        )
    )
    return True


async def consume(factory: async_sessionmaker[AsyncSession], bot: Bot, settings: Settings) -> None:
    while True:
        expired = False
        try:
            async with factory.begin() as db:
                await configuration_lock(db)
                await reconcile(db, await clock(db))
        except Exception:
            logging.error("capacity_reconciliation_failed correlation=%s", uuid4())
        try:
            async with factory.begin() as db:
                expired = await expire_one(db)
        except Exception:
            logging.error("quotation_expiration_failed correlation=%s", uuid4())
        try:
            async with factory.begin() as db:
                delivered = await deliver_one(db, bot, settings)
            if expired or delivered:
                continue
        except Exception:
            logging.error("notification_poll_failed correlation=%s", uuid4())
        await asyncio.sleep(5)
