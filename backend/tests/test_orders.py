import asyncio

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.analysis.orchestrator import process_one
from app.database.analysis_models import SlicerProfile
from app.database.payment_models import Credit
from tests.api_helpers import command, headers
from tests.inventory_helpers import receive
from tests.order_helpers import (
    ACCOUNT,
    BASE,
    DESK,
    DETAILS,
    accept_order,
    act_on_order,
    screenshot,
    set_account,
    view,
)
from tests.printing_helpers import submitted
from tests.signing import CUSTOMER_ID, OWNER_ID
from tests.test_pricing_api import configure
from tests.test_quotations import issued, send


async def design(client):
    rid, owner, _ = await issued(client)
    await set_account(client, owner)
    customer = await headers(client)
    key = command(customer)
    for _ in range(2):
        await send(client, rid, customer, "accept", 2, 1, key=key)
    order = await view(client, rid)
    assert order["mode"] == "simulation" and order["version"] == 1
    assert order["category"] == "digital_goods" and order["hold"] is None
    return rid, customer, order["quotation_id"]


async def test_manual_design_payment_required_and_refund(client, app):
    rid, customer, q = await design(client)
    assert (await view(client, rid))["bank_account"] is None
    await act_on_order(
        client,
        rid,
        customer,
        "checkout",
        1,
        quotation_id=q,
        code=403,
        key={"Idempotency-Key": "missing-csrf"},
    )
    await act_on_order(client, rid, customer, "checkout", 1, quotation_id=q)
    order = await view(client, rid)
    assert order["currency"] == "MMK" and order["bank_account"]["account_number"] == "00123456789"
    assert order["actions"] == ["submit_evidence"]
    await act_on_order(client, rid, customer, "simulate_stars", 2, quotation_id=q, code=422)
    await act_on_order(client, rid, customer, "submit_evidence", 2, code=422)
    await act_on_order(
        client,
        rid,
        customer,
        "submit_evidence",
        2,
        receipt_base64=screenshot(),
        amount="1",
        code=422,
    )
    key = command(customer)
    for _ in range(2):
        await act_on_order(
            client, rid, customer, "submit_evidence", 2, receipt_base64=screenshot(), key=key
        )
    assert (await view(client, rid))["payment"] == "under_review"
    verify = dict(
        reference="Test-123",
        amount=order["amount"],
        currency="MMK",
        reason="Confirmed against statement",
    )
    await act_on_order(client, rid, customer, "verify", 3, code=403, **verify)
    assert (await client.get(f"{DESK}/{rid}/receipt")).status_code == 403
    async with app.state.session_factory() as db:
        assert await db.scalar(text("SELECT count(*) FROM payment_credits")) == 0
        assert await db.scalar(text("SELECT count(*) FROM simulation_holds")) == 0
        assert await db.scalar(text("SELECT count(*) FROM material_reservations")) == 0
    owner = await headers(client, OWNER_ID)
    await act_on_order(client, rid, owner, "release", 3, code=422, reason="Skip proof")
    await act_on_order(client, rid, owner, "verify", 3, code=422, **(verify | dict(currency="XTR")))
    await act_on_order(client, rid, owner, "verify", 3, code=409, **(verify | dict(amount="1")))
    key = command(owner)
    for _ in range(2):
        await act_on_order(client, rid, owner, "verify", 3, key=key, **verify)
    assert (await view(client, rid, True))["status"] == "confirmed"
    await act_on_order(client, rid, owner, "request_refund", 4, reason="Customer request")
    await act_on_order(
        client, rid, owner, "refund", 5, reference="RETURN-001", reason="Manual refund"
    )
    assert (await view(client, rid, True))["status"] == "refunded"
    async with app.state.session_factory() as db:
        for table in ["payment_attempts", "payment_credits", "payment_refunds"]:
            assert await db.scalar(text(f"SELECT count(*) FROM {table}")) == 1
        assert await db.scalar(text("SELECT count(*) FROM sandbox_stars_events")) == 0
    for sql in [
        "UPDATE payment_credits SET amount=1",
        "DELETE FROM payment_refunds",
        "UPDATE stage_orders SET mode='live'",
        "DELETE FROM order_events",
        "UPDATE payment_obligations SET currency='XTR'",
        "DELETE FROM order_bank_accounts",
    ]:
        with pytest.raises(IntegrityError):
            async with app.state.session_factory.begin() as db:
                await db.execute(text(sql))


