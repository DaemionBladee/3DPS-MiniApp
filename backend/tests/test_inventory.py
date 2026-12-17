import asyncio
from decimal import Decimal
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.analysis.orchestrator import process_one
from app.database.pricing_models import PricingEstimate
from app.services.simulation_holds import demand
from tests.api_helpers import command, headers
from tests.inventory_helpers import RECEIPT, STOCK, receive
from tests.order_helpers import BASE, accept_order, act_on_order, screenshot
from tests.printing_helpers import submitted
from tests.scheduling_helpers import approve
from tests.signing import ORIGIN, OWNER_ID
from tests.test_orders import prints


async def detail(client, sid):
    result = await client.get(f"{STOCK}/spools/{sid}")
    assert result.status_code == 200, result.text
    return result.json()


async def test_owner_only_and_strict_inputs(client):
    customer = await headers(client)
    for path in ("", f"/spools/{uuid4()}"):
        assert (await client.get(STOCK + path)).status_code == 403
    data = dict(spool_id=str(uuid4()), version=1, reason="Inventory check")
    for path, body in [
        ("spools", RECEIPT),
        ("adjustments", dict(**data, kind="add", grams="10")),
        ("minimum", dict(**data, minimum_g="100")),
        ("usage", dict(**data, reservation_id=str(uuid4()), grams="2", wasted_grams="0")),
    ]:
        assert (
            await client.post(f"{STOCK}/{path}", headers=command(customer), json=body)
        ).status_code == 403
    owner = await headers(client, OWNER_ID)
    assert (
        await client.post(STOCK + "/spools", headers={"Idempotency-Key": uuid4().hex}, json=RECEIPT)
    ).status_code == 403
    for bad in [
        dict(grams="0"),
        dict(grams="1.2345"),
        dict(grams=-1),
        dict(cost_total="NaN"),
        dict(material_key="dev-petg"),
        dict(mode="live"),
        dict(reason=" "),
    ]:
        assert (
            await client.post(STOCK + "/spools", headers=command(owner), json=RECEIPT | bad)
        ).status_code == 422


async def test_receiving_count_waste_alerts_and_immutable_history(client, app):
    owner = await headers(client, OWNER_ID)
    key = command(owner)
    first = await client.post(STOCK + "/spools", headers=key, json=RECEIPT)
    assert first.status_code == 201, first.text
    sid = first.json()["spool_id"]
    assert (await client.post(STOCK + "/spools", headers=key, json=RECEIPT)).json() == first.json()
    assert (
        await client.post(STOCK + "/spools", headers=command(owner), json=RECEIPT)
    ).status_code == 409
    await receive(client, owner, label="A-102", kind="purchase", grams="40")
    page = (await client.get(STOCK + "?search=a-10&limit=1")).json()
    assert page["total"] == 2 and len(page["rows"]) == 1 and Decimal(page["on_hand"]) == 1040
    assert page["low_variants"] == 0
    assert (await client.get(STOCK + "?low=true")).json()["total"] == 0
    data = dict(spool_id=sid, reason="Shelf count reconciled", version=1)
    adj = STOCK + "/adjustments"
    count = data | dict(kind="count", grams="70")
    race = await asyncio.gather(
        *(client.post(adj, headers=command(owner), json=count) for _ in range(2))
    )
    assert sorted(r.status_code for r in race) == [201, 409]
    assert (
        await client.post(
            STOCK + "/minimum", headers=command(owner), json=data | dict(minimum_g="115")
        )
    ).status_code == 201
    assert (await client.get(STOCK + "?low=true")).json()["total"] == 2
    for i, (kind, value) in enumerate(
        [("waste", "5"), ("return", "1"), ("remove", "3"), ("add", "4"), ("count", "67")], start=2
    ):
        assert (
            await client.post(
                adj, headers=command(owner), json=data | dict(version=i, kind=kind, grams=value)
            )
        ).status_code == 201
    row = await detail(client, sid)
    assert Decimal(row["on_hand"]) == 67 and Decimal(row["variant_free"]) == 107
    assert len(row["events"]) == 8 and row["events"][0]["kind"] == "count"
    assert sum(Decimal(e["delta"]) for e in row["events"]) == 67
    assert (
        await client.post(
            adj, headers=command(owner), json=data | dict(version=7, kind="waste", grams="68")
        )
    ).status_code == 409
    for sql in (
        "UPDATE inventory_movements SET delta_grams=1",
        "DELETE FROM inventory_events",
        "UPDATE filament_spools SET purchased_grams=10",
        """INSERT INTO inventory_movements(event_id,spool_id,kind,delta_grams)
         SELECT id,spool_id,'purchase',1000 FROM inventory_events WHERE kind='opening_stock'""",
        """INSERT INTO inventory_movements(event_id,spool_id,kind,delta_grams)
         SELECT id,spool_id,'adjustment',-10000 FROM inventory_events WHERE kind='minimum'""",
    ):
        with pytest.raises(IntegrityError):
            async with app.state.session_factory.begin() as db:
                await db.execute(text(sql))


@pytest.fixture
async def buyer(app):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN}
    ) as http:
        yield http


