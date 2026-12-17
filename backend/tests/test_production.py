"""M12 real PostgreSQL and authenticated HTTP, including stale owner decisions."""

import asyncio
from decimal import Decimal
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.api_helpers import command, headers
from tests.design_helpers import step
from tests.model_fixtures import BINARY_STL
from tests.order_helpers import act_on_order, screenshot, view
from tests.scheduling_helpers import JOBS, approve
from tests.signing import CUSTOMER_ID, ORIGIN, OWNER_ID
from tests.test_design_intake import image_bytes, published, upload
from tests.test_orders import design, prints

BOARD = "/api/v1/owner/production"


async def work(client, rid):
    r = await client.get(f"{BOARD}/{rid}")
    assert r.status_code == 200, r.text
    return r.json()


async def decide(client, owner, rid, action, expected=200, index=-1, **fields):
    data = await work(client, rid)
    body = dict(version=data["version"], action=action, reason="Internal inspection 2026", **fields)
    if action in {"start", "pause", "resume", "finish", "fail", "cancel", "inspect", "reprint"}:
        body["assignment_id"] = data["jobs"][index]["assignment_id"]
    key = command(owner)
    path = f"{BOARD}/{rid}"
    response = await client.post(path, headers=key, json=body)
    assert response.status_code == expected, (action, response.text)
    if expected == 200:
        assert (await client.post(path, headers=key, json=body)).json() == response.json()
        assert (await client.post(path, headers=command(owner), json=body)).status_code == 409
    return response.json()


@pytest.mark.parametrize("combined,both", [(False, False), (True, False), (True, True)])
async def test_design_delivery_rights(client, app, combined, both):
    data, _, owner = await published(client, combined, with_model=True, both=both)
    rid = data["request"]["id"]
    v = data["versions"][-1]
    path = f"/api/v1/files/{v['manufacturing_file']['id']}/download"
    await decide(client, owner, rid, "release_design", 409, design_version_id=v["id"])
    customer = await headers(client)
    assert (await client.get(path)).status_code == 404
    assert (await client.get(BOARD)).status_code == 403
    approved = await step(
        client, customer, data, "reviews", dict(design_version_id=v["id"], decision="approved")
    )
    assert (
        await client.post(
            f"{BOARD}/{rid}",
            headers=command(customer),
            json=dict(
                version=0,
                reason="fake delivery",
                action="release_design",
                design_version_id=v["id"],
            ),
        )
    ).status_code == 403
    assert (await client.get(path)).status_code == 404
    owner = await headers(client, OWNER_ID)
    await decide(client, owner, rid, "release_design", 409, design_version_id=str(uuid4()))
    await decide(client, owner, rid, "dispatch", 409, details="No physical shipment")
    await decide(client, owner, rid, "release_design", design_version_id=v["id"])
    blocked = await upload(client, owner, approved, "design_proof", image_bytes(), "late.png")
    assert blocked.status_code == 409 and "handoff_completed" in blocked.text
    await headers(client)
    result = await view(client, rid)
    assert result["progress"]["phase"] == "completed" and not result["progress"]["method"]
    download = await client.get(path)
    if combined and not both:
        assert download.status_code == 404 and result["progress"]["file_id"] is None
    else:
        assert download.content == BINARY_STL
        assert result["progress"]["file_id"] == v["manufacturing_file"]["id"]
    async with AsyncClient(
        transport=ASGITransport(app=app, client=("127.0.0.9", 12345)),
        base_url=ORIGIN,
        headers={"Origin": ORIGIN},
    ) as stranger:
        await headers(stranger, CUSTOMER_ID + 9)
        assert (await stranger.get(path)).status_code == 404
        assert (await stranger.get(f"{BOARD}/{rid}")).status_code == 403
        assert (await stranger.get(f"/api/v1/orders/{rid}")).status_code == 404


