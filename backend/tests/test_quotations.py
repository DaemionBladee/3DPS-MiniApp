import asyncio

import pytest
from sqlalchemy import event, func, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.analysis.orchestrator import process_one
from app.api.quotation_schemas import EditLine, PublicLine
from app.database.business_models import AuditLog, NotificationOutbox
from app.database.quotation_models import Quotation
from tests.api_helpers import command, headers
from tests.design_helpers import scoped
from tests.printing_helpers import submitted
from tests.signing import CUSTOMER_ID, OWNER_ID
from tests.test_pricing_api import calculate, configure

OWNER = "/api/v1/owner/quotations"
PUBLIC = "/api/v1/quotations"


async def ready(client):
    data, _, _ = await scoped(client)
    owner, _ = await configure(client, "design")
    rid = data["request"]["id"]
    result = await calculate(
        client,
        owner,
        rid,
        {
            "scope_id": data["scopes"][-1]["id"],
            "estimated_hours": "1.5",
            "hours_per_revision": "0.5",
            "complexity": "standard",
            "usage_rights": "commercial",
        },
    )
    assert result.status_code == 201
    return rid, owner, result.json()["estimate_id"]


async def read(client, rid, owner=True):
    r = await client.get(f"{OWNER if owner else PUBLIC}/{rid}")
    assert r.status_code == 200, r.text
    return r.json()


async def send(client, rid, auth, action, seq, version=0, code=200, key=None, **kw):
    path = PUBLIC if action in {"accept", "decline", "request_change", "reply"} else OWNER
    r = await client.post(
        f"{path}/{rid}",
        headers=key or command(auth),
        json=dict(action=action, sequence=seq, version=version, **kw),
    )
    assert r.status_code == code, r.text
    return r.json()


async def issued(client):
    rid, owner, e = await ready(client)
    await send(client, rid, owner, "approve", 0, estimate_id=e)
    await send(client, rid, owner, "publish", 1, 1)
    return rid, owner, e


async def test_review_to_rejection(client, app):
    rid, owner, e = await ready(client)
    assert (await client.get(OWNER)).json()["counts"]["pending_review"] == 1
    assert (await client.get(OWNER + "?search=bracket&stage=design")).json()["items"][0][
        "request_id"
    ] == rid
    await send(client, rid, owner, "clarify", 0, code=422, message="  ")
    await send(client, rid, owner, "clarify", 0, message="Confirm the edge finish?")
    customer = await headers(client)
    assert (await read(client, rid, False))["item"]["status"] == "clarification_requested"
    await send(client, rid, customer, "reply", 1, message="Rounded as specified")
    owner = await headers(client, OWNER_ID)
    await send(client, rid, owner, "approve", 2, estimate_id=e)
    assert (await read(client, rid))["documents"][0]["policy_version"] == 1
    edit = dict(
        estimate_id=e,
        lines=[dict(description="Model", quantity=2, unit_price="72")],
        validity_minutes=20,
        notes="Two views",
        internal_notes="Private review",
    )
    for price in ["1.5", "1.000000001", "-1", 1.0, "1e3", "0"]:
        await send(
            client,
            rid,
            owner,
            "save",
            3,
            1,
            422,
            **{**edit, "lines": [dict(description="Model", quantity=1, unit_price=price)]},
        )
    await send(client, rid, owner, "save", 3, 1, **edit)
    await send(client, rid, owner, "publish", 3, 1, 409)
    await headers(client)
    assert (await read(client, rid, False))["documents"] == []
    owner = await headers(client, OWNER_ID)
    key = command(owner)
    for _ in range(2):
        await send(client, rid, owner, "publish", 4, 1, key=key)
    await send(client, rid, owner, "save", 5, 1, 409, **edit)
    customer = await headers(client)
    detail = await read(client, rid, False)
    assert all(
        k not in str(detail)
        for k in (
            "Private review",
            "internal_notes",
            "gross_margin",
            "policy_snapshot",
            "source_snapshot",
        )
    )
    assert detail["documents"][0]["total"] == "144.00000000"
    await send(client, rid, customer, "decline", 5, 1, message="Outside budget")
    # Customer retains the final decision in history.
    result = await read(client, rid, False)
    assert result["history"][0]["message"] == "Outside budget"
    assert result["documents"][0]["rejected_at"]
    async with app.state.session_factory() as db:
        events = (
            await db.scalars(
                select(NotificationOutbox).where(NotificationOutbox.event_type.like("quotation.%"))
            )
        ).all()
        assert sorted(x.event_type for x in events) == [
            "quotation.clarify",
            "quotation.declined",
            "quotation.published",
            "quotation.reply",
            "quotation.review",
        ]
        assert all(set(x.payload_minimized) <= {"request_id", "version"} for x in events)


