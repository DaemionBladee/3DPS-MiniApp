"""M11 calendar integration on PostgreSQL using real authenticated requests and slice output."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.analysis.orchestrator import process_one
from app.database.analysis_models import SlicerProfile, VirtualPrinterModel
from app.database.pricing_models import PricingEstimate
from app.database.scheduling_models import VirtualPrinter
from app.pricing.configuration import configuration_lock
from app.services.capacity import reconcile
from app.services.planning import Gap, Task, compatible, plan
from tests.api_helpers import command, headers
from tests.order_helpers import BASE, accept_order, act_on_order, screenshot, view
from tests.printing_helpers import submitted
from tests.scheduling_helpers import JOBS, OWNER, PRINTERS, approve, printer
from tests.signing import ORIGIN, OWNER_ID
from tests.test_orders import prints


def test_split_parallel_and_shared_profiles():
    now = datetime.now(UTC)
    model = uuid4()

    def lane(material="both", status="ready"):
        return Gap(
            VirtualPrinter(id=uuid4(), printer_model_id=model, material=material, status=status),
            now,
            now + timedelta(seconds=100),
        )

    a, b = lane(), lane()
    t = Task(uuid4(), model, uuid4(), "dev-pla", 4, 50)
    assert not plan([t], [a, lane("dev-petg"), lane(status="maintenance")])
    split = plan([t], [a, b])
    assert [s.quantity for s in split] == [2, 2]
    assert all(s.end == now + timedelta(seconds=100) for s in split)
    extra = Task(uuid4(), model, uuid4(), "dev-petg", 1, 1)
    assert plan([t, extra], [a, b]) == []
    assert plan([t], [a, b], a.printer.id) == []
    assert not plan([replace(t, required_by=now.date() - timedelta(days=1))], [a, b])
    assert plan([replace(t, required_by=now.date() + timedelta(days=1))], [a, b])


async def test_private_and_closed_contracts(client, registry):
    auth = await headers(client)
    rid = str(uuid4())
    for path in (PRINTERS, JOBS, JOBS + "/" + rid, OWNER + "/capacity-holds"):
        assert (await client.get(path)).status_code == 403
    payload = dict(reason="Customer cannot approve", order_version=1, revision=0, token="b" * 64)
    path = f"{JOBS}/{rid}/assignments"
    assert (await client.post(path, json=payload, headers=command(auth))).status_code == 403
    owner = await headers(client, OWNER_ID)
    for bad in (
        {"mode": "live"},
        {"physical_printer_id": rid},
        {"quantity": 1},
        {"start_at": "2026-01-01"},
    ):
        assert (
            await client.post(path, json=payload | bad, headers=command(owner))
        ).status_code == 422
    assert (
        await client.post(path, json=payload, headers={"Idempotency-Key": uuid4().hex})
    ).status_code == 403
    assert (await client.get(PRINTERS)).json()["physical"] == []
    pid = await printer(client, owner)
    b = dict(printer_id=pid, status="maintenance", version=1, reason="Change nozzle")
    results = await asyncio.gather(
        *(client.post(PRINTERS + "/shifts", json=b, headers=command(owner)) for _ in range(2))
    )
    assert sorted(r.status_code for r in results) == [200, 409]


async def test_capacity_race_and_expiry(client, app, sandbox):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN}
    ) as buyer:
        auth, [first] = await prints(buyer, app, sandbox, calendar=False)
        req = await submitted(client, await headers(client, 1002))
        assert await process_one(app.state.session_factory, app.state.storage, sandbox, "m11")
        owner = await headers(client, OWNER_ID)
        async with app.state.session_factory() as db:
            estimate = await db.scalar(select(PricingEstimate))
            item = estimate.source_snapshot["items"][0]
            profile = await db.scalar(
                select(SlicerProfile).where(SlicerProfile.id == item["profile"]["id"])
            )
            model = await db.get(VirtualPrinterModel, profile.virtual_printer_model_id)
            assert compatible(item, profile, model)
            oversized = item["geometry"] | {"dimensions_mm": {"x": 100000, "y": 1, "z": 1}}
            assert not compatible(item | {"geometry": oversized}, profile, model)
            assert not compatible(item | {"worker_image": "changed"}, profile, model)
            profile.active = False
            assert not compatible(item, profile, model)
            seconds = item["metrics"]["print_seconds"] * item["specification"]["quantity"]
            assert estimate.source_snapshot["calendar"][0]["available_seconds"] == 0
        start = datetime.now(UTC) + timedelta(hours=1)
        await printer(
            client,
            owner,
            window_start=start.isoformat(),
            window_end=(start + timedelta(seconds=seconds)).isoformat(),
        )
        auth2, second = await accept_order(client, owner, req["request"]["id"], customer_id=1002)
        attempts = [(buyer, auth, first), (client, auth2, second)]

        async def checkout(http, token, o):
            return await http.post(
                f"{BASE}/{o['order_id']}/checkout",
                headers=command(token),
                json=dict(action="checkout", version=1, quotation_id=o["quotation_id"]),
            )

        result = await asyncio.gather(*(checkout(*attempt) for attempt in attempts))
        assert sorted(r.status_code for r in result) == [200, 409], [r.text for r in result]
        loser = next(i for i, r in enumerate(result) if r.status_code == 409)
        async with app.state.session_factory.begin() as db:
            assert await db.scalar(text("SELECT count(*) FROM capacity_holds")) == 1
            assert await db.scalar(text("SELECT count(*) FROM material_reservations")) == 1
            await db.execute(
                text("UPDATE simulation_holds SET expires_at=now()-interval '1 second'")
            )
        assert (await checkout(*attempts[loser])).status_code == 200
        async with app.state.session_factory() as db:
            assert sorted(await db.scalars(text("SELECT status FROM capacity_holds"))) == [
                "expired",
                "held",
            ]


async def test_owner_review_reassignment_and_capacity_loss(client, app, sandbox):
    customer, [o] = await prints(client, app, sandbox)
    rid = o["order_id"]
    path = JOBS + "/" + rid
    await act_on_order(client, rid, customer, "checkout", 1, quotation_id=o["quotation_id"])
    await act_on_order(client, rid, customer, "submit_evidence", 2, receipt_base64=screenshot())
    owner = await headers(client, OWNER_ID)
    assert (await client.get(path)).status_code == 409
    assert (await client.get(OWNER + "/capacity-holds")).json()["items"][0]["status"] == "held"
    await act_on_order(
        client,
        rid,
        owner,
        "verify",
        3,
        reason="Checked test receipt",
        amount=o["amount"],
        currency="MMK",
        reference="verified-123",
    )
    [job] = (await client.get(JOBS)).json()["items"]
    assert job["state"] == "awaiting_assignment"
    p = (await client.get(path)).json()
    assert p["token"] and len(p["proposed"]) == 1, p
    first = p["proposed"][0]["printer_id"]
    second = await printer(client, owner, "Other virtual")
    body = dict(order_version=4, revision=0, token=p["token"], reason="Checked bed and time")
    keys = [command(owner), command(owner)]
    responses = await asyncio.gather(
        *(client.post(path + "/assignments", headers=key, json=body) for key in keys)
    )
    assert sorted(r.status_code for r in responses) == [201, 409]
    winner = next(i for i, r in enumerate(responses) if r.status_code == 201)
    replay = await client.post(path + "/assignments", headers=keys[winner], json=body)
    assert replay.status_code == 201 and replay.json() == responses[winner].json()
    assert (
        await client.post(path + "/assignments", headers=command(owner), json=body)
    ).status_code == 409
    assert (await view(client, rid, True))["schedule_state"] == "queued"
    assert (await approve(client, owner, rid, printer_id=second))["version"] == 2
    p = (await client.get(path)).json()
    assert [d["status"] for d in p["history"]] == ["approved", "superseded"]
    assert p["history"][1]["printer_id"] == first
    for statement in [
        "DELETE FROM job_assignments",
        "UPDATE job_assignments SET reason='edited'",
        "UPDATE capacity_holds SET quantity=42",
        """INSERT INTO capacity_holds(order_id,order_item_id,customer_id,printer_model_id,lane_id,profile_id,quantity,estimated_seconds,window_start,window_end,expires_at,status)
        SELECT order_id,order_item_id,customer_id,printer_model_id,lane_id,profile_id,quantity,estimated_seconds,window_start,window_end,expires_at,status
        FROM capacity_holds WHERE status='confirmed'""",
    ]:
        with pytest.raises(IntegrityError):
            async with app.state.session_factory.begin() as db:
                await db.execute(text(statement))
    async with app.state.session_factory() as db:
        assert (
            await db.scalar(
                text(
                    "SELECT count(*) FROM pg_constraint WHERE conname IN ('no_overlap_virtual_printer_id','no_overlap_physical_printer_id') AND contype='x'"
                )
            )
            == 2
        )
    stale = dict(printer_id=second, version=1, status="maintenance", reason="Workshop service")
    assert (
        await client.post(PRINTERS + "/shifts", headers=command(owner), json=stale)
    ).status_code == 409
    fleet = (await client.get(PRINTERS)).json()["printers"]
    for pid in (first, second):
        version = next(p["version"] for p in fleet if p["id"] == pid)
        result = await client.post(
            PRINTERS + "/shifts",
            headers=command(owner),
            json=dict(
                printer_id=pid, version=version, status="maintenance", reason="Workshop service"
            ),
        )
        assert result.status_code == 200, result.text
    status = await view(client, rid, True)
    assert (
        status["status"] == "on_hold"
        and status["payment"] == "paid"
        and not status["planned_start"]
    )
    assert (await client.get(OWNER + "/capacity-holds")).json()["items"] == []
    await act_on_order(client, rid, owner, "resume", 5, reason="No eligible shift", code=409)
    await printer(client, owner, "Replacement")
    await act_on_order(client, rid, owner, "resume", 5, reason="Confirmed replacement shift")
    assert (await view(client, rid, True))["schedule_state"] == "awaiting_assignment"
    assert (await approve(client, owner, rid))["version"] == 3
    await headers(client)
    public = await view(client, rid)
    assert public["schedule_state"] == "queued" and public["planned_start"]
    assert "Replacement" not in str(public) and "Checked bed and time" not in str(public)

    # Two timer passes after the approved booking ends must preserve the
    # payment and write a single hold transition, without inventing completion.
    async with app.state.session_factory.begin() as db:
        await configuration_lock(db)
        for _ in range(2):
            await reconcile(db, datetime.now(UTC) + timedelta(days=2))
        assert (
            await db.scalar(text("SELECT count(*) FROM job_assignments WHERE status='approved'"))
            == 0
        )
        assert (
            await db.scalar(text("SELECT count(*) FROM material_reservations WHERE status='firm'"))
            == 1
        )
    held = await view(client, rid)
    assert held["status"] == "on_hold" and held["payment"] == "paid"
    assert held["version"] == 7 and held["planned_end"] is None