async def test_preview_only_cannot_be_released(client):
    data, _, _ = await published(client)
    rid = data["request"]["id"]
    version = data["versions"][-1]["id"]
    await step(
        client,
        await headers(client),
        data,
        "reviews",
        dict(design_version_id=version, decision="approved"),
    )
    owner = await headers(client, OWNER_ID)
    assert (await work(client, rid))["release_version"] is None
    await decide(client, owner, rid, "release_design", 409, design_version_id=version)


async def test_unpaid_design(client):
    rid, _, _ = await design(client)
    owner = await headers(client, OWNER_ID)
    assert (await client.get(f"{BOARD}/{rid}")).status_code == 409
    assert (
        await client.post(
            f"{BOARD}/{rid}",
            headers=command(owner),
            json=dict(
                version=0,
                reason="fake release",
                action="release_design",
                design_version_id=str(uuid4()),
            ),
        )
    ).status_code == 409


async def paid_print(client, app, sandbox, delivery=False):
    buyer, [order] = await prints(client, app, sandbox, delivery=delivery)
    rid = order["order_id"]
    await act_on_order(client, rid, buyer, "checkout", 1, quotation_id=order["quotation_id"])
    await act_on_order(client, rid, buyer, "submit_evidence", 2, receipt_base64=screenshot())
    owner = await headers(client, OWNER_ID)
    await act_on_order(
        client,
        rid,
        owner,
        "verify",
        3,
        reason="Bank reference verified",
        amount=order["amount"],
        currency="MMK",
        reference="test-m12",
    )
    assert (await client.get(f"{BOARD}/{rid}")).status_code == 409
    await approve(client, owner, rid)
    return rid, owner


async def test_partial_failures_and_two_reprints(client, app, sandbox):
    rid, owner = await paid_print(client, app, sandbox)

    async def act(action, expected=200, **data):
        return await decide(client, owner, rid, action, expected, **data)

    await act("handover", 409)
    await act("start")
    assert (await act("pause"))["phase"] == "paused"
    await act("resume")
    assert (await client.get(f"{JOBS}/{rid}")).status_code == 409
    await act("finish", 409, completed=2, grams="90000", wasted_grams="0")
    await act("fail", 409, completed=1, grams="0", wasted_grams="0.02")
    await act("fail", downtime_minutes=12, completed=1, grams="0.1", wasted_grams="0.02")
    data = await work(client, rid)
    assert data["events"][0]["downtime_minutes"] == 12
    assert data["progress"]["phase"] == "quality_control" and len(data["jobs"]) == 1
    await act("inspect", 409, passed=2, rejected=0, rework=0)
    await act("inspect", passed=1, rejected=0, rework=0)
    await act("prepare", 409)
    await act("reprint", 409, token="c" * 64)
    data = await work(client, rid)
    [first] = data["jobs"]
    assert first["retry"]["quantity"] == 1 and first["status"] == "failed"
    body = dict(
        action="reprint",
        assignment_id=first["assignment_id"],
        version=data["version"],
        token=first["retry"]["token"],
        reason="Replace missing copy",
    )
    buyer = await headers(client)
    assert (
        await client.post(f"{BOARD}/{rid}", headers=command(buyer), json=body)
    ).status_code == 403
    owner = await headers(client, OWNER_ID)
    race = await asyncio.gather(
        *(client.post(f"{BOARD}/{rid}", headers=command(owner), json=body) for _ in range(2))
    )
    assert sorted(r.status_code for r in race) == [200, 409], [r.text for r in race]
    await act("start")
    await act("finish", completed=1, grams="0.1", wasted_grams="0")
    await act("inspect", passed=0, rejected=0, rework=1)
    await act("inspect", 409, passed=1, rejected=0, rework=0)
    await act("reprint", token=(await work(client, rid))["jobs"][-1]["retry"]["token"])
    await act("start")
    await act("finish", completed=1, grams="0.1", wasted_grams="0.01")
    assert (await act("inspect", passed=1, rejected=0, rework=0))[
        "phase"
    ] == "ready_for_fulfillment"
    await act("prepare")
    await act("close", 409)
    await act("dispatch", details="Counter 3 on Friday")
    await act("handover")
    await act("close")
    assert [j["parent"] for j in (await work(client, rid))["jobs"]] == [None, 1, 2]
    async with app.state.session_factory() as db:
        report = (await client.get("/api/v1/owner/reports/summary?mode=simulation")).json()
        assert Decimal(report["total_grams"]) == Decimal("0.33")
        assert Decimal(report["waste_grams"]) == Decimal("0.03")
        assert Decimal(report["total_cost_mmk"]) == await db.scalar(
            text("SELECT sum(cost_mmk) FROM job_usage")
        )
        assert await db.scalar(text("SELECT count(*) FROM job_usage")) == 3
        assert (
            await db.scalar(
                text("SELECT count(*) FROM notification_outbox WHERE event_type='work.failure'")
            )
            == 1
        )
        assert (
            float(
                await db.scalar(text("SELECT sum(grams+wasted_grams) FROM material_consumptions"))
            )
            == 0.33
        )
        assert not await db.scalar(
            text("SELECT count(*) FROM material_reservations WHERE status='firm'")
        )
        assert not await db.scalar(
            text("SELECT count(*) FROM capacity_holds WHERE status='confirmed'")
        )
    for statement in (
        "UPDATE quality_inspections SET passed=2",
        "DELETE FROM production_events",
        "UPDATE production_jobs SET status='running'",
    ):
        with pytest.raises(IntegrityError):
            async with app.state.session_factory.begin() as db:
                await db.execute(text(statement))
    await headers(client)
    public = await view(client, rid)
    notices = (await client.get("/api/v1/notifications")).json()
    assert notices["items"][0]["title"] == "Print order completed"
    assert "Print failure" not in str(notices)
    assert public["progress"]["phase"] == "completed" and public["progress"]["passed"] == 2
    assert "Internal inspection" not in str(public) and "Test A" not in str(public)


