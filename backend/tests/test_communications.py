"""M13 transaction, authorization, delivery and report contracts."""

import asyncio
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import UUID

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from telegram_bot.quotations import MAX_FAILURES, deliver_one

from app.database.business_models import AuditLog
from app.database.business_models import NotificationOutbox as Event
from tests.api_helpers import command, headers
from tests.design_helpers import scoped
from tests.order_helpers import act_on_order, screenshot, view
from tests.signing import CUSTOMER_ID, OWNER_ID
from tests.test_orders import design

NOTICES = "/api/v1/notifications"
FAILURES = "/api/v1/owner/notifications/failures"
SUPPORT = "/api/v1/support"
REPORT = "/api/v1/owner/reports/summary"


async def test_support_isolation_and_concurrency(client, app):
    data, _, owner = await scoped(client)
    rid = data["request"]["id"]
    path = SUPPORT + "/" + rid
    buyer = await headers(client)
    assert (await client.get(SUPPORT + "?view=new")).json()["items"][0]["id"] == rid
    message = dict(version=0, action="reply", message="Private support text")
    assert (await client.post(path, json=message)).status_code == 403
    key = command(buyer)
    first = await client.post(path, json=message, headers=key)
    assert first.status_code == 200, first.text
    assert (await client.post(path, json=message, headers=key)).json() == first.json()
    assert len((await client.get(path)).json()["messages"]) == 1
    own = (await client.get(NOTICES)).json()
    note = own["items"][0]
    assert own["unread"] == 1 and note["path"].endswith(rid)
    stranger = await headers(client, CUSTOMER_ID + 9)
    assert (await client.get(path)).status_code == 404
    assert (await client.post(path, json=message, headers=command(stranger))).status_code == 404
    for route in (SUPPORT, NOTICES):
        assert not (await client.get(route)).json()["items"]
    read = NOTICES + "/" + note["id"] + "/read"
    assert (await client.post(read, headers=command(stranger))).status_code == 404
    assert (await client.get(REPORT)).status_code == 403
    assert (await client.get(FAILURES)).status_code == 403
    owner = await headers(client, OWNER_ID)
    inbox = (await client.get(NOTICES)).json()
    assert "Private support text" not in str(inbox)
    assert any(i["path"] == "/owner/support/" + rid and i["priority"] for i in inbox["items"])
    assert (await client.get(SUPPORT + "?view=waiting")).json()["items"][0]["state"] == "owner"
    results = await asyncio.gather(
        *(
            client.post(
                path, headers=command(owner), json=dict(action="reply", version=1, message="Answer")
            )
            for _ in range(2)
        )
    )
    assert sorted(r.status_code for r in results) == [200, 409]
    buyer = await headers(client)
    assert (await client.post(read, headers=command(buyer))).status_code == 200
    assert (await client.get(NOTICES + "?unread=true")).json()["unread"] == 1
    assert (
        await client.post(path, headers=command(buyer), json=dict(action="resolve", version=2))
    ).status_code == 200
    assert (await client.get(path)).json()["topic"]["state"] == "resolved"
    assert (
        await client.post(path, headers=command(buyer), json=message | dict(version=3))
    ).status_code == 200
    async with app.state.session_factory() as db:
        audit = await db.scalar(
            select(AuditLog).where(
                AuditLog.correlation_id == UUID(first.headers["x-correlation-id"])
            )
        )
        assert audit and audit.action == "support.question"
        assert "Private support text" not in str(audit.metadata_snapshot)
    with pytest.raises(IntegrityError):
        async with app.state.session_factory.begin() as db:
            await db.execute(text("DELETE FROM support_messages"))


async def test_dead_letter_retry_and_redaction(client, app, caplog):
    data, _, owner = await scoped(client)
    factory = app.state.session_factory
    bot = AsyncMock()
    bot.send_message.side_effect = RuntimeError("private-bot-token-123")
    async with factory.begin() as db:
        await db.execute(
            text(
                "UPDATE notification_outbox SET next_attempt_at=now()+interval '1 day' WHERE event_type!='quotation.review'"
            )
        )
        event = await db.scalar(select(Event).where(Event.event_type == "quotation.review"))
        audit = await db.get(AuditLog, event.audit_log_id)
        assert audit
        trace = str(audit.correlation_id)
    for n in range(MAX_FAILURES):
        async with factory.begin() as db:
            await db.execute(
                text(
                    "UPDATE notification_outbox SET next_attempt_at=now() WHERE event_type='quotation.review'"
                )
            )
            assert await deliver_one(db, bot, app.state.settings)
            if n < MAX_FAILURES - 1:
                delay = await db.scalar(
                    text(
                        "SELECT extract(epoch FROM next_attempt_at-clock_timestamp()) FROM notification_outbox WHERE event_type='quotation.review'"
                    )
                )
                assert delay > 30 * 2**n - 4
        async with factory.begin() as db:
            assert not await deliver_one(db, bot, app.state.settings)
    assert trace in caplog.text and "private-bot-token" not in caplog.text
    result = await client.get(FAILURES)
    assert result.status_code == 200, result.text
    assert result.json()["dead"] == 1 and trace in result.text
    retry = f"/api/v1/owner/notifications/{event.id}/retry"
    key = command(owner)
    for _ in range(2):
        assert (
            await client.post(retry, headers=key, json={"version": MAX_FAILURES})
        ).status_code == 200
    bot.send_message.side_effect = None

    async def worker():
        async with factory.begin() as db:
            return await deliver_one(db, bot, app.state.settings)

    assert sorted(await asyncio.gather(worker(), worker())) == [False, True]
    assert bot.send_message.await_count == MAX_FAILURES + 1
    assert (await client.get(FAILURES)).json()["dead"] == 0
    async with factory() as db:
        assert (
            await db.scalar(text("SELECT count(*) FROM notification_delivery_log"))
            == MAX_FAILURES + 2
        )
        assert (
            await db.scalar(text("SELECT version FROM service_requests"))
            == data["request"]["version"]
        )
        saved = await db.get(Event, event.id)
        assert saved.delivered_at and saved.status == "sent" and saved.attempts == MAX_FAILURES + 1