async def test_checkout_race_expiry_partial_usage_and_refund(client, app, sandbox, buyer):
    # Distinct sessions and customers ensure the user lock cannot serialize this race.
    auth, [first] = await prints(buyer, app, sandbox, stock="0")
    second_id = 1002
    second_request = await submitted(client, await headers(client, second_id))
    assert await process_one(app.state.session_factory, app.state.storage, sandbox, "m10-race")
    auth2, second = await accept_order(
        client,
        await headers(client, OWNER_ID),
        second_request["request"]["id"],
        customer_id=second_id,
    )
    attempts = [(buyer, auth, first), (client, auth2, second)]
    async with app.state.session_factory() as db:
        estimate = await db.scalar(select(PricingEstimate))
        _, [item] = demand(estimate)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN}
    ) as workshop:
        await race_and_reconcile(workshop, app, attempts, item)


async def race_and_reconcile(client, app, attempts, item):
    owner = await headers(client, OWNER_ID)
    part = (item.grams / 2).quantize(Decimal("0.001"))
    sid = await receive(client, owner, grams=str(part), minimum_g="0")
    other = await receive(client, owner, label="A-102", grams=str(item.grams - part))

    async def checkout(buyer, customer, o):
        return await buyer.post(
            f"{BASE}/{o['order_id']}/checkout",
            headers=command(customer),
            json=dict(action="checkout", version=1, quotation_id=o["quotation_id"]),
        )

    results = await asyncio.gather(*(checkout(*args) for args in attempts))
    assert sorted(r.status_code for r in results) == [200, 409], [r.text for r in results]
    notices = (await client.get("/api/v1/notifications")).json()["items"]
    low = [item for item in notices if item["path"] == "/owner/inventory?low=true"]
    assert len(low) == 1 and low[0]["priority"]
    buyer, customer, loser = attempts[
        next(i for i, r in enumerate(results) if r.status_code == 409)
    ]
    row = await detail(client, sid)
    assert Decimal(row["reserved"]) == part and row["reservations"][0]["status"] == "held"
    assert (
        await client.post(
            STOCK + "/adjustments",
            headers=command(owner),
            json=dict(spool_id=sid, version=1, kind="count", grams="0", reason="Protected stock"),
        )
    ).status_code == 409
    async with app.state.session_factory.begin() as db:
        await db.execute(text("UPDATE simulation_holds SET expires_at=now()-interval '1 second'"))
    assert (await checkout(buyer, customer, loser)).status_code == 200
    rid = loser["order_id"]
    await act_on_order(buyer, rid, customer, "submit_evidence", 2, receipt_base64=screenshot())
    await act_on_order(
        client,
        rid,
        owner,
        "verify",
        3,
        reference="BANK-123",
        amount=loser["amount"],
        currency="MMK",
        reason="Transfer reconciled",
    )
    row = await detail(client, sid)
    assert [e["kind"] for e in row["events"]] == [
        "firm",
        "held",
        "expired",
        "held",
        "opening_stock",
    ]
    [firm] = row["reservations"]
    assert firm["order_id"] == rid and firm["status"] == "firm"
    assert (await detail(client, other))["reservations"][0]["order_item_id"] == firm[
        "order_item_id"
    ]
    b = dict(
        version=1,
        spool_id=sid,
        reservation_id=firm["id"],
        grams="0.002",
        wasted_grams="0.001",
        reason="Measured part and waste",
    )
    path = STOCK + "/usage"
    assert (await client.post(path, headers=command(owner), json=b)).status_code == 409
    await approve(client, owner, rid)
    assert (
        await client.post(path, headers=command(owner), json=b | dict(grams=str(part)))
    ).status_code == 409
    key = command(owner)
    for _ in range(2):
        response = await client.post(path, headers=key, json=b)
        assert response.status_code == 201, response.text
    row = await detail(client, sid)
    remaining = part - Decimal("0.003")
    assert Decimal(row["on_hand"]) == Decimal(row["reserved"]) == remaining
    assert Decimal(row["events"][0]["waste"]) == Decimal("0.001")
    await act_on_order(client, rid, owner, "hold", 4, reason="Paused for review")
    final = b | dict(version=2, grams=str(remaining), wasted_grams="0")
    assert (await client.post(path, headers=command(owner), json=final)).status_code == 409
    await act_on_order(client, rid, owner, "resume", 5, reason="Approved after review")
    await approve(client, owner, rid)
    assert (await client.post(path, headers=command(owner), json=final)).status_code == 201
    row = await detail(client, sid)
    assert Decimal(row["on_hand"]) == 0 and not row["reservations"]
    await act_on_order(client, rid, owner, "request_refund", 6, reason="Customer requested refund")
    row = await detail(client, other)
    assert Decimal(row["reserved"]) == 0 and Decimal(row["on_hand"]) == item.grams - part
    assert row["events"][0]["kind"] == "released"
    async with app.state.session_factory() as db:
        assert await db.scalar(text("SELECT count(*) FROM material_consumptions")) == 2
        assert (
            await db.scalar(
                text("SELECT count(*) FROM inventory_movements WHERE consumption_id IS NOT NULL")
            )
            == 3
        )
