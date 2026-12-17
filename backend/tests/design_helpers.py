"""Reusable design setup for intake and pricing scenarios."""

from httpx import AsyncClient

from tests.api_helpers import command, headers
from tests.signing import OWNER_ID

BRIEF = {
    "description": "Design a small bracket",
    "intended_use": "Indoor test fixture",
    "dimensions": "30 x 20 x 10",
    "units": "mm",
    "tolerances": "Owner to advise",
    "delivery_kind": "digital",
    "special_requirements": "Rounded edges",
}
SCOPE = {
    "deliverables": "One preview proof and an agreed model",
    "permitted_revisions": 2,
    "exclusions": "No structural certification",
    "includes_digital_delivery": True,
}


async def new_design(
    client: AsyncClient, auth: dict[str, str], kind: str = "custom_design"
) -> dict:
    created = await client.post(
        "/api/v1/requests", headers=command(auth), json={"service_type": kind}
    )
    assert created.status_code == 201, created.text
    request = created.json()["request"]
    result = await client.get(f"/api/v1/requests/{request['id']}/design")
    assert result.status_code == 200, result.text
    return result.json()


async def act(
    client: AsyncClient,
    auth: dict[str, str],
    data: dict,
    action: str,
    extra: dict | None = None,
    owner: bool = False,
    key: str | None = None,
):
    return await client.request(
        "PATCH" if action == "brief" else "POST",
        f"/api/v1/{'owner/' if owner else ''}design-projects/{data['id']}/{action}",
        headers={**command(auth), **({"Idempotency-Key": key} if key else {})},
        json={"expected_version": data["request"]["version"], **(extra or {})},
    )


async def step(
    client: AsyncClient,
    auth: dict[str, str],
    data: dict,
    action: str,
    extra: dict | None = None,
    owner: bool = False,
) -> dict:
    response = await act(client, auth, data, action, extra, owner)
    assert response.status_code == 200, response.text
    return response.json()


async def scoped(
    client: AsyncClient, combined: bool = False, *, both: bool = False
) -> tuple[dict, dict, dict]:
    customer = await headers(client)
    data = await new_design(client, customer, "design_and_print" if combined else "custom_design")
    data = await step(
        client,
        customer,
        data,
        "brief",
        {
            "brief": {
                **BRIEF,
                "delivery_kind": "both" if both else "printing" if combined else "digital",
            }
        },
    )
    data = await step(client, customer, data, "submit")
    owner = await headers(client, OWNER_ID)
    data = await step(
        client,
        owner,
        data,
        "scopes",
        {
            "scope": {**SCOPE, "includes_digital_delivery": both or not combined},
            "reason": "Simulation scope proposal",
        },
        True,
    )
    customer = await headers(client)
    data = await step(
        client, customer, data, "scope-agreements", {"scope_id": data["scopes"][-1]["id"]}
    )
    owner = await headers(client, OWNER_ID)
    return data, customer, owner