async def test_search_visible_references_and_withdrawn_price(client):
    rid, owner, estimate = await issued(client)
    original = (await read(client, rid))["documents"][0]
    await send(client, rid, owner, "revise", 2, 1, estimate_id=estimate)
    draft = (await read(client, rid))["documents"][0]

    async def search(path, doc):
        response = await client.get(path, params={"search": f"Q-{doc['id'][:8].upper()}"})
        assert response.status_code == 200
        return response.json()["items"]

    assert (await search(OWNER, draft))[0]["total"] == draft["total"]
    await headers(client)
    assert not await search(PUBLIC, draft)
    item = (await search(PUBLIC, original))[0]
    assert item["status"] == "pending_review"
    assert item["version"] == 1
    assert item["total"] is item["currency_code"] is item["expires_at"] is None
    assert (await read(client, rid, False))["item"] == item
    assert (await read(client, rid, False))["documents"][0]["total"] == original["total"]
    owner = await headers(client, OWNER_ID)
    await send(client, rid, owner, "publish", 3, 2)
    await headers(client)
    assert (await search(PUBLIC, original))[0]["version"] == 2
    result = await client.get(PUBLIC, params={"search": f"#{rid[:8].upper()}"})
    assert result.json()["items"] == await search(PUBLIC, draft)
    await headers(client, CUSTOMER_ID + 1)
    assert not await search(PUBLIC, original)


async def test_versions_access_and_racing_accept(client, app):
    rid, owner, e = await issued(client)
    await send(client, rid, owner, "accept", 2, 1, 403)
    await send(client, rid, owner, "revise", 2, 1, estimate_id=e)
    await send(client, rid, owner, "publish", 3, 2)
    stranger = await headers(client, CUSTOMER_ID + 1)
    assert not (await client.get(PUBLIC)).json()["items"]
    assert (await client.get(f"{PUBLIC}/{rid}")).status_code == 404
    await send(client, rid, stranger, "accept", 4, 2, 404)
    customer = await headers(client)
    assert (await client.get(OWNER)).status_code == 403
    assert (await client.get(f"{OWNER}/{rid}")).status_code == 403
    await send(client, rid, customer, "publish", 4, 2, 403)
    await send(client, rid, customer, "accept", 4, 2, 422, total="1")
    await send(client, rid, customer, "accept", 4, 2, 403, key={"Idempotency-Key": "csrf-missing"})
    assert (await read(client, rid, False))["documents"][1]["status"] == "test_superseded"

    async def accept(version):
        return await client.post(
            f"{PUBLIC}/{rid}",
            headers=command(customer),
            json={"action": "accept", "sequence": 4, "version": version},
        )

    responses = await asyncio.gather(accept(1), accept(2), accept(2))
    assert responses[0].status_code == 409
    assert sorted(r.status_code for r in responses) == [200, 409, 409]
    assert (await read(client, rid, False))["documents"][0]["accepted_at"]
    async with app.state.session_factory() as db:
        assert (
            await db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.action == "quotation.accepted")
            )
            == 1
        )
        assert await db.scalar(text("SELECT count(*) FROM stage_orders")) == 1
        assert (
            await db.scalar(text("SELECT count(*) FROM payment_obligations WHERE status='unpaid'"))
            == 1
        )
        assert await db.scalar(text("SELECT count(*) FROM payment_credits")) == 0


