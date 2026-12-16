import base64
import io

from PIL import Image

from tests.api_helpers import command, headers
from tests.signing import CUSTOMER_ID, OWNER_ID
from tests.test_pricing_api import calculate, configure
from tests.test_quotations import send

BASE = "/api/v1/orders"
DESK = "/api/v1/owner/orders"


ACCOUNT = "/api/v1/owner/payment-account"
DETAILS = dict(
    bank_name="Demo Bank", account_name="Test Workshop", account_number="00123456789", version=0
)


async def set_account(client, owner):
    response = await client.post(ACCOUNT, headers=command(owner), json=DETAILS)
    assert response.status_code == 201, response.text


def screenshot(color="blue"):
    buffer = io.BytesIO()
    Image.new("RGB", (60, 80), color).save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


async def view(client, rid, owner=False):
    r = await client.get(f"{DESK if owner else BASE}/{rid}")
    assert r.status_code == 200, r.text
    return r.json()


async def act_on_order(client, rid, auth, action, version, *, code=200, key=None, **kwargs):
    is_owner = action not in {"checkout", "simulate_stars", "create", "submit_evidence"}
    path = f"{DESK}/{rid}/verification" if is_owner else f"{BASE}/{rid}/checkout"
    r = await client.post(
        path, json=dict(action=action, version=version, **kwargs), headers=key or command(auth)
    )
    assert r.status_code == code, r.text
    return r.json()


async def accept_order(client, owner, rid, basis=None, *, customer_id=CUSTOMER_ID):
    result = await calculate(client, owner, rid, basis)
    assert result.status_code == 201, result.text
    await send(client, rid, owner, "approve", 0, estimate_id=result.json()["estimate_id"])
    await send(client, rid, owner, "publish", 1, 1)
    customer = await headers(client, customer_id)
    await send(client, rid, customer, "accept", 2, 1)
    return customer, await view(client, rid)


async def pay_design(client, data):
    owner, _ = await configure(client, "design")
    await set_account(client, owner)
    rid = data["request"]["id"]
    customer, order = await accept_order(
        client,
        owner,
        rid,
        dict(
            scope_id=data["approved_scope_id"],
            estimated_hours="1.5",
            hours_per_revision="0.5",
            complexity="standard",
            usage_rights="commercial",
        ),
    )
    await act_on_order(client, rid, customer, "checkout", 1, quotation_id=order["quotation_id"])
    await act_on_order(client, rid, customer, "submit_evidence", 2, receipt_base64=screenshot())
    owner = await headers(client, OWNER_ID)
    await act_on_order(
        client,
        rid,
        owner,
        "verify",
        3,
        reason="Manually checked transfer",
        reference="DESIGN001",
        currency="MMK",
        amount=order["amount"],
    )
    refreshed = (await client.get(f"/api/v1/design-projects/{data['id']}")).json()
    assert refreshed["work_released"]
    return refreshed, owner