async def test_preferences_mute_only_telegram(client, app):
    await scoped(client)
    buyer = await headers(client)
    prefs = (await client.get(NOTICES)).json()["preferences"]
    prefs["quotations"] = False
    for code in (200, 409):
        assert (
            await client.post(NOTICES + "/preferences", headers=command(buyer), json=prefs)
        ).status_code == code
    bot = AsyncMock()
    async with app.state.session_factory.begin() as db:
        while await deliver_one(db, bot, app.state.settings):
            await db.flush()
        assert (
            await db.scalar(
                text("SELECT count(*) FROM notification_outbox WHERE status='suppressed'")
            )
            == 1
        )
    assert all(c.kwargs["chat_id"] == OWNER_ID for c in bot.send_message.call_args_list)
    assert (await client.get(NOTICES)).json()["unread"] == 1


async def test_revenue_is_verified_cash_and_simulation_isolated(client):
    rid, buyer, q = await design(client)
    await act_on_order(client, rid, buyer, "checkout", 1, quotation_id=q)
    await act_on_order(client, rid, buyer, "submit_evidence", 2, receipt_base64=screenshot())
    amount = (await view(client, rid))["amount"]
    owner = await headers(client, OWNER_ID)

    async def money():
        result = await client.get(REPORT + "?mode=simulation&days=0")
        assert result.status_code == 200, result.text
        [row] = result.json()["balances"]
        assert row["currency"] == "MMK" and row["payments"] == 1
        return row

    pending = await money()
    assert pending["awaiting_review"] == 1 and not pending["credits"]
    verify = dict(reference="test-000013", amount=amount, currency="MMK", reason="Owner checked")
    key = command(owner)
    for _ in range(2):
        await act_on_order(client, rid, owner, "verify", 3, key=key, **verify)
    credited = await money()
    assert Decimal(credited["net"]) == Decimal(amount) and credited["credits"] == 1
    assert not (await client.get(REPORT)).json()["balances"]
    await act_on_order(client, rid, owner, "request_refund", 4, reason="Buyer request")
    await act_on_order(
        client, rid, owner, "refund", 5, reference="refund-13", reason="Returned funds"
    )
    refund = await money()
    assert (
        refund["refunds"] == 1
        and Decimal(refund["net"]) == 0
        and Decimal(refund["returned"]) == Decimal(amount)
    )
    assert (await client.get(REPORT + "?mode=all")).status_code == 422


async def test_standalone_waste_included_once(client):
    from tests.inventory_helpers import STOCK, receive

    owner = await headers(client, OWNER_ID)
    sid = await receive(client, owner)
    body = dict(spool_id=sid, version=1, kind="waste", grams="2", reason="Dryer waste")
    result = await client.post(STOCK + "/adjustments", json=body, headers=command(owner))
    assert result.is_success, result.text
    report = (await client.get(REPORT + "?mode=simulation")).json()
    assert Decimal(report["total_cost_mmk"]) == 100
    assert Decimal(report["waste_grams"]) == Decimal(report["total_grams"]) == 2
    assert not (await client.get(REPORT)).json()["usage"]


async def test_currency_and_period_boundaries(app):
    # Exercise the real aggregate on temporary facts without enabling live or Stars payments.
    from datetime import UTC, datetime, timedelta

    from app.services.reports import CASH

    async with app.state.session_factory.begin() as db:
        await db.execute(
            text("""CREATE TEMP TABLE payment_credits (obligation_id uuid,
            currency text, amount numeric, recorded_at timestamptz, mode text) ON COMMIT DROP""")
        )
        await db.execute(
            text("""INSERT INTO payment_credits VALUES
          (gen_random_uuid(),'MMK',500,'2026-02-01','simulation'),
          (gen_random_uuid(),'MMK',400,'2026-02-02','simulation'),
          (gen_random_uuid(),'XTR',3,'2026-02-01','simulation'),
          (gen_random_uuid(),'MMK',12,'2026-02-01','live')""")
        )
        start = datetime(2026, 2, 1, tzinfo=UTC)
        for mode, expected in [("simulation", {"MMK": 500, "XTR": 3}), ("live", {"MMK": 12})]:
            rows = await db.execute(
                CASH, dict(mode=mode, start=start, stop=start + timedelta(days=1))
            )
            assert {r.currency: r.net for r in rows} == expected