async def test_acceptance_rolls_back_without_obligation(client, app):
    rid, _, _ = await issued(client)
    customer = await headers(client)
    key = command(customer)

    def fail(conn, cursor, statement, *args):
        if statement.startswith("INSERT INTO payment_obligations"):
            raise SQLAlchemyError("Synthetic obligation failure")

    event.listen(app.state.engine.sync_engine, "before_cursor_execute", fail)
    try:
        await send(client, rid, customer, "accept", 2, 1, 503, key=key)
    finally:
        event.remove(app.state.engine.sync_engine, "before_cursor_execute", fail)
    assert (await read(client, rid, False))["documents"][0]["status"] == "test_issued"
    async with app.state.session_factory() as db:
        for table in ("stage_orders", "order_events", "payment_obligations"):
            assert await db.scalar(text(f"SELECT count(*) FROM {table}")) == 0
    await send(client, rid, customer, "accept", 2, 1, key=key)


async def test_immutable_and_changed_policy(client, app):
    rid, _, _ = await issued(client)
    for sql in [
        "UPDATE quotations SET notes='oops'",
        "UPDATE quotations SET status='test_accepted', accepted_at=now()",
        "UPDATE quotations SET total=1",
        "UPDATE quotations SET currency_code='XTR'",
        "UPDATE quotations SET lines='[]'::jsonb",
        "UPDATE quotations SET expires_at=expires_at+interval '1 hour'",
        "DELETE FROM quotations",
        "UPDATE quotations SET status='test_expired'",
        "UPDATE quotation_reviews SET sequence=5",
    ]:
        with pytest.raises(IntegrityError):
            async with app.state.session_factory.begin() as db:
                await db.execute(text(sql))
    await configure(client, "design", 1)
    customer = await headers(client)
    await send(client, rid, customer, "accept", 2, 1, 409)
    old = await read(client, rid, False)
    assert not old["can_accept"] and old["documents"][0]["policy_version"] == 1
    await send(client, rid, customer, "request_change", 2, 1, message="Can we simplify?")
    owner = await headers(client, OWNER_ID)
    await send(client, rid, owner, "reject", 3, 1, message="Unavailable in this scope")
    await headers(client)
    assert (await read(client, rid, False))["item"]["status"] == "rejected"


def test_fractional_line_price_can_be_edited_again():
    line = PublicLine(
        description="Finishing", quantity=2, unit_price="0.00000001", subtotal="0.00000002"
    )
    fields = line.model_dump(mode="json")
    assert fields.pop("subtotal") == "0.00000002"
    assert EditLine.model_validate(fields).unit_price == line.unit_price


async def test_native_print(client, app, sandbox):
    customer = await headers(client)
    data = await submitted(client, customer)
    rid = data["request"]["id"]
    assert await process_one(app.state.session_factory, app.state.storage, sandbox, "m08-test")
    owner, _ = await configure(client)
    e = (await calculate(client, owner, rid)).json()["estimate_id"]
    await send(client, rid, owner, "approve", 0, estimate_id=e)
    await send(client, rid, owner, "publish", 1, 1)
    customer = await headers(client)
    doc = (await read(client, rid, False))["documents"][0]
    assert doc["currency_code"] == "MMK" and doc["print_seconds"] > 0
    await send(client, rid, customer, "accept", 2, 1)
    await headers(client, OWNER_ID)
    assert (await read(client, rid))["item"]["status"] == "accepted"


async def test_rollback(client, app):
    rid, owner, e = await ready(client)
    await send(client, rid, owner, "approve", 0, estimate_id=e)

    def fail(conn, cursor, statement, *args):
        if statement.startswith("INSERT INTO notification_outbox"):
            raise SQLAlchemyError("Synthetic outbox failure")

    event.listen(app.state.engine.sync_engine, "before_cursor_execute", fail)
    key = command(owner)
    try:
        await send(client, rid, owner, "publish", 1, 1, 503, key=key)
    finally:
        event.remove(app.state.engine.sync_engine, "before_cursor_execute", fail)
    assert (await read(client, rid))["item"]["status"] == "draft"
    async with app.state.session_factory() as db:
        assert not await db.scalar(select(AuditLog).where(AuditLog.action == "quotation.published"))
    await send(client, rid, owner, "publish", 1, 1, key=key)