async def test_shipment_requires_handover(client, app, sandbox):
    rid, owner = await paid_print(client, app, sandbox, delivery=True)
    await decide(client, owner, rid, "start")
    await act_on_order(client, rid, owner, "request_refund", 4, reason="Still running", code=409)
    await decide(client, owner, rid, "fail", completed=0, grams="0", wasted_grams="0")
    [job] = (await work(client, rid))["jobs"]
    assert (await decide(client, owner, rid, "reprint", token=job["retry"]["token"]))[
        "phase"
    ] == "queued"
    await decide(client, owner, rid, "start")
    await decide(client, owner, rid, "finish", completed=2, grams="0.02", wasted_grams="0")
    await decide(client, owner, rid, "inspect", passed=2, rework=0, rejected=0)
    await decide(client, owner, rid, "prepare")
    result = await decide(client, owner, rid, "dispatch", details="Example carrier · Tracking 3344")
    assert result["phase"] == "shipped"
    await decide(client, owner, rid, "close", 409)
    await decide(client, owner, rid, "handover")
    await decide(client, owner, rid, "close")
    await headers(client)
    status = (await view(client, rid))["progress"]
    assert status["phase"] == "completed" and status["method"] == "delivery"
    assert status["details"] == "Example carrier · Tracking 3344"
    assert [e["phase"] for e in status["milestones"]][-3:] == ["shipped", "fulfilled", "completed"]


async def test_stopped_order_can_be_refunded(client, app, sandbox):
    rid, owner = await paid_print(client, app, sandbox)
    await decide(client, owner, rid, "start")
    await decide(client, owner, rid, "pause")
    await decide(client, owner, rid, "cancel", completed=0, grams="0", wasted_grams="0.001")
    assert (await view(client, rid, True))["actions"] == ["request_refund"]
    await act_on_order(client, rid, owner, "request_refund", 4, reason="Unable to reschedule")
    assert (await client.get(f"{BOARD}/{rid}")).status_code == 409
    await act_on_order(
        client, rid, owner, "refund", 5, reference="M12-refund", reason="Returned test credit"
    )
    assert (await view(client, rid, True))["progress"] is None
