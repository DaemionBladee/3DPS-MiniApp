"""Run transaction scenarios even on CI hosts without a delegated Docker cgroup.

The input is a recorded simulation of tests.analysis_fixtures.cube(). It is
strictly test data. These cases provide no new evidence of native execution.
The original Docker integration tests still require the real engine.
"""

import json
from pathlib import Path
from uuid import uuid4

import asyncpg
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.analysis.profile_config import ENGINE_VERSION
from app.analysis.registry import seed_profiles
from tests import test_inventory, test_orders, test_production, test_scheduling
from tests.signing import ORIGIN
from tests.test_migrations import run_migration


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def migrated_database(database_url):
    # Keep historical simulation profiles out of the active test registry.
    url = make_url(database_url)
    assert not url.query
    name = "3dps_test_recording_" + uuid4().hex
    admin = await asyncpg.connect(
        url.set(drivername="postgresql").render_as_string(hide_password=False)
    )
    await admin.execute(f'CREATE DATABASE "{name}"')
    try:
        dsn = url.set(database=name).render_as_string(hide_password=False)
        run_migration(dsn, "upgrade", "head")
        yield dsn
    finally:
        await admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')
        await admin.close()


class RecordedCube:
    def __init__(self):
        self.data = json.loads(Path(__file__).with_name("m14_recorded_cube.json").read_text())
        # Reuse only the 2.9.2 simulation payload for transaction tests. The
        # current profile uses synthetic IDs, never the historical binary's IDs.
        assert self.data["engine_version"] == "2.9.2+UNKNOWN"
        self.data.pop("worker_image")
        self.image = "sha256:" + "a" * 64
        self.data["executable_sha256"] = "b" * 64
        self.data["engine_version"] = ENGINE_VERSION
        self.data["sandbox"]["cgroup_limits"] = None

    async def execute(self, job, storage, on_started):
        assert job.image == self.image
        assert job.manifest["profile_sha256"] == self.data["profile_sha256"]
        assert job.sha256 == self.data["input_sha256"]
        with await storage.open_verified(job.storage_key, job.size_bytes, job.sha256):
            await on_started()
        return json.dumps(
            self.data
            | {
                "schema_version": 1,
                "normalization_verified": True,
                "task_id": str(job.task_id),
                "lease_token": str(job.lease_token),
            }
        ).encode()


@pytest.fixture
async def recorded(app):
    cube = RecordedCube()
    async with app.state.session_factory.begin() as db:
        await seed_profiles(db, cube.image, cube.data["executable_sha256"], 1)
        await db.execute(text("UPDATE slicer_profiles SET active=true"))
    return cube


async def test_last_material_reservation(client, app, recorded):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN}
    ) as buyer:
        await test_inventory.test_checkout_race_expiry_partial_usage_and_refund(
            client, app, recorded, buyer
        )


@pytest.mark.parametrize(
    "scenario",
    [
        test_scheduling.test_capacity_race_and_expiry,
        test_scheduling.test_owner_review_reassignment_and_capacity_loss,
        test_orders.test_concurrent_reference_unique,
        test_orders.test_mock_hold_and_evidence,
        test_orders.test_no_stock_blocks_checkout,
        test_production.test_partial_failures_and_two_reprints,
        test_production.test_shipment_requires_handover,
        test_production.test_stopped_order_can_be_refunded,
    ],
    ids=lambda fn: fn.__name__,
)
async def test_print_transactions_with_recorded_cube(client, app, recorded, scenario):
    await scenario(client, app, recorded)


async def test_combined_stage_requires_its_own_payment_and_qc(client, app, recorded):
    from tests.analysis_fixtures import cube
    from tests.test_design_intake import approved_print_stage

    rid = await approved_print_stage(client, app, cube())
    # Model a separate browser session for the second stage.
    async with AsyncClient(
        transport=ASGITransport(app=app, client=("192.0.2.14", 12345)),
        base_url=ORIGIN,
        headers={"Origin": ORIGIN},
    ) as second:
        await complete_print_stage(second, app, recorded, rid)


async def complete_print_stage(client, app, recorded, rid):
    from app.analysis.orchestrator import process_one
    from tests.api_helpers import headers
    from tests.inventory_helpers import receive
    from tests.order_helpers import accept_order, act_on_order, screenshot, view
    from tests.scheduling_helpers import approve, printer
    from tests.signing import OWNER_ID
    from tests.test_pricing_api import configure
    from tests.test_production import BOARD, decide

    assert await process_one(
        app.state.session_factory, app.state.storage, recorded, "m14-recording"
    )
    owner, _ = await configure(client)
    await receive(client, owner, grams="1000")
    await printer(client, owner)
    customer, order = await accept_order(client, owner, rid)
    await act_on_order(client, rid, customer, "checkout", 1, quotation_id=order["quotation_id"])
    await act_on_order(
        client, rid, customer, "submit_evidence", 2, receipt_base64=screenshot("red")
    )
    owner = await headers(client, OWNER_ID)
    assert (await client.get(f"{BOARD}/{rid}")).status_code == 409
    verification = dict(reason="Synthetic stage transfer", amount=order["amount"], currency="MMK")
    await act_on_order(
        client, rid, owner, "verify", 3, reference="DESIGN001", code=409, **verification
    )
    await act_on_order(client, rid, owner, "verify", 3, reference="PRINT002", **verification)
    assert (await client.get(f"{BOARD}/{rid}")).status_code == 409
    await approve(client, owner, rid)
    await decide(client, owner, rid, "start")
    await decide(client, owner, rid, "finish", completed=2, grams="7.38", wasted_grams="0")
    await decide(client, owner, rid, "prepare", 409)
    await decide(client, owner, rid, "inspect", passed=2, rejected=0, rework=0)
    await decide(client, owner, rid, "prepare")
    await decide(client, owner, rid, "dispatch", details="Synthetic collection")
    await decide(client, owner, rid, "handover")
    await decide(client, owner, rid, "close")
    await headers(client)
    assert (await view(client, rid))["progress"]["phase"] == "completed"
    async with app.state.session_factory() as db:
        assert await db.scalar(text("SELECT count(*) FROM payment_credits")) == 2


async def test_successful_result_is_retired_once_on_retry(client, app, recorded):
    from app.analysis.orchestrator import process_one
    from tests.api_helpers import headers
    from tests.printing_helpers import submitted
    from tests.test_analysis import concurrent_owner_retry

    data = await submitted(client, await headers(client))
    assert await process_one(app.state.session_factory, app.state.storage, recorded, "m14-retry")
    rid = data["request"]["id"]
    assert len((await client.get(f"/api/v1/requests/{rid}/analysis/results")).json()["items"]) == 1
    await concurrent_owner_retry(client, app, data)