async def test_expiry_and_reissue(client, app):
    rid, owner, e = await ready(client)
    await send(client, rid, owner, "approve", 0, estimate_id=e)
    await send(
        client,
        rid,
        owner,
        "save",
        1,
        1,
        estimate_id=e,
        lines=[dict(description="Model", quantity=1, unit_price="136")],
        validity_minutes=1,
        notes="",
        internal_notes="",
    )
    await send(client, rid, owner, "publish", 2, 1)
    customer = await headers(client)
    # Exercise the actual PostgreSQL clock, even with the bot stopped.
    await asyncio.sleep(61)
    await send(client, rid, customer, "accept", 3, 1, 409)
    expired = await read(client, rid, False)
    assert expired["item"]["status"] == "expired"
    owner = await headers(client, OWNER_ID)
    await send(client, rid, owner, "approve", 4, 1, estimate_id=e)
    await send(client, rid, owner, "publish", 5, 2)
    assert [doc["status"] for doc in (await read(client, rid))["documents"]] == [
        "test_issued",
        "test_expired",
    ]
    async with app.state.session_factory() as db:
        assert await db.scalar(select(Quotation).where(Quotation.status == "test_expired"))
        assert await db.scalar(select(AuditLog).where(AuditLog.action == "quotation.expired"))


async def test_private_alerts_retry(client, app):
    from unittest.mock import AsyncMock

    from telegram_bot.quotations import deliver_one

    rid, _, _ = await issued(client)
    bot = AsyncMock()
    bot.send_message.side_effect = [TimeoutError(), None, None]
    factory = app.state.session_factory
    async with factory.begin() as db:
        # Isolate the quotation retry sequence from design-scope updates.
        await db.execute(
            text(
                "UPDATE notification_outbox SET next_attempt_at=now()+interval '1 day' WHERE event_type LIKE 'design.%'"
            )
        )
        assert await deliver_one(db, bot, app.state.settings)
    async with factory.begin() as db:
        await db.execute(
            text("UPDATE notification_outbox SET next_attempt_at=now() WHERE attempts=1")
        )
        assert await deliver_one(db, bot, app.state.settings)
    async with factory.begin() as db:
        assert await deliver_one(db, bot, app.state.settings)
    async with factory.begin() as db:
        assert not await deliver_one(db, bot, app.state.settings)
    assert [c.kwargs["chat_id"] for c in bot.send_message.call_args_list] == [
        OWNER_ID,
        CUSTOMER_ID,
        OWNER_ID,
    ]
    for call in bot.send_message.call_args_list:
        side = "owner" if call.kwargs["chat_id"] == OWNER_ID else "app"
        assert (
            call.kwargs["reply_markup"].inline_keyboard[0][0].web_app.url
            == f"https://testserver/{side}/quotations/{rid}"
        )
        assert "bracket" not in call.kwargs["text"]


async def test_edit_and_publish_are_serialized(client):
    rid, owner, e = await ready(client)
    await send(client, rid, owner, "approve", 0, estimate_id=e)

    async def submit(action, **kwargs):
        return await client.post(
            f"{OWNER}/{rid}",
            headers=command(owner),
            json=dict(action=action, sequence=1, version=1, **kwargs),
        )

    responses = await asyncio.gather(
        submit(
            "save",
            estimate_id=e,
            lines=[dict(description="Design revision", quantity=1, unit_price="151")],
            validity_minutes=20,
            notes="",
            internal_notes="Complexity",
        ),
        submit("publish"),
    )
    assert sorted(r.status_code for r in responses) == [200, 409]
    review = await read(client, rid)
    assert review["sequence"] == 2
    doc = review["documents"][0]
    assert (doc["status"], doc["total"]) in {
        ("test_issued", "136.00000000"),
        ("draft", "151.00000000"),
    }


async def test_customer_change_and_accept_replay(client, app):
    rid, _, e = await issued(client)
    customer = await headers(client)
    await send(client, rid, customer, "request_change", 2, 1, message="Confirm deliverables")
    owner = await headers(client, OWNER_ID)
    await send(client, rid, owner, "approve", 3, 1, estimate_id=e)
    await send(client, rid, owner, "publish", 4, 2)
    customer = await headers(client)
    key = command(customer)
    await send(
        client, rid, customer, "accept", 5, 2, 403, key={**key, "Origin": "https://other.example"}
    )
    first = await send(client, rid, customer, "accept", 5, 2, key=key)
    assert first == await send(client, rid, customer, "accept", 5, 2, key=key)
    async with app.state.session_factory() as db:
        assert (
            await db.scalar(
                select(func.count())
                .select_from(NotificationOutbox)
                .where(NotificationOutbox.event_type == "quotation.accepted")
            )
            == 1
        )