async def test_failed_enqueue_rolls_back_support(client, app):
    from sqlalchemy import event
    from sqlalchemy.exc import SQLAlchemyError

    data, _, _ = await scoped(client)
    path = SUPPORT + "/" + data["request"]["id"]
    auth = await headers(client)

    def fail(_c, _cur, statement, *args):
        if statement.startswith("INSERT INTO notification_outbox"):
            raise SQLAlchemyError("private data")

    engine = app.state.engine.sync_engine
    event.listen(engine, "before_cursor_execute", fail)
    try:
        r = await client.post(
            path,
            headers=command(auth),
            json=dict(version=0, action="reply", message="Private text"),
        )
        assert r.status_code == 503 and "private data" not in r.text
        assert r.headers["X-Correlation-ID"] == r.json()["correlation_id"]
    finally:
        event.remove(engine, "before_cursor_execute", fail)
    assert (await client.get(path)).json()["messages"] == []


async def test_rate_limit_and_permanent_rejection(client, app, caplog):
    from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
    from aiogram.methods import SendMessage

    await scoped(client)
    buyer = await headers(client)
    bot = AsyncMock()
    method = SendMessage(chat_id=OWNER_ID, text="private-provider-payload")
    bot.send_message.side_effect = [
        TelegramRetryAfter(method=method, message="private-error", retry_after=120),
        TelegramForbiddenError(method=method, message="private-error"),
    ]
    factory = app.state.session_factory
    async with factory.begin() as db:
        await db.execute(
            text("""UPDATE notification_outbox SET next_attempt_at=now()+interval '1 day'
        WHERE event_type!='quotation.review'""")
        )
        assert await deliver_one(db, bot, app.state.settings)
        await db.flush()
        assert (
            await db.scalar(
                text("""SELECT extract(epoch FROM next_attempt_at-clock_timestamp())
          FROM notification_outbox WHERE last_error='rate_limited'""")
            )
            > 115
        )
    async with factory.begin() as db:
        await db.execute(
            text(
                "UPDATE notification_outbox SET next_attempt_at=now() WHERE last_error='rate_limited'"
            )
        )
        assert await deliver_one(db, bot, app.state.settings)
    async with factory() as db:
        event = await db.scalar(select(Event).where(Event.status == "dead"))
        assert event.attempts == 2 and event.last_error == "provider_rejected"
        retry = f"/api/v1/owner/notifications/{event.id}/retry"
        assert (
            await client.post(retry, headers=command(buyer), json={"version": 2})
        ).status_code == 403
    assert "private-provider-payload" not in caplog.text and "private-error" not in caplog.text


async def test_thread_history_and_private_telegram_destination(client, app):
    from app.api.communication_schemas import Reply
    from app.database.models import User
    from app.services.support import reply

    data, _, _ = await scoped(client)
    rid = UUID(data["request"]["id"])
    path = f"{SUPPORT}/{rid}"
    factory = app.state.session_factory
    async with factory.begin() as db:
        customer = await db.scalar(select(User).where(User.telegram_id == CUSTOMER_ID))
        for version in range(31):
            await reply(
                db,
                customer,
                rid,
                Reply(version=version, action="reply", message=f"Private message {version}"),
            )
        await db.flush()
        await db.execute(
            text("""UPDATE notification_outbox SET next_attempt_at=now()+interval '1 day'
            WHERE event_type!='support.question'""")
        )
    latest = (await client.get(path)).json()
    assert latest["older"] and [m["sequence"] for m in latest["messages"]] == list(range(2, 32))
    first = (await client.get(path + "?before=2")).json()
    assert not first["older"] and [m["sequence"] for m in first["messages"]] == [1]
    assert first["topic"]["version"] == 31
    bot = AsyncMock()
    async with factory.begin() as db:
        assert await deliver_one(db, bot, app.state.settings)
    sent = bot.send_message.await_args.kwargs
    assert sent["chat_id"] == OWNER_ID
    assert "Private message" not in str(sent)
    assert sent["reply_markup"].inline_keyboard[0][0].web_app.url.endswith(f"/owner/support/{rid}")
    with pytest.raises(IntegrityError):
        async with factory.begin() as db:
            await db.execute(
                text(
                    "UPDATE notification_outbox SET event_type='support.answer' WHERE event_type='support.question'"
                )
            )
    with pytest.raises(IntegrityError):
        async with factory.begin() as db:
            await db.execute(text("DELETE FROM notification_delivery_log"))