async def test_account_is_private_versioned_and_pinned(client):
    rid, owner, _ = await issued(client)
    assert (await client.get(ACCOUNT)).json() is None
    customer = await headers(client)
    await send(client, rid, customer, "accept", 2, 1)
    o = await view(client, rid)
    assert not o["actions"] and not o["bank_configured"]
    assert (await client.get(ACCOUNT)).status_code == 403
    assert (await client.post(ACCOUNT, headers=command(customer), json=DETAILS)).status_code == 403
    await act_on_order(
        client, rid, customer, "checkout", 1, quotation_id=o["quotation_id"], code=409
    )
    owner = await headers(client, OWNER_ID)
    await set_account(client, owner)
    customer = await headers(client)
    await act_on_order(client, rid, customer, "checkout", 1, quotation_id=o["quotation_id"])
    owner = await headers(client, OWNER_ID)
    assert (await client.post(ACCOUNT, headers=command(owner), json=DETAILS)).status_code == 409
    updated = DETAILS | dict(version=1, account_number="99999999")
    assert (await client.post(ACCOUNT, headers=command(owner), json=updated)).status_code == 201
    assert (await client.get(ACCOUNT)).json()["version"] == 2
    await headers(client)
    assert (await view(client, rid))["bank_account"] == DETAILS | dict(version=1)


async def test_order_isolation_and_cancellation(client):
    rid, customer, q = await design(client)
    outsider = await headers(client, CUSTOMER_ID + 15)
    assert not (await client.get(BASE)).json()["items"]
    assert (await client.get(f"{BASE}/{rid}")).status_code == 404
    for path in [DESK, f"{DESK}/{rid}", f"{DESK}/{rid}/receipt"]:
        assert (await client.get(path)).status_code == 403
    await act_on_order(client, rid, outsider, "checkout", 1, quotation_id=q, code=404)
    owner = await headers(client, OWNER_ID)
    await act_on_order(client, rid, owner, "cancel", 1, reason="Customer withdrew request")
    customer = await headers(client)
    await act_on_order(client, rid, customer, "checkout", 2, quotation_id=q, code=409)


async def prints(client, app, sandbox, count=1, stock="5000"):
    customer = await headers(client)
    ids = []
    for _ in range(count):
        data = await submitted(client, customer)
        ids.append(data["request"]["id"])
        assert await process_one(app.state.session_factory, app.state.storage, sandbox, "m09-test")
    owner, _ = await configure(client)
    if stock != "0":
        await receive(client, owner, grams=stock)
    await set_account(client, owner)
    async with app.state.session_factory() as db:
        profiles = (await db.scalars(select(SlicerProfile.id))).all()
    response = await client.post(
        "/api/v1/owner/pricing/availability-fixtures",
        headers=command(owner),
        json={
            "expected_version": 0,
            "reason": "Explicit simulation resources",
            "configuration": {
                "ttl_seconds": 3600,
                "stock": [
                    {"material_key": "dev-pla", "color_key": "dev-white", "available_g": "100000"}
                ],
                "capacity": [{"profile_id": str(p), "available_seconds": 100000} for p in profiles],
            },
        },
    )
    assert response.status_code == 201, response.text
    orders = []
    for rid in ids:
        owner = await headers(client, OWNER_ID)
        customer, order = await accept_order(client, owner, rid)
        orders.append(order)
    return customer, orders


async def test_mock_hold_and_evidence(client, app, sandbox):
    customer, [o] = await prints(client, app, sandbox)
    rid = o["order_id"]
    evidence = dict(receipt_base64=screenshot())
    await act_on_order(client, rid, customer, "submit_evidence", 1, **evidence, code=409)
    await act_on_order(client, rid, customer, "checkout", 1, quotation_id=o["quotation_id"])
    await act_on_order(
        client,
        rid,
        customer,
        "submit_evidence",
        2,
        receipt_base64="bad",
        code=422,
    )
    await act_on_order(client, rid, customer, "submit_evidence", 2, **evidence)
    assert (await view(client, rid))["payment"] == "under_review"
    owner = await headers(client, OWNER_ID)
    assert (await client.get(f"{DESK}/{rid}/receipt")).headers["content-type"] == "image/jpeg"
    await act_on_order(client, rid, owner, "hold", 3, reason="Review required")
    assert (await view(client, rid, True))["actions"] == ["resume"]
    await act_on_order(client, rid, owner, "cancel", 4, reason="Unresolved payment", code=409)
    await act_on_order(client, rid, owner, "resume", 4, reason="Review completed")
    await act_on_order(client, rid, owner, "reject", 5, reason="Unreadable attachment")
    customer = await headers(client)
    await act_on_order(client, rid, customer, "submit_evidence", 6, **evidence, code=409)
    async with app.state.session_factory.begin() as db:
        await db.execute(text("UPDATE simulation_holds SET expires_at=now()-interval '1 minute'"))
    await act_on_order(
        client, rid, customer, "submit_evidence", 6, receipt_base64=screenshot("red"), code=409
    )
    await act_on_order(client, rid, customer, "checkout", 6, quotation_id=o["quotation_id"])
    await act_on_order(
        client, rid, customer, "submit_evidence", 7, receipt_base64=screenshot("red")
    )
    owner = await headers(client, OWNER_ID)
    verify = dict(
        reference="test 123",
        amount=o["amount"],
        currency="MMK",
        reason="Checked mock bank transaction",
    )
    for change in [dict(amount="1"), dict(amount="1000000")]:
        await act_on_order(client, rid, owner, "verify", 8, **(verify | change), code=409)
    async with app.state.session_factory.begin() as db:
        await db.execute(text("UPDATE simulation_holds SET expires_at=now()-interval '1 minute'"))
    assert (await act_on_order(client, rid, owner, "verify", 8, **verify))["status"] == "on_hold"
    assert (await view(client, rid, True))["payment"] == "paid"
    await act_on_order(client, rid, owner, "resume", 9, reason="Reserve a new test slot")
    assert (await view(client, rid, True))["hold"] == "firm"
    await act_on_order(client, rid, owner, "request_refund", 10, reason="Customer request")
    await act_on_order(
        client, rid, owner, "refund", 11, reason="Returned mock transfer", reference="Refund-001"
    )
    assert (await view(client, rid, True))["hold"] == "released"


