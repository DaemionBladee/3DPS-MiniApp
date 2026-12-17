"""Build printing requests through the same HTTP endpoints used by the Mini App."""

import hashlib
from urllib.parse import quote
from uuid import uuid4

from httpx import AsyncClient

from tests.analysis_fixtures import cube
from tests.api_helpers import command
from tests.model_fixtures import BINARY_STL, COMPLETE_SPEC


async def draft(client: AsyncClient, auth: dict[str, str]) -> dict:
    response = await client.post(
        "/api/v1/requests", headers=command(auth), json={"service_type": "printing"}
    )
    assert response.status_code == 201, response.text
    return response.json()["request"]


async def item(
    client: AsyncClient, auth: dict[str, str], row: dict, spec: dict | None = None
) -> dict:
    response = await client.post(
        f"/api/v1/requests/{row['id']}/items",
        headers=command(auth),
        json={"expected_version": row["version"], "specification": spec or COMPLETE_SPEC},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def upload(
    client: AsyncClient,
    auth: dict[str, str],
    details: dict,
    data: bytes = BINARY_STL,
    name: str = "triangle.stl",
    key: str | None = None,
):
    row = details["request"]
    item_id = details["items"][-1]["id"]
    return await client.post(
        f"/api/v1/requests/{row['id']}/files?item_id={item_id}&expected_version={row['version']}",
        content=data,
        headers={
            **auth,
            "Idempotency-Key": key or uuid4().hex,
            "Content-Type": "application/octet-stream",
            "X-File-Name": quote(name, safe=""),
            "X-File-Size": str(len(data) or 1),
            "X-Content-SHA256": hashlib.sha256(data).hexdigest(),
        },
    )


async def submitted(client, auth, kind="stl", spec=None, data=None, *, delivery=False):
    details = await item(client, auth, await draft(client, auth), spec)
    response = await upload(
        client, auth, details, cube(kind) if data is None else data, "cube." + kind
    )
    assert response.status_code == 201, response.text
    row = response.json()["request"]
    if delivery:
        prefs = await client.patch(
            f"/api/v1/requests/{row['id']}/intake",
            headers=command(auth),
            json={
                "expected_version": row["version"],
                "customer_notes": "Delivery test",
                "fulfillment_method": "delivery",
                "fulfillment_notes": "City center",
            },
        )
        assert prefs.status_code == 200, prefs.text
        row = prefs.json()["request"]
    response = await client.post(
        f"/api/v1/requests/{row['id']}/submit",
        headers=command(auth),
        json={"expected_version": row["version"]},
    )
    assert response.status_code == 200, response.text
    return response.json()