async def test_concurrent_reference_unique(client, app, sandbox):
    customer, orders = await prints(client, app, sandbox, 2)
    for o, color in zip(orders, ["red", "green"], strict=True):
        await act_on_order(
            client, o["order_id"], customer, "checkout", 1, quotation_id=o["quotation_id"]
        )
        await act_on_order(
            client, o["order_id"], customer, "submit_evidence", 2, receipt_base64=screenshot(color)
        )
    owner = await headers(client, OWNER_ID)

    async def verify(o, ref):
        return await client.post(
            f"{DESK}/{o['order_id']}/verification",
            headers=command(owner),
            json=dict(
                action="verify",
                version=3,
                amount=o["amount"],
                currency="MMK",
                reason="Verified synthetic transfer",
                reference=ref,
            ),
        )

    results = await asyncio.gather(verify(orders[0], "test 123"), verify(orders[1], "TEST-123"))
    assert sorted(r.status_code for r in results) == [200, 409]
    async with app.state.session_factory() as db:
        assert len((await db.scalars(select(Credit))).all()) == 1
        assert (
            await db.scalar(text("SELECT count(*) FROM simulation_holds WHERE status='firm'")) == 1
        )


async def test_no_stock_blocks_checkout(client, app, sandbox):
    customer, [o] = await prints(client, app, sandbox, stock="0")
    rid = o["order_id"]

    async def checkout(auth, code):
        await act_on_order(
            client, rid, auth, "checkout", 1, quotation_id=o["quotation_id"], code=code
        )

    # A large legacy pricing fixture and incompatible spools cannot authorize stock.
    await checkout(customer, 409)
    owner = await headers(client, OWNER_ID)
    await receive(client, owner, label="BLACK", color_key="dev-black")
    await receive(client, owner, label="WIDE", diameter_mm="2.85")
    await checkout(await headers(client), 409)
    async with app.state.session_factory() as db:
        assert await db.scalar(text("SELECT count(*) FROM material_reservations")) == 0
        assert await db.scalar(text("SELECT count(*) FROM simulation_holds")) == 0
    sid = await receive(client, await headers(client, OWNER_ID))
    await checkout(await headers(client), 200)
    await act_on_order(
        client,
        rid,
        await headers(client, OWNER_ID),
        "cancel",
        2,
        reason="Cancelled before transfer",
    )
    async with app.state.session_factory() as db:
        assert (
            await db.execute(
                text("SELECT spool_id::text, status, remaining_grams FROM material_reservations")
            )
        ).one() == (sid, "released", 0)


async def test_receipt_preview_is_private_and_tracks_the_current_submission(client):
    rid, customer, quote = await design(client)
    customer_path = f"{BASE}/{rid}/receipt"
    owner_path = f"{DESK}/{rid}/receipt"
    assert (await client.get(customer_path)).status_code == 404
    await act_on_order(client, rid, customer, "checkout", 1, quotation_id=quote)
    await act_on_order(client, rid, customer, "submit_evidence", 2, receipt_base64=screenshot())
    original = await client.get(customer_path, params={"version": 3})
    assert original.status_code == 200 and original.content.startswith(b"\xff\xd8")
    assert original.headers["content-type"] == "image/jpeg"
    assert "no-store" in original.headers["cache-control"]
    assert original.headers["cross-origin-resource-policy"] == "same-origin"
    assert (await client.get(owner_path)).status_code == 403
    await headers(client, CUSTOMER_ID + 15)
    assert (await client.get(customer_path)).status_code == 404
    assert (await client.get(owner_path)).status_code == 403
    owner = await headers(client, OWNER_ID)
    assert (await client.get(customer_path)).status_code == 403
    assert (await client.get(owner_path)).content == original.content
    await act_on_order(client, rid, owner, "reject", 3, reason="Please replace this screenshot")
    customer = await headers(client)
    assert (await client.get(customer_path)).content == original.content
    await act_on_order(
        client, rid, customer, "submit_evidence", 4, receipt_base64=screenshot("green")
    )
    updated = await client.get(customer_path, params={"version": 5})
    assert updated.status_code == 200 and updated.content != original.content
    await headers(client, OWNER_ID)
    assert (await client.get(owner_path, params={"version": 3})).status_code == 409
    assert (await client.get(owner_path, params={"version": 5})).content == updated.content
